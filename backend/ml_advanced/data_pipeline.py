from pathlib import Path

import numpy as np
import pandas as pd

from database.connection import ket_noi_db

ROOT = Path(__file__).resolve().parents[2]

OUTPUT = ROOT / "data" / "ml_advanced"

OUTPUT.mkdir(parents=True, exist_ok=True)

NUMERIC_FEATURES = [
    "area",
    "latitude",
    "longitude",
    "center_distance_m",
    "nearest_university_m",
    "nearest_metro_m",
    "nearest_flood_m",
    "universities_1km",
    "hospitals_1km",
    "bus_stops_1km",
    "parks_1km",
    "schools_1km",
    "metro_stations_1km"
]

CATEGORICAL_FEATURES = [
    "district"
]

FEATURES = (
    NUMERIC_FEATURES
    + CATEGORICAL_FEATURES
)

TARGET = "price"

SQL = """
WITH room_data AS (

    SELECT
        r.id,
        r.title,
        r.district,
        r.price::double precision AS price,
        r.area::double precision AS area,
        r.latitude,
        r.longitude,

        EXISTS (
            SELECT 1
            FROM room_seed_batches b
            WHERE b.room_id = r.id
        ) AS is_generated,

        ST_SetSRID(
            ST_MakePoint(
                r.longitude,
                r.latitude
            ),
            4326
        )::geography AS geog

    FROM rooms r

    WHERE r.status = 'da_duyet'
      AND r.price > 0
      AND r.area > 0
      AND r.latitude BETWEEN 20.55 AND 21.45
      AND r.longitude BETWEEN 105.15 AND 106.10

)

SELECT

    r.id,
    r.title,
    r.district,
    r.price,
    r.area,
    r.latitude,
    r.longitude,
    r.is_generated,

    ST_Distance(
        r.geog,
        ST_SetSRID(
            ST_MakePoint(105.8523, 21.0287),
            4326
        )::geography
    ) AS center_distance_m,

    nearest.nearest_university_m,
    nearest.nearest_metro_m,
    nearest.nearest_flood_m,

    nearby.universities_1km,
    nearby.hospitals_1km,
    nearby.bus_stops_1km,
    nearby.parks_1km,
    nearby.schools_1km,
    nearby.metro_stations_1km,
    nearby.flood_points_1km,
    nearby.total_pois_1km

FROM room_data r

LEFT JOIN LATERAL (

    SELECT

        MIN(
            ST_Distance(
                r.geog,
                p.geom::geography
            )
        ) FILTER (
            WHERE p.category = 'university'
        ) AS nearest_university_m,

        MIN(
            ST_Distance(
                r.geog,
                p.geom::geography
            )
        ) FILTER (
            WHERE p.category = 'metro_station'
        ) AS nearest_metro_m,

        MIN(
            ST_Distance(
                r.geog,
                p.geom::geography
            )
        ) FILTER (
            WHERE p.category = 'flood_point'
        ) AS nearest_flood_m

    FROM osm_pois p

    WHERE p.category IN (
        'university',
        'metro_station',
        'flood_point'
    )

) nearest ON TRUE

LEFT JOIN LATERAL (

    SELECT

        COUNT(*) FILTER (
            WHERE p.category = 'university'
        ) AS universities_1km,

        COUNT(*) FILTER (
            WHERE p.category = 'hospital'
        ) AS hospitals_1km,

        COUNT(*) FILTER (
            WHERE p.category = 'bus_stop'
        ) AS bus_stops_1km,

        COUNT(*) FILTER (
            WHERE p.category = 'park'
        ) AS parks_1km,

        COUNT(*) FILTER (
            WHERE p.category = 'school'
        ) AS schools_1km,

        COUNT(*) FILTER (
            WHERE p.category = 'metro_station'
        ) AS metro_stations_1km,

        COUNT(*) FILTER (
            WHERE p.category = 'flood_point'
        ) AS flood_points_1km,

        COUNT(*) AS total_pois_1km

    FROM osm_pois p

    WHERE ST_DWithin(
        r.geog,
        p.geom::geography,
        1000
    )

) nearby ON TRUE

ORDER BY r.id;
"""


def load_training_data():

    conn = ket_noi_db()

    if conn is None:
        raise RuntimeError(
            "Cannot connect to PostgreSQL"
        )

    try:

        with conn.cursor() as cur:

            cur.execute(SQL)

            columns = [
                col[0]
                for col in cur.description
            ]

            rows = cur.fetchall()

        df = pd.DataFrame(
            rows,
            columns=columns
        )

    finally:

        conn.close()

    if df.empty:

        raise RuntimeError(
            "No eligible approved rooms"
        )

    for col in NUMERIC_FEATURES + [TARGET]:

        df[col] = pd.to_numeric(
            df[col],
            errors="coerce"
        )

    df.replace(
        [np.inf, -np.inf],
        np.nan,
        inplace=True
    )

    df = df.dropna(
        subset=[
            "price",
            "area",
            "latitude",
            "longitude"
        ]
    ).copy()

    df = df[
        (df["price"] > 0)
        & (df["area"] > 0)
    ].copy()

    df["district"] = (
        df["district"]
        .fillna("Unknown")
        .astype(str)
        .str.strip()
    )

    df["price_per_m2"] = (
        df["price"] / df["area"]
    )

    df = df.reset_index(drop=True)

    return df


def get_xy(df):

    X = df[FEATURES].copy()

    y = df[TARGET].copy()

    return X, y


if __name__ == "__main__":

    df = load_training_data()

    X, y = get_xy(df)

    print("=" * 65)
    print("ADVANCED MACHINE LEARNING - TRONHANH123")
    print("=" * 65)

    print("Training candidates:", len(df))
    print("Number of features:", len(FEATURES))
    print("Target:", TARGET)

    print("\n===== FEATURES =====")

    for feature in FEATURES:
        print("-", feature)

    print("\n===== PRICE STATISTICS =====")

    print(y.describe().to_string())

    print("\n===== MISSING VALUES =====")

    print(
        X.isna().sum().to_string()
    )

    print("\n===== SAMPLE DATA =====")

    print(
        df[
            [
                "id",
                "district",
                "price",
                "area",
                "nearest_university_m",
                "nearest_metro_m",
                "total_pois_1km"
            ]
        ].head(10).to_string(index=False)
    )

    output = OUTPUT / "training_snapshot.csv"

    df.to_csv(
        output,
        index=False,
        encoding="utf-8-sig"
    )

    print("\nSnapshot:", output)

    print("DATABASE PIPELINE READY")
    print("===== BUOC 101 COMPLETED =====")
