from pathlib import Path
from datetime import datetime
import sys
import math
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "backend"))

from database.connection import ket_noi_db

out = ROOT / "data/housing"

df = pd.read_csv(
    out / "geocode_recovery_final.csv",
    encoding="utf-8-sig"
)

assert len(df) == 161
assert df["room_id"].is_unique

conn = ket_noi_db()
conn.autocommit = False
cur = conn.cursor()

try:
    cur.execute("""
        SELECT id, latitude, longitude,
               geocode_level, geocode_source,
               geocode_osm_id, geocode_osm_type
        FROM rooms
        WHERE dataset_batch = 'HOUSING_1000_V1'
          AND is_active = TRUE
        FOR UPDATE
    """)

    backup = pd.DataFrame(
        cur.fetchall(),
        columns=[
            "id", "latitude", "longitude",
            "geocode_level", "geocode_source",
            "geocode_osm_id", "geocode_osm_type"
        ]
    )

    assert len(backup) == 1000

    old_count = int(
        (backup["geocode_level"] == "road_approximate").sum()
    )

    assert old_count == 192

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")

    backup_path = (
        out / f"geocode_backup_1255_{timestamp}.csv"
    )

    backup.to_csv(
        backup_path,
        index=False,
        encoding="utf-8-sig"
    )

    print("Backup:", backup_path)

    updated = 0

    for row in df.itertuples(index=False):

        lat = float(row.latitude)
        lon = float(row.longitude)
        spread = float(row.spread_m)

        assert math.isfinite(lat)
        assert math.isfinite(lon)
        assert math.isfinite(spread)
        assert 20.55 <= lat <= 21.45
        assert 105.15 <= lon <= 106.10
        assert 0 <= spread <= 500

        cur.execute("""
            UPDATE rooms
            SET latitude = %s,
                longitude = %s,
                geocode_level = 'road_approximate',
                geocode_source = %s,
                geocode_osm_id = %s,
                geocode_osm_type = %s
            WHERE id = %s
              AND dataset_batch = 'HOUSING_1000_V1'
              AND is_active = TRUE
              AND geocode_level IS DISTINCT FROM
                  'road_approximate'
              AND EXISTS (
                  SELECT 1
                  FROM housing_osm_places p
                  WHERE p.osm_id = %s
                    AND p.osm_type = %s
                    AND ABS(p.latitude - %s) < 0.0000001
                    AND ABS(p.longitude - %s) < 0.0000001
              )
        """, (
            lat,
            lon,
            str(row.geocode_source),
            int(row.osm_id),
            str(row.osm_type),
            int(row.room_id),
            int(row.osm_id),
            str(row.osm_type),
            lat,
            lon
        ))

        assert cur.rowcount == 1, (
            f"Invalid room: {row.room_id}"
        )

        updated += cur.rowcount

    cur.execute("""
        SELECT geocode_level, COUNT(*)
        FROM rooms
        WHERE dataset_batch = 'HOUSING_1000_V1'
          AND is_active = TRUE
        GROUP BY geocode_level
    """)

    counts = dict(cur.fetchall())

    assert updated == 161
    assert sum(counts.values()) == 1000
    assert counts.get("road_approximate") == 353

    conn.commit()

    print("\n===== GEOCODE UPDATE =====")
    print("Updated rooms:", updated)

    for level, count in counts.items():
        print(level, ":", count)

    print("TOTAL ROOMS:", sum(counts.values()))
    print("BUOC 125.5 HOAN THANH")

except Exception:
    conn.rollback()
    print("ROLLBACK - DATABASE NOT MODIFIED")
    raise

finally:
    cur.close()
    conn.close()
