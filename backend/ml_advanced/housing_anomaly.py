from pathlib import Path

import numpy as np
import pandas as pd
import joblib
import json

from sklearn.ensemble import IsolationForest
from sklearn.impute import SimpleImputer
from sklearn.pipeline import Pipeline

from backend.ml_advanced.housing_pipeline import (
    load_dataset
)

ROOT = Path(__file__).resolve().parents[2]

OUTPUT = ROOT / "data/housing/models"

OUTPUT.mkdir(parents=True, exist_ok=True)

RANDOM_STATE = 42

CONTAMINATION = 0.10

ANOMALY_FEATURES = [
    "log_price",
    "log_area",
    "log_price_per_m2",
    "log_district_price_ratio",
    "floors",
    "bedrooms",
    "length",
    "width"
]


def build_reference(train):

    reference = train.copy()

    reference["price_per_m2"] = (
        reference["price"] / reference["area"]
    )

    global_median = float(
        reference["price_per_m2"].median()
    )

    district_stats = (
        reference.groupby("district")["price_per_m2"]
        .agg(["median", "count"])
    )

    district_medians = {
        str(district): float(row["median"])
        for district, row in district_stats.iterrows()
        if row["count"] >= 5
    }

    return {
        "global_median": global_median,
        "district_medians": district_medians
    }


def prepare_anomaly_features(df, reference):

    result = df.copy()

    result["price_per_m2"] = (
        result["price"] / result["area"]
    )

    result["district_median_price_m2"] = (
        result["district"]
        .map(reference["district_medians"])
        .fillna(reference["global_median"])
    )

    result["district_price_ratio"] = (
        result["price_per_m2"] /
        result["district_median_price_m2"]
    )

    result["log_price"] = np.log1p(
        result["price"]
    )

    result["log_area"] = np.log1p(
        result["area"]
    )

    result["log_price_per_m2"] = np.log1p(
        result["price_per_m2"]
    )

    result["log_district_price_ratio"] = np.log(
        result["district_price_ratio"].clip(
            lower=1e-9
        )
    )

    result[ANOMALY_FEATURES] = (
        result[ANOMALY_FEATURES]
        .replace([np.inf, -np.inf], np.nan)
    )

    return result


def fit_isolation_forest(train):

    reference = build_reference(train)

    prepared = prepare_anomaly_features(
        train,
        reference
    )

    model = Pipeline([
        (
            "imputer",
            SimpleImputer(
                strategy="median",
                keep_empty_features=True
            )
        ),
        (
            "isolation_forest",
            IsolationForest(
                n_estimators=300,
                contamination=CONTAMINATION,
                max_samples="auto",
                random_state=RANDOM_STATE,
                n_jobs=2
            )
        )
    ])

    model.fit(
        prepared[ANOMALY_FEATURES]
    )

    return {
        "model": model,
        "reference": reference,
        "features": ANOMALY_FEATURES,
        "contamination": CONTAMINATION,
        "random_state": RANDOM_STATE,
        "training_samples": len(train)
    }


def detect_anomalies(df, bundle):

    result = prepare_anomaly_features(
        df,
        bundle["reference"]
    )

    X = result[bundle["features"]]

    result["anomaly_score"] = (
        bundle["model"].decision_function(X)
    )

    result["is_anomaly"] = (
        bundle["model"].predict(X) == -1
    )

    result["is_unusually_cheap"] = (
        result["district_price_ratio"] < 0.5
    )

    result["is_unusually_expensive"] = (
        result["district_price_ratio"] > 3.0
    )

    result["needs_review"] = (
        result["is_anomaly"] |
        result["is_unusually_cheap"] |
        result["is_unusually_expensive"]
    )

    result["warning_type"] = np.select(
        [
            result["is_unusually_cheap"],
            result["is_unusually_expensive"],
            result["is_anomaly"]
        ],
        [
            "UNUSUALLY_CHEAP",
            "UNUSUALLY_EXPENSIVE",
            "ISOLATION_FOREST_ANOMALY"
        ],
        default="NORMAL"
    )

    return result


def filter_training_data(train):

    bundle = fit_isolation_forest(train)

    result = detect_anomalies(
        train,
        bundle
    )

    clean = result[
        ~result["needs_review"]
    ].copy()

    if len(clean) < 20:
        raise RuntimeError(
            "Khong du mau sau khi loc bat thuong"
        )

    return clean.reset_index(drop=True), bundle


def run_training():

    df = load_dataset()

    train = df[
        df["dataset_split"] == "train"
    ].copy()

    test = df[
        df["dataset_split"] == "test"
    ].copy()

    assert len(train) == 800
    assert len(test) == 200

    assert set(train["source_id"]).isdisjoint(
        set(test["source_id"])
    )

    print("=" * 60)
    print("TRAINING ISOLATION FOREST")
    print("=" * 60)

    print("Train:", len(train))
    print("Test:", len(test))
    print("Contamination:", CONTAMINATION)
    print("Number of trees: 300")
    print("Random state:", RANDOM_STATE)

    bundle = fit_isolation_forest(train)

    train_result = detect_anomalies(
        train,
        bundle
    )

    test_result = detect_anomalies(
        test,
        bundle
    )

    clean_train = train_result[
        ~train_result["needs_review"]
    ].copy()

    all_results = pd.concat(
        [train_result, test_result],
        ignore_index=True
    )

    anomaly_rooms = all_results[
        all_results["needs_review"]
    ].copy()

    joblib.dump(
        bundle,
        OUTPUT / "housing_isolation_forest.joblib"
    )

    files = {
        "isolation_forest_train.csv": train_result,
        "isolation_forest_test.csv": test_result,
        "isolation_forest_results.csv": all_results,
        "clean_training_data.csv": clean_train,
        "anomaly_rooms.csv": anomaly_rooms
    }

    for filename, data in files.items():

        data.to_csv(
            OUTPUT / filename,
            index=False,
            encoding="utf-8-sig"
        )

    summary = {
        "dataset": "HOUSING_1000_V1",
        "model": "Isolation Forest",
        "n_estimators": 300,
        "contamination": CONTAMINATION,
        "random_state": RANDOM_STATE,
        "features": ANOMALY_FEATURES,

        "total_samples": int(len(df)),

        "train_samples": int(len(train)),

        "test_samples": int(len(test)),

        "train_if_anomalies": int(
            train_result["is_anomaly"].sum()
        ),

        "test_if_anomalies": int(
            test_result["is_anomaly"].sum()
        ),

        "train_needs_review": int(
            train_result["needs_review"].sum()
        ),

        "test_needs_review": int(
            test_result["needs_review"].sum()
        ),

        "clean_train_samples": int(
            len(clean_train)
        ),

        "total_needs_review": int(
            len(anomaly_rooms)
        ),

        "unusually_cheap": int(
            all_results["is_unusually_cheap"].sum()
        ),

        "unusually_expensive": int(
            all_results["is_unusually_expensive"].sum()
        ),

        "normal_samples": int(
            (~all_results["needs_review"]).sum()
        ),

        "warning_counts": {
            str(k): int(v)
            for k, v in
            all_results["warning_type"]
            .value_counts().items()
        },

        "price_source": "estimated_from_sale"
    }

    (OUTPUT / "isolation_forest_summary.json").write_text(
        json.dumps(
            summary,
            ensure_ascii=False,
            indent=2
        ),
        encoding="utf-8"
    )

    print("=" * 60)
    print("BUOC 120.2 HOAN THANH")
    print("=" * 60)

    print(json.dumps(
        summary,
        ensure_ascii=False,
        indent=2
    ))

    print("=" * 60)
    print("TOP 10 MAU BAT THUONG")
    print("=" * 60)

    columns = [
        "room_id",
        "district",
        "area",
        "price",
        "district_price_ratio",
        "anomaly_score",
        "warning_type",
        "dataset_split"
    ]

    print(
        anomaly_rooms
        .sort_values("anomaly_score")
        [columns]
        .head(10)
        .to_string(index=False)
    )

    print("=" * 60)
    print("MODEL SAVED:", OUTPUT)
    print("=" * 60)


if __name__ == "__main__":

    run_training()
