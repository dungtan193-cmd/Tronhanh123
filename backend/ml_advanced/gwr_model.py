from pathlib import Path
from datetime import datetime, timezone

import joblib
import numpy as np
import pandas as pd

from pyproj import Transformer

from mgwr.gwr import GWR
from mgwr.sel_bw import Sel_BW

from sklearn.model_selection import KFold
from sklearn.preprocessing import StandardScaler
from sklearn.impute import SimpleImputer

from backend.ml_advanced.data_pipeline import (
    load_training_data
)

from backend.ml_advanced.stacking_model import (
    prepare_data
)

from backend.ml_advanced.train_base_models import (
    filter_training_data,
    calculate_metrics
)

ROOT = Path(__file__).resolve().parents[2]

OUTPUT = ROOT / "data" / "ml_advanced"

OUTPUT.mkdir(parents=True, exist_ok=True)

GWR_FEATURES = [
    "area",
    "center_distance_m",
    "nearest_university_m",
    "nearest_metro_m",
    "total_pois_1km"
]

SCALE = 1000000.0

TRANSFORMER = Transformer.from_crs(
    "EPSG:4326",
    "EPSG:32648",
    always_xy=True
)


def get_coordinates(df):

    x, y = TRANSFORMER.transform(
        df["longitude"].to_numpy(),
        df["latitude"].to_numpy()
    )

    return np.column_stack([x, y])


def fit_gwr(df):

    train = filter_training_data(df)

    coords = get_coordinates(train)

    imputer = SimpleImputer(
        strategy="median"
    )

    scaler = StandardScaler()

    X = imputer.fit_transform(
        train[GWR_FEATURES]
    )

    X = scaler.fit_transform(X)

    y = (
        train["price"].to_numpy()
        .reshape(-1, 1) / SCALE
    )

    design = np.column_stack([
        np.ones(len(X)),
        X
    ])

    if np.linalg.matrix_rank(design) < design.shape[1]:

        raise RuntimeError(
            "GWR features are collinear"
        )

    min_bw = max(
        len(GWR_FEATURES) + 5,
        int(np.ceil(len(train) * 0.65))
    )

    max_bw = len(train)

    if min_bw >= max_bw:

        raise RuntimeError(
            "Insufficient training data for GWR"
        )

    selector = Sel_BW(
        coords,
        y,
        X,
        kernel="bisquare",
        fixed=False,
        constant=True,
        n_jobs=1
    )

    bandwidth = selector.search(
        search_method="interval",
        criterion="AICc",
        bw_min=min_bw,
        bw_max=max_bw,
        interval=1
    )

    bandwidth = int(bandwidth)

    model = GWR(
        coords,
        y,
        X,
        bw=bandwidth,
        kernel="bisquare",
        fixed=False,
        constant=True,
        n_jobs=1
    )

    fitted = model.fit()

    return {
        "coords": coords,
        "X": X,
        "y": y,
        "imputer": imputer,
        "scaler": scaler,
        "features": GWR_FEATURES,
        "bandwidth": bandwidth,
        "scale": SCALE,
        "training_rooms": len(train),
        "training_room_ids": train["id"].tolist(),
        "local_params": fitted.params,
        "residuals": fitted.resid_response,
        "residual_scale": float(fitted.scale),
        "train_r2": float(fitted.R2),
        "aicc": float(fitted.aicc)
    }


def predict_gwr(bundle, df):

    coords = get_coordinates(df)

    X = bundle["imputer"].transform(
        df[bundle["features"]]
    )

    X = bundle["scaler"].transform(X)

    model = GWR(
        bundle["coords"],
        bundle["y"],
        bundle["X"],
        bw=bundle["bandwidth"],
        kernel="bisquare",
        fixed=False,
        constant=True,
        n_jobs=1
    )

    result = model.predict(
        coords,
        X,
        exog_scale=bundle["residual_scale"],
        exog_resid=bundle["residuals"]
    )

    return (
        np.asarray(result.predictions)
        .reshape(-1)
        * bundle["scale"]
    )


def run_training():

    df = prepare_data(
        load_training_data()
    )

    if len(df) < 25:

        raise RuntimeError(
            "At least 25 rooms required"
        )

    cv = KFold(
        n_splits=5,
        shuffle=True,
        random_state=42
    )

    oof = np.full(
        len(df),
        np.nan
    )

    folds = []

    print("=" * 65)
    print("GEOGRAPHICALLY WEIGHTED REGRESSION")
    print("TRONHANH123")
    print("=" * 65)

    for fold, (train_idx, test_idx) in enumerate(
        cv.split(df),
        start=1
    ):

        train = df.iloc[train_idx].copy()

        test = df.iloc[test_idx].copy()

        bundle = fit_gwr(train)

        pred = predict_gwr(
            bundle,
            test
        )

        if not np.isfinite(pred).all():

            raise RuntimeError(
                f"Invalid GWR predictions in fold {fold}"
            )

        oof[test_idx] = pred

        metrics = calculate_metrics(
            test["price"],
            pred
        )

        folds.append({
            "fold": fold,
            "model": "GWR",
            "train_count": len(train),
            "filtered_train_count": (
                bundle["training_rooms"]
            ),
            "test_count": len(test),
            "bandwidth": bundle["bandwidth"],
            **metrics
        })

        print(f"\n===== FOLD {fold} / 5 =====")

        print("Training:", len(train))

        print(
            "Filtered training:",
            bundle["training_rooms"]
        )

        print("Testing:", len(test))

        print(
            "Bandwidth:",
            bundle["bandwidth"]
        )

        print(
            "MAE:",
            round(metrics["MAE"], 2)
        )

        print(
            "RMSE:",
            round(metrics["RMSE"], 2)
        )

        print(
            "R2:",
            round(metrics["R2"], 4)
        )

    if not np.isfinite(oof).all():

        raise RuntimeError(
            "Missing GWR OOF predictions"
        )

    metrics = calculate_metrics(
        df["price"],
        oof
    )

    metrics_df = pd.DataFrame([
        {
            "model": "GWR",
            **metrics
        }
    ])

    result = df[
        [
            "id",
            "district",
            "price",
            "area",
            "latitude",
            "longitude",
            "is_generated"
        ]
    ].copy()

    result["predicted_price"] = oof

    result["absolute_error"] = np.abs(
        result["price"] - oof
    )

    print("\n===== FINAL TRAINING =====")

    final_bundle = fit_gwr(df)

    final_bundle["trained_at"] = (
        datetime.now(timezone.utc).isoformat()
    )

    params = np.asarray(
        final_bundle["local_params"]
    )

    scaler = final_bundle["scaler"]

    # Convert standardized coefficients
    # back to original units and VND.

    raw_coefs = (
        params[:, 1:] * SCALE
        / scaler.scale_
    )

    raw_intercepts = (
        params[:, 0] * SCALE
        - raw_coefs @ scaler.mean_
    )

    coefficients = pd.DataFrame(
        raw_coefs,
        columns=[
            "beta_" + feature
            for feature in GWR_FEATURES
        ]
    )

    coefficients.insert(
        0,
        "intercept_vnd",
        raw_intercepts
    )

    coefficients.insert(
        0,
        "room_id",
        final_bundle["training_room_ids"]
    )

    locations = df[
        ["id", "latitude", "longitude"]
    ].rename(
        columns={"id": "room_id"}
    )

    coefficients = coefficients.merge(
        locations,
        on="room_id",
        how="left",
        validate="one_to_one"
    )

    joblib.dump(
        final_bundle,
        OUTPUT / "gwr_model.joblib"
    )

    pd.DataFrame(folds).to_csv(
        OUTPUT / "gwr_fold_metrics.csv",
        index=False,
        encoding="utf-8-sig"
    )

    metrics_df.to_csv(
        OUTPUT / "gwr_metrics.csv",
        index=False,
        encoding="utf-8-sig"
    )

    result.to_csv(
        OUTPUT / "gwr_oof_predictions.csv",
        index=False,
        encoding="utf-8-sig"
    )

    coefficients.to_csv(
        OUTPUT / "gwr_local_coefficients.csv",
        index=False,
        encoding="utf-8-sig"
    )

    comparison_file = (
        OUTPUT / "model_comparison.csv"
    )

    if comparison_file.exists():

        old = pd.read_csv(
            comparison_file
        )

        old = old[
            old["model"] != "GWR"
        ]

        comparison = pd.concat(
            [old, metrics_df],
            ignore_index=True
        )

    else:

        comparison = metrics_df

    comparison = comparison.sort_values(
        "MAE"
    )

    comparison.to_csv(
        comparison_file,
        index=False,
        encoding="utf-8-sig"
    )

    print("\n===== GWR PARAMETERS =====")

    print(
        "Final bandwidth:",
        final_bundle["bandwidth"]
    )

    print(
        "Training rooms:",
        final_bundle["training_rooms"]
    )

    print(
        "Training R2:",
        round(final_bundle["train_r2"], 4)
    )

    print(
        "AICc:",
        round(final_bundle["aicc"], 4)
    )

    print("\n===== MODEL COMPARISON =====")

    print(
        comparison.round(4)
        .to_string(index=False)
    )

    print(
        "\nBest model by MAE:",
        comparison.iloc[0]["model"]
    )

    print("\n===== LOCAL COEFFICIENTS =====")

    print(
        coefficients.head(5)
        .round(4)
        .to_string(index=False)
    )

    print("\n===== BUOC 105 COMPLETED =====")


if __name__ == "__main__":

    run_training()
