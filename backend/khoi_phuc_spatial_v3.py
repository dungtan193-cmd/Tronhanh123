from pathlib import Path
import sys
import re
import math
import unicodedata
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "backend"))

from database.connection import ket_noi_db

def norm(value):
    s = str(value or "").lower().strip()
    s = s.replace("đ", "d")
    s = "".join(
        c for c in unicodedata.normalize("NFD", s)
        if unicodedata.category(c) != "Mn"
    )
    s = re.sub(r"\bql\s*(\d+)", r"quoc lo \1", s)
    s = re.sub(r"\bquoc lo\s*(\d+)", r"quoc lo \1", s)
    s = re.sub(r"^(duong|pho)\s+", "", s)
    s = re.sub(r"[^a-z0-9 ]", " ", s)
    return " ".join(s.split())

def admin(value):
    return re.sub(
        r"^(phuong|xa|quan|huyen|thi tran)\s+",
        "",
        norm(value)
    )

def distance(a, b):
    lat1, lon1 = map(math.radians, a)
    lat2, lon2 = map(math.radians, b)

    h = (
        math.sin((lat2-lat1)/2)**2
        + math.cos(lat1)*math.cos(lat2)
        * math.sin((lon2-lon1)/2)**2
    )

    return 6371000 * 2 * math.asin(
        math.sqrt(min(1, max(0, h)))
    )

out = ROOT / "data/housing"

audit = pd.read_csv(
    out / "geocode_recovery_audit.csv",
    encoding="utf-8-sig"
).fillna("")

verified = pd.read_csv(
    out / "geocode_recovery_verified.csv",
    encoding="utf-8-sig"
)

done = set(verified["room_id"].astype(int))

conn = ket_noi_db()
cur = conn.cursor()

cur.execute("""
    SELECT osm_area_id, name, admin_level
    FROM housing_admin_boundaries
    WHERE admin_level IN (6, 9)
""")

boundaries = {}

for oid, name, level in cur.fetchall():
    boundaries.setdefault(admin(name), []).append(
        (oid, level)
    )

cur.execute("""
    SELECT osm_type, osm_id, name, street,
           category, latitude, longitude,
           district, ward
    FROM housing_osm_places
    WHERE category IN ('road', 'address')
      AND latitude IS NOT NULL
      AND longitude IS NOT NULL
""")

index = {}

for typ, oid, name, street, cat, lat, lon, d, w in cur.fetchall():

    key = norm(street if cat == "address" else name)

    if key:
        index.setdefault(key, []).append({
            "osm_type": typ,
            "osm_id": oid,
            "point": (float(lat), float(lon)),
            "district": admin(d),
            "ward": admin(w)
        })

results = []
rejected = []

for _, room in audit.iterrows():

    rid = int(room["room_id"])

    if rid in done:
        continue

    district = admin(room["district"])
    ward = admin(room["ward"])

    # Prefer historical ward-level boundaries.
    areas = [
        oid for oid, level
        in boundaries.get(ward, [])
        if level == 9
    ]

    if len(areas) != 1:
        rejected.append({
            "room_id": rid,
            "reason": "NO_UNIQUE_WARD_BOUNDARY"
        })
        continue

    keys = []

    if room["street_key"]:
        keys.append(room["street_key"])

    for part in str(room["address"]).split(","):

        raw = part.strip()
        key = norm(raw)

        if re.match(
            r"^(phuong|xa|quan|huyen|thi tran|ha noi)\b",
            key
        ):
            continue

        if re.fullmatch(r"\d+[a-z]?", key):
            continue

        if key in index and key not in keys:
            keys.append(key)

    if not keys:
        rejected.append({
            "room_id": rid,
            "reason": "NO_STREET_MATCH"
        })
        continue

    candidates = []

    for c in index.get(keys[0], []):

        if c["district"] and c["district"] != district:
            continue

        if c["ward"] and c["ward"] != ward:
            continue

        lat, lon = c["point"]

        cur.execute("""
            SELECT ST_Covers(
                geom,
                ST_SetSRID(ST_MakePoint(%s, %s), 4326)
            )
            FROM housing_admin_boundaries
            WHERE osm_area_id = %s
        """, (lon, lat, areas[0]))

        row = cur.fetchone()

        if row and row[0]:
            candidates.append(c)

    if not candidates:
        rejected.append({
            "room_id": rid,
            "reason": "OUTSIDE_WARD_OR_NO_MATCH"
        })
        continue

    points = list(set(c["point"] for c in candidates))

    spread = max(
        distance(a, b)
        for a in points
        for b in points
    )

    if spread > 500:
        rejected.append({
            "room_id": rid,
            "reason": "AMBIGUOUS_LOCATION",
            "spread_m": round(spread, 2)
        })
        continue

    center = (
        sum(p[0] for p in points) / len(points),
        sum(p[1] for p in points) / len(points)
    )

    selected = min(
        candidates,
        key=lambda c: distance(c["point"], center)
    )

    results.append({
        "room_id": rid,
        "address": room["address"],
        "district": room["district"],
        "ward": room["ward"],
        "latitude": selected["point"][0],
        "longitude": selected["point"][1],
        "osm_type": selected["osm_type"],
        "osm_id": selected["osm_id"],
        "candidate_count": len(candidates),
        "spread_m": round(spread, 2),
        "house_number_match": False,
        "geocode_level": "road_approximate",
        "geocode_source": "OSM_WARD_POLYGON_V3"
    })

df = pd.DataFrame(results)
bad = pd.DataFrame(rejected)

combined = pd.concat(
    [verified, df],
    ignore_index=True
).drop_duplicates("room_id")

combined.to_csv(
    out / "geocode_recovery_final.csv",
    index=False,
    encoding="utf-8-sig"
)

bad.to_csv(
    out / "geocode_recovery_remaining.csv",
    index=False,
    encoding="utf-8-sig"
)

print("\n===== SPATIAL RECOVERY V3 =====")
print("Original GIS rooms:", 192)
print("Recovered V2:", len(verified))
print("Recovered V3:", len(df))
print("Total new candidates:", len(combined))
print("Potential GIS total:", 192 + len(combined))
print("Remaining unresolved:", 808 - len(combined))

if not bad.empty:
    print("\n===== REMAINING REASONS =====")
    print(bad["reason"].value_counts().to_string())

if not df.empty:
    print("\n===== SAMPLE RESULTS =====")
    print(df[
        [
            "room_id",
            "district",
            "latitude",
            "longitude",
            "spread_m"
        ]
    ].head(20).to_string(index=False))

cur.close()
conn.close()

print("\nDATABASE NOT MODIFIED")
print("BUOC 125.4 HOAN THANH")
