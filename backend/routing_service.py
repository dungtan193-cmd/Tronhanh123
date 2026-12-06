from pathlib import Path
from threading import RLock
import pickle
import gc
import math

import networkx as nx

from pyproj import Transformer

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data" / "osm"

MODES = {
    "walk": "walk",
    "motorcycle": "motorcycle",
    "car": "car"
}

TRANSFORMER = Transformer.from_crs(
    4326, 32648, always_xy=True
)

LOCK = RLock()

CURRENT_MODE = None
GRAPH = None
INDEX = None


def load_network(mode):

    global CURRENT_MODE, GRAPH, INDEX

    if mode not in MODES:
        raise ValueError("Invalid transport mode")

    if CURRENT_MODE == mode and GRAPH is not None:
        return GRAPH, INDEX

    GRAPH = None
    INDEX = None
    CURRENT_MODE = None

    gc.collect()

    graph_file = DATA / f"hanoi_{mode}_network.pkl"
    index_file = DATA / f"hanoi_{mode}_kdtree.pkl"

    if not graph_file.exists():
        raise FileNotFoundError(graph_file)

    if not index_file.exists():
        raise FileNotFoundError(index_file)

    print("Loading network:", mode, flush=True)

    with graph_file.open("rb") as f:
        graph = pickle.load(f)

    with index_file.open("rb") as f:
        index = pickle.load(f)

    GRAPH = graph
    INDEX = index
    CURRENT_MODE = mode

    print("Network ready:", mode, flush=True)

    return GRAPH, INDEX


def nearest_node(index, lat, lon):

    x, y = TRANSFORMER.transform(lon, lat)

    distance, position = index["tree"].query(
        [x, y]
    )

    node = int(index["node_ids"][position])

    return node, float(distance)


def calculate_route(
    start_lat,
    start_lon,
    end_lat,
    end_lon,
    mode="walk"
):

    coordinates = [
        (start_lat, start_lon),
        (end_lat, end_lon)
    ]

    for lat, lon in coordinates:

        if not (
            math.isfinite(lat)
            and math.isfinite(lon)
            and 20.55 <= lat <= 21.45
            and 105.15 <= lon <= 106.10
        ):
            raise ValueError(
                "Location outside road network"
            )

    with LOCK:

        graph, index = load_network(mode)

        start_node, start_snap = nearest_node(
            index,
            start_lat,
            start_lon
        )

        end_node, end_snap = nearest_node(
            index,
            end_lat,
            end_lon
        )

        if max(start_snap, end_snap) > 200:

            raise ValueError(
                "Location too far from road network"
            )

        try:

            seconds, path = nx.bidirectional_dijkstra(
                graph,
                start_node,
                end_node,
                weight="travel_time_s"
            )

        except nx.NetworkXNoPath:

            raise ValueError(
                "No available route for this mode"
            )

        distance_m = 0

        for a, b in zip(path, path[1:]):

            distance_m += graph[a][b]["length_m"]

        road_coordinates = []

        for node in path:

            road_coordinates.append([
                graph.nodes[node]["longitude"],
                graph.nodes[node]["latitude"]
            ])

        access_distance = start_snap + end_snap

        access_seconds = access_distance / 1.25

        total_distance = distance_m + access_distance

        total_seconds = seconds + access_seconds

        geometry = None

        if len(road_coordinates) >= 2:

            geometry = {
                "type": "LineString",
                "coordinates": road_coordinates
            }

        return {
            "success": True,
            "mode": mode,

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
