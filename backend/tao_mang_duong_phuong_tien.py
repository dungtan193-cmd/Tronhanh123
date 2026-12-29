from pathlib import Path
import pickle
import math
import re
import gc
import time
from math import cos, radians

import osmium
import networkx as nx
import numpy as np
import pandas as pd

from scipy.spatial import cKDTree
from pyproj import Transformer
from backend.rental_study_data import CITIES, DATA as RENTAL_DATA

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data" / "osm"
PBF = DATA / "vietnam-latest.osm.pbf"

if not PBF.exists():
    raise SystemExit("OSM PBF file not found")

NETWORK_CITY_NAMES = {"hn": "hanoi", "hcm": "hcm", "dn": "danang"}

ROAD_SPEEDS = {
    "motorway": 80,
    "motorway_link": 40,
    "trunk": 50,
    "trunk_link": 30,
    "primary": 40,
    "primary_link": 25,
    "secondary": 35,
    "secondary_link": 25,
    "tertiary": 30,
    "tertiary_link": 20,
    "unclassified": 25,
    "residential": 20,
    "living_street": 10,
    "service": 10,
    "track": 10
}

DENIED = {
    "no",
    "private",
    "agricultural",
    "forestry",
    "customers",
    "delivery"
}

# WGS84/UTM: chiếu tọa độ đường sang mét để lập cây tìm node gần nhất.
TRANSFORMER = Transformer.from_crs(
    4326,
    32648,
    always_xy=True
)


def inside(lat, lon, bounds):

    min_lon, min_lat, max_lon, max_lat = bounds

    return (
        min_lat <= lat <= max_lat
        and min_lon <= lon <= max_lon
    )


def network_bounds(city, padding_km=3):
    """Cover this city's rental coordinates plus nearby roads without loading a whole province."""
    rentals = pd.read_csv(
        RENTAL_DATA / "rentals.csv",
        usecols=["city", "latitude", "longitude"],
    )
    locations = rentals.loc[rentals["city"].eq(city)].copy()
    latitudes = pd.to_numeric(locations["latitude"], errors="coerce").dropna()
    longitudes = pd.to_numeric(locations.loc[latitudes.index, "longitude"], errors="coerce").dropna()
    if latitudes.empty or longitudes.empty:
        raise ValueError(f"No rental coordinates available for {city}")

    lat_pad = padding_km / 111.32
    mid_lat = float(latitudes.median())
    lon_pad = padding_km / (111.32 * cos(radians(mid_lat)))
    min_lon, min_lat, max_lon, max_lat = CITIES[city]["bounds"]
    return (
        max(min_lon, float(longitudes.min()) - lon_pad),
        max(min_lat, float(latitudes.min()) - lat_pad),
        min(max_lon, float(longitudes.max()) + lon_pad),
        min(max_lat, float(latitudes.max()) + lat_pad),
    )


def distance(lat1, lon1, lat2, lon2):
    # Haversine: đo khoảng cách thẳng giữa hai node OSM để ước lượng chiều dài đoạn đường.

    # Bán kính Trái Đất theo mét để kết quả cuối cùng cũng có đơn vị mét.
    r = 6371000

    # Đổi hai vĩ độ sang radian cho phép tính lượng giác.
    a1 = math.radians(lat1)
    a2 = math.radians(lat2)

    # Tính độ chênh tọa độ theo radian.
    dlat = math.radians(lat2 - lat1)
    dlon = math.radians(lon2 - lon1)

    # Công thức Haversine tính nửa bình phương dây cung giữa hai điểm.
    a = (
        math.sin(dlat / 2) ** 2
        + math.cos(a1)
        * math.cos(a2)
        * math.sin(dlon / 2) ** 2
    )

    # Chặn sai số dấu phẩy động để căn bậc hai luôn nhận giá trị trong [0,1].
    a = min(1.0, max(0.0, a))

    # Đổi góc trung tâm thành chiều dài cung trên mặt cầu, đơn vị mét.
    return r * 2 * math.asin(math.sqrt(a))


def access_allowed(tags, mode):
    # Lọc đường theo thẻ OSM và loại phương tiện trước khi đưa vào đồ thị.
    highway = tags.get("highway")

    if highway not in ROAD_SPEEDS:
        return False

    if tags.get("area") == "yes":
        return False

    if tags.get("construction"):
        return False

    if tags.get("impassable") == "yes":
        return False

    if mode == "motorcycle":

        if highway in {
            "motorway",
            "motorway_link"
        }:
            return False

        if tags.get("motorroad") == "yes":
            return False

        access = tags.get(
            "motorcycle",
            tags.get(
                "motor_vehicle",
                tags.get(
                    "vehicle",
                    tags.get("access", "yes")
                )
            )
        )

    else:

        access = tags.get(
            "motorcar",
            tags.get(
                "motor_vehicle",
                tags.get(
                    "vehicle",
                    tags.get("access", "yes")
                )
            )
        )

    if access in DENIED:
        return False

    if tags.get("service") in {
        "driveway",
        "parking_aisle"
    } and access not in {
        "yes",
        "designated",
        "permissive"
    }:
        return False

    return True


def speed_for(tags, mode):
    # Chọn tốc độ cơ sở theo loại đường trong ROAD_SPEEDS.
    highway = tags["highway"]

    speed = ROAD_SPEEDS[highway]

    # Đặt trần tốc độ ước tính theo loại phương tiện của mô hình.
    if mode == "motorcycle":
        speed = min(speed, 30)
    else:
        speed = min(speed, 45)

    # Nếu OSM có maxspeed dạng số thì không cho tốc độ mô hình vượt quá giới hạn đó.
    raw = tags.get("maxspeed", "")

    if re.fullmatch(
        r"\d+(\.\d+)?",
        raw
    ):
        speed = min(speed, float(raw))

    # Giảm tốc độ trên mặt đường đất/sỏi/cát chưa trải nhựa.
    surface = tags.get("surface", "")

    if surface in {
        "gravel",
        "dirt",
        "ground",
        "sand",
        "mud",
        "unpaved"
    }:
        speed = min(speed, 10)

    return max(speed, 1)


def direction_for(tags, mode):
    # Đọc thẻ một chiều phù hợp với xe máy hoặc ô tô.
    mode_key = (
        "motorcycle"
        if mode == "motorcycle"
        else "motorcar"
    )

    value = tags.get(
        "oneway:" + mode_key,
        tags.get(
            "oneway:motor_vehicle",
            tags.get("oneway", "")
        )
    )

    # 1 nghĩa là chỉ đi theo chiều node OSM đang lưu.
    if value in {"yes", "1", "true"}:
        return 1

    # -1 nghĩa là chỉ đi ngược chiều node OSM đang lưu.
    if value == "-1":
        return -1

    # 0 nghĩa là được đi hai chiều, nên lúc dựng đồ thị sẽ thêm cả hai cạnh.
    if value in {"no", "0", "false"}:
        return 0

    if tags.get("junction") == "roundabout":
        return 1

    if tags.get("highway") == "motorway":
        return 1

    return 0


class RoadHandler(osmium.SimpleHandler):

    def __init__(self, mode, bounds):

        super().__init__()

        self.mode = mode
        self.bounds = bounds
        # Mỗi nút là vị trí trên đường OSM; đồ thị có hướng giữ được chiều lưu thông.
        # Dijkstra: dùng đồ thị có hướng để giữ chiều đi của đường khi tìm tuyến.
        self.graph = nx.DiGraph()
        self.road_count = 0

    def add_edge(
        self,
        source,
        target,
        length,
        seconds,
        highway
    ):

        existing = self.graph.get_edge_data(
            source,
            target
        )

        if (
            existing is not None
            and existing["travel_time_s"] <= seconds
        ):
            return

        # Dijkstra: lưu thời gian đi trên cạnh để thuật toán tối ưu thời gian, không chỉ độ dài.
        self.graph.add_edge(
            source,
            target,
            length_m=length,
            travel_time_s=seconds,
            highway=highway
        )

    def way(self, w):
        # Mỗi way OSM là một đoạn đường có các node theo thứ tự.
        tags = dict(w.tags)

        # Bỏ way không thuộc nhóm đường hoặc phương tiện bị cấm đi qua.
        if not access_allowed(
            tags,
            self.mode
        ):
            return

        highway = tags["highway"]

        # Tốc độ và chiều đi sẽ quyết định trọng số và hướng cạnh của graph.
        speed = speed_for(
            tags,
            self.mode
        )

        direction = direction_for(
            tags,
            self.mode
        )

        # previous giữ node liền trước để biến way thành các cạnh giữa node kế tiếp.
        previous = None
        added = False

        # Duyệt lần lượt node của way để cắt thành các đoạn đường nhỏ.
        for node in w.nodes:

            if not node.location.valid():

                previous = None
                continue

            lat = node.location.lat
            lon = node.location.lon

            if not inside(lat, lon, self.bounds):

                previous = None
                continue

            # Lưu mã node cùng tọa độ; dùng với previous ở lượt tiếp theo.
            current = (
                node.ref,
                lat,
                lon
            )

            if previous is not None:

                id1, lat1, lon1 = previous
                id2, lat2, lon2 = current

                # Haversine tính chiều dài đoạn giữa hai node liên tiếp.
                length = distance(
                    lat1,
                    lon1,
                    lat2,
                    lon2
                )

                if length > 0:

                    # Dijkstra: đổi tốc độ km/giờ sang m/giây; thời gian cạnh = chiều dài / tốc độ.
                    # Dijkstra dùng giây làm trọng số: giây = mét / tốc độ m/giây.
                    seconds = (
                        length / (speed / 3.6)
                    )

                    self.graph.add_node(
                        id1,
                        latitude=lat1,
                        longitude=lon1
                    )

                    self.graph.add_node(
                        id2,
                        latitude=lat2,
                        longitude=lon2
                    )

                    # Thêm cạnh xuôi nếu đường hai chiều hoặc cho phép đi theo chiều gốc.
                    if direction in {0, 1}:

                        self.add_edge(
                            id1,
                            id2,
                            length,
                            seconds,
                            highway
                        )

                    # Thêm cạnh ngược nếu đường hai chiều hoặc chỉ cho phép chiều ngược.
                    if direction in {0, -1}:

                        self.add_edge(
                            id2,
                            id1,
                            length,
                            seconds,
                            highway
                        )

                    added = True

            previous = current

        if added:

            self.road_count += 1

            if self.road_count % 10000 == 0:

                print(
                    self.mode,
                    "Roads:",
                    self.road_count,
                    flush=True
                )


def build_index(graph, output):

    node_ids = np.fromiter(
        graph.nodes,
        dtype=np.int64,
        count=graph.number_of_nodes()
    )

    longitude = np.array([
        graph.nodes[int(n)]["longitude"]
        for n in node_ids
    ])

    latitude = np.array([
        graph.nodes[int(n)]["latitude"]
        for n in node_ids
    ])

    # WGS84/UTM: chuyển tọa độ kinh độ/vĩ độ của node mạng đường sang mét.
    x, y = TRANSFORMER.transform(
        longitude,
        latitude
    )

    # KDTree: lập chỉ mục node đường để chức năng tìm tuyến truy vấn nhanh.
    tree = cKDTree(
        np.column_stack((x, y))
    )

    with output.open("wb") as f:

        pickle.dump(
            {
                "node_ids": node_ids,
                "tree": tree
            },
            f,
            protocol=pickle.HIGHEST_PROTOCOL
        )


def build_network(mode, city="hn"):

    if mode not in {"motorcycle", "car"}:
        raise ValueError("Mode must be motorcycle or car")
    if city not in CITIES:
        raise ValueError("City must be hn, hcm, or dn")

    start = time.perf_counter()
    network_city = NETWORK_CITY_NAMES[city]

    print(
        "\n===== BUILDING",
        network_city.upper(),
        mode.upper(),
        "NETWORK =====",
        flush=True
    )

    bounds = network_bounds(city)
    print("Coverage bounds:", tuple(round(value, 5) for value in bounds), flush=True)
    handler = RoadHandler(mode, bounds)

    handler.apply_file(
        str(PBF),
        locations=True,
        idx="sparse_file_array"
    )

    graph = handler.graph

    if graph.number_of_nodes() == 0:

        raise RuntimeError(
            "Empty road network"
        )

    graph_file = DATA / (
        f"{network_city}_{mode}_network.pkl"
    )

    index_file = DATA / (
        f"{network_city}_{mode}_kdtree.pkl"
    )

    print("\n===== STATISTICS =====")

    print("Mode:", mode)
    print("Roads:", handler.road_count)
    print("Nodes:", graph.number_of_nodes())
    print("Directed edges:", graph.number_of_edges())

    print("Saving graph...", flush=True)

    with graph_file.open("wb") as f:

        pickle.dump(
            graph,
            f,
            protocol=pickle.HIGHEST_PROTOCOL
        )

    print("Building KDTree...", flush=True)

    build_index(
        graph,
        index_file
    )

    print("Graph saved:", graph_file)
    print("Index saved:", index_file)

    print(
        "Processing seconds:",
        round(
            time.perf_counter() - start,
            2
        )
    )

    del graph
    del handler

    gc.collect()




if __name__ == "__main__":

    import sys

    if len(sys.argv) not in {2, 3}:
        raise SystemExit(
            "Usage: python -m backend.tao_mang_duong_phuong_tien <motorcycle|car> [hn|hcm|dn]"
        )

    mode = sys.argv[1]
    city = sys.argv[2] if len(sys.argv) == 3 else "hn"

    if mode not in {"motorcycle", "car"}:
        raise SystemExit("Invalid mode")

    build_network(mode, city)

    print(
        "NETWORK COMPLETED:",
        NETWORK_CITY_NAMES[city].upper(), mode.upper()
    )
