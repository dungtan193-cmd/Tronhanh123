import json
import subprocess

from fastapi import APIRouter, HTTPException, Query

router = APIRouter(
    prefix="/api/gis-v2",
    tags=["GIS Metro Flood"]
)


def query_json(sql):
    try:
        result = subprocess.run(
            [
                "docker", "exec",
                "-e", "PGCLIENTENCODING=UTF8",
                "postgres_db",
                "psql",
                "-X", "-q", "-t", "-A",
                "-v", "ON_ERROR_STOP=1",
                "-U", "postgres",
                "-d", "tronhanh123",
                "-c", sql
            ],
            capture_output=True,
            timeout=30
        )

        if result.returncode != 0:
            error = result.stderr.decode(
                "utf-8", errors="replace"
            )
            print("GIS SQL ERROR:", error)
            raise HTTPException(
                status_code=500,
                detail="GIS SQL error"
            )

        return json.loads(
            result.stdout.decode("utf-8").strip()
            or "null"
        )

    except subprocess.TimeoutExpired:
        raise HTTPException(
            status_code=503,
            detail="GIS database timeout"
        )


def get_room(room_id):

    room = query_json(f"""
        SELECT row_to_json(t)
        FROM (
            SELECT id, latitude, longitude
            FROM rooms
            WHERE id = {room_id}
              AND status = 'da_duyet' AND is_active = TRUE AND (dataset_batch IS NULL OR geocode_level = 'road_approximate')
              AND latitude BETWEEN -90 AND 90
              AND longitude BETWEEN -180 AND 180
        ) t;
    """)

    if room is None:
        raise HTTPException(
            status_code=404,
            detail="Chưa đủ dữ liệu vị trí để phân tích tiện ích xung quanh và chỉ đường."
        )

    return room


def get_pois(room_id, radius_m, limit):

    get_room(room_id)

    return query_json(f"""
        WITH room_location AS (
            SELECT ST_SetSRID(
                ST_MakePoint(longitude, latitude),
                4326
            )::geography AS location
            FROM rooms
            WHERE id = {room_id}
        )

        SELECT COALESCE(
            json_agg(t ORDER BY t.distance_m),
            '[]'::json
        )
        FROM (
            SELECT
                p.id,
                p.name,
                p.category,
                p.subcategory,
                ST_Y(p.geom) AS latitude,
                ST_X(p.geom) AS longitude,
                ROUND(
                    ST_Distance(
                        p.geom::geography,
                        r.location
                    )::numeric, 2
                ) AS distance_m

            FROM osm_pois p
            CROSS JOIN room_location r

            WHERE ST_DWithin(
                p.geom::geography,
                r.location,
                {radius_m}
            )

            AND p.category IN (
                'university',
                'hospital',
                'bus_stop',
                'park',
                'school',
                'metro_station',
                'flood_point'
            )

            ORDER BY distance_m, p.id
            LIMIT {limit}
        ) t;
    """)


@router.get("/rooms/{room_id}/summary")
def summary(room_id: int):

    room = get_room(room_id)

    pois = get_pois(room_id, 1000, 100000)

    counts = {
        "universities_1km": 0,
        "hospitals_1km": 0,
        "bus_stops_1km": 0,
        "parks_1km": 0,
        "schools_1km": 0,
        "metro_stations_1km": 0,
        "flood_points_1km": 0
    }

    mapping = {
        "university": "universities_1km",
        "hospital": "hospitals_1km",
        "bus_stop": "bus_stops_1km",
        "park": "parks_1km",
        "school": "schools_1km",
        "metro_station": "metro_stations_1km",
        "flood_point": "flood_points_1km"
    }

    for poi in pois:
        key = mapping.get(poi["category"])
        if key:
            counts[key] += 1

    nearest = query_json(f"""
        WITH room_location AS (
            SELECT ST_SetSRID(
                ST_MakePoint(longitude, latitude),
                4326
            )::geography AS location
            FROM rooms
            WHERE id = {room_id}
        )

        SELECT COALESCE(json_agg(t), '[]'::json)
        FROM (
            SELECT DISTINCT ON (p.category)
                p.category,
                p.name,
                ROUND(
                    ST_Distance(
                        p.geom::geography,
                        r.location
                    )::numeric, 2
                ) AS distance_m

            FROM osm_pois p
            CROSS JOIN room_location r

            WHERE p.category IN (
                'university',
                'metro_station',
                'flood_point'
            )

            ORDER BY
                p.category,
                ST_Distance(
                    p.geom::geography,
                    r.location
                )
        ) t;
    """)

    nearest = {
        item["category"]: item
        for item in nearest
    }

    university = nearest.get("university", {})
    metro = nearest.get("metro_station", {})
    flood = nearest.get("flood_point", {})

    data = {
        **room,
        **counts,
        "room_id": room_id,
        "total_pois_1km": len(pois),

        "university_name": university.get("name"),
        "nearest_university_distance_m":
            university.get("distance_m"),

        "nearest_university_m":
            university.get("distance_m"),

        "nearest_metro": metro.get("name"),
        "nearest_metro_m": metro.get("distance_m"),

        "nearest_flood": flood.get("name"),
        "nearest_flood_m": flood.get("distance_m")
    }

    return {
        **data,
        "success": True,
        "status": "success",
        "data": data,
        "summary": data
    }


@router.get("/rooms/{room_id}/nearby")
def nearby(
    room_id: int,
    radius_m: int = Query(1000, ge=1, le=20000),
    limit: int = Query(3000, ge=1, le=3000)
):

    rows = get_pois(room_id, radius_m, limit)

    return {
        "success": True,
        "status": "success",
        "room_id": room_id,
        "total": len(rows),
        "radius_m": radius_m,
        "data": rows,
        "pois": rows,
        "items": rows
    }
