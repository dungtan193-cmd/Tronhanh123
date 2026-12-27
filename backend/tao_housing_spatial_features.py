from pathlib import Path
import sys
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]

sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "backend"))

from database.connection import ket_noi_db

BATCH = "HOUSING_1000_V1"

conn = ket_noi_db()
cur = conn.cursor()

try:

    cur.execute("""
        CREATE TABLE IF NOT EXISTS housing_spatial_features (
            room_id INTEGER PRIMARY KEY
                REFERENCES rooms(id) ON DELETE CASCADE,

            latitude DOUBLE PRECISION,
            longitude DOUBLE PRECISION,

            center_distance_m DOUBLE PRECISION,
            nearest_university_m DOUBLE PRECISION,
            nearest_hospital_m DOUBLE PRECISION,
            nearest_metro_m DOUBLE PRECISION,
            nearest_flood_m DOUBLE PRECISION,

            universities_1km INTEGER,
            schools_1km INTEGER,
            hospitals_1km INTEGER,
            bus_stops_1km INTEGER,
            parks_1km INTEGER,
            metro_stations_1km INTEGER,
            flood_points_1km INTEGER,
            total_pois_1km INTEGER,

            geocode_level TEXT,
            updated_at TIMESTAMP DEFAULT NOW()
        );
    """)

    print("Dang tao chi muc POI...")

    cur.execute("""
        CREATE INDEX IF NOT EXISTS
        idx_osm_pois_geography
        ON osm_pois
        USING GIST ((geom::geography));
    """)

    cur.execute("""
        ANALYZE osm_pois;
    """)

    cur.execute("""
        SELECT category, COUNT(*)
        FROM osm_pois
        GROUP BY category
        ORDER BY category;
    """)

    print("DU LIEU POI:")

    for row in cur.fetchall():
        print(row)

    cur.execute("""
        DELETE FROM housing_spatial_features f
        USING rooms r
        WHERE f.room_id = r.id
          AND r.dataset_batch = %s;
    """, (BATCH,))

    cur.execute("""
        SELECT id, latitude, longitude,
               geocode_level
        FROM rooms
        WHERE dataset_batch = %s
          AND is_active = TRUE
          AND geocode_level = 'road_approximate'
          AND latitude IS NOT NULL
          AND longitude IS NOT NULL
        ORDER BY id;
    """, (BATCH,))

    rooms = cur.fetchall()

    print("So mau tinh GIS:", len(rooms))

    if not rooms:
        raise RuntimeError("Khong co mau GIS")

    categories = [
        "university",
        "hospital",
        "metro_station",
        "flood_point"
    ]

    for index, room in enumerate(rooms, 1):

        room_id, lat, lon, level = room

        cur.execute("""
            SELECT ST_Distance(
                ST_SetSRID(
                    ST_MakePoint(%s, %s),
                    4326
                )::geography,
                ST_SetSRID(
                    ST_MakePoint(
                        105.8523, 21.0287
                    ), 4326
                )::geography
            );
        """, (lon, lat))

        center_distance = cur.fetchone()[0]

        distances = []

        for category in categories:

            cur.execute("""
                SELECT MIN(
                    ST_Distance(
                        geom::geography,
                        ST_SetSRID(
                            ST_MakePoint(%s, %s),
                            4326
                        )::geography
                    )
                )
                FROM osm_pois
                WHERE category = %s
                  AND geom IS NOT NULL;
            """, (
                lon, lat, category
            ))

            distances.append(
                cur.fetchone()[0]
            )

        cur.execute("""
            SELECT
                COUNT(*) FILTER (
                    WHERE category = 'university'
                ),
                COUNT(*) FILTER (
                    WHERE category = 'school'
                ),
                COUNT(*) FILTER (
                    WHERE category = 'hospital'
                ),
                COUNT(*) FILTER (
                    WHERE category = 'bus_stop'
                ),
                COUNT(*) FILTER (
                    WHERE category = 'park'
                ),
                COUNT(*) FILTER (
                    WHERE category = 'metro_station'
                ),
                COUNT(*) FILTER (
                    WHERE category = 'flood_point'
                ),
                COUNT(*)
            FROM osm_pois
            WHERE category IN (
                'university',
                'school',
                'hospital',
                'bus_stop',
                'park',
                'metro_station',
                'flood_point'
            )
              AND ST_DWithin(
                  geom::geography,
                  ST_SetSRID(
                      ST_MakePoint(%s, %s),
                      4326
                  )::geography,
                  1000
              );
        """, (lon, lat))

        counts = cur.fetchone()

        cur.execute("""
            INSERT INTO housing_spatial_features (
                room_id,
                latitude,
                longitude,
                center_distance_m,
                nearest_university_m,
                nearest_hospital_m,
                nearest_metro_m,
                nearest_flood_m,
                universities_1km,
                schools_1km,
                hospitals_1km,
                bus_stops_1km,
                parks_1km,
                metro_stations_1km,
                flood_points_1km,
                total_pois_1km,
                geocode_level
            )
            VALUES (
                %s,%s,%s,%s,%s,%s,
                %s,%s,%s,%s,%s,%s,
                %s,%s,%s,%s,%s
            );
        """, (
            room_id,
            lat,
            lon,
            center_distance,
            *distances,
            *counts,
            level
        ))

        if index % 20 == 0 or index == len(rooms):

            print(
                "Da tinh GIS:",
                index,
                "/",
                len(rooms),
                flush=True
            )

    cur.execute("""
        CREATE OR REPLACE VIEW
        v_housing_ml_dataset AS

        SELECT
            r.id AS room_id,
            r.source_id,
            r.title,
            r.address,
            r.district,
            r.ward,
            r.house_type,
            r.legal_status,
            r.floors,
            r.bedrooms,
            r.area,
            r.length,
            r.width,
            r.price,
            r.price / NULLIF(r.area, 0)
                AS price_per_m2,

            r.dataset_split,
            r.price_source,
            r.geocode_level,

            f.latitude,
            f.longitude,
            f.center_distance_m,
            f.nearest_university_m,
            f.nearest_hospital_m,
            f.nearest_metro_m,
            f.nearest_flood_m,

            f.universities_1km,
            f.schools_1km,
            f.hospitals_1km,
            f.bus_stops_1km,
            f.parks_1km,
            f.metro_stations_1km,
            f.flood_points_1km,
            f.total_pois_1km

        FROM rooms r

        LEFT JOIN housing_spatial_features f
            ON r.id = f.room_id

        WHERE r.dataset_batch = 'HOUSING_1000_V1'
          AND r.is_active = TRUE
          AND r.status = 'da_duyet';
    """)

    cur.execute("""
        SELECT *
        FROM v_housing_ml_dataset
        ORDER BY room_id;
    """)

    columns = [
        d[0] for d in cur.description
    ]

    df = pd.DataFrame(
        cur.fetchall(),
        columns=columns
    )

    train = df[
        df["dataset_split"] == "train"
    ].copy()

    test = df[
        df["dataset_split"] == "test"
    ].copy()

    spatial = df[
        df["latitude"].notna() &
        df["longitude"].notna()
    ].copy()

    spatial_train = spatial[
        spatial["dataset_split"] == "train"
    ]

    spatial_test = spatial[
        spatial["dataset_split"] == "test"
    ]

    assert len(df) == 1000
    assert len(train) == 800
    assert len(test) == 200
    assert len(spatial) == len(rooms)

    assert df["room_id"].is_unique

    output = ROOT / "data/housing"

    files = {
        "ml_dataset_1000.csv": df,
        "ml_train_800.csv": train,
        "ml_test_200.csv": test,
        "ml_spatial_dataset.csv": spatial,
        "ml_spatial_train.csv": spatial_train,
        "ml_spatial_test.csv": spatial_test
    }

    conn.commit()

    for name, data in files.items():

        data.to_csv(
            output / name,
            index=False,
            encoding="utf-8-sig"
        )

    print("=" * 60)
    print("BUOC 116.4 HOAN THANH")
    print("=" * 60)

    print("Tong du lieu ML:", len(df))
    print("Train:", len(train))
    print("Test:", len(test))

    print("Du lieu GIS:", len(spatial))
    print("GIS Train:", len(spatial_train))
    print("GIS Test:", len(spatial_test))

    print(
        "So toa do phan biet:",
        len(
            spatial[
                ["latitude", "longitude"]
            ].drop_duplicates()
        )
    )

    print("=" * 60)
    print("THONG KE DAC TRUNG GIS")

    print(
        spatial[
            [
                "center_distance_m",
                "nearest_university_m",
                "nearest_metro_m",
                "total_pois_1km"
            ]
        ].describe().to_string()
    )

    print("=" * 60)
    print("CAC FILE DU LIEU DA TAO")

    for name in files:
        print(output / name)

    print("=" * 60)

except Exception:
    conn.rollback()
    raise

finally:
    cur.close()
    conn.close()
