from pathlib import Path
import sys
import osmium
import re
import unicodedata
from collections import Counter

ROOT = Path(__file__).resolve().parents[1]

sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "backend"))

from database.connection import ket_noi_db

SOURCE = ROOT / "data/osm/vietnam-latest.osm.pbf"

def normalize(value):
    value = unicodedata.normalize(
        "NFC", str(value or "")
    ).casefold().strip()

    value = re.sub(
        r"^(quận|huyện|thị xã|phường|xã|thị trấn)\s+",
        "",
        value
    )

    return re.sub(r"\s+", " ", value)

conn = ket_noi_db()
cur = conn.cursor()

factory = osmium.geom.WKBFactory()

stats = Counter()

class BoundaryHandler(osmium.SimpleHandler):

    def area(self, a):

        tags = a.tags

        if tags.get("boundary") != "administrative":
            return

        level = tags.get("admin_level")

        if level not in ("4", "5", "6", "7", "8", "9", "10"):
            return

        name = (
            tags.get("name:vi")
            or tags.get("name")
        )

        if not name:
            return

        try:
            wkb = factory.create_multipolygon(a)
        except Exception:
            stats["invalid_geometry"] += 1
            return

        cur.execute("""
            WITH boundary AS (
                SELECT ST_Multi(
                    ST_CollectionExtract(
                        ST_MakeValid(
                            ST_GeomFromWKB(
                                decode(%s, 'hex'),
                                4326
                            )
                        ), 3
                    )
                ) AS geom
            )
            INSERT INTO housing_admin_boundaries (
                osm_area_id,
                name,
                normalized_name,
                admin_level,
                geom
            )
            SELECT %s, %s, %s, %s, geom
            FROM boundary
            WHERE NOT ST_IsEmpty(geom)
              AND ST_Intersects(
                  geom,
                  ST_MakeEnvelope(
                      105.15, 20.55,
                      106.10, 21.45,
                      4326
                  )
              )
            ON CONFLICT (osm_area_id)
            DO UPDATE SET
                name = EXCLUDED.name,
                normalized_name =
                    EXCLUDED.normalized_name,
                admin_level =
                    EXCLUDED.admin_level,
                geom = EXCLUDED.geom;
        """, (
            wkb,
            a.id,
            name,
            normalize(name),
            int(level)
        ))

        if cur.rowcount:
            stats[level] += 1

            total = sum(
                n for k, n in stats.items()
                if k != "invalid_geometry"
            )

            if total % 100 == 0:
                print(
                    "Da luu ranh gioi:",
                    total,
                    flush=True
                )

try:

    cur.execute("""
        CREATE TABLE IF NOT EXISTS
        housing_admin_boundaries (
            osm_area_id BIGINT PRIMARY KEY,
            name TEXT NOT NULL,
            normalized_name TEXT,
            admin_level INTEGER,
            geom GEOMETRY(MultiPolygon, 4326)
        );
    """)

    print("Dang trich xuat ranh gioi OSM...")

    handler = BoundaryHandler()

    handler.apply_file(
        str(SOURCE),
        locations=True,
        idx="sparse_file_array"
    )

    cur.execute("""
        CREATE INDEX IF NOT EXISTS
        idx_housing_boundaries_geom
        ON housing_admin_boundaries
        USING GIST(geom);
    """)

    cur.execute("""
        CREATE INDEX IF NOT EXISTS
        idx_housing_boundaries_name
        ON housing_admin_boundaries(
            normalized_name
        );
    """)

    cur.execute("""
        ANALYZE housing_admin_boundaries;
    """)

    cur.execute("""
        SELECT admin_level, COUNT(*)
        FROM housing_admin_boundaries
        GROUP BY admin_level
        ORDER BY admin_level;
    """)

    print("=" * 60)
    print("THONG KE RANH GIOI HANH CHINH")

    for row in cur.fetchall():
        print(row)

    cur.execute("""
        SELECT COUNT(*)
        FROM housing_admin_boundaries;
    """)

    total = cur.fetchone()[0]

    if total == 0:
        raise RuntimeError(
            "Khong tim thay ranh gioi hanh chinh"
        )

    conn.commit()

    print("=" * 60)
    print("BUOC 116.3.1 HOAN THANH")
    print("Tong ranh gioi:", total)
    print("Thong ke xu ly:", dict(stats))
    print("=" * 60)

except Exception:
    conn.rollback()
    raise

finally:
    cur.close()
    conn.close()
