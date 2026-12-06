from pathlib import Path
import json

import numpy as np
import pandas as pd
import joblib
import shap

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from backend.ml_advanced.housing_pipeline import (
    load_dataset,
    FEATURES,
    NUMERIC_FEATURES,
    CATEGORICAL_FEATURES
)

from backend.ml_advanced.housing_stacking import (
    predict_stacking
)

ROOT = Path(__file__).resolve().parents[2]
MODELS = ROOT / "data/housing/models"
OUTPUT = ROOT / "data/housing/shap"

OUTPUT.mkdir(parents=True, exist_ok=True)

SCALE = 1e6

LABELS = {
    "area": "Diện tích",
    "floors": "Số tầng",
    "bedrooms": "Số phòng ngủ",
    "length": "Chiều dài",
    "width": "Chiều rộng",
    "district": "Quận/huyện",
    "ward": "Phường/xã",
    "house_type": "Loại hình nhà ở",
    "legal_status": "Giấy tờ pháp lý"
}

plt.rcParams["font.family"] = "DejaVu Sans"


def get_feature_groups(preprocessor):

    groups = list(NUMERIC_FEATURES)

    encoder = (
        preprocessor
        .named_transformers_["categorical"]
        .named_steps["encoder"]
    )

    for feature, categories in zip(
        CATEGORICAL_FEATURES,
        encoder.categories_
    ):

        groups.extend(
            [feature] * len(categories)
        )

    return groups


def explain_tree(pipeline, df):

    preprocessor = pipeline.named_steps[
        "preprocessor"
    ]

    model = pipeline.named_steps["model"]

    X = preprocessor.transform(
        df[FEATURES]
    )

    explainer = shap.TreeExplainer(model)

    values = np.asarray(
        explainer.shap_values(X),
        dtype=float
    )

    base_value = float(
        np.asarray(
            explainer.expected_value
        ).reshape(-1)[0]
    ) * SCALE

    groups = get_feature_groups(
        preprocessor
    )

    if len(groups) != values.shape[1]:

        raise RuntimeError(
            "SHAP feature dimension mismatch"
        )

    grouped = np.zeros(
        (len(df), len(FEATURES))
    )

    for j, feature in enumerate(FEATURES):

        indices = [
            i for i, name in enumerate(groups)
            if name == feature
        ]

        if indices:

            grouped[:, j] = (
                values[:, indices].sum(axis=1)
                * SCALE
            )

    raw_prediction = (
        pipeline.predict(df[FEATURES])
        * SCALE
    )

    reconstructed = (
        base_value + grouped.sum(axis=1)
    )

    np.testing.assert_allclose(
        reconstructed,
        raw_prediction,
        rtol=1e-4,
        atol=100
    )

    clipped_prediction = np.maximum(
        raw_prediction,
        0
    )

    adjustment = (
        clipped_prediction - raw_prediction
    )

    return {
        "base_value": base_value,
        "values": grouped,
        "prediction": clipped_prediction,
        "raw_prediction": raw_prediction,
        "adjustment": adjustment
    }


def explain_stacking(bundle, df):

    meta = bundle["meta_model"]

    values = np.zeros(
        (len(df), len(FEATURES))
    )

    base_value = float(
        meta.intercept_ * SCALE
    )

    base_adjustment = np.zeros(len(df))

    for name, weight in zip(
        bundle["model_names"],
        meta.coef_
    ):

        result = explain_tree(
            bundle["base_models"][name],
            df
        )

        values += (
            float(weight) * result["values"]
        )

        base_value += (
            float(weight) * result["base_value"]
        )

        base_adjustment += (
            float(weight) * result["adjustment"]
        )

    raw_prediction = (
        base_value
        + values.sum(axis=1)
        + base_adjustment
    )

    prediction, _ = predict_stacking(
        bundle,
        df
    )

    final_adjustment = (
        np.maximum(raw_prediction, 0)
        - raw_prediction
    )

    adjustment = (
        base_adjustment + final_adjustment
    )

    reconstructed = (
        base_value
        + values.sum(axis=1)
        + adjustment
    )

    np.testing.assert_allclose(
        reconstructed,
        prediction,
        rtol=1e-4,
        atol=100
    )

    return {
        "base_value": base_value,
        "values": values,
        "prediction": prediction,
        "adjustment": adjustment
    }


def export_importance(name, result):

    values = result["values"]

    importance = pd.DataFrame({
        "feature": FEATURES,
        "label": [
            LABELS[f] for f in FEATURES
        ],
        "mean_abs_shap": (
            np.abs(values).mean(axis=0)
        ),
        "mean_shap": values.mean(axis=0)
    })

    total = importance[
        "mean_abs_shap"
    ].sum()

    importance["importance_percent"] = (
        importance["mean_abs_shap"]
        / max(total, 1e-9) * 100
    )

    importance = importance.sort_values(
        "mean_abs_shap",
        ascending=False
    )

    importance.to_csv(
        OUTPUT / f"{name}_shap_importance.csv",
        index=False,
        encoding="utf-8-sig"
    )

    return importance


def save_plot(filename):

    plt.tight_layout()

    plt.savefig(
        OUTPUT / filename,
        dpi=160,
        bbox_inches="tight",
        facecolor="white"
    )

    plt.close("all")

    print("DA TAO:", filename, flush=True)


def create_plots(name, result, df):

    labels = [
        LABELS[f] for f in FEATURES
    ]

    values = result["values"] / SCALE

    explanation = shap.Explanation(
        values=values,
        base_values=np.full(
            len(df),
            result["base_value"] / SCALE
        ),
        feature_names=labels
    )

    shap.plots.bar(
        explanation,
        max_display=9,
        show=False
    )

    plt.xlabel(
        "Mean |SHAP| (triệu đồng)"
    )

    plt.title(
        f"{name.upper()} - SHAP Feature Importance"
    )

    save_plot(
        f"{name}_shap_importance.png"
    )

    shap.plots.beeswarm(
        explanation,
        max_display=9,
        show=False
    )

    plt.xlabel(
        "SHAP value (triệu đồng)"
    )

    plt.title(
        f"{name.upper()} - SHAP Summary"
    )

    save_plot(
        f"{name}_shap_summary.png"
    )

    # Chon mau test co gia gan trung vi nhat.

    index = int(
        np.argmin(
            np.abs(
                df["price"].to_numpy()
                - df["price"].median()
            )
        )
    )

    local_values = list(
        values[index]
    )

    local_labels = list(labels)

    adjustment = float(
        result["adjustment"][index]
    )

    if abs(adjustment) > 1e-6:

        local_values.append(
            adjustment / SCALE
        )

        local_labels.append(
            "Hiệu chỉnh giá không âm"
        )

    local = shap.Explanation(
        values=np.asarray(local_values),
        base_values=(
            result["base_value"] / SCALE
        ),
        feature_names=local_labels
    )

    shap.plots.waterfall(
        local,
        max_display=10,
        show=False
    )

    plt.title(
        f"{name.upper()} - Phòng "
        f"{df.iloc[index]['room_id']}"
    )

    save_plot(
        f"{name}_shap_waterfall.png"
    )


def export_local_explanations(
    name,
    result,
    df
):

    rows = []

    for i, row in enumerate(
        df.itertuples(index=False)
    ):

        values = result["values"][i]

        total_abs = float(
            np.abs(values).sum()
        )

        for feature, value in zip(
            FEATURES,
            values
        ):

            rows.append({
                "room_id": int(row.room_id),
                "model": name,
                "dataset_split": row.dataset_split,
                "feature": feature,
                "label": LABELS[feature],
                "feature_value": str(
                    getattr(row, feature)
                ),
                "shap_vnd": float(value),
                "contribution_percent": (
                    float(value)
                    / max(total_abs, 1e-9)
                    * 100
                ),
                "direction": (
                    "increase"
                    if value > 0
                    else "decrease"
                    if value < 0
                    else "neutral"
                ),
                "base_value": float(
                    result["base_value"]
                ),
                "prediction": float(
                    result["prediction"][i]
                ),
                "clipping_adjustment": float(
                    result["adjustment"][i]
                ),
                "actual_price": float(row.price)
            })

    output = pd.DataFrame(rows)

    output.to_csv(
        OUTPUT / f"{name}_shap_local.csv",
        index=False,
        encoding="utf-8-sig"
    )

    return output


def run():

    df = load_dataset().reset_index(
        drop=True
    )

    test = df[
        df["dataset_split"] == "test"
    ].copy().reset_index(drop=True)

    assert len(df) == 1000
    assert len(test) == 200

    base_bundle = joblib.load(
        MODELS / "housing_base_models.joblib"
    )

    stacking_bundle = joblib.load(
        MODELS / "housing_stacking.joblib"
    )

    print("=" * 65)
    print("TREE SHAP EXPLANATION")
    print("=" * 65)

    results = {

        "xgboost": explain_tree(
            base_bundle["models"]["XGBoost"],
            df
        ),

        "stacking": explain_stacking(
            stacking_bundle,
            df
        )
    }

    summary = {
        "dataset": "HOUSING_1000_V1",
        "method": "TreeSHAP",
        "total_samples": len(df),
        "summary_samples": len(test),
        "features": FEATURES,
        "models": {},
        "price_source": "estimated_from_sale"
    }

    test_mask = (
        df["dataset_split"] == "test"
    ).to_numpy()

    for name, result in results.items():

        test_result = {
            "base_value": result["base_value"],
            "values": result["values"][test_mask],
            "prediction": (
                result["prediction"][test_mask]
            ),
            "adjustment": (
                result["adjustment"][test_mask]
            )
        }

        importance = export_importance(
            name,
            test_result
        )

        create_plots(
            name,
            test_result,
            test
        )

        local = export_local_explanations(
            name,
            result,
            df
        )

        summary["models"][name] = {
            "base_value": float(
                result["base_value"]
            ),
            "local_explanations": len(local),
            "importance": importance.to_dict(
                orient="records"
            ),
            "charts": [
                f"{name}_shap_importance.png",
                f"{name}_shap_summary.png",
                f"{name}_shap_waterfall.png"
            ]
        }

        print("=" * 65)
        print(name.upper(), "SHAP IMPORTANCE")
        print("=" * 65)

        print(
            importance[
                [
                    "feature",
                    "mean_abs_shap",
                    "importance_percent"
                ]
            ].round(4).to_string(index=False)
        )

    (OUTPUT / "shap_summary.json").write_text(
        json.dumps(
            summary,
            ensure_ascii=False,
            indent=2
        ),
        encoding="utf-8"
    )

    print("=" * 65)
    print("BUOC 123.1 HOAN THANH")
    print("=" * 65)

    print("Explained samples:", len(df))
    print("Summary test samples:", len(test))
    print("Models: XGBoost, Stacking")
    print("Local explanations per model:", 1000 * 9)
    print("OUTPUT:", OUTPUT)
    print("=" * 65)


if __name__ == "__main__":

    run()
