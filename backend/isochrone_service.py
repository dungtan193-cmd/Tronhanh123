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

GRAPH_FILE = DATA / "hanoi_walk_network.pkl"
INDEX_FILE = DATA / "hanoi_walk_kdtree.pkl"

TO_UTM = Transformer.from_crs(
    4326, 32648, always_xy=True
)

TO_WGS84 = Transformer.from_crs(
    32648, 4326, always_xy=True
)

WALK_SPEED = 4.5 / 3.6
BUFFER_M = 25



# BUOC_100_SHARED_NETWORK
from backend.routing_service import (
    load_network as shared_load_network,
    LOCK as routing_lock
)

def load_network():
    return shared_load_network("walk")


def _create_isochrone(latitude, longitude):

    graph, index = load_network()

    ox, oy = TO_UTM.transform(
        longitude, latitude
    )

    snap_distance, position = index["tree"].query(
        [ox, oy]
    )

    origin = int(
        index["node_ids"][position]
    )

    snap_distance = float(snap_distance)

    if snap_distance > 200:
        raise ValueError(
            "Room is too far from road network"
        )

    access_seconds = snap_distance / WALK_SPEED

    times = nx.single_source_dijkstra_path_length(
        graph,
        origin,
        cutoff=max(0, 900 - access_seconds),
        weight="travel_time_s"
    )

    @lru_cache(maxsize=None)
    def xy(node):

        data = graph.nodes[node]

        return TO_UTM.transform(
            data["longitude"],
            data["latitude"]
        )

    features = []

    colors = {
        5: "#16a34a",
        10: "#2563eb",
        15: "#ca8a04"
    }

    for minutes in [5, 10, 15]:

        budget = minutes * 60 - access_seconds

        reachable = {
            node
            for node, seconds in times.items()
            if seconds <= budget
        }

        segments = []

        for node in reachable:

            remaining = budget - times[node]

            for neighbor, edge in graph[node].items():

                duration = edge["travel_time_s"]

                if duration <= 0 or remaining <= 0:
                    continue

                fraction = min(
                    1.0,
                    remaining / duration
                )

                x1, y1 = xy(node)
                x2, y2 = xy(neighbor)

                end_x = x1 + (x2 - x1) * fraction
                end_y = y1 + (y2 - y1) * fraction

                segments.append(
                    LineString([
                        (x1, y1),
                        (end_x, end_y)
                    ])
                )

        if segments:

            network = unary_union(segments)

            polygon = network.buffer(BUFFER_M)

        elif reachable:

            polygon = Point(
                xy(origin)
            ).buffer(BUFFER_M)

        else:
            continue

        area_m2 = polygon.area

        polygon_wgs84 = transform(
            TO_WGS84.transform,
            polygon
        )

        features.append({
            "type": "Feature",
            "properties": {
                "minutes": minutes,
                "mode": "walking",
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



def create_isochrone(latitude, longitude):
    with routing_lock:
        return _create_isochrone(latitude, longitude)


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
