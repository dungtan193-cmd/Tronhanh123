from pathlib import Path
import sys
import osmium
import unicodedata
import re
from psycopg2.extras import execute_values

ROOT = Path(__file__).resolve().parents[1]

sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "backend"))

from database.connection import ket_noi_db

SOURCE = ROOT / "data/osm/vietnam-latest.osm.pbf"

if not SOURCE.exists():
    raise FileNotFoundError(SOURCE)

def normalize(value):
    value = unicodedata.normalize(
        "NFC", str(value)
    ).casefold()

    value = re.sub(
        r"\s+", " ", value
    ).strip()

    return value

def inside(lat, lon):
    return (
        20.55 <= lat <= 21.45
        and 105.15 <= lon <= 106.10
    )

conn = ket_noi_db()
cur = conn.cursor()

class AddressHandler(osmium.SimpleHandler):

    def __init__(self):
        super().__init__()
        self.rows = []
        self.total = 0

    def save(
        self, osm_type, osm_id,
        name, category, lat, lon,
        district=None, ward=None,
        street=None, house_number=None
    ):

        if not name:
            return

        if not inside(lat, lon):
            return

        self.rows.append((
            osm_type,
            osm_id,
            name,
            normalize(name),
            category,
            district,
            ward,
            street,
            house_number,
            lat,
            lon
        ))

        if len(self.rows) >= 5000:
            self.flush()

    def flush(self):

        if not self.rows:
            return

        execute_values(cur, """
            INSERT INTO housing_osm_places (
                osm_type,
                osm_id,
                name,
                normalized_name,
                category,
                district,
                ward,
                street,
                house_number,
                latitude,
                longitude
            )
            VALUES %s
            ON CONFLICT (osm_type, osm_id)
            DO UPDATE SET
                name = EXCLUDED.name,
                normalized_name =
                    EXCLUDED.normalized_name,
                category = EXCLUDED.category,
                district = EXCLUDED.district,
                ward = EXCLUDED.ward,
                street = EXCLUDED.street,
                house_number =
                    EXCLUDED.house_number,
                latitude = EXCLUDED.latitude,
                longitude = EXCLUDED.longitude
        """, self.rows)

        self.total += len(self.rows)
        self.rows.clear()

        print(
            "Da trich xuat:",
            self.total,
            flush=True
        )

    def node(self, n):

        if not n.location.valid():
            return

        lat = n.location.lat
        lon = n.location.lon

        if not inside(lat, lon):
            return

        tags = n.tags

        name = (
            tags.get("name:vi")
            or tags.get("name")
        )

        street = tags.get("addr:street")
        number = tags.get("addr:housenumber")

        place = tags.get("place")

        district = tags.get("addr:district")
        ward = tags.get("addr:subdistrict")

        if street and number:

            self.save(
                "node", n.id,
                f"{number} {street}",
                "address",
                lat, lon,
                district, ward,
                street, number
            )

        elif place and name:

            self.save(
                "node", n.id,
                name,
                place,
                lat, lon,
                district, ward
            )

    def way(self, w):

        tags = w.tags

        name = (
            tags.get("name:vi")
            or tags.get("name")
        )

        street = tags.get("addr:street")
        number = tags.get("addr:housenumber")

        highway = tags.get("highway")

        is_address = bool(street and number)
        is_road = bool(name and highway)

        if not is_address and not is_road:
            return

        points = [
            (n.location.lat, n.location.lon)
            for n in w.nodes
            if n.location.valid()
        ]

        if not points:
            return

        lat = sum(p[0] for p in points) / len(points)
        lon = sum(p[1] for p in points) / len(points)

        district = tags.get("addr:district")
        ward = tags.get("addr:subdistrict")

        if is_address:

            self.save(
                "way", w.id,
                f"{number} {street}",
                "address",
                lat, lon,
                district, ward,
                street, number
            )

        else:

            self.save(
                "way", w.id,
                name,
                "road",
                lat, lon,
                district, ward,
                name
            )

try:

    cur.execute("""
        CREATE TABLE IF NOT EXISTS housing_osm_places (
            id BIGSERIAL PRIMARY KEY,
            osm_type TEXT NOT NULL,
            osm_id BIGINT NOT NULL,
            name TEXT,
            normalized_name TEXT,
            category TEXT,
            district TEXT,
            ward TEXT,
            street TEXT,
            house_number TEXT,
            latitude DOUBLE PRECISION,
            longitude DOUBLE PRECISION,
            geom GEOMETRY(Point, 4326),
            UNIQUE(osm_type, osm_id)
        );
    """)

    handler = AddressHandler()

    print("Dang doc OpenStreetMap...")

    handler.apply_file(
        str(SOURCE),
        locations=True,
        idx="sparse_file_array"
    )

    handler.flush()

    cur.execute("""
        UPDATE housing_osm_places
        SET geom = ST_SetSRID(
            ST_MakePoint(
                longitude,
                latitude
            ), 4326
        );
    """)

    cur.execute("""
        CREATE INDEX IF NOT EXISTS
        idx_housing_osm_places_geom
        ON housing_osm_places
        USING GIST(geom);
    """)

    cur.execute("""
        CREATE INDEX IF NOT EXISTS
        idx_housing_osm_places_name
        ON housing_osm_places(normalized_name);
    """)

    cur.execute("""
        CREATE INDEX IF NOT EXISTS
        idx_housing_osm_places_category
        ON housing_osm_places(category);
    """)

    cur.execute("""
        SELECT category, COUNT(*)
        FROM housing_osm_places
        GROUP BY category
        ORDER BY COUNT(*) DESC;
    """)

    print("=" * 60)
    print("THONG KE DIA DANH OPENSTREETMAP")

    for row in cur.fetchall():
        print(row)

    cur.execute("""
        SELECT COUNT(*)
        FROM housing_osm_places;
    """)

    total = cur.fetchone()[0]

    if total == 0:
        raise RuntimeError(
            "Khong trich xuat duoc dia danh"
        )

    conn.commit()

    print("=" * 60)
    print("BUOC 116.1 HOAN THANH")
    print("Tong dia danh:", total)
    print("Da tao chi muc khong gian GiST")
    print("=" * 60)

except Exception:
    conn.rollback()
    raise

finally:
    cur.close()
    conn.close()
