import json

from fastapi import APIRouter, HTTPException, Query
from database.connection import ket_noi_db

router = APIRouter(
    prefix="/api/gis-v2",
    tags=["GIS Metro Flood"]
)


def query_json(sql):
    # Dùng một kết nối PostGIS để chạy truy vấn JSON do endpoint truyền vào.
    conn = ket_noi_db()
    if conn is None:
        raise HTTPException(
            status_code=503,
            detail="Không kết nối được cơ sở dữ liệu GIS."
        )

    try:
        with conn.cursor() as cursor:
            # Gửi SQL tới PostGIS và lấy một dòng kết quả.
            cursor.execute(sql)
            row = cursor.fetchone()
        # Trả None nếu SQL không tạo ra giá trị JSON.
        if row is None or row[0] is None:
            return None
        # psycopg2 có thể trả JSON dạng chuỗi hoặc object Python; chuẩn hóa thành object.
        value = row[0]
        return json.loads(value) if isinstance(value, str) else value
    except HTTPException:
        raise
    except Exception as exc:
        print("GIS SQL ERROR:", repr(exc), flush=True)
        raise HTTPException(
            status_code=500,
            detail="Không truy vấn được dữ liệu tiện ích GIS."
        ) from exc
    finally:
        conn.close()


def get_room(room_id):
    # Lấy vị trí phòng đã duyệt và đang hoạt động, chỉ khi vĩ/kinh độ nằm trong miền hợp lệ.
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

    # POI visualization: xác nhận phòng tồn tại trước khi truy vấn các tiện ích quanh phòng.
    get_room(room_id)

#Phân tích tiện ích xung quanh – Proximity Analysis
#Show code 3: Tạo điểm không gian và gán hệ tọa độ
# ST_MakePoint(): Tạo điểm từ kinh độ và vĩ độ.
# ST_SetSRID(): Gán hệ tọa độ.
# 4326: Mã EPSG của WGS84.
# ::geography: Chuyển sang kiểu dữ liệu phù hợp để tính khoảng cách địa lý theo mét.
# location: Vị trí phòng.
    return query_json(f"""
        -- room_location đổi cặp kinh độ/vĩ độ của phòng thành geography WGS84.
        WITH room_location AS (
            
            SELECT ST_SetSRID(
                ST_MakePoint(longitude, latitude),
                4326
            )::geography AS location
            FROM rooms
            WHERE id = {room_id}
        )

        -- Gom danh sách tiện ích gần nhất thành JSON; nếu rỗng thì trả mảng rỗng.
        SELECT COALESCE(
            json_agg(t ORDER BY t.distance_m),
            '[]'::json
        )
        FROM (
            -- Chọn thuộc tính hiển thị và tính khoảng cách thật theo geography.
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

            -- Kết hợp từng tiện ích với đúng một vị trí phòng.
            FROM osm_pois p
            CROSS JOIN room_location r
            -- Phân tích vùng lân cận bằng PostGIS.
            -- Lọc tiện ích nằm trong bán kính yêu cầu rồi sắp theo khoảng cách.
   
            WHERE ST_DWithin(
                p.geom::geography,
                r.location,
                {radius_m}
            )

            -- Chỉ trả các nhóm tiện ích mà giao diện bản đồ hỗ trợ.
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
    # Lấy thông tin phòng và toàn bộ POI trong 1 km để dựng bộ đếm tiện ích.
    room = get_room(room_id)

    pois = get_pois(room_id, 1000, 100000)

    # Khởi tạo bộ đếm bằng 0; mỗi nhóm API sẽ tăng bộ đếm tương ứng.
    counts = {
        "universities_1km": 0,
        "hospitals_1km": 0,
        "bus_stops_1km": 0,
        "parks_1km": 0,
        "schools_1km": 0,
        "metro_stations_1km": 0,
        "flood_points_1km": 0
    }

    # Ánh xạ category lưu trong PostGIS sang tên trường trả về cho frontend.
    mapping = {
        "university": "universities_1km",
        "hospital": "hospitals_1km",
        "bus_stop": "bus_stops_1km",
        "park": "parks_1km",
        "school": "schools_1km",
        "metro_station": "metro_stations_1km",
        "flood_point": "flood_points_1km"
    }

    # POI visualization: gom kết quả thành số lượng từng nhóm tiện ích cho phần tóm tắt bản đồ.
    for poi in pois:
        key = mapping.get(poi["category"])
        if key:
            counts[key] += 1

    # Truy vấn thêm POI gần nhất của từng nhóm để hiển thị dòng tóm tắt.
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
