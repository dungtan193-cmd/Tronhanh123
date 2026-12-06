import json
import subprocess
from threading import Lock

from fastapi import APIRouter, HTTPException
from backend.isochrone_service import create_isochrone

router = APIRouter(
    prefix="/api/isochrone",
    tags=["Isochrone Map"]
)

compute_lock = Lock()


@router.get("/health")
def health():

    return {
        "success": True,
        "algorithm": "Dijkstra",
        "mode": "walking",
        "speed_kmh": 4.5,
        "minutes": [5, 10, 15],
        "crs": "EPSG:4326",
        "calculation_crs": "EPSG:32648"
    }


@router.get("/rooms/{room_id}")
def room_isochrone(room_id: int):

    sql = f"""
        SELECT row_to_json(t)
        FROM (
            SELECT
                id,
                latitude,
                longitude
            FROM rooms
            WHERE id = {room_id}
              AND status = 'da_duyet' AND is_active = TRUE AND (dataset_batch IS NULL OR geocode_level = 'road_approximate')
              AND latitude BETWEEN 20.55 AND 21.45
              AND longitude BETWEEN 105.15 AND 106.10
        ) t;
    """

    try:

        result = subprocess.run(
            [
                "docker", "exec",
                "-e", "PGCLIENTENCODING=UTF8",
                "postgres_db",
                "psql", "-X", "-q", "-t", "-A",
                "-v", "ON_ERROR_STOP=1",
                "-U", "postgres",
                "-d", "tronhanh123",
                "-c", sql
            ],
            capture_output=True,
            timeout=20,
            check=True
        )

        room = json.loads(
            result.stdout.decode("utf-8").strip()
            or "null"
        )

    except Exception as exc:

        print("ISOCHRONE DB ERROR:", exc)

        raise HTTPException(
            status_code=503,
            detail="Database unavailable"
        )

    if room is None:

        raise HTTPException(
            status_code=404,
            detail="Room location unavailable"
        )

    try:

        with compute_lock:

            data = create_isochrone(
                room["latitude"],
                room["longitude"]
            )

        return {
            "success": True,
            "room_id": room_id,
            "data": data
        }

    except ValueError as exc:

        raise HTTPException(
            status_code=422,
            detail=str(exc)
        )

    except Exception as exc:

        print("ISOCHRONE ERROR:", exc)

        raise HTTPException(
            status_code=500,
            detail="Cannot calculate isochrone"
        )
