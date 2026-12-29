from pathlib import Path
from functools import lru_cache
import pickle
import json

import networkx as nx

from pyproj import Transformer
from shapely.geometry import LineString, Point, mapping
from shapely.ops import unary_union, transform

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data" / "osm"

# WGS84/UTM: đổi vị trí sang hệ tọa độ mét để snap vào mạng đường và tạo vùng đệm.
TO_UTM = Transformer.from_crs(
    4326, 32648, always_xy=True
)

# WGS84/UTM: đổi Polygon kết quả về kinh độ/vĩ độ để trả GeoJSON cho Leaflet.
TO_WGS84 = Transformer.from_crs(
    32648, 4326, always_xy=True
)

WALK_SPEED = 4.5 / 3.6
BUFFER_M = 25



# BUOC_100_SHARED_NETWORK
from backend.routing_service import (
    load_network as shared_load_network,
    LOCK as routing_lock,
    city_for_point,
)

def load_network(city="hn"):
    return shared_load_network("walk", city)


def _create_isochrone(latitude, longitude, city=None):
    # Isochrone: dựng các vùng tiếp cận đi bộ 5, 10 và 15 phút từ điểm xuất phát.
    # Chọn thành phố theo điểm xuất phát nếu API chưa nhận city riêng.
    city = city or city_for_point(latitude, longitude)
    # Nạp đồ thị đi bộ và KDTree node đã dựng trước cho thành phố đó.
    graph, index = load_network(city)

    # Chiếu điểm phòng sang UTM để KDTree đo khoảng cách theo mét.
    ox, oy = TO_UTM.transform(
        longitude, latitude
    )

    # KDTree: tìm node đường gần vị trí phòng nhất để làm điểm bắt đầu đi bộ.
    snap_distance, position = index["tree"].query(
        [ox, oy]
    )

    # Đổi vị trí trong mảng KDTree thành mã node thật trong đồ thị.
    origin = int(
        index["node_ids"][position]
    )

    snap_distance = float(snap_distance)

    # Không tạo vùng nếu điểm phòng cách mạng đường quá 200 m.
    if snap_distance > 200:
        raise ValueError(
            "Room is too far from road network"
        )

    # Quy đổi đoạn nối thẳng tới đường thành thời gian đi bộ ước tính.
    access_seconds = snap_distance / WALK_SPEED

   #ISOCHRONE – PHÂN TÍCH VÙNG ĐI BỘ
   #Show code 2: Tính toán vùng tiếp cận
    times = nx.single_source_dijkstra_path_length(
        graph,
        origin,
        cutoff=max(0, 900 - access_seconds),
        weight="travel_time_s"
    )

    @lru_cache(maxsize=None)
    def xy(node):
        # Ghi nhớ tọa độ UTM của node vì node có thể được dùng nhiều lần khi tạo vùng.
        data = graph.nodes[node]

        return TO_UTM.transform(
            data["longitude"],
            data["latitude"]
        )

    features = []

    # Màu ổn định cho ba lớp thời gian để bản đồ và chú giải luôn khớp nhau.
    colors = {
        5: "#16a34a",
        10: "#2563eb",
        15: "#ca8a04"
    }

    # Isochrone: tạo ba vùng theo giới hạn 5, 10 và 15 phút đi bộ.
    for minutes in [5, 10, 15]:
        # Đổi số phút thành ngân sách giây, trừ thời gian nối từ phòng ra node đường.
        budget = minutes * 60 - access_seconds

        # Tập node mà Dijkstra tới được trong ngân sách của lớp phút hiện tại.
        reachable = {
            node
            for node, seconds in times.items()
            if seconds <= budget
        }

        segments = []

        # Duyệt từng node tới được để dựng các đoạn đường nằm trong vùng tiếp cận.
        for node in reachable:

            # Số giây còn dư sau khi đến node này, dùng để lấy một phần cạnh tiếp theo.
            remaining = budget - times[node]

            # Xét các cạnh xuất phát từ node này trong đồ thị đi bộ.
            for neighbor, edge in graph[node].items():

                # Trọng số thời gian của cạnh, đã được gán khi dựng mạng đường.
                duration = edge["travel_time_s"]

                # Bỏ cạnh lỗi hoặc node đã dùng hết ngân sách thời gian.
                if duration <= 0 or remaining <= 0:
                    continue

                # Tỷ lệ cạnh có thể đi thêm: tối đa 100% chiều dài cạnh.
                fraction = min(
                    1.0,
                    remaining / duration
                )

                x1, y1 = xy(node)
                x2, y2 = xy(neighbor)

                # Nội suy điểm cuối trên cạnh theo phần thời gian còn lại.
                end_x = x1 + (x2 - x1) * fraction
                end_y = y1 + (y2 - y1) * fraction

                # Lưu đoạn đường tới được để sau đó gộp thành vùng Polygon.
                segments.append(
                    LineString([
                        (x1, y1),
                        (end_x, end_y)
                    ])
                )

        #ISOCHRONE – PHÂN TÍCH VÙNG ĐI BỘ
        # Hình dạng theo mạng đường và thời gian, không phải vòng tròn bán kính cố định.
        if segments:

            # Hợp nhất các đoạn đường rời rạc thành một hình học mạng duy nhất.
            network = unary_union(segments)

            # Đệm 25 m hai bên đường để vùng tiếp cận nhìn rõ trên bản đồ.
            polygon = network.buffer(BUFFER_M)

        elif reachable:

            polygon = Point(
                xy(origin)
            ).buffer(BUFFER_M)

        else:
            continue

        # Tính diện tích trên hệ UTM, nơi đơn vị tọa độ là mét.
        area_m2 = polygon.area

        # Chuyển Polygon về WGS84 để GeoJSON/Leaflet có thể vẽ đúng vị trí.
        polygon_wgs84 = transform(
            TO_WGS84.transform,
            polygon
        )

        # Đóng gói Polygon và thông tin mốc phút thành một GeoJSON Feature.
        features.append({
            "type": "Feature",
            "properties": {
                "minutes": minutes,
                "mode": "walking",
                "city": city,
                "color": colors[minutes],
                "reachable_nodes": len(reachable),
                "area_km2": round(
                    area_m2 / 1000000, 4
                ),
                "buffer_m": BUFFER_M
            },
            "geometry": mapping(polygon_wgs84)
        })

    return {
        "type": "FeatureCollection",
        "origin": {
            "latitude": latitude,
            "longitude": longitude,
            "snap_distance_m": round(
                snap_distance, 2
            ),
            "access_seconds": round(
                access_seconds, 2
            )
        },
        "features": features
    }



def create_isochrone(latitude, longitude, city=None):
    with routing_lock:
        return _create_isochrone(latitude, longitude, city)


if __name__ == "__main__":

    print("===== BUOC 100.3 =====")

    result = create_isochrone(
        latitude=21.05,
        longitude=105.8
    )

    output = DATA / "isochrone_room_1.geojson"

    output.write_text(
        json.dumps(
            result,
            ensure_ascii=False,
            indent=2
        ),
        encoding="utf-8"
    )

    for feature in result["features"]:

        properties = feature["properties"]

        print(
            properties["minutes"], "minutes",
            "| Nodes:",
            properties["reachable_nodes"],
            "| Area:",
            properties["area_km2"], "km2",
            "| Geometry:",
            feature["geometry"]["type"]
        )

    print("Saved:", output)
    print("===== BUOC 100.3 COMPLETED =====")
