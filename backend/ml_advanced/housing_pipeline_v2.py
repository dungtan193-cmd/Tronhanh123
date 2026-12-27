from pathlib import Path
import sys
import json
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]

sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "backend"))

from database.connection import ket_noi_db

OUTPUT = ROOT / "data/housing/advanced_v2"
OUTPUT.mkdir(parents=True, exist_ok=True)

RANDOM_STATE = 42
N_SPLITS = 5

TARGET = "price"

NUMERIC_FEATURES = [
    "area",
    "floors",
    "bedrooms",
    "length",
    "width",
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

CATEGORICAL_FEATURES = [
    "district",
    "ward",
    "house_type",
    "legal_status"
]

FEATURES = NUMERIC_FEATURES + CATEGORICAL_FEATURES

def load_dataset():

    conn = ket_noi_db()
    cur = conn.cursor()

    try:

        cur.execute("""
            SELECT
                v.*,
                r.location_is_simulated,
                r.geocode_source,
                r.latitude AS room_latitude,
                r.longitude AS room_longitude
            FROM v_housing_ml_dataset v
            JOIN rooms r ON r.id = v.room_id
            ORDER BY v.room_id
        """)

        columns = [
            col[0] for col in cur.description
        ]

        df = pd.DataFrame(
            cur.fetchall(),
            columns=columns
        )

    finally:

        cur.close()
        conn.close()

    required = FEATURES + [
        TARGET,
        "room_id",
        "source_id",
        "dataset_split"
    ]

    missing = [
        c for c in required
        if c not in df.columns
    ]

    if missing:
        raise RuntimeError(
            f"Missing columns: {missing}"
        )

    for col in NUMERIC_FEATURES + [TARGET]:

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
            .replace("", "Unknown")
        )

    assert len(df) == 1000, (
        f"Expected 1000 rooms, got {len(df)}"
    )

    assert df["room_id"].is_unique
    assert df["source_id"].notna().all()
    assert df["source_id"].is_unique
    assert df[TARGET].notna().all()
    assert (df[TARGET] > 0).all()
    assert (df["area"] > 0).all()

    assert df["latitude"].notna().all(), (
        "Missing GIS latitude"
    )

    assert df["longitude"].notna().all(), (
        "Missing GIS longitude"
    )

    assert df["latitude"].between(
        20.55, 21.45
    ).all()

    assert df["longitude"].between(
        105.15, 106.10
    ).all()

    assert np.allclose(
        df["latitude"],
        df["room_latitude"].astype(float),
        rtol=0,
        atol=1e-7
    ), "Stale GIS latitude"

    assert np.allclose(
        df["longitude"],
        df["room_longitude"].astype(float),
        rtol=0,
        atol=1e-7
    ), "Stale GIS longitude"

    poi_columns = [
        "universities_1km",
        "schools_1km",
        "hospitals_1km",
        "bus_stops_1km",
        "parks_1km",
        "metro_stations_1km",
        "flood_points_1km"
    ]

    assert df[poi_columns].notna().all().all()
    assert (df[poi_columns] >= 0).all().all()

    assert np.allclose(
        df[poi_columns].sum(axis=1),
        df["total_pois_1km"]
    ), "Invalid POI totals"

    forbidden = {
        "price",
        "price_per_m2",
        "sale_price",
        "sale_price_per_m2",
        "rental_yield",
        "room_id",
        "source_id",
        "dataset_split"
    }

    assert not forbidden.intersection(FEATURES)

    return df

def split_dataset(df):

    train = df[
        df["dataset_split"] == "train"
    ].copy().reset_index(drop=True)

    test = df[
        df["dataset_split"] == "test"
    ].copy().reset_index(drop=True)

    assert len(train) == 800
    assert len(test) == 200

    assert set(train["source_id"]).isdisjoint(
        set(test["source_id"])
    )

    return train, test

def load_train():

    train, _ = split_dataset(load_dataset())
    return train

def load_test():

    _, test = split_dataset(load_dataset())
    return test

def main():

    df = load_dataset()
    train, test = split_dataset(df)

    train_points = set(zip(
        train["latitude"].round(7),
        train["longitude"].round(7)
    ))

    test_points = set(zip(
        test["latitude"].round(7),
        test["longitude"].round(7)
    ))

    shared = train_points.intersection(test_points)

    coverage = pd.DataFrame({
        "feature": FEATURES,
        "available": [
            int(df[c].notna().sum())
            for c in FEATURES
        ],
        "missing": [
            int(df[c].isna().sum())
            for c in FEATURES
        ]
    })

    coverage["coverage_percent"] = (
        coverage["available"] / len(df) * 100
    )

    district_distribution = pd.crosstab(
        df["district"],
        df["dataset_split"]
    )

    district_distribution["total"] = (
        district_distribution.sum(axis=1)
    )

    df.to_csv(
        OUTPUT / "dataset_1000.csv",
        index=False,
        encoding="utf-8-sig"
    )

    train.to_csv(
        OUTPUT / "train_800.csv",
        index=False,
        encoding="utf-8-sig"
    )

    test.to_csv(
        OUTPUT / "test_200.csv",
        index=False,
        encoding="utf-8-sig"
    )

    coverage.to_csv(
        OUTPUT / "feature_coverage.csv",
        index=False,
        encoding="utf-8-sig"
    )

    district_distribution.to_csv(
        OUTPUT / "district_distribution.csv",
        encoding="utf-8-sig"
    )

    summary = {
        "dataset": "HOUSING_ADVANCED_V2",
        "total_samples": len(df),
        "train_samples": len(train),
        "test_samples": len(test),
        "total_features": len(FEATURES),
        "numeric_features": len(NUMERIC_FEATURES),
        "categorical_features": len(CATEGORICAL_FEATURES),
        "gis_features": 15,
        "gis_samples": int(
            df["latitude"].notna().sum()
        ),
        "districts": int(
            df["district"].nunique()
        ),
        "simulated_locations": int(
            df["location_is_simulated"].sum()
        ),
        "unique_train_locations": len(train_points),
        "unique_test_locations": len(test_points),
        "shared_locations": len(shared),
        "random_state": RANDOM_STATE,
        "cv_folds": N_SPLITS,
        "target": TARGET,
        "price_source": "estimated_from_sale",
        "location_note": "Simulated OSM locations",
        "features": FEATURES
    }

    with open(
        OUTPUT / "dataset_summary.json",
        "w",
        encoding="utf-8"
    ) as f:

        json.dump(
            summary,
            f,
            ensure_ascii=False,
            indent=2
        )

    print("\n" + "=" * 65)
    print("ADVANCED MACHINE LEARNING DATASET V2")
    print("=" * 65)

    print(json.dumps(
        summary,
        ensure_ascii=False,
        indent=2
    ))

    print("\n===== FEATURE COVERAGE =====")

    print(coverage.to_string(index=False))

    print("\n===== DISTRICT DISTRIBUTION =====")

    print(district_distribution.to_string())

    print("\nOUTPUT:", OUTPUT)

    print("BUOC 128.2 HOAN THANH")

if __name__ == "__main__":
    main()
