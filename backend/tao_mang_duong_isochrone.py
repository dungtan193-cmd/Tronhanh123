from pathlib import Path
import osmium
import networkx as nx
import pickle
import math

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data" / "osm"

PBF = DATA / "vietnam-latest.osm.pbf"
OUTPUT = DATA / "hanoi_walk_network.pkl"

if not PBF.exists():
    raise SystemExit("OSM PBF file not found")

MIN_LAT = 20.55
MAX_LAT = 21.45
MIN_LON = 105.15
MAX_LON = 106.10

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


def inside(lat, lon):
    return (
        MIN_LAT <= lat <= MAX_LAT
        and MIN_LON <= lon <= MAX_LON
    )


def distance(lat1, lon1, lat2, lon2):

    radius = 6371000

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

    return radius * 2 * math.asin(math.sqrt(a))


class RoadHandler(osmium.SimpleHandler):

    def __init__(self):
        super().__init__()

        self.graph = nx.Graph()
        self.road_count = 0

    def way(self, w):

        tags = dict(w.tags)

        highway = tags.get("highway")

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

            current = (node.ref, lat, lon)

            if previous is not None:

                id1, lat1, lon1 = previous
                id2, lat2, lon2 = current

                length = distance(
                    lat1, lon1, lat2, lon2
                )

                if length > 0:

                    speed = WALK_SPEED

                    if highway == "steps":
                        speed = 2.0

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


print("===== BUOC 100.1 =====")
print("Reading OSM road network...", flush=True)

handler = RoadHandler()

handler.apply_file(
    str(PBF),
    locations=True,
    idx="flex_mem"
)

graph = handler.graph

if graph.number_of_nodes() == 0:
    raise SystemExit("No road network found")

print("\n===== NETWORK STATISTICS =====")

print("Roads:", handler.road_count)
print("Nodes:", graph.number_of_nodes())
print("Edges:", graph.number_of_edges())

components = list(
    nx.connected_components(graph)
)

print("Connected components:", len(components))

largest = max(components, key=len)

print("Largest component:", len(largest))

total_length = sum(
    edge["length_m"]
    for _, _, edge in graph.edges(data=True)
)

print(
    "Total network km:",
    round(total_length / 1000, 2)
)

with OUTPUT.open("wb") as file:
    pickle.dump(
        graph,
        file,
        protocol=pickle.HIGHEST_PROTOCOL
    )

print("Saved:", OUTPUT)

print("===== BUOC 100.1 COMPLETED =====")
