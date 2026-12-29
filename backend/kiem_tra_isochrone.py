from pathlib import Path
import pickle
import time

import numpy as np
import networkx as nx

from scipy.spatial import cKDTree
from pyproj import Transformer

ROOT = Path(r"D:\baicuoiki")
DATA = ROOT / "data" / "osm"

GRAPH_FILE = DATA / "hanoi_walk_network.pkl"
INDEX_FILE = DATA / "hanoi_walk_kdtree.pkl"

print("===== BUOC 100.2 =====")

start = time.perf_counter()

print("Loading graph...", flush=True)

with GRAPH_FILE.open("rb") as f:
    graph = pickle.load(f)

print("Nodes:", graph.number_of_nodes())
print("Edges:", graph.number_of_edges())

print("Building spatial index...", flush=True)

node_ids = np.array(
    list(graph.nodes),
    dtype=np.int64
)

longitudes = np.array([
    graph.nodes[n]["longitude"]
    for n in node_ids
])

latitudes = np.array([
    graph.nodes[n]["latitude"]
    for n in node_ids
])

transformer = Transformer.from_crs(
    "EPSG:4326",
    "EPSG:32648",
    always_xy=True
)

x, y = transformer.transform(
    longitudes,
    latitudes
)

coordinates = np.column_stack((x, y))

tree = cKDTree(coordinates)

with INDEX_FILE.open("wb") as f:
    pickle.dump(
        {
            "node_ids": node_ids,
            "tree": tree
        },
        f,
        protocol=pickle.HIGHEST_PROTOCOL
    )

print("Spatial index saved:", INDEX_FILE)

# Room ID 1 coordinates

lat = 21.05
lon = 105.8

origin_x, origin_y = transformer.transform(
    lon, lat
)

distance_m, index = tree.query(
    [origin_x, origin_y]
)

origin = int(node_ids[index])

# Include estimated access time to road

access_seconds = distance_m / (4.5 / 3.6)

print("\n===== ORIGIN =====")
print("Room latitude:", lat)
print("Room longitude:", lon)
print("Nearest road node:", origin)
print("Snap distance m:", round(distance_m, 2))
print("Access seconds:", round(access_seconds, 2))

if distance_m > 200:
    print("WARNING: Room far from road network")

print("\n===== DIJKSTRA TEST =====")

start_dijkstra = time.perf_counter()

if access_seconds <= 900:
##Isochrone – Phân tích vùng tiếp cận theo thời gian
    times = nx.single_source_dijkstra_path_length(
        graph,
        origin,
        cutoff=900 - access_seconds,
        weight="travel_time_s"
    )

else:
    times = {}

for minutes in [5, 10, 15]:

    reachable = [
        node
        for node, seconds in times.items()
        if seconds + access_seconds <= minutes * 60
    ]

    print(
        f"{minutes} minutes:",
        len(reachable),
        "reachable nodes"
    )

print(
    "Dijkstra seconds:",
    round(time.perf_counter() - start_dijkstra, 4)
)

print(
    "Total processing seconds:",
    round(time.perf_counter() - start, 2)
)

print("===== BUOC 100.2 COMPLETED =====")
