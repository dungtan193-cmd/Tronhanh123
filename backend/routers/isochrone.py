from threading import Lock

from fastapi import APIRouter, HTTPException
from psycopg2.extras import RealDictCursor

from backend.isochrone_service import create_isochrone
from database.connection import ket_noi_db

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
    connection = None
    try:
        connection = ket_noi_db()
        if connection is None:
            raise RuntimeError("Database connection could not be opened")
        with connection.cursor(cursor_factory=RealDictCursor) as cursor:
            cursor.execute(
                """
                SELECT id, latitude, longitude
                FROM rooms
                WHERE id = %s
                  AND status = 'da_duyet'
                  AND is_active = TRUE
                  AND (dataset_batch IS NULL OR geocode_level = 'road_approximate')
                  AND latitude BETWEEN 20.55 AND 21.45
                  AND longitude BETWEEN 105.15 AND 106.10
                """,
                (room_id,),
            )
            room = cursor.fetchone()
    except Exception as exc:
        print("ISOCHRONE DB ERROR:", exc)
        raise HTTPException(
            status_code=503,
            detail="Database unavailable"
        )
    finally:
        if connection is not None:
            connection.close()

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
