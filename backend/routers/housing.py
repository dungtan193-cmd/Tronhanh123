from fastapi import Depends
from backend.routers.admin import kiem_tra_admin
from fastapi import APIRouter
from backend.ml_advanced.housing_pipeline import (
    load_dataset,
    FEATURES,
    SPATIAL_FEATURES
)

router = APIRouter(
    prefix="/api/housing",
    tags=["Housing Dataset"]
)

@router.get("/summary", dependencies=[Depends(kiem_tra_admin)])
def dataset_summary():

    df = load_dataset()

    spatial = df[
        df["latitude"].notna() &
        df["longitude"].notna()
    ]

    return {
        "success": True,
        "dataset": "HOUSING_1000_V1",
        "total_rooms": int(len(df)),
        "train_rooms": int(
            (df["dataset_split"] == "train").sum()
        ),
        "test_rooms": int(
            (df["dataset_split"] == "test").sum()
        ),
        "district_count": int(
            df["district"].nunique()
        ),
        "spatial_rooms": int(len(spatial)),
        "average_price": float(df["price"].mean()),
        "median_price": float(df["price"].median()),
        "min_price": float(df["price"].min()),
        "max_price": float(df["price"].max()),
        "average_area": float(df["area"].mean()),
        "basic_features": FEATURES,
        "spatial_features": SPATIAL_FEATURES,
        "price_source": "estimated_from_sale",
        "rental_yield": 0.03,
        "data_note": (
            "Gia thue uoc tinh tu gia ban, "
            "khong phai gia thue quan sat thuc te."
        )
    }


@router.get("/districts", dependencies=[Depends(kiem_tra_admin)])
def district_statistics():

    df = load_dataset()

    result = []

    for district, group in df.groupby("district"):

        result.append({
            "district": str(district),
            "total": int(len(group)),
            "train": int(
                (group["dataset_split"] == "train").sum()
            ),
            "test": int(
                (group["dataset_split"] == "test").sum()
            ),
            "average_price": float(
                group["price"].mean()
            ),
            "median_price": float(
                group["price"].median()
            ),
            "average_area": float(
                group["area"].mean()
            ),
            "average_price_per_m2": float(
                group["price_per_m2"].mean()
            )
        })

    return {
        "success": True,
        "districts": result
    }


@router.get("/geocode", dependencies=[Depends(kiem_tra_admin)])
def geocode_statistics():

    df = load_dataset()

    result = []

    for level, group in df.groupby("geocode_level"):

        result.append({
            "level": str(level),
            "total": int(len(group)),
            "train": int(
                (group["dataset_split"] == "train").sum()
            ),
            "test": int(
                (group["dataset_split"] == "test").sum()
            )
        })

    return {
        "success": True,
        "geocode": result
    }


@router.get("/features", dependencies=[Depends(kiem_tra_admin)])
def feature_statistics():

    df = load_dataset()

    return {
        "success": True,
        "features": [
            {
                "name": name,
                "available": int(
                    df[name].notna().sum()
                ),
                "missing": int(
                    df[name].isna().sum()
                )
            }
            for name in FEATURES + SPATIAL_FEATURES
        ]
    }
