from fastapi import Depends
from backend.routers.admin import kiem_tra_admin
from pathlib import Path
from functools import lru_cache
import json

import numpy as np
import pandas as pd
import joblib

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse

from backend.ml_advanced.housing_pipeline import (
    load_dataset,
    FEATURES
)

from backend.ml_advanced.housing_base_models import (
    predict_model
)

from backend.ml_advanced.housing_stacking import (
    predict_stacking
)

from backend.ml_advanced.housing_gwr import (
    predict_gwr
)

from backend.ml_advanced.housing_anomaly import (
    detect_anomalies
)

router = APIRouter(
    prefix="/api/housing-ai",
    tags=["Housing Advanced AI"]
)

ROOT = Path(__file__).resolve().parents[2]

MODELS = ROOT / "data/housing/models"
SHAP = ROOT / "data/housing/shap"


def read_json(path):

    if not path.exists():
        raise HTTPException(
            status_code=503,
            detail="Model result not available"
        )

    return json.loads(
        path.read_text(encoding="utf-8-sig")
    )


def records(df):

    return json.loads(
        df.to_json(
            orient="records",
            force_ascii=False
        )
    )


def read_csv(path):

    if not path.exists():
        raise HTTPException(
            status_code=503,
            detail="Result file not available"
        )

    return pd.read_csv(path)


@lru_cache(maxsize=8)
def load_model(filename):

    path = MODELS / filename

    if not path.exists():
        raise HTTPException(
            status_code=503,
            detail="Model not available"
        )

    return joblib.load(path)


def get_room(room_id):

    df = load_dataset()

    room = df[
        df["room_id"] == room_id
    ].copy()

    if room.empty:

        raise HTTPException(
            status_code=404,
            detail="Room not in housing dataset"
        )

    return room.reset_index(drop=True)


@router.get("/status", dependencies=[Depends(kiem_tra_admin)])
def status():

    anomaly = read_json(
        MODELS / "isolation_forest_summary.json"
    )

    base = read_json(
        MODELS / "base_models_summary.json"
    )

    stacking = read_json(
        MODELS / "stacking_summary.json"
    )

    gwr = read_json(
        MODELS / "gwr_summary.json"
    )

    shap = read_json(
        SHAP / "shap_summary.json"
    )

    return {
        "success": True,
        "dataset": "HOUSING_1000_V1",
        "total_samples": 1000,
        "train_samples": 800,
        "test_samples": 200,
        "clean_train_samples": (
            anomaly["clean_train_samples"]
        ),
        "gis_samples": 192,
        "gis_train_samples": 154,
        "gis_test_samples": 38,
        "best_model": (
            stacking["best_model_by_cv"]
        ),
        "total_features": len(FEATURES),
        "price_source": "estimated_from_sale",
        "rental_yield": 0.03,
        "automatic_training": False,
        "models": [
            "Isolation Forest",
            "XGBoost",
            "LightGBM",
            "CatBoost",
            "Stacking",
            "GWR",
            "OLS"
        ],
        "shap_ready": bool(shap["models"]),
        "base_summary": base,
        "stacking_summary": stacking,
        "gwr_summary": gwr,
        "anomaly_summary": anomaly
    }


@router.get("/comparison", dependencies=[Depends(kiem_tra_admin)])
def comparison():

    return {
        "success": True,
        "base_models": records(
            read_csv(
                MODELS / "base_models_comparison.csv"
            )
        ),
        "stacking": records(
            read_csv(
                MODELS / "stacking_comparison.csv"
            )
        ),
        "gwr": records(
            read_csv(
                MODELS / "gwr_comparison.csv"
            )
        )
    }


@router.get("/folds", dependencies=[Depends(kiem_tra_admin)])
def folds():

    return {
        "success": True,
        "base_models": records(
            read_csv(
                MODELS / "base_models_fold_metrics.csv"
            )
        ),
        "stacking": records(
            read_csv(
                MODELS / "stacking_fold_metrics.csv"
            )
        ),
        "gwr": records(
            read_csv(
                MODELS / "gwr_fold_metrics.csv"
            )
        )
    }


@router.get("/predictions", dependencies=[Depends(kiem_tra_admin)])
def predictions():

    return {
        "success": True,
        "base_models": records(
            read_csv(
                MODELS / "base_models_test_predictions.csv"
            )
        ),
        "stacking": records(
            read_csv(
                MODELS / "stacking_test_predictions.csv"
            )
        ),
        "gwr": records(
            read_csv(
                MODELS / "gwr_test_predictions.csv"
            )
        )
    }


@router.get("/stacking/weights", dependencies=[Depends(kiem_tra_admin)])
def stacking_weights():

    return {
        "success": True,
        "weights": records(
            read_csv(
                MODELS / "stacking_weights.csv"
            )
        ),
        "summary": read_json(
            MODELS / "stacking_summary.json"
        )
    }


@router.get("/anomalies", dependencies=[Depends(kiem_tra_admin)])
def anomalies():

    df = read_csv(
        MODELS / "isolation_forest_results.csv"
    )

    columns = [
        "room_id",
        "district",
        "area",
        "price",
        "dataset_split",
        "district_price_ratio",
        "anomaly_score",
        "is_anomaly",
        "needs_review",
        "warning_type"
    ]

    return {
        "success": True,
        "summary": read_json(
            MODELS / "isolation_forest_summary.json"
        ),
        "rooms": records(
            df[columns].sort_values(
                "anomaly_score"
            )
        )
    }


@router.get("/gwr/coefficients", dependencies=[Depends(kiem_tra_admin)])
def gwr_coefficients():

    return {
        "success": True,
        "summary": read_json(
            MODELS / "gwr_summary.json"
        ),
        "coefficients": records(
            read_csv(
                MODELS / "gwr_local_coefficients.csv"
            )
        )
    }


@router.get("/shap/summary", dependencies=[Depends(kiem_tra_admin)])
def shap_summary():

    return read_json(
        SHAP / "shap_summary.json"
    )


@router.get("/shap/charts/{filename}", dependencies=[Depends(kiem_tra_admin)])
def shap_chart(filename: str):

    allowed = {
        f"{model}_shap_{chart}.png"
        for model in ["xgboost", "stacking"]
        for chart in [
            "importance",
            "summary",
            "waterfall"
        ]
    }

    if filename not in allowed:

        raise HTTPException(
            status_code=404,
            detail="Chart not found"
        )

    path = SHAP / filename

    if not path.is_file():

        raise HTTPException(
            status_code=404,
            detail="Chart not found"
        )

    return FileResponse(
        path,
        media_type="image/png"
    )


@router.get("/rooms", dependencies=[Depends(kiem_tra_admin)])
def rooms():

    df = load_dataset()

    columns = [
        "room_id",
        "title",
        "district",
        "area",
        "price",
        "dataset_split",
        "geocode_level"
    ]

    return {
        "success": True,
        "total": len(df),
        "rooms": records(
            df[columns]
        )
    }


@router.get("/rooms/{room_id}/predict", dependencies=[Depends(kiem_tra_admin)])
def predict_room(room_id: int):

    room = get_room(room_id)

    base = load_model(
        "housing_base_models.joblib"
    )

    stacking = load_model(
        "housing_stacking.joblib"
    )

    predictions = {}

    for name, model in base["models"].items():

        predictions[name] = float(
            predict_model(model, room)[0]
        )

    stacking_pred, _ = predict_stacking(
        stacking,
        room
    )

    predictions["Stacking"] = float(
        stacking_pred[0]
    )

    predictions["GWR"] = None

    row = room.iloc[0]

    if (
        row["geocode_level"] == "road_approximate"
        and pd.notna(row["latitude"])
        and pd.notna(row["longitude"])
    ):

        gwr = load_model(
            "housing_gwr.joblib"
        )

        predictions["GWR"] = float(
            predict_gwr(gwr, room)[0]
        )

    actual = float(row["price"])

    recommended = predictions["XGBoost"]

    return {
        "success": True,
        "room_id": room_id,
        "district": str(row["district"]),
        "area": float(row["area"]),
        "dataset_split": str(
            row["dataset_split"]
        ),
        "actual_price": actual,
        "predictions": predictions,
        "recommended_model": "XGBoost",
        "recommended_price": recommended,
        "absolute_error": abs(
            recommended - actual
        ),
        "price_source": "estimated_from_sale"
    }


@router.get("/rooms/{room_id}/anomaly")
def room_anomaly(room_id: int):

    room = get_room(room_id)

    bundle = load_model(
        "housing_isolation_forest.joblib"
    )

    result = detect_anomalies(
        room,
        bundle
    )

    row = result.iloc[0]

    return {
        "success": True,
        "room_id": room_id,
        "price": float(row["price"]),
        "district_price_ratio": float(
            row["district_price_ratio"]
        ),
        "district_median_price_m2": float(
            row["district_median_price_m2"]
        ),
        "anomaly_score": float(
            row["anomaly_score"]
        ),
        "is_anomaly": bool(
            row["is_anomaly"]
        ),
        "is_unusually_cheap": bool(
            row["is_unusually_cheap"]
        ),
        "is_unusually_expensive": bool(
            row["is_unusually_expensive"]
        ),
        "needs_review": bool(
            row["needs_review"]
        ),
        "warning_type": str(
            row["warning_type"]
        ),
        "price_source": "estimated_from_sale"
    }


@router.get("/rooms/{room_id}/shap", dependencies=[Depends(kiem_tra_admin)])
def room_shap(
    room_id: int,
    model: str = "xgboost"
):

    if model not in ["xgboost", "stacking"]:

        raise HTTPException(
            status_code=400,
            detail="Unsupported SHAP model"
        )

    df = read_csv(
        SHAP / f"{model}_shap_local.csv"
    )

    result = df[
        df["room_id"] == room_id
    ].copy()

    if result.empty:

        raise HTTPException(
            status_code=404,
            detail="SHAP explanation not found"
        )

    row = result.iloc[0]

    result["absolute_shap"] = (
        result["shap_vnd"].abs()
    )

    result = result.sort_values(
        "absolute_shap",
        ascending=False
    )

    return {
        "success": True,
        "room_id": room_id,
        "model": model,
        "base_value": float(
            row["base_value"]
        ),
        "prediction": float(
            row["prediction"]
        ),
        "actual_price": float(
            row["actual_price"]
        ),
        "clipping_adjustment": float(
            row["clipping_adjustment"]
        ),
        "contributions": records(result),
        "price_source": "estimated_from_sale"
    }
