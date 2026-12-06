from pathlib import Path
import pickle
import math
import re
import gc
import time

import osmium
import networkx as nx
import numpy as np

from scipy.spatial import cKDTree
from pyproj import Transformer

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data" / "osm"
PBF = DATA / "vietnam-latest.osm.pbf"

if not PBF.exists():
    raise SystemExit("OSM PBF file not found")

MIN_LAT = 20.55
MAX_LAT = 21.45
MIN_LON = 105.15
MAX_LON = 106.10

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

TRANSFORMER = Transformer.from_crs(
    4326,
    32648,
    always_xy=True
)


def inside(lat, lon):

    return (
        MIN_LAT <= lat <= MAX_LAT
        and MIN_LON <= lon <= MAX_LON
    )


def distance(lat1, lon1, lat2, lon2):

    r = 6371000

    a1 = math.radians(lat1)
    a2 = math.radians(lat2)

    dlat = math.radians(lat2 - lat1)
    dlon = math.radians(lon2 - lon1)

    a = (
        math.sin(dlat / 2) ** 2
        + math.cos(a1)
        * math.cos(a2)
        * math.sin(dlon / 2) ** 2
    )

    a = min(1.0, max(0.0, a))

    return r * 2 * math.asin(math.sqrt(a))


def access_allowed(tags, mode):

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

    highway = tags["highway"]

    speed = ROAD_SPEEDS[highway]

    if mode == "motorcycle":
        speed = min(speed, 30)
    else:
        speed = min(speed, 45)

    raw = tags.get("maxspeed", "")

    if re.fullmatch(
        r"\d+(\.\d+)?",
        raw
    ):
        speed = min(speed, float(raw))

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

    if value in {"yes", "1", "true"}:
        return 1

    if value == "-1":
        return -1

    if value in {"no", "0", "false"}:
        return 0

    if tags.get("junction") == "roundabout":
        return 1

    if tags.get("highway") == "motorway":
        return 1

    return 0


class RoadHandler(osmium.SimpleHandler):

    def __init__(self, mode):

        super().__init__()

        self.mode = mode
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

        self.graph.add_edge(
            source,
            target,
            length_m=length,
            travel_time_s=seconds,
            highway=highway
        )

    def way(self, w):

        tags = dict(w.tags)

        if not access_allowed(
            tags,
            self.mode
        ):
            return

        highway = tags["highway"]

        speed = speed_for(
            tags,
            self.mode
        )

        direction = direction_for(
            tags,
            self.mode
        )

        previous = None
        added = False

        for node in w.nodes:

            if not node.location.valid():

                previous = None
                continue

            lat = node.location.lat
            lon = node.location.lon

            if not inside(lat, lon):

                previous = None
                continue

            current = (
                node.ref,
                lat,
                lon
            )

            if previous is not None:

                id1, lat1, lon1 = previous
                id2, lat2, lon2 = current

                length = distance(
                    lat1,
                    lon1,
                    lat2,
                    lon2
                )

                if length > 0:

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

                    if direction in {0, 1}:

                        self.add_edge(
                            id1,
                            id2,
                            length,
                            seconds,
                            highway
                        )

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

    x, y = TRANSFORMER.transform(
        longitude,
        latitude
    )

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


def build_network(mode):

    start = time.perf_counter()

    print(
        "\n===== BUILDING",
        mode.upper(),
        "NETWORK =====",
        flush=True
    )

    handler = RoadHandler(mode)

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
        f"hanoi_{mode}_network.pkl"
    )

    index_file = DATA / (
        f"hanoi_{mode}_kdtree.pkl"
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

    if len(sys.argv) != 2:
        raise SystemExit(
            "Usage: motorcycle or car"
        )

    mode = sys.argv[1]

    if mode not in {"motorcycle", "car"}:
        raise SystemExit("Invalid mode")

    build_network(mode)

    print(
        "NETWORK COMPLETED:",
        mode.upper()
    )
