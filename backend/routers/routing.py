from typing import Literal

from fastapi import APIRouter, HTTPException
from psycopg2.extras import RealDictCursor

from database.connection import ket_noi_db
from backend.routing_service import calculate_route

router = APIRouter(
    prefix="/api/routing",
    tags=["Routing"]
)


@router.get("/health")
def health():

    conn = ket_noi_db()

    if conn is None:
        raise HTTPException(
            status_code=503,
            detail="PostgreSQL connection failed"
        )

    try:
        with conn.cursor() as cur:
            cur.execute("SELECT 1")
            cur.fetchone()
    finally:
        conn.close()

    return {
        "success": True,
        "database": "connected",
        "algorithm": "Bidirectional Dijkstra",
        "direction": "room_to_poi",
        "modes": [
            "walk",
            "motorcycle",
            "car"
        ]
    }


@router.get("/rooms/{room_id}/pois/{poi_id}")
def route_to_poi(
    room_id: int,
    poi_id: int,
    mode: Literal[
        "walk",
        "motorcycle",
        "car"
    ] = "walk"
):

    conn = ket_noi_db()

    if conn is None:

        raise HTTPException(
            status_code=503,
            detail="PostgreSQL connection failed"
        )

    try:

        with conn.cursor(
            cursor_factory=RealDictCursor
        ) as cur:

            cur.execute(
                """
                SELECT
                    id,
                    title,
                    latitude,
                    longitude
                FROM rooms
                WHERE id = %s
                  AND status = 'da_duyet' AND is_active = TRUE AND (dataset_batch IS NULL OR geocode_level = 'road_approximate')
                  AND latitude IS NOT NULL
                  AND longitude IS NOT NULL
                """,
                (room_id,)
            )

            room = cur.fetchone()

            if room is None:

                raise HTTPException(
                    status_code=404,
                    detail="Room not found"
                )

            cur.execute(
                """
                SELECT
                    id,
                    name,
                    category,
                    ST_Y(geom) AS latitude,
                    ST_X(geom) AS longitude
                FROM osm_pois
                WHERE id = %s
                """,
                (poi_id,)
            )

            poi = cur.fetchone()

            if poi is None:

                raise HTTPException(
                    status_code=404,
                    detail="POI not found"
                )

            start_lat = float(room["latitude"])
            start_lon = float(room["longitude"])

            end_lat = float(poi["latitude"])
            end_lon = float(poi["longitude"])

            cur.execute(
                """
                SELECT ST_Distance(
                    ST_SetSRID(
                        ST_MakePoint(%s, %s),
                        4326
                    )::geography,
                    ST_SetSRID(
                        ST_MakePoint(%s, %s),
                        4326
                    )::geography
                ) AS distance_m
                """,
                (
                    start_lon,
                    start_lat,
                    end_lon,
                    end_lat
                )
            )

            straight_distance = float(
                cur.fetchone()["distance_m"]
            )

    except HTTPException:
        raise

    except Exception as exc:

        print(
            "ROUTING SQL ERROR:",
            repr(exc),
            flush=True
        )

        raise HTTPException(
            status_code=500,
            detail="Routing SQL query failed"
        )

    finally:

        conn.close()

    try:

        print(
            "ROUTING FROM ROOM:",
            room_id,
            start_lat,
            start_lon,
            flush=True
        )

        print(
            "ROUTING TO POI:",
            poi_id,
            end_lat,
            end_lon,
            flush=True
        )

        route = calculate_route(
            start_lat=start_lat,
            start_lon=start_lon,
            end_lat=end_lat,
            end_lon=end_lon,
            mode=mode
        )

        route["direction"] = "room_to_poi"

        route["origin"] = {
            "type": "room",
            "id": room_id,
            "name": room["title"],
            "latitude": start_lat,
            "longitude": start_lon
        }

        route["destination"] = {
            "type": "poi",
            "id": poi_id,
            "name": poi["name"],
            "latitude": end_lat,
            "longitude": end_lon
        }

        return {
            "success": True,
            "room_id": room_id,
            "room_title": room["title"],
            "poi_id": poi_id,
            "poi_name": poi["name"],
            "poi_category": poi["category"],
            "straight_distance_m": round(
                straight_distance,
                1
            ),
            "route": route
        }

    except ValueError as exc:

        raise HTTPException(
            status_code=422,
            detail=str(exc)
        )

    except Exception as exc:

        print(
            "ROUTING CALCULATION ERROR:",
            repr(exc),
            flush=True
        )

        raise HTTPException(
            status_code=500,
            detail="Cannot calculate route"
        )
