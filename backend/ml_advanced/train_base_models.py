from pathlib import Path

import joblib
import numpy as np
import pandas as pd

from sklearn.model_selection import KFold
from sklearn.metrics import (
    mean_absolute_error,
    mean_squared_error,
    r2_score
)

from backend.ml_advanced.data_pipeline import (
    load_training_data,
    FEATURES
)

from backend.ml_advanced.preprocessing import (
    clean_data
)

from backend.ml_advanced.anomaly_detection import (
    fit_anomaly_model,
    detect_anomalies
)

from backend.ml_advanced.base_models import (
    build_model_pipelines
)

ROOT = Path(__file__).resolve().parents[2]

OUTPUT = ROOT / "data" / "ml_advanced"

OUTPUT.mkdir(parents=True, exist_ok=True)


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


def filter_training_data(train):

    anomaly_model = fit_anomaly_model(train)

    result = detect_anomalies(
        train,
        anomaly_model,
        train
    )

    filtered = result[
        ~result["needs_review"]
    ].copy()

    if len(filtered) < 10:

        raise RuntimeError(
            "Insufficient rooms after filtering"
        )

    return filtered


def run_training():

    df = clean_data(
        load_training_data()
    )

    df["district"] = (
        df["district"]
        .str.replace(
            r"\s*,\s*h\u00e0 n\u1ed9i$",
            "",
            regex=True
        )
        .str.strip()
    )

    if len(df) < 25:

        raise RuntimeError(
            "At least 25 eligible rooms required"
        )

    kfold = KFold(
        n_splits=5,
        shuffle=True,
        random_state=42
    )

    model_names = [
        "XGBoost",
        "LightGBM",
        "CatBoost"
    ]

    predictions = {
        name: np.full(len(df), np.nan)
        for name in model_names
    }

    fold_results = []

    for fold, (train_idx, test_idx) in enumerate(
        kfold.split(df),
        start=1
    ):

        train = df.iloc[train_idx].copy()

        test = df.iloc[test_idx].copy()

        filtered_train = filter_training_data(
            train
        )

        X_train = filtered_train[FEATURES]
        y_train = filtered_train["price"]

        X_test = test[FEATURES]
        y_test = test["price"]

        models = build_model_pipelines()

        print(
            "\n===== FOLD",
            fold,
            "/ 5 ====="
        )

        print("Original training:", len(train))
        print("Filtered training:", len(filtered_train))
        print("Testing:", len(test))

        for name, model in models.items():

            model.fit(
                X_train,
                y_train
            )

            pred = model.predict(
                X_test
            )

            predictions[name][test_idx] = pred

            metrics = calculate_metrics(
                y_test,
                pred
            )

            fold_results.append({
                "fold": fold,
                "model": name,
                "train_count": len(train),
                "filtered_train_count": len(filtered_train),
                "test_count": len(test),
                **metrics
            })

            print(
                name,
                "| MAE:",
                round(metrics["MAE"], 2),
                "| RMSE:",
                round(metrics["RMSE"], 2),
                "| R2:",
                round(metrics["R2"], 4)
            )

    summary = []

    result_df = df[
        ["id", "district", "price", "area", "is_generated"]
    ].copy()

    for name in model_names:

        pred = predictions[name]

        if not np.isfinite(pred).all():
            raise RuntimeError(
                "Missing OOF predictions"
            )

        metrics = calculate_metrics(
            df["price"],
            pred
        )

        summary.append({
            "model": name,
            **metrics
        })

        result_df[
            f"{name}_prediction"
        ] = pred

        result_df[
            f"{name}_absolute_error"
        ] = np.abs(
            df["price"] - pred
        )

    metrics_df = pd.DataFrame(
        summary
    ).sort_values("MAE")

    pd.DataFrame(fold_results).to_csv(
        OUTPUT / "base_models_fold_metrics.csv",
        index=False,
        encoding="utf-8-sig"
    )

    metrics_df.to_csv(
        OUTPUT / "base_models_metrics.csv",
        index=False,
        encoding="utf-8-sig"
    )

    result_df.to_csv(
        OUTPUT / "base_models_oof_predictions.csv",
        index=False,
        encoding="utf-8-sig"
    )

    final_train = filter_training_data(df)

    final_models = build_model_pipelines()

    for name, model in final_models.items():

        model.fit(
            final_train[FEATURES],
            final_train["price"]
        )

        joblib.dump(
            model,
            OUTPUT / f"{name.lower()}_model.joblib"
        )

    print("\n===== FINAL RESULTS =====")

    print(
        metrics_df.round(4).to_string(
            index=False
        )
    )

    print("\nTotal rooms:", len(df))

    print(
        "Final filtered training:",
        len(final_train)
    )

    print("\nBest model by MAE:")

    print(
        metrics_df.iloc[0]["model"]
    )

    print("\n===== BUOC 103 COMPLETED =====")


if __name__ == "__main__":

    run_training()
