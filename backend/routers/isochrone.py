import json
import subprocess
from threading import Lock

from fastapi import APIRouter, HTTPException
import pandas as pd
from backend.isochrone_service import create_isochrone
from backend.routers.rental_study import dataset, listing_row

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
              AND latitude IS NOT NULL AND longitude IS NOT NULL
        ) t;
    """

    # Chạy truy vấn trong container PostgreSQL rồi chuyển JSON đầu ra thành dict.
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

    # Không có bản ghi phòng hợp lệ thì không có điểm bắt đầu cho vùng tiếp cận.
    if room is None:

        raise HTTPException(
            status_code=404,
            detail="Room location unavailable"
        )

    try:

        # Tránh hai request đồng thời dùng đồ thị lớn cùng lúc.
        with compute_lock:

            # Service chạy Dijkstra rồi trả Polygon GeoJSON cho ba ngưỡng thời gian.
            data = create_isochrone(
                room["latitude"],
                room["longitude"],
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

    except FileNotFoundError as exc:
        raise HTTPException(
            status_code=503,
            detail="Mạng đường đi bộ OSM cho thành phố của phòng chưa được tạo.",
        ) from exc

    except Exception as exc:

        print("ISOCHRONE ERROR:", exc)

        raise HTTPException(
            status_code=500,
            detail="Cannot calculate isochrone"
        )


@router.get("/references/{listing_id}")
def reference_isochrone(listing_id: str):
    # Isochrone: endpoint dành cho tin tham khảo, dùng chung service dựng vùng đi bộ.
    frame, _ = dataset()
    # Tìm đúng dòng tin lịch sử theo ID.
    listing = listing_row(frame, listing_id)
    # Không có tọa độ đại diện thì báo lỗi thay vì dùng điểm mặc định.
    if pd.isna(listing.latitude) or pd.isna(listing.longitude):
        raise HTTPException(status_code=404, detail="Tin tham khảo chưa có tọa độ.")
    try:
        # Dùng khóa chung và cùng service giống tuyến phòng thật.
        with compute_lock:
            data = create_isochrone(
                float(listing.latitude),
                float(listing.longitude),
                city=listing.city,
            )
        return {"success": True, "room_id": listing_id, "data": data}
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except FileNotFoundError as exc:
        raise HTTPException(
            status_code=503,
            detail="Mạng đường đi bộ OSM cho thành phố của tin chưa được tạo.",
        ) from exc
    except Exception as exc:
        print("ISOCHRONE ERROR:", exc)
        raise HTTPException(status_code=500, detail="Cannot calculate isochrone") from exc
