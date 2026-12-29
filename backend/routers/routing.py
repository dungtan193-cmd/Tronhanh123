from math import asin, cos, radians, sin, sqrt
from typing import Literal

from fastapi import APIRouter, HTTPException
from psycopg2.extras import RealDictCursor
import pandas as pd

from database.connection import ket_noi_db
from backend.routing_service import calculate_route
from backend.rental_study_data import CITIES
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
    # Dijkstra: endpoint lấy hai đầu mút; thuật toán tìm tuyến nằm trong calculate_route.
    # Haversine: endpoint trả khoảng cách đường chim bay để so với quãng đường theo đường bộ.
    # Tải bộ tin lịch sử và lọc đúng bản ghi có mã listing_id.
    frame, _ = dataset()
    matching = frame.loc[frame.id.eq(listing_id)]
    if matching.empty:
        raise HTTPException(status_code=404, detail="Không tìm thấy tin tham khảo.")
    # Lấy bản ghi đầu tiên sau khi xác nhận mã tin tồn tại.
    listing = matching.iloc[0]
    # Dừng nếu tin lịch sử chưa có tọa độ để tạo điểm đầu tuyến.
    if pd.isna(listing.latitude) or pd.isna(listing.longitude):
        raise HTTPException(status_code=422, detail="Tin tham khảo chưa có tọa độ.")

    # Kết nối PostGIS để lấy tọa độ của tiện ích đích.
    conn = ket_noi_db()
    if conn is None:
        raise HTTPException(status_code=503, detail="Chưa kết nối được dữ liệu bản đồ.")
    try:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            # Tra tiện ích theo ID và chuyển tọa độ hình học về vĩ độ/kinh độ.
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

    # Haversine: đổi tọa độ phòng và tiện ích sang số thực trước khi tính khoảng cách thẳng.
    # Chuyển tọa độ của tin và tiện ích từ dữ liệu nguồn thành số thực.
    start_lat, start_lon = float(listing.latitude), float(listing.longitude)
    end_lat, end_lon = float(poi["latitude"]), float(poi["longitude"])
    # Haversine cần vĩ độ ở dạng radian để tính bằng các hàm lượng giác.
    lat1, lat2 = radians(start_lat), radians(end_lat)
    # Tính độ chênh tọa độ; kinh độ cũng đổi sang radian trước khi đưa vào công thức.
    delta_lat, delta_lon = lat2 - lat1, radians(end_lon - start_lon)
    # Haversine: tính đường chim bay; đây là số tham khảo khác với quãng đường theo mạng đường.
    haversine = 2 * 6371000 * asin(sqrt(
        sin(delta_lat / 2) ** 2 + cos(lat1) * cos(lat2) * sin(delta_lon / 2) ** 2
    ))

    try:
        # Điểm đại diện cấp quận xa đường hơn nên cho phép snap 1.500 m; cấp khác 300 m.
        # Tin lịch sử có thể chỉ được định vị tới quận; cho phép connector dài hơn
        # nhưng giữ nguyên trên bản đồ để người xem thấy phần tọa độ đại diện.
        max_snap_m = 1500 if listing.geocode_level == "district" else 300
        # Dijkstra: chuyển hai tọa độ sang service để tìm tuyến trên mạng đường OSM.
        route = calculate_route(
            start_lat, start_lon, end_lat, end_lon, mode,
            city=listing.city, max_snap_m=max_snap_m,
        )
    except FileNotFoundError as exc:
        raise HTTPException(
            status_code=503,
            detail=f"Mạng đường OSM cho {CITIES[listing.city]['label']} chưa được tạo.",
        ) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    # Gắn lời giải thích để UI phân biệt tuyến mạng đường với khoảng cách Haversine.
    route["estimated"] = False
    route_note = (
        f"Tuyến theo mạng đường OpenStreetMap của {CITIES[listing.city]['label']}; "
        "thời gian dựa trên tốc độ đường, chưa tính tình trạng giao thông hiện tại."
    )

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
    # Dijkstra: endpoint xác minh phòng/tiện ích rồi gọi service tính tuyến mạng đường.
    # Mở PostGIS để lấy tọa độ xuất phát và điểm đến.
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

            # Chỉ lấy phòng đã duyệt, đang hoạt động và có tọa độ đủ chính xác để chỉ đường.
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

            # Đọc bản ghi phòng; không tìm thấy thì trả lỗi 404.
            room = cur.fetchone()

            if room is None:

                raise HTTPException(
                    status_code=404,
                    detail="Room not found"
                )

            # Tra tên, nhóm và tọa độ của tiện ích đích theo ID.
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

            # Đọc tiện ích; ID không hợp lệ thì trả lỗi 404.
            poi = cur.fetchone()

            if poi is None:

                raise HTTPException(
                    status_code=404,
                    detail="POI not found"
                )

            # Chuyển bốn tọa độ từ kết quả DB thành số thực cho PostGIS/service.
            start_lat = float(room["latitude"])
            start_lon = float(room["longitude"])

            end_lat = float(poi["latitude"])
            end_lon = float(poi["longitude"])

            # Tính khoảng cách đường chim bay bằng geography WGS84, đơn vị mét.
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

            # Lấy kết quả khoảng cách số từ PostGIS.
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

        # Dijkstra: tính tuyến đường bộ theo loại phương tiện được chọn.
        route = calculate_route(
            start_lat=start_lat,
            start_lon=start_lon,
            end_lat=end_lat,
            end_lon=end_lon,
            mode=mode
        )

        # Gắn hướng tuyến để frontend biết phòng là điểm xuất phát và tiện ích là đích.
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

    except FileNotFoundError as exc:
        raise HTTPException(
            status_code=503,
            detail="Mạng đường OSM cho thành phố của phòng chưa được tạo.",
        ) from exc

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
