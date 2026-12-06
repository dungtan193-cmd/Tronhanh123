from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import shap

from backend.ml_advanced.data_pipeline import (
    load_training_data
)

from backend.ml_advanced.stacking_model import (
    prepare_data,
    predict_stacking
)

ROOT = Path(__file__).resolve().parents[2]

OUTPUT = ROOT / "data" / "ml_advanced"

MODEL_PATH = OUTPUT / "stacking_model.joblib"

FEATURE_LABELS = {
    "area": "Dien tich",
    "latitude": "Vi do",
    "longitude": "Kinh do",
    "district": "Khu vuc",
    "center_distance_m": "Khoang cach trung tam",
    "nearest_university_m": "Khoang cach dai hoc",
    "nearest_metro_m": "Khoang cach metro",
    "nearest_flood_m": "Khoang cach diem ngap",
    "universities_1km": "Dai hoc trong 1km",
    "hospitals_1km": "Benh vien trong 1km",
    "bus_stops_1km": "Tram xe buyt trong 1km",
    "parks_1km": "Cong vien trong 1km",
    "schools_1km": "Truong hoc trong 1km",
    "metro_stations_1km": "Ga metro trong 1km"
}


def load_bundle():

    if not MODEL_PATH.exists():

        raise FileNotFoundError(
            "Stacking model not found"
        )

    return joblib.load(MODEL_PATH)


def original_feature(name, features):

    name = str(name).split("__")[-1]

    if name in features:

        return name

    for feature in sorted(
        features,
        key=len,
        reverse=True
    ):

        if name.startswith(feature + "_"):

            return feature

    raise ValueError(
        f"Unknown transformed feature: {name}"
    )


def explain_stacking(bundle, df):

    features = bundle["features"]

    X = df[features].copy()

    meta = bundle["meta_model"]

    weights = np.asarray(
        meta.coef_
    ).reshape(-1)

    scale = float(bundle["scale"])

    contributions = pd.DataFrame(
        0.0,
        index=np.arange(len(df)),
        columns=features
    )

    baseline = np.full(
        len(df),
        float(meta.intercept_) * scale
    )

    for index, model_name in enumerate(
        bundle["model_names"]
    ):

        pipeline = bundle[
            "base_models"
        ][model_name]

        preprocessor = pipeline.named_steps[
            "preprocessor"
        ]

        model = pipeline.named_steps[
            "model"
        ]

        transformed = preprocessor.transform(X)

        if hasattr(transformed, "toarray"):

            transformed = transformed.toarray()

        transformed = np.asarray(
            transformed,
            dtype=float
        )

        transformed_names = (
            preprocessor.get_feature_names_out()
        )

        explainer = shap.TreeExplainer(
            model,
            feature_perturbation="tree_path_dependent"
        )

        values = explainer.shap_values(
            transformed,
            check_additivity=False
        )

        values = np.asarray(
            values,
            dtype=float
        )

        expected = float(
            np.asarray(
                explainer.expected_value
            ).reshape(-1)[0]
        )

        if values.shape != transformed.shape:

            raise RuntimeError(
                f"Invalid SHAP shape: {model_name}"
            )

        base_prediction = np.asarray(
            pipeline.predict(X)
        ).reshape(-1)

        reconstructed = (
            expected + values.sum(axis=1)
        )

        if not np.allclose(
            reconstructed,
            base_prediction,
            atol=10,
            rtol=1e-5
        ):

            raise RuntimeError(
                f"SHAP additivity failed: {model_name}"
            )

        weight = float(weights[index])

        baseline += weight * expected

        for col, transformed_name in enumerate(
            transformed_names
        ):

            feature = original_feature(
                transformed_name,
                features
            )

            contributions[feature] += (
                weight * values[:, col]
            )

    predictions = np.asarray(
        predict_stacking(bundle, X)
    ).reshape(-1)

    reconstructed = (
        baseline
        + contributions.sum(axis=1).to_numpy()
    )

    errors = np.abs(
        reconstructed - predictions
    )

    if not np.allclose(
        reconstructed,
        predictions,
        atol=20,
        rtol=1e-5
    ):

        raise RuntimeError(
            "Stacking SHAP additivity failed"
        )

    return {
        "predictions": predictions,
        "baseline": baseline,
        "contributions": contributions,
        "additivity_errors": errors
    }


def explain_room(bundle, room):

    df = room.copy().reset_index(drop=True)

    if len(df) != 1:

        raise ValueError(
            "Exactly one room required"
        )

    result = explain_stacking(
        bundle,
        df
    )

    prediction = float(
        result["predictions"][0]
    )

    baseline = float(
        result["baseline"][0]
    )

    contributions = result[
        "contributions"
    ].iloc[0]

    total_abs = float(
        contributions.abs().sum()
    )

    features = []

    for feature, value in contributions.items():

        value = float(value)

        raw_value = df.iloc[0][feature]

        if pd.isna(raw_value):

            raw_value = None

        elif isinstance(raw_value, np.generic):

            raw_value = raw_value.item()

        features.append({
            "feature": feature,
            "label": FEATURE_LABELS.get(
                feature,
                feature
            ),
            "feature_value": raw_value,
            "contribution_vnd": value,
            "contribution_percent": (
                value / prediction * 100
                if prediction > 0
                else None
            ),
            "importance_percent": (
                abs(value) / total_abs * 100
                if total_abs > 0
                else 0
            ),
            "direction": (
                "increase"
                if value > 0
                else "decrease"
                if value < 0
                else "neutral"
            )
        })

    features.sort(
        key=lambda item: abs(
            item["contribution_vnd"]
        ),
        reverse=True
    )

    return {
        "model": "Stacking Ensemble",
        "method": "Weighted TreeSHAP",
        "room_id": (
            int(df.iloc[0]["id"])
            if "id" in df.columns
            else None
        ),
        "predicted_price": prediction,
        "base_value": baseline,
        "base_percent": (
            baseline / prediction * 100
            if prediction > 0
            else None
        ),
        "total_contribution": float(
            contributions.sum()
        ),
        "additivity_error": float(
            result["additivity_errors"][0]
        ),
        "features": features
    }


def build_shap_summary(bundle, df):

    result = explain_stacking(
        bundle,
        df
    )

    contributions = result[
        "contributions"
    ]

    importance = (
        contributions.abs().mean()
    )

    total = float(importance.sum())

    summary = []

    for feature in importance.index:

        value = float(importance[feature])

        summary.append({
            "feature": feature,
            "label": FEATURE_LABELS.get(
                feature,
                feature
            ),
            "mean_abs_shap_vnd": value,
            "mean_shap_vnd": float(
                contributions[feature].mean()
            ),
            "importance_percent": (
                value / total * 100
                if total > 0
                else 0
            )
        })

    summary.sort(
        key=lambda item: item[
            "mean_abs_shap_vnd"
        ],
        reverse=True
    )

    points = []

    for index in range(len(df)):

        for feature in bundle["features"]:

            raw_value = df.iloc[index][feature]

            if pd.isna(raw_value):

                raw_value = None

            elif isinstance(
                raw_value,
                np.generic
            ):

                raw_value = raw_value.item()

            points.append({
                "room_id": int(
                    df.iloc[index]["id"]
                ),
                "feature": feature,
                "feature_value": raw_value,
                "shap_vnd": float(
                    contributions.iloc[index][feature]
                )
            })

    return {
        "model": "Stacking Ensemble",
        "total_rooms": len(df),
        "total_features": len(
            bundle["features"]
        ),
        "max_additivity_error": float(
            result["additivity_errors"].max()
        ),
        "importance": summary,
        "points": points
    }


def run_test():

    print("=" * 65)

    print("TREESHAP - STACKING ENSEMBLE")

    print("TRONHANH123")

    print("=" * 65)

    bundle = load_bundle()

    df = prepare_data(
        load_training_data()
    )

    if df.empty:

        raise RuntimeError(
            "No approved rooms found"
        )

    room = df.iloc[[0]]

    explanation = explain_room(
        bundle,
        room
    )

    print("\n===== ROOM EXPLANATION =====")

    print(
        "Room ID:",
        explanation["room_id"]
    )

    print(
        "Actual price:",
        float(room.iloc[0]["price"])
    )

    print(
        "Predicted price:",
        round(
            explanation["predicted_price"],
            2
        )
    )

    print(
        "Base value:",
        round(
            explanation["base_value"],
            2
        )
    )

    print(
        "Total contribution:",
        round(
            explanation["total_contribution"],
            2
        )
    )

    print(
        "Additivity error:",
        explanation["additivity_error"]
    )

    table = pd.DataFrame(
        explanation["features"]
    )

    print(
        table[
            [
                "feature",
                "contribution_vnd",
                "contribution_percent",
                "importance_percent"
            ]
        ].round(4).to_string(index=False)
    )

    summary = build_shap_summary(
        bundle,
        df
    )

    print("\n===== SHAP SUMMARY =====")

    print(
        "Total rooms:",
        summary["total_rooms"]
    )

    print(
        "Total features:",
        summary["total_features"]
    )

    print(
        "Max additivity error:",
        summary["max_additivity_error"]
    )

    print(
        pd.DataFrame(
            summary["importance"]
        ).round(4).to_string(index=False)
    )

    print(
        "\nSummary points:",
        len(summary["points"])
    )

    print("Output type: JSON-compatible data")

    print("PNG files created: 0")

    print("\n===== BUOC 107 COMPLETED =====")


if __name__ == "__main__":

    run_test()
