from pathlib import Path
from datetime import datetime
import sys
import re
import random
import unicodedata
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "backend"))

from database.connection import ket_noi_db

rng = random.Random(42)

def norm(value):
    s = str(value or "").lower().strip()
    s = s.replace("đ", "d")

    s = "".join(
        c for c in unicodedata.normalize("NFD", s)
        if unicodedata.category(c) != "Mn"
    )

    s = re.sub(r"[^a-z0-9 ]", " ", s)

    s = re.sub(
        r"^(quan|huyen|phuong|xa|thi tran|duong|pho)\s+",
        "",
        s
    )

    s = re.sub(
        r"\bql\s*(\d+)",
        r"quoc lo \1",
        s
    )

    return " ".join(s.split())

conn = ket_noi_db()
conn.autocommit = False
cur = conn.cursor()

try:

    cur.execute("""
        SELECT id, address, district, ward,
               latitude, longitude,
               geocode_level, geocode_source,
               geocode_osm_id, geocode_osm_type
        FROM rooms
        WHERE dataset_batch = 'HOUSING_1000_V1'
          AND is_active = TRUE
        ORDER BY id
        FOR UPDATE
    """)

    rooms = cur.fetchall()

    assert len(rooms) == 1000

    backup = pd.DataFrame(
        rooms,
        columns=[
            "id", "address", "district", "ward",
            "latitude", "longitude",
            "geocode_level", "geocode_source",
            "geocode_osm_id", "geocode_osm_type"
        ]
    )

    out = ROOT / "data/housing"
    out.mkdir(parents=True, exist_ok=True)

    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")

    backup_path = out / f"backup_address_1262_{stamp}.csv"

    backup.to_csv(
        backup_path,
        index=False,
        encoding="utf-8-sig"
    )

    print("BACKUP:", backup_path)

    cur.execute("""
        ALTER TABLE rooms
        ADD COLUMN IF NOT EXISTS original_address TEXT,
        ADD COLUMN IF NOT EXISTS original_ward TEXT,
        ADD COLUMN IF NOT EXISTS location_is_simulated
            BOOLEAN NOT NULL DEFAULT FALSE
    """)

    cur.execute("""
        SELECT osm_type, osm_id, name, street,
               house_number, district, ward,
               latitude, longitude, category
        FROM housing_osm_places
        WHERE category IN ('address', 'road')
          AND latitude BETWEEN 20.55 AND 21.45
          AND longitude BETWEEN 105.15 AND 106.10
        ORDER BY osm_type, osm_id
    """)

    by_street = {}
    by_district = {}
    by_osm = {}

    for row in cur.fetchall():

        typ, oid, name, street, number, d, w, lat, lon, cat = row

        street_name = street if cat == "address" else name

        if not street_name:
            continue

        item = {
            "osm_type": typ,
            "osm_id": oid,
            "street": street_name,
            "number": str(number or "").strip(),
            "district": norm(d),
            "ward": norm(w),
            "ward_name": w,
            "latitude": float(lat),
            "longitude": float(lon)
        }

        by_street.setdefault(
            norm(street_name), []
        ).append(item)

        by_osm[(typ, oid)] = item

        if item["district"]:
            by_district.setdefault(
                item["district"], []
            ).append(item)

    updated = 0
    unresolved = []
    methods = {}

    for row in rooms:

        rid, address, district, ward, lat, lon, level, source, oid, typ = row

        dkey = norm(district)
        wkey = norm(ward)

        candidates = []
        method = "SAME_STREET_DISTRICT"

        for part in str(address or "").split(","):

            key = norm(part)

            if key in (dkey, wkey, "ha noi"):
                continue

            candidates = [
                p for p in by_street.get(key, [])
                if p["district"] == dkey
                and (
                    not p["ward"]
                    or p["ward"] == wkey
                )
            ]

            if candidates:
                break

        if not candidates and level == "road_approximate":

            existing = by_osm.get((typ, oid))

            if existing:
                candidates = [existing]
                method = "EXISTING_ROAD"

        if not candidates:

            candidates = by_district.get(dkey, [])
            method = "SAME_DISTRICT"

        if not candidates:

            unresolved.append({
                "room_id": rid,
                "district": district,
                "address": address
            })

            continue

        numbered = [
            p for p in candidates
            if p["number"]
        ]

        p = rng.choice(numbered or candidates)

        number = p["number"] or str(
            rng.randint(1, 250)
        )

        street_name = p["street"]

        new_ward = p["ward_name"]

        parts = [
            number,
            street_name
        ]

        if new_ward:
            parts.append(str(new_ward))

        parts.extend([
            district,
            "Hà Nội"
        ])

        new_address = ", ".join(parts)

        cur.execute("""
            UPDATE rooms
            SET original_address = COALESCE(
                    original_address, address
                ),
                original_ward = COALESCE(
                    original_ward, ward
                ),
                address = %s,
                ward = %s,
                latitude = %s,
                longitude = %s,
                geocode_level = 'road_approximate',
                geocode_source = 'SIMULATED_OSM',
                geocode_osm_id = %s,
                geocode_osm_type = %s,
                location_is_simulated = TRUE
            WHERE id = %s
              AND dataset_batch = 'HOUSING_1000_V1'
              AND is_active = TRUE
        """, (
            new_address,
            new_ward,
            p["latitude"],
            p["longitude"],
            int(p["osm_id"]),
            p["osm_type"],
            rid
        ))

        assert cur.rowcount == 1

        updated += 1

        methods[method] = methods.get(method, 0) + 1

    cur.execute("""
        SELECT COUNT(*)
        FROM rooms
        WHERE dataset_batch = 'HOUSING_1000_V1'
          AND is_active = TRUE
    """)

    assert cur.fetchone()[0] == 1000

    cur.execute("""
        SELECT dataset_split, COUNT(*)
        FROM rooms
        WHERE dataset_batch = 'HOUSING_1000_V1'
          AND is_active = TRUE
        GROUP BY dataset_split
    """)

    splits = dict(cur.fetchall())

    assert splits.get("train") == 800
    assert splits.get("test") == 200

    conn.commit()

    print("\n===== ADDRESS UPDATE =====")
    print("TOTAL ROOMS:", 1000)
    print("UPDATED:", updated)
    print("UNRESOLVED:", len(unresolved))

    print("\n===== MATCH METHODS =====")

    for method, count in methods.items():
        print(method, ":", count)

    if unresolved:

        missing = pd.DataFrame(unresolved)

        missing.to_csv(
            out / "address_unresolved_1262.csv",
            index=False,
            encoding="utf-8-sig"
        )

        print("\n===== UNRESOLVED DISTRICTS =====")

        print(
            missing["district"]
            .value_counts()
            .to_string()
        )

    print("\nBUOC 126.2 HOAN THANH")

except Exception:

    conn.rollback()

    print("ROLLBACK - DATABASE NOT MODIFIED")

    raise

finally:

    cur.close()
    conn.close()
