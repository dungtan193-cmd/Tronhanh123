from pathlib import Path
import json
import time

import numpy as np
import pandas as pd
import joblib

from pyproj import Transformer

from sklearn.impute import SimpleImputer
from sklearn.preprocessing import StandardScaler
from sklearn.linear_model import LinearRegression
from sklearn.model_selection import GroupKFold

from mgwr.gwr import GWR
from mgwr.sel_bw import Sel_BW

from backend.ml_advanced.housing_pipeline import (
    load_dataset,
    spatial_subset
)

from backend.ml_advanced.housing_base_models import (
    calculate_metrics,
    predict_model
)

from backend.ml_advanced.housing_stacking import (
    predict_stacking
)

ROOT = Path(__file__).resolve().parents[2]
OUTPUT = ROOT / "data/housing/models"

OUTPUT.mkdir(parents=True, exist_ok=True)

SCALE = 1e6

GWR_FEATURES = [
    "area",
    "center_distance_m",
    "nearest_university_m",
    "nearest_metro_m",
    "total_pois_1km"
]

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


def get_groups(df):

    return (
        df["latitude"].round(7).astype(str)
        + "_"
        + df["longitude"].round(7).astype(str)
    ).to_numpy()


def fit_gwr(train):

    train = train.reset_index(drop=True)

    coords = get_coordinates(train)

    imputer = SimpleImputer(
        strategy="median",
        keep_empty_features=True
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
            "GWR design matrix is rank deficient"
        )

    min_bw = max(
        len(GWR_FEATURES) + 10,
        int(np.ceil(len(train) * 0.60))
    )

    max_bw = len(train)

    if min_bw >= max_bw:

        raise RuntimeError(
            "Not enough training samples for GWR"
        )

    selector = Sel_BW(
        coords,
        y,
        X,
        kernel="bisquare",
        fixed=False,
        spherical=False,
        n_jobs=1
    )

    bandwidth = selector.search(
        search_method="interval",
        criterion="AICc",
        bw_min=min_bw,
        bw_max=max_bw,
        interval=1
    )

    model = GWR(
        coords,
        y,
        X,
        bw=bandwidth,
        kernel="bisquare",
        fixed=False,
        spherical=False,
        n_jobs=1
    )

    result = model.fit()

    ols = LinearRegression()

    ols.fit(
        X,
        y.ravel()
    )

    return {
        "coords": coords,
        "X": X,
        "y": y,
        "imputer": imputer,
        "scaler": scaler,
        "features": GWR_FEATURES,
        "bandwidth": float(bandwidth),
        "params": result.params,
        "residuals": result.resid_response,
        "residual_scale": float(result.scale),
        "train_r2": float(result.R2),
        "aicc": float(result.aicc),
        "training_samples": len(train),
        "training_room_ids": (
            train["room_id"].tolist()
        ),
        "ols": ols,
        "scale": SCALE
    }


def prepare_X(bundle, df):

    X = bundle["imputer"].transform(
        df[bundle["features"]]
    )

    return bundle["scaler"].transform(X)


def predict_gwr(bundle, df):

    coords = get_coordinates(df)

    X = prepare_X(bundle, df)

    model = GWR(
        bundle["coords"],
        bundle["y"],
        bundle["X"],
        bw=bundle["bandwidth"],
        kernel="bisquare",
        fixed=False,
        spherical=False,
        n_jobs=1
    )

    result = model.predict(
        coords,
        X,
        exog_scale=bundle["residual_scale"],
        exog_resid=bundle["residuals"]
    )

    prediction = (
        result.predictions.ravel()
        * bundle["scale"]
    )

    return np.maximum(prediction, 0)


def predict_ols(bundle, df):

    X = prepare_X(bundle, df)

    prediction = (
        bundle["ols"].predict(X)
        * bundle["scale"]
    )

    return np.maximum(prediction, 0)


def export_coefficients(bundle, train):

    params = bundle["params"]

    means = bundle["scaler"].mean_
    scales = bundle["scaler"].scale_

    raw_betas = (
        params[:, 1:] / scales
    ) * SCALE

    raw_intercepts = (
        params[:, 0] * SCALE
        - np.sum(
            raw_betas * means,
            axis=1
        )
    )

    coefficients = train[
        [
            "room_id",
            "district",
            "latitude",
            "longitude",
            "price"
        ]
    ].copy()

    coefficients["intercept_vnd"] = (
        raw_intercepts
    )

    for j, feature in enumerate(
        GWR_FEATURES
    ):

        coefficients[
            f"beta_{feature}"
        ] = raw_betas[:, j]

    coefficients.to_csv(
        OUTPUT / "gwr_local_coefficients.csv",
        index=False,
        encoding="utf-8-sig"
    )

    return coefficients


def run_training():

    start = time.time()

    df = spatial_subset(
        load_dataset()
    )

    train = df[
        df["dataset_split"] == "train"
    ].copy().reset_index(drop=True)

    test = df[
        df["dataset_split"] == "test"
    ].copy().reset_index(drop=True)

    assert len(df) == len(train) + len(test)
    assert len(train) >= 30
    assert len(test) > 0

    assert set(train["source_id"]).isdisjoint(
        set(test["source_id"])
    )

    train_groups = get_groups(train)
    test_groups = get_groups(test)

    shared_locations = set(
        train_groups
    ).intersection(
        test_groups
    )

    print("=" * 65)
    print("GWR TRAINING")
    print("=" * 65)

    print("Total GIS samples:", len(df))
    print("Train:", len(train))
    print("Test:", len(test))

    print(
        "Unique train locations:",
        len(set(train_groups))
    )

    print(
        "Unique test locations:",
        len(set(test_groups))
    )

    print(
        "Shared train/test locations:",
        len(shared_locations)
    )

    print("CRS: EPSG:32648")
    print("Kernel: Adaptive Bisquare")
    print("Bandwidth criterion: AICc")
    print("Features:", GWR_FEATURES)

    cv = GroupKFold(n_splits=5)

    oof = train[
        [
            "room_id",
            "district",
            "latitude",
            "longitude",
            "price"
        ]
    ].copy()

    oof["fold"] = 0
    oof["GWR"] = np.nan
    oof["OLS"] = np.nan

    fold_results = []

    for fold, (tr_idx, va_idx) in enumerate(
        cv.split(
            train,
            groups=train_groups
        ),
        1
    ):

        fold_train = train.iloc[
            tr_idx
        ].copy()

        fold_val = train.iloc[
            va_idx
        ].copy()

        assert set(
            get_groups(fold_train)
        ).isdisjoint(
            get_groups(fold_val)
        )

        print("=" * 65)

        print(
            "FOLD", fold,
            "| Train:", len(fold_train),
            "| Validation:", len(fold_val),
            flush=True
        )

        bundle = fit_gwr(
            fold_train
        )

        predictions = {
            "GWR": predict_gwr(
                bundle,
                fold_val
            ),
            "OLS": predict_ols(
                bundle,
                fold_val
            )
        }

        oof.loc[va_idx, "fold"] = fold

        for name, pred in predictions.items():

            oof.loc[
                va_idx,
                name
            ] = pred

            metrics = calculate_metrics(
                fold_val["price"],
                pred
            )

            fold_results.append({
                "model": name,
                "fold": fold,
                "training_samples": len(fold_train),
                "validation_samples": len(fold_val),
                "bandwidth": (
                    bundle["bandwidth"]
                    if name == "GWR"
                    else None
                ),
                **metrics
            })

            print(
                name,
                "| MAE:", round(metrics["MAE"]),
                "| RMSE:", round(metrics["RMSE"]),
                "| R2:", round(metrics["R2"], 4),
                flush=True
            )

        print(
            "Bandwidth:",
            bundle["bandwidth"],
            flush=True
        )

    assert oof[
        ["GWR", "OLS"]
    ].notna().all().all()

    print("=" * 65)
    print("FINAL GWR TRAINING")
    print("=" * 65)

    final_bundle = fit_gwr(train)

    test_predictions = test[
        [
            "room_id",
            "district",
            "latitude",
            "longitude",
            "price"
        ]
    ].copy()

    test_predictions["GWR"] = (
        predict_gwr(
            final_bundle,
            test
        )
    )

    test_predictions["OLS"] = (
        predict_ols(
            final_bundle,
            test
        )
    )

    base_bundle = joblib.load(
        OUTPUT / "housing_base_models.joblib"
    )

    for name, model in base_bundle[
        "models"
    ].items():

        test_predictions[name] = (
            predict_model(
                model,
                test
            )
        )

    stacking_bundle = joblib.load(
        OUTPUT / "housing_stacking.joblib"
    )

    stacking_pred, _ = predict_stacking(
        stacking_bundle,
        test
    )

    test_predictions["Stacking"] = (
        stacking_pred
    )

    comparison = []

    for name in ["GWR", "OLS"]:

        comparison.append({
            "model": name,
            "evaluation": "GROUP_CV_GIS",
            "samples": len(train),
            "training_scope": f"GIS_{len(train)}",
            **calculate_metrics(
                oof["price"],
                oof[name]
            )
        })

    names = [
        "GWR",
        "OLS",
        "XGBoost",
        "LightGBM",
        "CatBoost",
        "Stacking"
    ]

    for name in names:

        comparison.append({
            "model": name,
            "evaluation": "HOLDOUT_GIS_TEST",
            "samples": len(test),
            "training_scope": (
                f"GIS_{len(train)}"
                if name in ["GWR", "OLS"]
                else "FULL_800_PIPELINE"
            ),
            **calculate_metrics(
                test_predictions["price"],
                test_predictions[name]
            )
        })

    comparison_df = pd.DataFrame(
        comparison
    )

    cv_table = comparison_df[
        comparison_df["evaluation"]
        == "GROUP_CV_GIS"
    ].sort_values("MAE")

    test_table = comparison_df[
        comparison_df["evaluation"]
        == "HOLDOUT_GIS_TEST"
    ].sort_values("MAE")

    coefficients = export_coefficients(
        final_bundle,
        train
    )

    joblib.dump(
        final_bundle,
        OUTPUT / "housing_gwr.joblib"
    )

    oof.to_csv(
        OUTPUT / "gwr_oof_predictions.csv",
        index=False,
        encoding="utf-8-sig"
    )

    test_predictions.to_csv(
        OUTPUT / "gwr_test_predictions.csv",
        index=False,
        encoding="utf-8-sig"
    )

    pd.DataFrame(fold_results).to_csv(
        OUTPUT / "gwr_fold_metrics.csv",
        index=False,
        encoding="utf-8-sig"
    )

    comparison_df.to_csv(
        OUTPUT / "gwr_comparison.csv",
        index=False,
        encoding="utf-8-sig"
    )

    summary = {
        "dataset": "HOUSING_1000_V1",
        "model": "GWR",
        "kernel": "adaptive_bisquare",
        "crs": "EPSG:32648",
        "bandwidth": final_bundle["bandwidth"],
        "bandwidth_criterion": "AICc",
        "aicc": final_bundle["aicc"],
        "train_r2": final_bundle["train_r2"],
        "features": GWR_FEATURES,
        "total_gis_samples": len(df),
        "train_samples": len(train),
        "test_samples": len(test),
        "unique_train_locations": len(
            set(train_groups)
        ),
        "unique_test_locations": len(
            set(test_groups)
        ),
        "shared_train_test_locations": len(
            shared_locations
        ),
        "coefficient_rows": len(coefficients),
        "cv_results": cv_table.to_dict(
            orient="records"
        ),
        "test_results": test_table.to_dict(
            orient="records"
        ),
        "training_seconds": round(
            time.time() - start,
            2
        ),
        "price_source": "estimated_from_sale",
        "geocode_level": "road_approximate",
        "evaluation_note": (
            "Group CV separates identical coordinates. "
            "Fixed holdout may contain shared locations. "
            "GWR and OLS use GIS training data only. "
            "Other models use the full training pipeline."
        )
    }

    (OUTPUT / "gwr_summary.json").write_text(
        json.dumps(
            summary,
            ensure_ascii=False,
            indent=2
        ),
        encoding="utf-8"
    )

    print("=" * 65)
    print("BUOC 122.2 HOAN THANH")
    print("=" * 65)

    print(
        "Optimal bandwidth:",
        final_bundle["bandwidth"]
    )

    print(
        "AICc:",
        round(final_bundle["aicc"], 4)
    )

    print(
        "Training R2:",
        round(final_bundle["train_r2"], 4)
    )

    print(
        "Shared train/test locations:",
        len(shared_locations)
    )

    print("=" * 65)
    print("GROUP CROSS VALIDATION - GIS")
    print("=" * 65)

    print(
        cv_table[
            ["model", "MAE", "RMSE", "R2"]
        ].round(4).to_string(index=False)
    )

    print("=" * 65)
    print(f"COMPARISON - SAME {len(test)} GIS TEST SAMPLES")
    print("=" * 65)

    print(
        test_table[
            ["model", "MAE", "RMSE", "R2"]
        ].round(4).to_string(index=False)
    )

    print("=" * 65)

    print(
        "Training seconds:",
        summary["training_seconds"]
    )

    print("MODEL SAVED:", OUTPUT)

    print("=" * 65)


if __name__ == "__main__":

    run_training()
