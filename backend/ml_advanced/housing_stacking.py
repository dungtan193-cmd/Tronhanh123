from pathlib import Path
import json
import time

import numpy as np
import pandas as pd
import joblib

from sklearn.model_selection import KFold
from sklearn.linear_model import RidgeCV

from backend.ml_advanced.housing_pipeline import (
    load_dataset,
    FEATURES
)

from backend.ml_advanced.housing_anomaly import (
    filter_training_data
)

from backend.ml_advanced.housing_base_models import (
    build_models,
    predict_model,
    calculate_metrics
)

ROOT = Path(__file__).resolve().parents[2]
OUTPUT = ROOT / "data/housing/models"

OUTPUT.mkdir(parents=True, exist_ok=True)

MODEL_NAMES = [
    "XGBoost",
    "LightGBM",
    "CatBoost"
]

VARIANTS = [
    "unfiltered",
    "isolation_filtered"
]

ALPHAS = [
    0.001,
    0.01,
    0.1,
    1.0,
    10.0,
    100.0
]

SCALE = 1e6
RANDOM_STATE = 42
N_SPLITS = 5


def fit_variant_models(train, variant):

    models = build_models()

    for name, model in models.items():

        model.fit(
            train[FEATURES],
            train["price"] / SCALE
        )

    return models


def create_oof(train):

    train = train.reset_index(drop=True)

    kfold = KFold(
        n_splits=N_SPLITS,
        shuffle=True,
        random_state=RANDOM_STATE
    )

    predictions = {
        variant: np.full(
            (len(train), len(MODEL_NAMES)),
            np.nan
        )
        for variant in VARIANTS
    }

    for fold, (tr_idx, va_idx) in enumerate(
        kfold.split(train),
        1
    ):

        fold_train = train.iloc[tr_idx].copy()
        fold_val = train.iloc[va_idx].copy()

        clean_train, _ = filter_training_data(
            fold_train
        )

        for variant in VARIANTS:

            fit_data = (
                clean_train
                if variant == "isolation_filtered"
                else fold_train
            )

            models = fit_variant_models(
                fit_data,
                variant
            )

            for j, name in enumerate(MODEL_NAMES):

                predictions[variant][va_idx, j] = (
                    predict_model(
                        models[name],
                        fold_val
                    )
                )

        print(
            "  Inner fold", fold,
            "| Train:", len(fold_train),
            "| Clean:", len(clean_train),
            "| Validation:", len(fold_val),
            flush=True
        )

    selected_variants = {}

    selected_oof = np.zeros(
        (len(train), len(MODEL_NAMES))
    )

    for j, name in enumerate(MODEL_NAMES):

        scores = {}

        for variant in VARIANTS:

            pred = predictions[variant][:, j]

            assert np.isfinite(pred).all()

            scores[variant] = calculate_metrics(
                train["price"],
                pred
            )["MAE"]

        selected = min(
            scores,
            key=scores.get
        )

        selected_variants[name] = selected

        selected_oof[:, j] = (
            predictions[selected][:, j]
        )

    return selected_oof, selected_variants


def fit_stacking(train):

    train = train.reset_index(drop=True)

    oof, selected_variants = create_oof(
        train
    )

    meta_model = RidgeCV(
        alphas=ALPHAS
    )

    meta_model.fit(
        oof / SCALE,
        train["price"].to_numpy() / SCALE
    )

    clean_train, _ = filter_training_data(
        train
    )

    final_models = build_models()

    training_counts = {}

    for name, model in final_models.items():

        variant = selected_variants[name]

        fit_data = (
            clean_train
            if variant == "isolation_filtered"
            else train
        )

        model.fit(
            fit_data[FEATURES],
            fit_data["price"] / SCALE
        )

        training_counts[name] = int(
            len(fit_data)
        )

    return {
        "dataset": "HOUSING_1000_V1",
        "base_models": final_models,
        "meta_model": meta_model,
        "model_names": MODEL_NAMES,
        "features": FEATURES,
        "selected_variants": selected_variants,
        "training_counts": training_counts,
        "scale": SCALE,
        "training_samples": len(train),
        "clean_training_samples": len(clean_train)
    }


def predict_stacking(bundle, df):

    base_predictions = np.column_stack([
        predict_model(
            bundle["base_models"][name],
            df
        )
        for name in bundle["model_names"]
    ])

    final_prediction = (
        bundle["meta_model"].predict(
            base_predictions / bundle["scale"]
        ) * bundle["scale"]
    )

    final_prediction = np.maximum(
        final_prediction,
        0
    )

    return final_prediction, base_predictions


def run_training():

    start = time.time()

    df = load_dataset()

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

    print("=" * 65)
    print("STACKING ENSEMBLE - NESTED CROSS VALIDATION")
    print("=" * 65)

    outer_kfold = KFold(
        n_splits=N_SPLITS,
        shuffle=True,
        random_state=RANDOM_STATE
    )

    oof_results = train[
        [
            "room_id",
            "source_id",
            "district",
            "price"
        ]
    ].copy()

    oof_results["fold"] = 0

    oof_results["Stacking"] = np.nan

    for name in MODEL_NAMES:

        oof_results[name] = np.nan

    fold_results = []

    for fold, (tr_idx, va_idx) in enumerate(
        outer_kfold.split(train),
        1
    ):

        outer_train = train.iloc[
            tr_idx
        ].copy()

        outer_val = train.iloc[
            va_idx
        ].copy()

        print("=" * 65)

        print(
            "OUTER FOLD", fold,
            "| Train:", len(outer_train),
            "| Validation:", len(outer_val),
            flush=True
        )

        bundle = fit_stacking(
            outer_train
        )

        prediction, base_predictions = (
            predict_stacking(
                bundle,
                outer_val
            )
        )

        oof_results.loc[
            va_idx,
            "fold"
        ] = fold

        oof_results.loc[
            va_idx,
            "Stacking"
        ] = prediction

        for j, name in enumerate(MODEL_NAMES):

            oof_results.loc[
                va_idx,
                name
            ] = base_predictions[:, j]

        metrics = calculate_metrics(
            outer_val["price"],
            prediction
        )

        fold_results.append({
            "model": "Stacking",
            "fold": fold,
            "training_samples": len(outer_train),
            "validation_samples": len(outer_val),
            "alpha": float(
                bundle["meta_model"].alpha_
            ),
            **metrics
        })

        print(
            "Stacking",
            "| MAE:", round(metrics["MAE"]),
            "| RMSE:", round(metrics["RMSE"]),
            "| R2:", round(metrics["R2"], 4),
            flush=True
        )

    assert oof_results[
        "Stacking"
    ].notna().all()

    cv_metrics = calculate_metrics(
        oof_results["price"],
        oof_results["Stacking"]
    )

    print("=" * 65)
    print("FINAL STACKING TRAINING - 800 SAMPLES")
    print("=" * 65)

    final_bundle = fit_stacking(
        train
    )

    test_pred, base_test_pred = (
        predict_stacking(
            final_bundle,
            test
        )
    )

    test_metrics = calculate_metrics(
        test["price"],
        test_pred
    )

    test_results = test[
        [
            "room_id",
            "source_id",
            "district",
            "price"
        ]
    ].copy()

    test_results["Stacking"] = test_pred

    for j, name in enumerate(MODEL_NAMES):

        test_results[name] = (
            base_test_pred[:, j]
        )

    meta_model = final_bundle[
        "meta_model"
    ]

    weights = pd.DataFrame({
        "model": MODEL_NAMES,
        "weight": meta_model.coef_
    })

    weights["variant"] = [
        final_bundle["selected_variants"][name]
        for name in MODEL_NAMES
    ]

    weights["training_samples"] = [
        final_bundle["training_counts"][name]
        for name in MODEL_NAMES
    ]

    comparison = []

    for name in MODEL_NAMES + ["Stacking"]:

        comparison.append({
            "model": name,
            "evaluation": "NESTED_CV_OOF",
            "samples": len(train),
            **calculate_metrics(
                oof_results["price"],
                oof_results[name]
            )
        })

        comparison.append({
            "model": name,
            "evaluation": "HOLDOUT_TEST",
            "samples": len(test),
            **calculate_metrics(
                test_results["price"],
                test_results[name]
            )
        })

    comparison_df = pd.DataFrame(
        comparison
    )

    joblib.dump(
        final_bundle,
        OUTPUT / "housing_stacking.joblib"
    )

    oof_results.to_csv(
        OUTPUT / "stacking_oof_predictions.csv",
        index=False,
        encoding="utf-8-sig"
    )

    test_results.to_csv(
        OUTPUT / "stacking_test_predictions.csv",
        index=False,
        encoding="utf-8-sig"
    )

    pd.DataFrame(fold_results).to_csv(
        OUTPUT / "stacking_fold_metrics.csv",
        index=False,
        encoding="utf-8-sig"
    )

    weights.to_csv(
        OUTPUT / "stacking_weights.csv",
        index=False,
        encoding="utf-8-sig"
    )

    comparison_df.to_csv(
        OUTPUT / "stacking_comparison.csv",
        index=False,
        encoding="utf-8-sig"
    )

    cv_table = comparison_df[
        comparison_df["evaluation"]
        == "NESTED_CV_OOF"
    ].sort_values("MAE")

    test_table = comparison_df[
        comparison_df["evaluation"]
        == "HOLDOUT_TEST"
    ].sort_values("MAE")

    summary = {
        "dataset": "HOUSING_1000_V1",
        "model": "Stacking Ensemble",
        "meta_learner": "RidgeCV",
        "base_models": MODEL_NAMES,
        "features": FEATURES,
        "train_samples": len(train),
        "test_samples": len(test),
        "outer_folds": N_SPLITS,
        "inner_folds": N_SPLITS,
        "selected_variants": (
            final_bundle["selected_variants"]
        ),
        "alpha": float(meta_model.alpha_),
        "intercept_vnd": float(
            meta_model.intercept_ * SCALE
        ),
        "weights": {
            name: float(weight)
            for name, weight in zip(
                MODEL_NAMES,
                meta_model.coef_
            )
        },
        "cv_metrics": cv_metrics,
        "test_metrics": test_metrics,
        "best_model_by_cv": str(
            cv_table.iloc[0]["model"]
        ),
        "training_seconds": round(
            time.time() - start,
            2
        ),
        "price_source": "estimated_from_sale"
    }

    (OUTPUT / "stacking_summary.json").write_text(
        json.dumps(
            summary,
            ensure_ascii=False,
            indent=2
        ),
        encoding="utf-8"
    )

    print("=" * 65)
    print("BUOC 122.1 HOAN THANH")
    print("=" * 65)

    print("RIDGE CV ALPHA:", meta_model.alpha_)

    print(
        "INTERCEPT VND:",
        round(meta_model.intercept_ * SCALE, 2)
    )

    print("=" * 65)
    print("STACKING WEIGHTS")
    print("=" * 65)

    print(
        weights.round(6).to_string(
            index=False
        )
    )

    print("=" * 65)
    print("NESTED CROSS VALIDATION")
    print("=" * 65)

    print(
        cv_table[
            ["model", "MAE", "RMSE", "R2"]
        ].round(4).to_string(index=False)
    )

    print("=" * 65)
    print("HOLDOUT TEST - 200 SAMPLES")
    print("=" * 65)

    print(
        test_table[
            ["model", "MAE", "RMSE", "R2"]
        ].round(4).to_string(index=False)
    )

    print("=" * 65)

    print(
        "Best model by CV:",
        summary["best_model_by_cv"]
    )

    print(
        "Training seconds:",
        summary["training_seconds"]
    )

    print("MODEL SAVED:", OUTPUT)

    print("=" * 65)


if __name__ == "__main__":

    run_training()
