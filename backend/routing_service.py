from pathlib import Path
from threading import RLock
import pickle
import gc
import math

import networkx as nx

from pyproj import Transformer
from backend.rental_study_data import CITIES

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data" / "osm"

MODES = {
    "walk": "walk",
    "motorcycle": "motorcycle",
    "car": "car"
}

# WGS84/UTM: chuyển kinh độ/vĩ độ sang mét để đo khoảng cách đến nút đường.
TRANSFORMER = Transformer.from_crs(
    4326, 32648, always_xy=True
)

LOCK = RLock()

CURRENT_MODE = None
CURRENT_CITY = None
GRAPH = None
INDEX = None


NETWORK_CITY_NAMES = {"hn": "hanoi", "hcm": "hcm", "dn": "danang"}

def load_network(mode, city="hn"):

    global CURRENT_MODE, CURRENT_CITY, GRAPH, INDEX

    if mode not in MODES:
        raise ValueError("Invalid transport mode")
    if city not in NETWORK_CITY_NAMES:
        raise ValueError("Invalid city for road network")

    if CURRENT_MODE == mode and CURRENT_CITY == city and GRAPH is not None:
        return GRAPH, INDEX

    GRAPH = None
    INDEX = None
    CURRENT_MODE = None
    CURRENT_CITY = None

    gc.collect()

    network_city = NETWORK_CITY_NAMES[city]
    graph_file = DATA / f"{network_city}_{mode}_network.pkl"
    index_file = DATA / f"{network_city}_{mode}_kdtree.pkl"

    if not graph_file.exists():
        raise FileNotFoundError(graph_file)

    if not index_file.exists():
        raise FileNotFoundError(index_file)

    print("Loading network:", network_city, mode, flush=True)

    with graph_file.open("rb") as f:
        graph = pickle.load(f)

    with index_file.open("rb") as f:
        index = pickle.load(f)

    GRAPH = graph
    INDEX = index
    CURRENT_MODE = mode
    CURRENT_CITY = city

    print("Network ready:", network_city, mode, flush=True)

    return GRAPH, INDEX


def nearest_node(index, lat, lon):
    # WGS84/UTM: dùng cùng phép chiếu với lúc dựng chỉ mục nút mạng đường.
    x, y = TRANSFORMER.transform(lon, lat)

    # KDTree: truy vấn nút đường gần nhất và lấy khoảng cách snap tính bằng mét.
    distance, position = index["tree"].query(
        [x, y]
    )

    node = int(index["node_ids"][position])

    return node, float(distance)


# Dijkstra: nối điểm đầu/cuối vào nút đường rồi tìm tuyến có tổng thời gian nhỏ nhất.
# KDTree: hàm nearest_node phía trên tìm nút đường gần nhất cho hai đầu tuyến.
def city_for_point(latitude, longitude):
    for city, settings in CITIES.items():
        min_lon, min_lat, max_lon, max_lat = settings["bounds"]
        if min_lat <= latitude <= max_lat and min_lon <= longitude <= max_lon:
            return city
    raise ValueError("Tọa độ nằm ngoài vùng có mạng đường hỗ trợ")


def city_for_coordinates(start_lat, start_lon, end_lat, end_lon):
    start_city = city_for_point(start_lat, start_lon)
    end_city = city_for_point(end_lat, end_lon)
    if start_city != end_city:
        raise ValueError("Điểm đầu và điểm đến phải thuộc cùng thành phố")
    return start_city


def calculate_route(
    start_lat,
    start_lon,
    end_lat,
    end_lon,
    mode="walk",
    city=None,
    max_snap_m=200,
):
    # Chưa biết thành phố thì xác định bằng khung tọa độ của điểm đầu và điểm cuối.
    if city is None:
        city = city_for_coordinates(start_lat, start_lon, end_lat, end_lon)
    # Dừng sớm nếu thành phố không có cấu hình mạng đường.
    if city not in CITIES:
        raise ValueError("Thành phố không có trong cấu hình mạng đường")

    # Lấy khung kinh độ/vĩ độ để từ chối điểm ngoài phạm vi mạng đường đã dựng.
    min_lon, min_lat, max_lon, max_lat = CITIES[city]["bounds"]

    coordinates = [
        (start_lat, start_lon),
        (end_lat, end_lon)
    ]

    # Kiểm tra lần lượt cả điểm xuất phát lẫn điểm đến.
    for lat, lon in coordinates:

        # Chặn NaN/vô cực và tọa độ nằm ngoài ranh giới thành phố.
        if not (
            math.isfinite(lat)
            and math.isfinite(lon)
            and min_lat <= lat <= max_lat
            and min_lon <= lon <= max_lon
        ):
            raise ValueError(
                "Location outside road network"
            )

    # Khóa vì đồ thị dùng chung trong bộ nhớ và được nạp theo mode/thành phố.
    with LOCK:

        # Nạp đồ thị đường và KDTree đã dựng cho thành phố/phương tiện đang chọn.
        graph, index = load_network(mode, city)

        # Snap điểm xuất phát vào node đường gần nhất; start_snap là khoảng cách nối.
        start_node, start_snap = nearest_node(
            index,
            start_lat,
            start_lon
        )

        # Snap điểm đến vào node đường gần nhất; end_snap là đoạn nối cuối.
        end_node, end_snap = nearest_node(
            index,
            end_lat,
            end_lon
        )

        # Từ chối nếu một đầu quá xa mạng đường, tránh tạo tuyến đại diện sai.
        if max(start_snap, end_snap) > max_snap_m:

            raise ValueError(
                "Location too far from road network"
            )

        try:
            #  DIJKSTRA – TÌM ĐƯỜNG TỐI ƯU
            #Show code 2: Xử lý thuật toán
            seconds, path = nx.bidirectional_dijkstra(
                graph,
                start_node,
                end_node,
                weight="travel_time_s"
            )
#nx	Thư viện NetworkX
#bidirectional_dijkstra()	Dijkstra hai chiều
#graph	Đồ thị mạng đường
#start_node	Nút xuất phát
#end_node	Nút đích
#weight	Trọng số thời gian
#seconds	Tổng thời gian đi trên tuyến
#path	Danh sách nút thuộc tuyến đường
        # Không có đường nối hai node thì trả lỗi thay vì dựng tuyến giả.
        except nx.NetworkXNoPath:

            raise ValueError(
                "No available route for this mode"
            )

        # Cộng độ dài các cạnh trên đường đi để tính tổng quãng đường đường bộ.
        distance_m = 0

        # Ghép từng cặp node liên tiếp trên đường đi đã tìm được.
        for a, b in zip(path, path[1:]):

            distance_m += graph[a][b]["length_m"]

        road_coordinates = []

        # Lấy tọa độ của node theo thứ tự đường đi để tạo LineString GeoJSON.
        for node in path:

            road_coordinates.append([
                graph.nodes[node]["longitude"],
                graph.nodes[node]["latitude"]
            ])

        # Cộng hai đoạn nối ngoài mạng đường vào tổng độ dài hiển thị.
        access_distance = start_snap + end_snap

        # Ước lượng thời gian đi bộ cho đoạn nối bằng tốc độ 1,25 m/giây.
        access_seconds = access_distance / 1.25

        # Tổng quãng đường = phần trên mạng đường + hai đoạn nối tới node.
        total_distance = distance_m + access_distance

        # Tổng thời gian = thời gian Dijkstra + thời gian ước lượng đoạn nối.
        total_seconds = seconds + access_seconds

        # GeoJSON: chuẩn bị hình học LineString theo thứ tự [kinh độ, vĩ độ] cho Leaflet.
        geometry = None

        if len(road_coordinates) >= 2:

            geometry = {
                "type": "LineString",
                "coordinates": road_coordinates
            }

        return {
            "success": True,
            "mode": mode,
            "city": city,

            "distance_m": round(total_distance, 1),
            "distance_km": round(
                total_distance / 1000, 3
            ),

            "duration_seconds": round(
                total_seconds, 1
            ),

            "duration_minutes": round(
                total_seconds / 60, 1
            ),

            "road_distance_m": round(
                distance_m, 1
            ),

            "road_duration_seconds": round(
                seconds, 1
            ),

            "start_snap_m": round(
                start_snap, 1
            ),

            "end_snap_m": round(
                end_snap, 1
            ),

            "access_distance_m": round(
                access_distance, 1
            ),

            "access_duration_seconds": round(
                access_seconds, 1
            ),

            "route_nodes": len(path),

            "geometry": geometry,

            "start_connector": {
                "type": "LineString",
                "coordinates": [
                    [start_lon, start_lat],
                    road_coordinates[0]
                ]
            },

            "end_connector": {
                "type": "LineString",
                "coordinates": [
                    road_coordinates[-1],
                    [end_lon, end_lat]
                ]
            }
        }


if __name__ == "__main__":

    import sys

    mode = sys.argv[1] if len(sys.argv) > 1 else "walk"

    result = calculate_route(
        start_lat=21.05,
        start_lon=105.8,
        end_lat=21.045,
        end_lon=105.805,
        mode=mode
    )

    print("\n===== ROUTING RESULT =====")

    for key in [
        "mode",
        "distance_m",
        "distance_km",
        "duration_minutes",
        "road_distance_m",
        "start_snap_m",
        "end_snap_m",
        "route_nodes"
    ]:

        print(key, ":", result[key])

    print("===== BUOC 100.7 COMPLETED =====")
