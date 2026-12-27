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

conn = ket_noi_db()
cur = conn.cursor()

cur.execute("""
    SELECT osm_type, osm_id, name, street,
           house_number, category,
           latitude, longitude, district, ward
    FROM housing_osm_places
    WHERE category IN ('road', 'address')
      AND latitude IS NOT NULL
      AND longitude IS NOT NULL
""")

index = {}

for row in cur.fetchall():
    typ, oid, name, street, number, cat, lat, lon, d, w = row

    key = norm(street if cat == "address" else name)

    if not key:
        continue

    index.setdefault(key, []).append({
        "osm_type": typ,
        "osm_id": oid,
        "category": cat,
        "number": norm(number),
        "point": (float(lat), float(lon)),
        "district": admin(d),
        "ward": admin(w)
    })

audit = pd.read_csv(
    ROOT / "data/housing/geocode_recovery_audit.csv",
    encoding="utf-8-sig"
).fillna("")

results = []
rejected = []

for _, room in audit.iterrows():

    rid = int(room["room_id"])
    key = room["street_key"]

    district = admin(room["district"])
    ward = admin(room["ward"])

    candidates = []

    for c in index.get(key, []):

        if not ward or c["ward"] != ward:
            continue

        if c["district"] and c["district"] != district:
            continue

        candidates.append(c)

    if not candidates:
        rejected.append({
            "room_id": rid,
            "reason": "NO_VERIFIED_WARD"
        })
        continue

    first = str(room["address"]).split(",")[0].strip()

    number = norm(first) if re.fullmatch(
        r"\d+[a-zA-Z]?", first
    ) else ""

    exact = [
        c for c in candidates
        if number
        and c["category"] == "address"
        and c["number"] == number
    ]

    if exact:
        candidates = exact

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
        "house_number_match": bool(exact),
        "geocode_level": "road_approximate",
        "geocode_source": "OSM_WARD_MATCH_V2"
    })

out = ROOT / "data/housing"

df = pd.DataFrame(results)
bad = pd.DataFrame(rejected)

df.to_csv(
    out / "geocode_recovery_verified.csv",
    index=False,
    encoding="utf-8-sig"
)

bad.to_csv(
    out / "geocode_recovery_rejected.csv",
    index=False,
    encoding="utf-8-sig"
)

print("\n===== GEOCODE RECOVERY V2 =====")
print("Existing GIS rooms:", 192)
print("New qualified candidates:", len(df))
print("Remaining unresolved:", len(bad))
print("Potential GIS total:", 192 + len(df))

if not df.empty:
    print("\nHouse number matches:",
          df["house_number_match"].sum())

    print("\n===== SAMPLE COORDINATES =====")

    print(df[
        [
            "room_id",
            "district",
            "latitude",
            "longitude",
            "candidate_count",
            "spread_m"
        ]
    ].head(20).to_string(index=False))

if not bad.empty:
    print("\n===== REJECTED REASONS =====")
    print(bad["reason"].value_counts().to_string())

cur.close()
conn.close()

print("\nDATABASE NOT MODIFIED")
print("BUOC 125.3 HOAN THANH")
