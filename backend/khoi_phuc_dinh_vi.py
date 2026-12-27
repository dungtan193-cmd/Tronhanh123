from pathlib import Path
import sys
import re
import unicodedata
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "backend"))

from database.connection import ket_noi_db

def normalize(value):
    value = str(value or "").lower().strip()
    value = value.replace("đ", "d")

    value = "".join(
        c for c in unicodedata.normalize("NFD", value)
        if unicodedata.category(c) != "Mn"
    )

    value = re.sub(r"\bql\s*(\d+)", r"quoc lo \1", value)
    value = re.sub(r"\bquoc lo\s*(\d+)", r"quoc lo \1", value)
    value = re.sub(r"^(duong|pho)\s+", "", value)
    value = re.sub(r"[^a-z0-9 ]", " ", value)

    return " ".join(value.split())

conn = ket_noi_db()
cur = conn.cursor()

cur.execute("""
    SELECT id, address, district, ward
    FROM rooms
    WHERE dataset_batch = 'HOUSING_1000_V1'
      AND is_active = TRUE
      AND geocode_level IS DISTINCT FROM 'road_approximate'
    ORDER BY id
""")

rooms = cur.fetchall()

cur.execute("""
    SELECT
        osm_id, name, street, house_number,
        category, latitude, longitude,
        district, ward
    FROM housing_osm_places
    WHERE category IN ('road', 'address')
      AND latitude IS NOT NULL
      AND longitude IS NOT NULL
""")

places = cur.fetchall()

index = {}

for row in places:
    osm_id, name, street, number, category, lat, lon, district, ward = row

    key = normalize(
        street if category == "address" else name
    )

    if not key:
        continue

    index.setdefault(key, []).append({
        "osm_id": osm_id,
        "name": name,
        "number": number,
        "category": category,
        "latitude": lat,
        "longitude": lon,
        "district": district,
        "ward": ward
    })

results = []

for room_id, address, district, ward in rooms:

    parts = [
        p.strip()
        for p in str(address or "").split(",")
        if p.strip()
    ]

    street = ""

    for part in parts:
        key = normalize(part)

        if re.match(
            r"^(phuong|xa|quan|huyen|thi tran|ha noi)\b",
            key
        ):
            continue

        if re.fullmatch(r"\d+[a-z]?", key):
            continue

        if key in index:
            street = key
            break

    candidates = index.get(street, [])

    district_key = normalize(district)
    ward_key = normalize(ward)

    def admin_key(value):
        return re.sub(
            r"^(phuong|xa|quan|huyen|thi tran)\s+",
            "",
            normalize(value)
        )

    matched = []

    for candidate in candidates:

        cd = admin_key(candidate["district"])
        cw = admin_key(candidate["ward"])

        if cd and cd != admin_key(district):
            continue

        if cw and cw != admin_key(ward):
            continue

        if cd or cw:
            matched.append(candidate)

    results.append({
        "room_id": room_id,
        "address": address,
        "district": district,
        "ward": ward,
        "street_key": street,
        "osm_candidates": len(candidates),
        "admin_candidates": len(matched),
        "status": (
            "ADMIN_MATCH"
            if matched else
            "STREET_MATCH"
            if candidates else
            "NO_MATCH"
        )
    })

df = pd.DataFrame(results)

output = ROOT / "data/housing/geocode_recovery_audit.csv"
output.parent.mkdir(parents=True, exist_ok=True)

df.to_csv(output, index=False, encoding="utf-8-sig")

print("\n===== GEOCODE RECOVERY AUDIT =====")
print("Total rooms:", len(df))
print(df["status"].value_counts().to_string())

print("\n===== SAMPLE RESULTS =====")
print(
    df[
        [
            "room_id",
            "district",
            "street_key",
            "osm_candidates",
            "admin_candidates",
            "status"
        ]
    ].head(30).to_string(index=False)
)

print("\nReport:", output)
print("DATABASE NOT MODIFIED")
print("BUOC 125.2 HOAN THANH")

cur.close()
conn.close()
