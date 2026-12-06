from pathlib import Path

import joblib
import numpy as np
import pandas as pd

from sklearn.ensemble import IsolationForest
from sklearn.impute import SimpleImputer
from sklearn.pipeline import Pipeline

from backend.ml_advanced.data_pipeline import (
    load_training_data
)

from backend.ml_advanced.preprocessing import (
    clean_data
)

ROOT = Path(__file__).resolve().parents[2]

OUTPUT = ROOT / "data" / "ml_advanced"

OUTPUT.mkdir(parents=True, exist_ok=True)

ANOMALY_FEATURES = [
    "price",
    "area",
    "price_per_m2",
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


def prepare_features(df):

    X = df[ANOMALY_FEATURES].copy()

    for col in [
        "price",
        "area",
        "price_per_m2"
    ]:

        X[col] = np.log1p(X[col])

    return X


def fit_anomaly_model(df):

    X = prepare_features(df)

    model = Pipeline([
        (
            "imputer",
            SimpleImputer(strategy="median")
        ),
        (
            "isolation_forest",
            IsolationForest(
                n_estimators=300,
                contamination=0.10,
                random_state=42,
                n_jobs=2
            )
        )
    ])

    model.fit(X)

    return model


def detect_anomalies(df, model, reference_df):

    result = df.copy()

    X = prepare_features(result)

    result["anomaly_score"] = (
        model.decision_function(X)
    )

    result["is_anomaly"] = (
        model.predict(X) == -1
    )

    global_median = float(
        reference_df["price_per_m2"].median()
    )

    district_stats = (
        reference_df.groupby("district")
        ["price_per_m2"]
        .agg(["median", "count"])
    )

    district_medians = district_stats.loc[
        district_stats["count"] >= 5,
        "median"
    ]

    result["reference_price_per_m2"] = (
        result["district"]
        .map(district_medians)
        .fillna(global_median)
    )

    result["price_ratio"] = (
        result["price_per_m2"]
        / result["reference_price_per_m2"]
    )

    result["unusually_cheap"] = (
        result["price_ratio"] < 0.50
    )

    result["unusually_expensive"] = (
        result["price_ratio"] > 3.00
    )

    result["needs_review"] = (
        result["is_anomaly"]
        | result["unusually_cheap"]
        | result["unusually_expensive"]
    )

    def warning(row):

        if row["unusually_cheap"]:
            return "UNUSUALLY_CHEAP"

        if row["unusually_expensive"]:
            return "UNUSUALLY_EXPENSIVE"

        if row["is_anomaly"]:
            return "ISOLATION_FOREST_ANOMALY"

        return "NORMAL"

    result["warning_type"] = result.apply(
        warning,
        axis=1
    )

    return result


def run_pipeline():

    df = clean_data(
        load_training_data()
    )

    if len(df) < 20:

        raise RuntimeError(
            "At least 20 eligible rooms required"
        )

    model = fit_anomaly_model(df)

    result = detect_anomalies(
        df,
        model,
        df
    )

    normal = result[
        ~result["needs_review"]
    ].copy()

    anomalies = result[
        result["needs_review"]
    ].copy()

    anomalies = anomalies.sort_values(
        "anomaly_score"
    )

    joblib.dump(
        {
            "model": model,
            "features": ANOMALY_FEATURES,
            "reference_df": df[
                ["district", "price_per_m2"]
            ].copy()
        },
        OUTPUT / "isolation_forest.joblib"
    )

    result.to_csv(
        OUTPUT / "anomaly_results.csv",
        index=False,
        encoding="utf-8-sig"
    )

    normal.to_csv(
        OUTPUT / "clean_training_data.csv",
        index=False,
        encoding="utf-8-sig"
    )

    anomalies.to_csv(
        OUTPUT / "anomaly_rooms.csv",
        index=False,
        encoding="utf-8-sig"
    )

    print("=" * 65)
    print("ISOLATION FOREST - TRONHANH123")
    print("=" * 65)

    print("Total rooms:", len(result))

    print(
        "Isolation Forest anomalies:",
        int(result["is_anomaly"].sum())
    )

    print(
        "Unusually cheap:",
        int(result["unusually_cheap"].sum())
    )

    print(
        "Unusually expensive:",
        int(result["unusually_expensive"].sum())
    )

    print("Needs review:", len(anomalies))
    print("Clean training rooms:", len(normal))

    print("\n===== DISTRICTS =====")

    print(
        result["district"]
        .value_counts()
        .to_string()
    )

    print("\n===== ANOMALY ROOMS =====")

    columns = [
        "id",
        "district",
        "price",
        "area",
        "price_per_m2",
        "price_ratio",
        "anomaly_score",
        "warning_type"
    ]

    if anomalies.empty:

        print("No anomalies detected")

    else:

        print(
            anomalies[columns]
            .round(4)
            .to_string(index=False)
        )

    print("\n===== OUTPUT FILES =====")

    for name in [
        "isolation_forest.joblib",
        "anomaly_results.csv",
        "clean_training_data.csv",
        "anomaly_rooms.csv"
    ]:

        print(OUTPUT / name)

    print("===== BUOC 102 COMPLETED =====")

    return result, normal, model


if __name__ == "__main__":

    run_pipeline()
