from math import asin, cos, radians, sin, sqrt
from typing import Literal

from fastapi import APIRouter, HTTPException
from psycopg2.extras import RealDictCursor
import pandas as pd

from database.connection import ket_noi_db
from backend.routing_service import calculate_route
from backend.routers.rental_study import dataset

router = APIRouter(
    prefix="/api/routing",
    tags=["Routing"]
)


@router.get("/references/{listing_id}/pois/{poi_id}")
def route_to_reference_poi(
    listing_id: str,
    poi_id: int,
    mode: Literal["walk", "motorcycle", "car"] = "walk",
):
    frame, _ = dataset()
    matching = frame.loc[frame.id.eq(listing_id)]
    if matching.empty:
        raise HTTPException(status_code=404, detail="Không tìm thấy tin tham khảo.")
    listing = matching.iloc[0]
    if pd.isna(listing.latitude) or pd.isna(listing.longitude):
        raise HTTPException(status_code=422, detail="Tin tham khảo chưa có tọa độ.")

    conn = ket_noi_db()
    if conn is None:
        raise HTTPException(status_code=503, detail="Chưa kết nối được dữ liệu bản đồ.")
    try:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute(
                """
                SELECT id, name, category, ST_Y(geom) AS latitude, ST_X(geom) AS longitude
                FROM osm_pois WHERE id = %s
                """,
                (poi_id,),
            )
            poi = cur.fetchone()
            if poi is None:
                raise HTTPException(status_code=404, detail="Không tìm thấy tiện ích.")
    finally:
        conn.close()

    start_lat, start_lon = float(listing.latitude), float(listing.longitude)
    end_lat, end_lon = float(poi["latitude"]), float(poi["longitude"])
    lat1, lat2 = radians(start_lat), radians(end_lat)
    delta_lat, delta_lon = lat2 - lat1, radians(end_lon - start_lon)
    haversine = 2 * 6371000 * asin(sqrt(
        sin(delta_lat / 2) ** 2 + cos(lat1) * cos(lat2) * sin(delta_lon / 2) ** 2
    ))

    if listing.city == "hn":
        try:
            route = calculate_route(start_lat, start_lon, end_lat, end_lon, mode)
        except (ValueError, FileNotFoundError) as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        route["estimated"] = False
        route_note = "Tuyến tính theo mạng đường bộ OpenStreetMap của Hà Nội."
    else:
        # Bộ định tuyến đường bộ hiện chỉ có mạng Hà Nội; các thành phố còn lại
        # dùng ước lượng quãng đường và tốc độ trung bình, không vẽ thành tuyến thật.
        road_factor = 1.3
        speed_kmh = {"walk": 4.5, "motorcycle": 22.0, "car": 18.0}[mode]
        road_distance = haversine * road_factor
        duration_minutes = max(1.0, road_distance / (speed_kmh * 1000 / 60))
        route = {
            "success": True, "mode": mode, "distance_m": round(road_distance, 1),
            "distance_km": round(road_distance / 1000, 3),
            "duration_seconds": round(duration_minutes * 60, 1),
            "duration_minutes": round(duration_minutes, 1),
            "geometry": None, "estimated": True,
        }
        route_note = "Ước lượng từ khoảng cách và tốc độ trung bình; chưa tính theo mạng đường thực tế."

    return {
        "success": True, "room_id": listing_id,
        "room_title": f"Tin tham khảo · {listing.district}",
        "poi_id": poi_id, "poi_name": poi["name"], "poi_category": poi["category"],
        "straight_distance_m": round(haversine, 1), "route": route,
        "route_note": route_note,
    }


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
