from pathlib import Path
from datetime import datetime, timezone

import joblib
import numpy as np
import pandas as pd

from sklearn.model_selection import KFold
from sklearn.linear_model import RidgeCV

from backend.ml_advanced.data_pipeline import (
    load_training_data,
    FEATURES
)

from backend.ml_advanced.preprocessing import (
    clean_data
)

from backend.ml_advanced.base_models import (
    build_model_pipelines
)

from backend.ml_advanced.train_base_models import (
    filter_training_data,
    calculate_metrics
)

ROOT = Path(__file__).resolve().parents[2]

OUTPUT = ROOT / "data" / "ml_advanced"

OUTPUT.mkdir(parents=True, exist_ok=True)

MODEL_NAMES = [
    "XGBoost",
    "LightGBM",
    "CatBoost"
]


def prepare_data(df):

    df = clean_data(df)

    df["district"] = (
        df["district"]
        .str.replace(
            r"\s*,\s*h\u00e0 n\u1ed9i$",
            "",
            regex=True
        )
        .str.strip()
    )

    return df.reset_index(drop=True)


def fit_stacking(df):

    df = df.reset_index(drop=True)

    inner_cv = KFold(
        n_splits=5,
        shuffle=True,
        random_state=42
    )

    meta_X = np.full(
        (len(df), len(MODEL_NAMES)),
        np.nan
    )

    meta_valid = np.zeros(
        len(df),
        dtype=bool
    )

    for train_idx, valid_idx in inner_cv.split(df):

        train = df.iloc[train_idx].copy()

        valid = df.iloc[valid_idx].copy()

        filtered = filter_training_data(train)

        models = build_model_pipelines()

        for j, name in enumerate(MODEL_NAMES):

            model = models[name]

            model.fit(
                filtered[FEATURES],
                filtered["price"]
            )

            meta_X[valid_idx, j] = model.predict(
                valid[FEATURES]
            )

        meta_valid[valid_idx] = True

    if not meta_valid.all():
        raise RuntimeError("Missing meta predictions")

    if not np.isfinite(meta_X).all():
        raise RuntimeError("Invalid meta predictions")

    final_train = filter_training_data(df)

    # Select clean rows for the meta learner.
    clean_ids = set(final_train["id"])

    meta_mask = df["id"].isin(
        clean_ids
    ).to_numpy()

    if meta_mask.sum() < 10:
        raise RuntimeError("Insufficient meta training data")

    # Scale predictions to million VND.
    scale = 1000000.0

    meta_model = RidgeCV(
        alphas=[
            0.01,
            0.1,
            1.0,
            10.0,
            100.0
        ]
    )

    meta_model.fit(
        meta_X[meta_mask] / scale,
        df.loc[meta_mask, "price"] / scale
    )

    final_models = build_model_pipelines()

    for name in MODEL_NAMES:

        final_models[name].fit(
            final_train[FEATURES],
            final_train["price"]
        )

    return {
        "model_names": MODEL_NAMES,
        "base_models": final_models,
        "meta_model": meta_model,
        "scale": scale,
        "features": FEATURES,
        "total_rooms": len(df),
        "training_rooms": len(final_train),
        "training_room_ids": (
            final_train["id"].tolist()
        )
    }


def predict_stacking(bundle, X):

    predictions = []

    for name in bundle["model_names"]:

        model = bundle["base_models"][name]

        pred = model.predict(
            X[bundle["features"]]
        )

        predictions.append(pred)

    meta_X = np.column_stack(
        predictions
    )

    scale = bundle["scale"]

    final_prediction = (
        bundle["meta_model"].predict(
            meta_X / scale
        ) * scale
    )

    return final_prediction


def run_training():

    df = prepare_data(
        load_training_data()
    )

    if len(df) < 25:

        raise RuntimeError(
            "At least 25 eligible rooms required"
        )

    outer_cv = KFold(
        n_splits=5,
        shuffle=True,
        random_state=42
    )

    oof = np.full(
        len(df),
        np.nan
    )

    fold_results = []

    print("=" * 65)
    print("STACKING ENSEMBLE - TRONHANH123")
    print("=" * 65)

    for fold, (train_idx, test_idx) in enumerate(
        outer_cv.split(df),
        start=1
    ):

        train = df.iloc[train_idx].copy()

        test = df.iloc[test_idx].copy()

        bundle = fit_stacking(train)

        pred = predict_stacking(
            bundle,
            test[FEATURES]
        )

        oof[test_idx] = pred

        metrics = calculate_metrics(
            test["price"],
            pred
        )

        fold_results.append({
            "fold": fold,
            "model": "Stacking Ensemble",
            "train_count": len(train),
            "filtered_train_count": (
                bundle["training_rooms"]
            ),
            "test_count": len(test),
            **metrics
        })

        print(
            f"\n===== FOLD {fold} / 5 ====="
        )

        print("Training:", len(train))

        print(
            "Filtered training:",
            bundle["training_rooms"]
        )

        print("Testing:", len(test))

        print("MAE:", round(metrics["MAE"], 2))

        print("RMSE:", round(metrics["RMSE"], 2))

        print("R2:", round(metrics["R2"], 4))

    if not np.isfinite(oof).all():

        raise RuntimeError(
            "Missing outer OOF predictions"
        )

    metrics = calculate_metrics(
        df["price"],
        oof
    )

    metrics_df = pd.DataFrame([
        {
            "model": "Stacking Ensemble",
            **metrics
        }
    ])

    result = df[
        ["id", "district", "price", "area", "is_generated"]
    ].copy()

    result["predicted_price"] = oof

    result["absolute_error"] = np.abs(
        result["price"] - oof
    )

    result["percentage_error"] = (
        result["absolute_error"]
        / result["price"]
        * 100
    )

    pd.DataFrame(fold_results).to_csv(
        OUTPUT / "stacking_fold_metrics.csv",
        index=False,
        encoding="utf-8-sig"
    )

    metrics_df.to_csv(
        OUTPUT / "stacking_metrics.csv",
        index=False,
        encoding="utf-8-sig"
    )

    result.to_csv(
        OUTPUT / "stacking_oof_predictions.csv",
        index=False,
        encoding="utf-8-sig"
    )

    print("\n===== FINAL TRAINING =====")

    final_bundle = fit_stacking(df)

    final_bundle["trained_at"] = (
        datetime.now(timezone.utc).isoformat()
    )

    joblib.dump(
        final_bundle,
        OUTPUT / "stacking_model.joblib"
    )

    meta = final_bundle["meta_model"]

    weights = pd.DataFrame({
        "model": MODEL_NAMES,
        "weight": meta.coef_
    })

    weights.to_csv(
        OUTPUT / "stacking_weights.csv",
        index=False,
        encoding="utf-8-sig"
    )

    print("\n===== META LEARNER =====")

    print("Type: RidgeCV")

    print("Selected alpha:", meta.alpha_)

    print(
        "Intercept VND:",
        round(
            meta.intercept_
            * final_bundle["scale"],
            2
        )
    )

    print(
        weights.round(6).to_string(
            index=False
        )
    )

    base_metrics_file = (
        OUTPUT / "base_models_metrics.csv"
    )

    if base_metrics_file.exists():

        comparison = pd.concat(
            [
                pd.read_csv(base_metrics_file),
                metrics_df
            ],
            ignore_index=True
        )

    else:

        comparison = metrics_df

    comparison = comparison.sort_values(
        "MAE"
    )

    comparison.to_csv(
        OUTPUT / "model_comparison.csv",
        index=False,
        encoding="utf-8-sig"
    )

    print("\n===== MODEL COMPARISON =====")

    print(
        comparison.round(4).to_string(
            index=False
        )
    )

    print("\nTotal rooms:", len(df))

    print(
        "Final training rooms:",
        final_bundle["training_rooms"]
    )

    print(
        "Best model by MAE:",
        comparison.iloc[0]["model"]
    )

    print("\nModel saved:")

    print(
        OUTPUT / "stacking_model.joblib"
    )

    print("===== BUOC 104 COMPLETED =====")


if __name__ == "__main__":

    run_training()
