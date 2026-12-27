from pathlib import Path
import osmium
import json
import subprocess

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data" / "osm"
PBF = DATA / "vietnam-latest.osm.pbf"

if not PBF.is_file():
    raise SystemExit("LOI: Chua tai file OSM PBF")

MIN_LAT = 20.55
MAX_LAT = 21.45
MIN_LON = 105.15
MAX_LON = 106.10


def in_hanoi(lat, lon):
    return (
        MIN_LAT <= lat <= MAX_LAT
        and MIN_LON <= lon <= MAX_LON
    )


def classify(tags):

    if (
        tags.get("station") in ["subway", "light_rail"]
        or (
            tags.get("railway") in ["station", "halt"]
            and tags.get("subway") == "yes"
        )
    ):
        return "metro_station"

    if (
        tags.get("hazard") in ["flood", "flooding"]
        or tags.get("flood_prone") == "yes"
    ):
        return "flood_point"

    return None


class HanoiHandler(osmium.SimpleHandler):

    def __init__(self):
        super().__init__()
        self.results = []

    def add_poi(self, osm_type, osm_id, tags, lat, lon):

        if not in_hanoi(lat, lon):
            return

        category = classify(tags)

        if category is None:
            return

        self.results.append({
            "osm_type": osm_type,
            "osm_id": osm_id,
            "name": tags.get("name"),
            "category": category,
            "latitude": lat,
            "longitude": lon,
            "tags": tags
        })

    def node(self, n):

        tags = dict(n.tags)

        if not classify(tags):
            return

        if not n.location.valid():
            return

        self.add_poi(
            "node",
            n.id,
            tags,
            n.location.lat,
            n.location.lon
        )

    def way(self, w):

        tags = dict(w.tags)

        if not classify(tags):
            return

        points = []

        for n in w.nodes:
            if n.location.valid():
                points.append(
                    (n.location.lat, n.location.lon)
                )

        if not points:
            return

        lat = sum(p[0] for p in points) / len(points)
        lon = sum(p[1] for p in points) / len(points)

        self.add_poi(
            "way",
            w.id,
            tags,
            lat,
            lon
        )


def quote(value):

    if value is None:
        return "NULL"

    return "'" + str(value).replace("'", "''") + "'"


print("===== OSM OFFLINE HANOI =====")
print("Dang doc file:", PBF, flush=True)

handler = HanoiHandler()

handler.apply_file(
    str(PBF),
    locations=True,
    idx="flex_mem"
)

pois = handler.results

print("Tong POI tim thay:", len(pois))

output = DATA / "hanoi_metro_flood.json"

output.write_text(
    json.dumps(
        pois,
        ensure_ascii=False,
        indent=2
    ),
    encoding="utf-8"
)

sql = [
    "BEGIN;",
    "SET LOCAL standard_conforming_strings = on;"
]

for poi in pois:

    osm_type = quote(poi["osm_type"])
    osm_id = int(poi["osm_id"])
    name = quote(poi["name"])
    category = quote(poi["category"])
    lat = float(poi["latitude"])
    lon = float(poi["longitude"])

    tags = quote(
        json.dumps(
            poi["tags"],
            ensure_ascii=False
        )
    )

    sql.append(f"""
        INSERT INTO osm_pois (
            osm_type,
            osm_id,
            name,
            category,
            subcategory,
            tags,
            geom,
            updated_at
        )
        VALUES (
            {osm_type},
            {osm_id},
            {name},
            {category},
            {category},
            {tags}::jsonb,
            ST_SetSRID(
                ST_MakePoint({lon}, {lat}),
                4326
            ),
            NOW()
        )
        ON CONFLICT (osm_type, osm_id)
        DO UPDATE SET
            name = EXCLUDED.name,
            tags = EXCLUDED.tags,
            geom = EXCLUDED.geom,
            updated_at = NOW()
        WHERE osm_pois.category = EXCLUDED.category;
    """)

sql.append("COMMIT;")

subprocess.run(
    [
        "docker", "exec", "-i",
        "postgres_db",
        "psql",
        "-X", "-q",
        "-v", "ON_ERROR_STOP=1",
        "-U", "postgres",
        "-d", "tronhanh123"
    ],
    input="\n".join(sql).encode("utf-8"),
    check=True
)

metro = sum(
    p["category"] == "metro_station"
    for p in pois
)

flood = sum(
    p["category"] == "flood_point"
    for p in pois
)

print("\n===== KET QUA TRICH XUAT =====")
print("Metro:", metro)
print("Flood:", flood)
print("JSON:", output)

print("\n===== DATABASE STATISTICS =====")

subprocess.run([
    "docker", "exec",
    "postgres_db",
    "psql",
    "-U", "postgres",
    "-d", "tronhanh123",
    "-c",
    """
    SELECT category, COUNT(*) AS total
    FROM osm_pois
    GROUP BY category
    ORDER BY total DESC;
    """
], check=True)

print("\n===== HOAN THANH BUOC 96.4 =====")
