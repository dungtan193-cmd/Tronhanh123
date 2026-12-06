from backend.ml_advanced.model_registry import active_directory, worker_status

from pathlib import Path

import joblib
import numpy as np
import pandas as pd

from fastapi import APIRouter, HTTPException

from backend.ml_advanced.data_pipeline import (
    load_training_data
)

from backend.ml_advanced.stacking_model import (
    prepare_data,
    predict_stacking
)

from backend.ml_advanced.gwr_model import (
    predict_gwr
)

from backend.ml_advanced.tree_shap import (
    explain_room,
    build_shap_summary
)

from backend.ml_advanced.anomaly_detection import (
    detect_anomalies
)

router = APIRouter(
    prefix="/api/ml-advanced",
    tags=["Advanced Machine Learning"]
)

ROOT = Path(__file__).resolve().parents[2]

DATA = ROOT / "data" / "ml_advanced"


def read_csv(filename):

    path = active_directory() / filename

    if not path.exists():

        raise HTTPException(
            status_code=503,
            detail=f"Result unavailable: {filename}"
        )

    df = pd.read_csv(path)

    return df.replace(
        [np.inf, -np.inf],
        np.nan
    ).astype(object).where(
        pd.notna(df),
        None
    ).to_dict(orient="records")


def load_model(filename):

    path = active_directory() / filename

    if not path.exists():

        raise HTTPException(
            status_code=503,
            detail="Model unavailable"
        )

    return joblib.load(path)


def current_data():

    return prepare_data(
        load_training_data()
    )


def get_room(room_id):

    df = current_data()

    room = df[df["id"] == room_id].copy()

    if room.empty:

        raise HTTPException(
            status_code=404,
            detail="Room not found or not approved"
        )

    return room.reset_index(drop=True)


@router.get("/status")
def get_status():

    df = current_data()

    bundle = load_model(
        "stacking_model.joblib"
    )

    return {
        "success": True,
        "current_rooms": len(df),
        "model_total_rooms": bundle["total_rooms"],
        "training_rooms": bundle["training_rooms"],
        "filtered_rooms": (
            bundle["total_rooms"]
            - bundle["training_rooms"]
        ),
        "total_features": len(bundle["features"]),
        "trained_at": bundle.get("trained_at"),
        **worker_status(),
        "models": [
            "XGBoost",
            "LightGBM",
            "CatBoost",
            "Stacking Ensemble",
            "GWR"
        ]
    }


@router.get("/comparison")
def model_comparison():

    return {
        "success": True,
        "data": read_csv(
            "model_comparison.csv"
        )
    }


@router.get("/folds")
def fold_metrics():

    return {
        "success": True,
        "base_models": read_csv(
            "base_models_fold_metrics.csv"
        ),
        "stacking": read_csv(
            "stacking_fold_metrics.csv"
        ),
        "gwr": read_csv(
            "gwr_fold_metrics.csv"
        )
    }


@router.get("/predictions")
def predictions():

    return {
        "success": True,
        "stacking": read_csv(
            "stacking_oof_predictions.csv"
        ),
        "gwr": read_csv(
            "gwr_oof_predictions.csv"
        ),
        "base_models": read_csv(
            "base_models_oof_predictions.csv"
        )
    }


@router.get("/gwr/coefficients")
def gwr_coefficients():

    return {
        "success": True,
        "data": read_csv(
            "gwr_local_coefficients.csv"
        )
    }


@router.get("/rooms/{room_id}/predict")
def predict_room(room_id: int):

    room = get_room(room_id)

    stacking = load_model(
        "stacking_model.joblib"
    )

    gwr = load_model(
        "gwr_model.joblib"
    )

    stacking_price = float(
        predict_stacking(
            stacking,
            room
        )[0]
    )

    gwr_price = float(
        predict_gwr(
            gwr,
            room
        )[0]
    )

    actual_price = float(
        room.iloc[0]["price"]
    )

    base_predictions = {}

    for name, model in stacking[
        "base_models"
    ].items():

        base_predictions[name] = float(
            model.predict(
                room[stacking["features"]]
            )[0]
        )

    return {
        "success": True,
        "room_id": room_id,
        "actual_price": actual_price,
        "stacking_price": stacking_price,
        "gwr_price": gwr_price,
        "base_predictions": base_predictions,
        "trained_at": stacking.get(
            "trained_at"
        )
    }


@router.get("/rooms/{room_id}/shap")
def room_shap(room_id: int):

    room = get_room(room_id)

    bundle = load_model(
        "stacking_model.joblib"
    )

    return {
        "success": True,
        "data": explain_room(
            bundle,
            room
        )
    }


@router.get("/shap/summary")
def shap_summary():

    bundle = load_model(
        "stacking_model.joblib"
    )

    df = current_data()

    return {
        "success": True,
        "data": build_shap_summary(
            bundle,
            df
        )
    }


@router.get("/anomalies")
def anomalies():

    df = current_data()

    bundle = load_model(
        "isolation_forest.joblib"
    )

    result = detect_anomalies(
        df,
        bundle["model"],
        bundle["reference_df"]
    )

    result = result.replace(
        [np.inf, -np.inf],
        np.nan
    )

    records = result.astype(
        object
    ).where(
        pd.notna(result),
        None
    ).to_dict(orient="records")

    return {
        "success": True,
        "total_rooms": len(result),
        "needs_review": int(
            result["needs_review"].sum()
        ),
        "data": records
    }


@router.get("/rooms/{room_id}/anomaly")
def room_anomaly(room_id: int):

    room = get_room(room_id)

    bundle = load_model(
        "isolation_forest.joblib"
    )

    result = detect_anomalies(
        room,
        bundle["model"],
        bundle["reference_df"]
    )

    row = result.iloc[0]

    return {
        "success": True,
        "room_id": room_id,
        "needs_review": bool(
            row["needs_review"]
        ),
        "is_anomaly": bool(
            row["is_anomaly"]
        ),
        "unusually_cheap": bool(
            row["unusually_cheap"]
        ),
        "unusually_expensive": bool(
            row["unusually_expensive"]
        ),
        "anomaly_score": float(
            row["anomaly_score"]
        ),
        "price_ratio": float(
            row["price_ratio"]
        ),
        "warning_type": str(
            row["warning_type"]
        )
    }
