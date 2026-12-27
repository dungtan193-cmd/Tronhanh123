from pathlib import Path
import sys
import re
import unicodedata
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]

sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "backend"))

from database.connection import ket_noi_db

BATCH = "HOUSING_1000_V1"

def normalize(value):

    value = unicodedata.normalize(
        "NFD", str(value or "").casefold()
    )

    value = "".join(
        c for c in value
        if unicodedata.category(c) != "Mn"
    )

    value = value.replace("đ", "d")

    value = re.sub(
        r"^(quan|huyen|thi xa|phuong|xa|thi tran|duong|pho)\s+",
        "",
        value.strip()
    )

    return re.sub(r"[^a-z0-9]", "", value)

conn = ket_noi_db()
cur = conn.cursor()

try:

    cur.execute("""
        ALTER TABLE housing_admin_boundaries
        ADD COLUMN IF NOT EXISTS search_key TEXT;

        ALTER TABLE housing_osm_places
        ADD COLUMN IF NOT EXISTS search_key TEXT;
    """)

    cur.execute("""
        SELECT osm_area_id, name
        FROM housing_admin_boundaries;
    """)

    boundaries = cur.fetchall()

    for osm_id, name in boundaries:

        cur.execute("""
            UPDATE housing_admin_boundaries
            SET search_key = %s
            WHERE osm_area_id = %s;
        """, (normalize(name), osm_id))

    cur.execute("""
        SELECT id, name
        FROM housing_osm_places;
    """)

    places = cur.fetchall()

    from psycopg2.extras import execute_values

    values = [
        (row[0], normalize(row[1]))
        for row in places
    ]

    execute_values(cur, """
        UPDATE housing_osm_places AS p
        SET search_key = v.search_key
        FROM (VALUES %s) AS v(id, search_key)
        WHERE p.id = v.id;
    """, values, page_size=5000)

    cur.execute("""
        CREATE INDEX IF NOT EXISTS
        idx_housing_places_search_key
        ON housing_osm_places(search_key);

        CREATE INDEX IF NOT EXISTS
        idx_housing_boundaries_search_key
        ON housing_admin_boundaries(search_key);
    """)

    cur.execute("""
        SELECT DISTINCT district
        FROM rooms
        WHERE dataset_batch = %s;
    """, (BATCH,))

    districts = [r[0] for r in cur.fetchall()]

    district_map = {}

    for district in districts:

        key = normalize(district)

        cur.execute("""
            SELECT
                osm_area_id,
                name,
                admin_level
            FROM housing_admin_boundaries
            WHERE search_key = %s;
        """, (key,))

        matches = cur.fetchall()

        if len(matches) == 1:

            district_map[district] = matches[0][0]

            print(
                "KHOP RANH GIOI:",
                district,
                "->",
                matches[0][1]
            )

        else:

            print(
                "CHUA XAC DINH:",
                district,
                matches
            )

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

    report = []

    for index, row in enumerate(rooms, 1):

        room_id, source_id, address, district, ward, split = row

        boundary_id = district_map.get(district)

        lat = None
        lon = None
        osm_id = None
        osm_type = None
        level = "unmatched"

        street = str(address or "").split(",")[0].strip()

        street = re.sub(
            r"^(?:so|số)?\s*\d+[a-zA-Z]?(?:/\d+)*\s+",
            "",
            street,
            flags=re.IGNORECASE
        )

        street_key = normalize(street)
        ward_key = normalize(ward)

        if boundary_id is not None:

            # Tim polygon phuong/xa trong quan/huyen
            ward_boundary = None

            if ward_key:

                cur.execute("""
                    SELECT w.osm_area_id
                    FROM housing_admin_boundaries w
                    JOIN housing_admin_boundaries d
                      ON d.osm_area_id = %s
                    WHERE w.search_key = %s
                      AND w.osm_area_id <> d.osm_area_id
                      AND ST_Covers(
                          d.geom,
                          ST_PointOnSurface(w.geom)
                      )
                      AND ST_Area(w.geom) < ST_Area(d.geom);
                """, (
                    boundary_id,
                    ward_key
                ))

                matches = cur.fetchall()

                if len(matches) == 1:
                    ward_boundary = matches[0][0]

            # Uu tien tim duong trong phuong/xa
            search_boundary = (
                ward_boundary
                if ward_boundary is not None
                else boundary_id
            )

            if street_key:

                cur.execute("""
                    WITH candidates AS (
                        SELECT
                            p.osm_id,
                            p.osm_type,
                            p.geom,
                            p.latitude,
                            p.longitude
                        FROM housing_osm_places p
                        JOIN housing_admin_boundaries b
                          ON b.osm_area_id = %s
                        WHERE p.search_key = %s
                          AND p.category = 'road'
                          AND ST_Covers(b.geom, p.geom)
                    ),
                    center AS (
                        SELECT ST_Centroid(
                            ST_Collect(geom)
                        ) AS geom
                        FROM candidates
                    ),
                    spread AS (
                        SELECT MAX(
                            ST_Distance(
                                c.geom::geography,
                                s.geom::geography
                            )
                        ) AS distance_m
                        FROM candidates c
                        CROSS JOIN center s
                    )
                    SELECT
                        c.latitude,
                        c.longitude,
                        c.osm_id,
                        c.osm_type
                    FROM candidates c
                    CROSS JOIN center s
                    CROSS JOIN spread p
                    WHERE p.distance_m <= 1000
                    ORDER BY ST_Distance(
                        c.geom::geography,
                        s.geom::geography
                    )
                    LIMIT 1;
                """, (
                    search_boundary,
                    street_key
                ))

                found = cur.fetchone()

                if found:

                    lat, lon, osm_id, osm_type = found
                    level = "road_approximate"

            # Neu khong tim thay duong:
            # su dung diem dai dien phuong/xa
            if lat is None and ward_boundary is not None:

                cur.execute("""
                    SELECT
                        ST_Y(ST_PointOnSurface(geom)),
                        ST_X(ST_PointOnSurface(geom))
                    FROM housing_admin_boundaries
                    WHERE osm_area_id = %s;
                """, (ward_boundary,))

                found = cur.fetchone()

                if found:

                    lat, lon = found
                    level = "ward_approximate"

            # Neu khong tim thay phuong:
            # su dung diem dai dien quan/huyen
            if lat is None:

                cur.execute("""
                    SELECT
                        ST_Y(ST_PointOnSurface(geom)),
                        ST_X(ST_PointOnSurface(geom))
                    FROM housing_admin_boundaries
                    WHERE osm_area_id = %s;
                """, (boundary_id,))

                found = cur.fetchone()

                if found:

                    lat, lon = found
                    level = "district_approximate"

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
            "OSM_SPATIAL_JOIN" if lat is not None else None,
            level,
            osm_id,
            osm_type,
            room_id,
            BATCH
        ))

        report.append({
            "room_id": room_id,
            "source_id": source_id,
            "address": address,
            "district": district,
            "ward": ward,
            "split": split,
            "latitude": lat,
            "longitude": lon,
            "geocode_level": level
        })

        if index % 100 == 0:

            print(
                "Da dinh vi:",
                index,
                "/ 1000",
                flush=True
            )

    df = pd.DataFrame(report)

    conn.commit()

    df.to_csv(
        ROOT / "data/housing/housing_geocode_report.csv",
        index=False,
        encoding="utf-8-sig"
    )

    df[
        df["geocode_level"] == "unmatched"
    ].to_csv(
        ROOT / "data/housing/housing_unmatched.csv",
        index=False,
        encoding="utf-8-sig"
    )

    print("=" * 60)
    print("BUOC 116.3.3 HOAN THANH")
    print("=" * 60)

    print(df["geocode_level"].value_counts())

    print(pd.crosstab(
        df["geocode_level"],
        df["split"]
    ).to_string())

    print("Tong mau:", len(df))

    print(
        "So mau co toa do:",
        df["latitude"].notna().sum()
    )

    print(
        "So mau chua co toa do:",
        df["latitude"].isna().sum()
    )

    print(
        "Ty le dinh vi:",
        round(df["latitude"].notna().mean() * 100, 2),
        "%"
    )

    print("=" * 60)

except Exception:
    conn.rollback()
    raise

finally:
    cur.close()
    conn.close()
