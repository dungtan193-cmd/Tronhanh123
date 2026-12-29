from pathlib import Path
import osmium
import networkx as nx
import pickle
import math
import sys
from math import cos, radians
import numpy as np
import pandas as pd
from scipy.spatial import cKDTree
from pyproj import Transformer
from backend.rental_study_data import CITIES, DATA as RENTAL_DATA

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data" / "osm"

PBF = DATA / "vietnam-latest.osm.pbf"
OUTPUT = DATA / "hanoi_walk_network.pkl"

if not PBF.exists():
    raise SystemExit("OSM PBF file not found")

NETWORK_CITY_NAMES = {"hn": "hanoi", "hcm": "hcm", "dn": "danang"}
# WGS84/UTM: chuyển node đường sang mét để tạo chỉ mục tìm vị trí snap nhanh.
TO_UTM = Transformer.from_crs(4326, 32648, always_xy=True)

WALK_SPEED = 4.5

ALLOWED = {
    "residential",
    "living_street",
    "service",
    "pedestrian",
    "footway",
    "path",
    "steps",
    "track",
    "unclassified",
    "tertiary",
    "tertiary_link",
    "secondary",
    "secondary_link",
    "primary",
    "primary_link"
}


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
    # Haversine: tính chiều dài mét giữa hai node liên tiếp trên đường đi bộ OSM.
    # Bán kính Trái Đất dùng để đổi góc cầu thành khoảng cách thực.
    radius = 6371000

    # Đổi vĩ độ và độ chênh tọa độ sang radian.
    a1 = math.radians(lat1)
    a2 = math.radians(lat2)

    dlat = math.radians(lat2 - lat1)
    dlon = math.radians(lon2 - lon1)

    # Tính nửa bình phương dây cung bằng công thức Haversine.
    a = (
        math.sin(dlat / 2) ** 2
        + math.cos(a1)
        * math.cos(a2)
        * math.sin(dlon / 2) ** 2
    )

    # Chặn sai số làm a vượt khỏi miền hợp lệ của căn bậc hai.
    a = min(1.0, max(0.0, a))

    # Trả chiều dài cung trên Trái Đất theo mét.
    return radius * 2 * math.asin(math.sqrt(a))


class RoadHandler(osmium.SimpleHandler):

    def __init__(self, bounds):
        super().__init__()

        self.bounds = bounds
        self.graph = nx.Graph()
        self.road_count = 0

    def way(self, w):
        # Mỗi way là một đường; đọc thẻ để chỉ giữ đoạn cho phép người đi bộ.
        tags = dict(w.tags)

        highway = tags.get("highway")

        # Loại đường không nằm trong danh sách cho phép thì bỏ khỏi mạng đi bộ.
        if highway not in ALLOWED:
            return

        if tags.get("foot") in {
            "no", "private"
        }:
            return

        if tags.get("access") in {
            "no", "private"
        } and tags.get("foot") not in {
            "yes", "designated", "permissive"
        }:
            return

        if tags.get("motorroad") == "yes":
            return

        if tags.get("construction"):
            return

        if tags.get("area") == "yes":
            return

        # previous giữ node liền trước để tạo các cạnh theo thứ tự đường OSM.
        previous = None
        added = False

        # Đi lần lượt các node; các node ngoài ranh giới sẽ ngắt đoạn hiện tại.
        for node in w.nodes:

            if not node.location.valid():
                previous = None
                continue

            lat = node.location.lat
            lon = node.location.lon

            if not inside(lat, lon, self.bounds):
                previous = None
                continue

            # Lưu ID và tọa độ node hiện tại để tạo cạnh với node trước.
            current = (node.ref, lat, lon)

            if previous is not None:

                id1, lat1, lon1 = previous
                id2, lat2, lon2 = current

                # Haversine tính chiều dài mét giữa hai node liên tiếp.
                length = distance(
                    lat1, lon1, lat2, lon2
                )

                if length > 0:

                    speed = WALK_SPEED

                    if highway == "steps":
                        speed = 2.0

                    # Tính thời gian đi bộ dự kiến; cầu thang dùng tốc độ thấp hơn.
                    travel_time = (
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

                    # Dijkstra: thời gian trên từng cạnh là trọng số để tìm vùng tới được theo phút.
                    self.graph.add_edge(
                        id1,
                        id2,
                        length_m=length,
                        travel_time_s=travel_time,
                        highway=highway
                    )

                    added = True

            previous = current

        if added:
            self.road_count += 1

            if self.road_count % 10000 == 0:
                print(
                    "Roads:",
                    self.road_count,
                    flush=True
                )


def build_index(graph, output):
    # KDTree: lấy mã node và tọa độ địa lý của toàn bộ node trong mạng đi bộ.
    node_ids = np.fromiter(graph.nodes, dtype=np.int64, count=graph.number_of_nodes())
    longitude = np.fromiter((graph.nodes[int(node)]["longitude"] for node in node_ids), dtype=float)
    latitude = np.fromiter((graph.nodes[int(node)]["latitude"] for node in node_ids), dtype=float)
    # WGS84/UTM: chiếu kinh độ/vĩ độ sang tọa độ mét trước khi tìm láng giềng.
    x, y = TO_UTM.transform(longitude, latitude)
    # KDTree: lập cấu trúc tìm node đường gần một tọa độ đầu vào.
    tree = cKDTree(np.column_stack((x, y)))
    with output.open("wb") as file:
        pickle.dump({"node_ids": node_ids, "tree": tree}, file, protocol=pickle.HIGHEST_PROTOCOL)


def build_network(city="hn"):
    if city not in CITIES:
        raise SystemExit("Usage: python -m backend.tao_mang_duong_isochrone [hn|hcm|dn]")
    if not PBF.exists():
        raise SystemExit(f"OSM PBF file not found: {PBF}")

    network_city = NETWORK_CITY_NAMES[city]
    print(f"Building {network_city} walking network from OSM...", flush=True)
    bounds = network_bounds(city)
    print("Coverage bounds:", tuple(round(value, 5) for value in bounds), flush=True)
    handler = RoadHandler(bounds)
    handler.apply_file(str(PBF), locations=True, idx="sparse_file_array")
    graph = handler.graph
    if graph.number_of_nodes() == 0:
        raise SystemExit("No road network found inside the selected city bounds")

    graph_file = DATA / f"{network_city}_walk_network.pkl"
    index_file = DATA / f"{network_city}_walk_kdtree.pkl"
    print("Roads:", handler.road_count)
    print("Nodes:", graph.number_of_nodes())
    print("Edges:", graph.number_of_edges())

    with graph_file.open("wb") as file:
        pickle.dump(graph, file, protocol=pickle.HIGHEST_PROTOCOL)
    build_index(graph, index_file)
    print("Saved:", graph_file)
    print("Saved:", index_file)


if __name__ == "__main__":
    city = sys.argv[1] if len(sys.argv) == 2 else "hn"
    build_network(city)
