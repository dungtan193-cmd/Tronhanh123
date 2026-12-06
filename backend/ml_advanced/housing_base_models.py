from pathlib import Path
import json
import time

import numpy as np
import pandas as pd
import joblib

from sklearn.compose import ColumnTransformer
from sklearn.preprocessing import OneHotEncoder
from sklearn.impute import SimpleImputer
from sklearn.pipeline import Pipeline
from sklearn.model_selection import KFold
from sklearn.metrics import (
    mean_absolute_error,
    mean_squared_error,
    r2_score
)

from xgboost import XGBRegressor
from lightgbm import LGBMRegressor
from catboost import CatBoostRegressor

from backend.ml_advanced.housing_pipeline import (
    load_dataset,
    NUMERIC_FEATURES,
    CATEGORICAL_FEATURES,
    FEATURES
)

from backend.ml_advanced.housing_anomaly import (
    filter_training_data
)

ROOT = Path(__file__).resolve().parents[2]
OUTPUT = ROOT / "data/housing/models"

OUTPUT.mkdir(parents=True, exist_ok=True)

RANDOM_STATE = 42
N_SPLITS = 5

MODEL_NAMES = [
    "XGBoost",
    "LightGBM",
    "CatBoost"
]


def build_preprocessor():

    numeric = Pipeline([
        (
            "imputer",
            SimpleImputer(
                strategy="median",
                keep_empty_features=True
            )
        )
    ])

    categorical = Pipeline([
        (
            "imputer",
            SimpleImputer(
                strategy="most_frequent"
            )
        ),
        (
            "encoder",
            OneHotEncoder(
                handle_unknown="ignore",
                sparse_output=False
            )
        )
    ])

    return ColumnTransformer([
        (
            "numeric",
            numeric,
            NUMERIC_FEATURES
        ),
        (
            "categorical",
            categorical,
            CATEGORICAL_FEATURES
        )
    ])


def build_models():

    estimators = {

        "XGBoost": XGBRegressor(
            n_estimators=300,
            max_depth=4,
            learning_rate=0.04,
            min_child_weight=3,
            subsample=0.85,
            colsample_bytree=0.85,
            reg_alpha=0.1,
            reg_lambda=2.0,
            objective="reg:squarederror",
            random_state=RANDOM_STATE,
            n_jobs=2,
            verbosity=0
        ),

        "LightGBM": LGBMRegressor(
            n_estimators=300,
            learning_rate=0.04,
            max_depth=5,
            num_leaves=15,
            min_child_samples=10,
            subsample=0.85,
            subsample_freq=1,
            colsample_bytree=0.85,
            reg_alpha=0.1,
            reg_lambda=2.0,
            random_state=RANDOM_STATE,
            n_jobs=2,
            verbosity=-1
        ),

        "CatBoost": CatBoostRegressor(
            iterations=300,
            depth=5,
            learning_rate=0.04,
            l2_leaf_reg=5,
            loss_function="RMSE",
            random_seed=RANDOM_STATE,
            thread_count=2,
            verbose=False,
            allow_writing_files=False
        )
    }

    return {
        name: Pipeline([
            (
                "preprocessor",
                build_preprocessor()
            ),
            (
                "model",
                estimator
            )
        ])
        for name, estimator in estimators.items()
    }


def calculate_metrics(y_true, y_pred):

    return {
        "MAE": float(
            mean_absolute_error(y_true, y_pred)
        ),
        "RMSE": float(
            np.sqrt(
                mean_squared_error(y_true, y_pred)
            )
        ),
        "R2": float(
            r2_score(y_true, y_pred)
        )
    }


def fit_models(train):

    models = build_models()

    for name, model in models.items():

        model.fit(
            train[FEATURES],
            train["price"] / 1e6
        )

    return models


def predict_model(model, df):

    prediction = model.predict(
        df[FEATURES]
    ) * 1e6

    return np.maximum(
        prediction,
        0
    )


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

    forbidden = {
        "price",
        "price_per_m2",
        "sale_price",
        "sale_price_per_m2",
        "rental_yield",
        "source_id",
        "room_id",
        "dataset_split"
    }

    assert not forbidden.intersection(FEATURES)

    kfold = KFold(
        n_splits=N_SPLITS,
        shuffle=True,
        random_state=RANDOM_STATE
    )

    variants = [
        "unfiltered",
        "isolation_filtered"
    ]

    fold_results = []
    comparison = []

    oof = train[
        [
            "room_id",
            "source_id",
            "district",
            "price"
        ]
    ].copy()

    oof["fold"] = 0

    test_predictions = test[
        [
            "room_id",
            "source_id",
            "district",
            "price"
        ]
    ].copy()

    for variant in variants:

        for name in MODEL_NAMES:

            oof[f"{name}_{variant}"] = np.nan

    print("=" * 65)
    print("TRAINING BASE MODELS")
    print("=" * 65)

    print("Train:", len(train))
    print("Test:", len(test))
    print("Features:", FEATURES)
    print("Cross Validation:", N_SPLITS)

    for fold, (train_idx, val_idx) in enumerate(
        kfold.split(train),
        1
    ):

        fold_train = train.iloc[
            train_idx
        ].copy()

        fold_val = train.iloc[
            val_idx
        ].copy()

        clean_train, _ = filter_training_data(
            fold_train
        )

        oof.loc[val_idx, "fold"] = fold

        print("=" * 65)

        print(
            "FOLD", fold,
            "| Train:", len(fold_train),
            "| Clean:", len(clean_train),
            "| Validation:", len(fold_val),
            flush=True
        )

        for variant in variants:

            fit_data = (
                clean_train
                if variant == "isolation_filtered"
                else fold_train
            )

            models = fit_models(fit_data)

            for name, model in models.items():

                prediction = predict_model(
                    model,
                    fold_val
                )

                column = f"{name}_{variant}"

                oof.loc[
                    val_idx,
                    column
                ] = prediction

                metrics = calculate_metrics(
                    fold_val["price"],
                    prediction
                )

                fold_results.append({
                    "model": name,
                    "variant": variant,
                    "fold": fold,
                    "training_samples": len(fit_data),
                    "validation_samples": len(fold_val),
                    "filtered_samples": (
                        len(fold_train) - len(fit_data)
                    ),
                    **metrics
                })

                print(
                    name,
                    "|", variant,
                    "| MAE:", round(metrics["MAE"]),
                    "| RMSE:", round(metrics["RMSE"]),
                    "| R2:", round(metrics["R2"], 4),
                    flush=True
                )

    for variant in variants:

        for name in MODEL_NAMES:

            column = f"{name}_{variant}"

            assert oof[column].notna().all()

            metrics = calculate_metrics(
                oof["price"],
                oof[column]
            )

            comparison.append({
                "model": name,
                "variant": variant,
                "evaluation": "CV_OOF",
                "samples": len(oof),
                **metrics
            })

    cv_table = pd.DataFrame(comparison)

    selected_variants = {}

    for name in MODEL_NAMES:

        candidates = cv_table[
            cv_table["model"] == name
        ].sort_values("MAE")

        selected_variants[name] = (
            candidates.iloc[0]["variant"]
        )

    print("=" * 65)
    print("SELECTED BY CROSS VALIDATION MAE")
    print(selected_variants)

    clean_full_train, anomaly_bundle = (
        filter_training_data(train)
    )

    final_models = {}

    for variant in variants:

        fit_data = (
            clean_full_train
            if variant == "isolation_filtered"
            else train
        )

        models = fit_models(fit_data)

        for name, model in models.items():

            column = f"{name}_{variant}"

            prediction = predict_model(
                model,
                test
            )

            test_predictions[column] = prediction

            metrics = calculate_metrics(
                test["price"],
                prediction
            )

            comparison.append({
                "model": name,
                "variant": variant,
                "evaluation": "HOLDOUT_TEST",
                "samples": len(test),
                **metrics
            })

            if selected_variants[name] == variant:

                final_models[name] = model

                joblib.dump(
                    model,
                    OUTPUT / f"housing_{name.lower()}.joblib"
                )

                oof[name] = oof[column]

                test_predictions[name] = prediction

    results = pd.DataFrame(comparison)

    results["selected_by_cv"] = results.apply(
        lambda row: (
            selected_variants[row["model"]]
            == row["variant"]
        ),
        axis=1
    )

    selected_results = results[
        results["selected_by_cv"]
    ].copy()

    cv_selected = selected_results[
        selected_results["evaluation"] == "CV_OOF"
    ].sort_values("MAE")

    test_selected = selected_results[
        selected_results["evaluation"] == "HOLDOUT_TEST"
    ].sort_values("MAE")

    bundle = {
        "dataset": "HOUSING_1000_V1",
        "models": final_models,
        "features": FEATURES,
        "model_names": MODEL_NAMES,
        "selected_variants": selected_variants,
        "prediction_scale": 1e6,
        "train_samples": len(train),
        "clean_train_samples": len(clean_full_train),
        "test_samples": len(test),
        "random_state": RANDOM_STATE,
        "n_splits": N_SPLITS
    }

    joblib.dump(
        bundle,
        OUTPUT / "housing_base_models.joblib"
    )

    pd.DataFrame(fold_results).to_csv(
        OUTPUT / "base_models_fold_metrics.csv",
        index=False,
        encoding="utf-8-sig"
    )

    results.to_csv(
        OUTPUT / "base_models_comparison.csv",
        index=False,
        encoding="utf-8-sig"
    )

    selected_results.to_csv(
        OUTPUT / "base_models_selected_metrics.csv",
        index=False,
        encoding="utf-8-sig"
    )

    oof.to_csv(
        OUTPUT / "base_models_oof_predictions.csv",
        index=False,
        encoding="utf-8-sig"
    )

    test_predictions.to_csv(
        OUTPUT / "base_models_test_predictions.csv",
        index=False,
        encoding="utf-8-sig"
    )

    summary = {
        "dataset": "HOUSING_1000_V1",
        "train_samples": int(len(train)),
        "test_samples": int(len(test)),
        "clean_train_samples": int(len(clean_full_train)),
        "filtered_train_samples": int(
            len(train) - len(clean_full_train)
        ),
        "n_splits": N_SPLITS,
        "features": FEATURES,
        "selected_variants": selected_variants,
        "best_model_by_cv": str(
            cv_selected.iloc[0]["model"]
        ),
        "training_seconds": round(
            time.time() - start,
            2
        ),
        "cv_results": cv_selected.to_dict(
            orient="records"
        ),
        "test_results": test_selected.to_dict(
            orient="records"
        )
    }

    (OUTPUT / "base_models_summary.json").write_text(
        json.dumps(
            summary,
            ensure_ascii=False,
            indent=2
        ),
        encoding="utf-8"
    )

    print("=" * 65)
    print("BUOC 121.2 HOAN THANH")
    print("=" * 65)

    print("Train:", len(train))
    print("Clean Train:", len(clean_full_train))
    print("Test:", len(test))

    print("=" * 65)
    print("CROSS VALIDATION - SELECTED MODELS")
    print("=" * 65)

    print(
        cv_selected[
            ["model", "variant", "MAE", "RMSE", "R2"]
        ].round(4).to_string(index=False)
    )

    print("=" * 65)
    print("HOLDOUT TEST - 200 SAMPLES")
    print("=" * 65)

    print(
        test_selected[
            ["model", "variant", "MAE", "RMSE", "R2"]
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
