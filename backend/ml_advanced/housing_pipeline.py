from pathlib import Path
import sys
import pandas as pd
import numpy as np

ROOT = Path(__file__).resolve().parents[2]

sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "backend"))

from database.connection import ket_noi_db

OUTPUT = ROOT / "data" / "housing"

TARGET = "price"

NUMERIC_FEATURES = [
    "area",
    "floors",
    "bedrooms",
    "length",
    "width"
]

CATEGORICAL_FEATURES = [
    "district",
    "ward",
    "house_type",
    "legal_status"
]

SPATIAL_FEATURES = [
    "latitude",
    "longitude",
    "center_distance_m",
    "nearest_university_m",
    "nearest_hospital_m",
    "nearest_metro_m",
    "nearest_flood_m",
    "universities_1km",
    "schools_1km",
    "hospitals_1km",
    "bus_stops_1km",
    "parks_1km",
    "metro_stations_1km",
    "flood_points_1km",
    "total_pois_1km"
]

FEATURES = (
    NUMERIC_FEATURES +
    CATEGORICAL_FEATURES
)

FEATURES_GIS = (
    FEATURES +
    SPATIAL_FEATURES
)

def load_dataset():

    conn = ket_noi_db()
    cur = conn.cursor()

    try:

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

    finally:

        cur.close()
        conn.close()

    numeric = (
        NUMERIC_FEATURES +
        SPATIAL_FEATURES +
        ["price", "price_per_m2"]
    )

    for col in numeric:

        df[col] = pd.to_numeric(
            df[col],
            errors="coerce"
        )

        df[col] = df[col].replace(
            [np.inf, -np.inf],
            np.nan
        )

    for col in CATEGORICAL_FEATURES:

        df[col] = (
            df[col]
            .fillna("Unknown")
            .astype(str)
            .str.strip()
        )

    assert len(df) == 1000
    assert df["room_id"].is_unique
    assert df["source_id"].is_unique
    assert df["price"].notna().all()
    assert (df["price"] > 0).all()

    return df


def load_train():

    df = load_dataset()

    train = df[
        df["dataset_split"] == "train"
    ].copy()

    assert len(train) == 800

    return train.reset_index(drop=True)


def load_test():

    df = load_dataset()

    test = df[
        df["dataset_split"] == "test"
    ].copy()

    assert len(test) == 200

    return test.reset_index(drop=True)


def spatial_subset(df):

    return df[
        df["latitude"].notna() &
        df["longitude"].notna() &
        (
            df["geocode_level"] ==
            "road_approximate"
        )
    ].copy().reset_index(drop=True)


def load_spatial_train():

    return spatial_subset(load_train())


def load_spatial_test():

    return spatial_subset(load_test())


def validate_dataset():

    train = load_train()
    test = load_test()

    spatial_train = spatial_subset(train)
    spatial_test = spatial_subset(test)

    assert set(train["source_id"]).isdisjoint(
        set(test["source_id"])
    )

    assert len(spatial_train) > 0
    assert len(spatial_test) > 0

    train_points = set(
        zip(
            spatial_train["latitude"],
            spatial_train["longitude"]
        )
    )

    test_points = set(
        zip(
            spatial_test["latitude"],
            spatial_test["longitude"]
        )
    )

    overlap = train_points & test_points

    forbidden = {
        "price",
        "price_per_m2",
        "sale_price",
        "sale_price_per_m2",
        "rental_yield",
        "dataset_split",
        "room_id",
        "source_id"
    }

    assert not forbidden.intersection(
        FEATURES_GIS
    )

    print("=" * 60)
    print("HOUSING DATA PIPELINE")
    print("=" * 60)

    print("Train:", len(train))
    print("Test:", len(test))

    print("Spatial Train:", len(spatial_train))
    print("Spatial Test:", len(spatial_test))

    print("Numeric Features:", len(NUMERIC_FEATURES))
    print("Categorical Features:", len(CATEGORICAL_FEATURES))
    print("Spatial Features:", len(SPATIAL_FEATURES))

    print("Total Basic Features:", len(FEATURES))
    print("Total GIS Features:", len(FEATURES_GIS))

    print("Train Unique Locations:", len(train_points))
    print("Test Unique Locations:", len(test_points))
    print("Shared Locations:", len(overlap))

    print("Target:", TARGET)

    print("=" * 60)
    print("MISSING VALUES - TRAIN")
    print("=" * 60)

    print(
        train[FEATURES]
        .isna()
        .sum()
        .to_string()
    )

    print("=" * 60)
    print("BUOC 117.1 HOAN THANH")
    print("TRAIN TEST TACH BIET")
    print("KHONG SU DUNG GIA BAN LAM DAU VAO")
    print("=" * 60)


if __name__ == "__main__":

    validate_dataset()
