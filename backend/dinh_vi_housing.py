from pathlib import Path
from collections import defaultdict, Counter
import sys
import re
import unicodedata
import pandas as pd
import numpy as np

ROOT = Path(__file__).resolve().parents[1]

sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "backend"))

from database.connection import ket_noi_db

BATCH = "HOUSING_1000_V1"

def normalize(value):

    if value is None:
        return ""

    value = unicodedata.normalize(
        "NFC", str(value)
    ).casefold().strip()

    value = re.sub(
        r"\s+", " ", value
    )

    return value

def area_name(value):

    value = normalize(value)

    value = re.sub(
        r"^(quận|huyện|thị xã|phường|xã|thị trấn)\s+",
        "",
        value
    )

    return value.strip()

def road_name(value):

    value = normalize(value)

    value = re.sub(
        r"^(đường|phố)\s+",
        "",
        value
    )

    return value.strip()

def parse_address(address):

    parts = [
        p.strip()
        for p in str(address or "").split(",")
        if p.strip()
    ]

    first = parts[0] if parts else ""

    match = re.match(r"^(?:số\s+)?(\d+[a-zA-Z]?(?:/\d+[a-zA-Z]?)*)\s+(.+)$", first, flags=re.IGNORECASE)

    if match:
        return (
            normalize(match.group(1)),
            road_name(match.group(2))
        )

    return "", road_name(first)

conn = ket_noi_db()
cur = conn.cursor()

try:

    cur.execute("""
        ALTER TABLE rooms
        ADD COLUMN IF NOT EXISTS
            geocode_source TEXT,
        ADD COLUMN IF NOT EXISTS
            geocode_level TEXT,
        ADD COLUMN IF NOT EXISTS
            geocode_osm_id BIGINT,
        ADD COLUMN IF NOT EXISTS
            geocode_osm_type TEXT,
        ADD COLUMN IF NOT EXISTS
            geocode_updated_at TIMESTAMP;
    """)

    cur.execute("""
        SELECT
            osm_type,
            osm_id,
            name,
            category,
            district,
            ward,
            street,
            house_number,
            latitude,
            longitude
        FROM housing_osm_places
        WHERE latitude IS NOT NULL
          AND longitude IS NOT NULL;
    """)

    roads = defaultdict(list)
    addresses = defaultdict(list)
    places = defaultdict(list)

    for row in cur.fetchall():

        item = {
            "osm_type": row[0],
            "osm_id": row[1],
            "name": row[2],
            "category": row[3],
            "district": area_name(row[4]),
            "ward": area_name(row[5]),
            "street": road_name(row[6]),
            "number": normalize(row[7]),
            "lat": float(row[8]),
            "lon": float(row[9])
        }

        if item["category"] == "road":

            roads[
                road_name(item["name"])
            ].append(item)

        elif item["category"] == "address":

            addresses[
                (
                    item["number"],
                    item["street"]
                )
            ].append(item)

        else:

            places[
                area_name(item["name"])
            ].append(item)

    def match_area(items, district, ward):

        result = []

        for item in items:

            d = item["district"]
            w = item["ward"]

            if d and district and d != district:
                continue

            if w and ward and w != ward:
                continue

            if district and d == district:

                result.append(item)

        return result

    def representative(items, max_spread_m):

        if not items:
            return None

        coords = np.array([
            [p["lat"], p["lon"]]
            for p in items
        ])

        center = np.median(
            coords, axis=0
        )

        distances = np.sqrt(
            ((coords[:, 0] - center[0])
             * 111320) ** 2
            +
            ((coords[:, 1] - center[1])
             * 111320
             * np.cos(np.radians(center[0]))) ** 2
        )

        if distances.max() > max_spread_m:
            return None

        index = int(
            np.argmin(distances)
        )

        return items[index]

    def geocode(address, district, ward):

        district = area_name(district)
        ward = area_name(ward)

        number, street = parse_address(
            address
        )

        if number and street:

            candidates = match_area(
                addresses.get(
                    (number, street), []
                ),
                district,
                ward
            )

            item = representative(
                candidates, 100
            )

            if item:
                return item, "address_match"

        if street:

            candidates = match_area(
                roads.get(street, []),
                district,
                ward
            )

            item = representative(
                candidates, 1000
            )

            if item:
                return item, "road_approximate"

        if ward:

            candidates = match_area(
                places.get(ward, []),
                district,
                ward
            )

            item = representative(
                candidates, 1500
            )

            if item:
                return item, "ward_approximate"

        return None, "unmatched"

    cur.execute("""
        SELECT
            id,
            source_id,
            address,
            district,
            ward,
            dataset_split
        FROM rooms
        WHERE dataset_batch = %s
          AND is_active = TRUE
        ORDER BY id;
    """, (BATCH,))

    rooms = cur.fetchall()

    assert len(rooms) == 1000

    stats = Counter()
    report = []

    for index, row in enumerate(
        rooms, start=1
    ):

        room_id = row[0]
        source_id = row[1]
        address = row[2]
        district = row[3]
        ward = row[4]
        split = row[5]

        item, level = geocode(
            address,
            district,
            ward
        )

        lat = item["lat"] if item else None
        lon = item["lon"] if item else None

        osm_id = (
            item["osm_id"] if item else None
        )

        osm_type = (
            item["osm_type"] if item else None
        )

        cur.execute("""
            UPDATE rooms
            SET latitude = %s,
                longitude = %s,
                geocode_source = %s,
                geocode_level = %s,
                geocode_osm_id = %s,
                geocode_osm_type = %s,
                geocode_updated_at = NOW()
            WHERE id = %s
              AND dataset_batch = %s;
        """, (
            lat,
            lon,
            "OSM_OFFLINE" if item else None,
            level,
            osm_id,
            osm_type,
            room_id,
            BATCH
        ))

        stats[level] += 1

        report.append({
            "room_id": room_id,
            "source_id": source_id,
            "address": address,
            "district": district,
            "ward": ward,
            "split": split,
            "latitude": lat,
            "longitude": lon,
            "geocode_level": level,
            "osm_id": osm_id,
            "osm_type": osm_type
        })

        if index % 100 == 0:

            print(
                "Da xu ly:",
                index,
                "/ 1000",
                flush=True
            )

    output = ROOT / "data/housing"

    result = pd.DataFrame(report)

    result.to_csv(
        output / "housing_geocode_report.csv",
        index=False,
        encoding="utf-8-sig"
    )

    result[
        result["geocode_level"] == "unmatched"
    ].to_csv(
        output / "housing_unmatched.csv",
        index=False,
        encoding="utf-8-sig"
    )

    conn.commit()

    print("=" * 60)
    print("KET QUA DINH VI GIS")
    print("=" * 60)

    for level, count in stats.items():
        print(level, ":", count)

    print("=" * 60)

    print(pd.crosstab(
        result["geocode_level"],
        result["split"]
    ).to_string())

    print("=" * 60)
    print("BUOC 116.2 HOAN THANH")
    print("Tong mau:", len(result))

    print(
        "Co toa do:",
        result["latitude"].notna().sum()
    )

    print(
        "Chua co toa do:",
        result["latitude"].isna().sum()
    )

    print(
        "Ty le dinh vi:",
        round(
            result["latitude"].notna().mean()
            * 100, 2
        ),
        "%"
    )

    print("=" * 60)

except Exception:
    conn.rollback()
    raise

finally:
    cur.close()
    conn.close()

