from fastapi import Depends
from backend.routers.admin import kiem_tra_admin
from pathlib import Path
import json

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse

router = APIRouter(
    prefix="/api/housing-analytics",
    tags=["Housing Analytics"]
)

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data/housing/analytics"

CHARTS = {
    "boxplot.png",
    "violin.png",
    "treemap.png",
    "spatial_heatmap.png",
    "correlation_heatmap.png",
    "gis_correlation_heatmap.png"
}


@router.get("/summary", dependencies=[Depends(kiem_tra_admin)])
def analytics_summary():

    path = DATA / "summary.json"

    if not path.exists():
        raise HTTPException(
            status_code=404,
            detail="Analytics data not found"
        )

    return json.loads(
        path.read_text(encoding="utf-8")
    )


@router.get("/charts/{filename}", dependencies=[Depends(kiem_tra_admin)])
def get_chart(filename: str):

    if filename not in CHARTS:
        raise HTTPException(
            status_code=404,
            detail="Chart not found"
        )

    path = DATA / filename

    if not path.is_file():
        raise HTTPException(
            status_code=404,
            detail="Chart not found"
        )

    return FileResponse(
        path,
        media_type="image/png"
    )


@router.get("/interactive", dependencies=[Depends(kiem_tra_admin)])
def interactive_analytics():
    from backend.ml_advanced.housing_pipeline_v2 import load_dataset
    import numpy as np

    df = load_dataset().copy()

    columns = [
        "room_id", "district", "price", "area",
        "floors", "bedrooms", "length", "width",
        "latitude", "longitude",
        "center_distance_m",
        "nearest_university_m",
        "nearest_hospital_m",
        "nearest_metro_m",
        "nearest_flood_m",
        "universities_1km",
        "schools_1km",
        "hospitals_1km",
        "bus_stops_1km",
        "parks_1km",
        "metro_stations_1km",
        "flood_points_1km",
        "total_pois_1km"
    ]

    df = df[[c for c in columns if c in df.columns]]
    df = df.replace([np.inf, -np.inf], np.nan)

    basic = [
        "price", "area", "floors",
        "bedrooms", "length", "width"
    ]

    gis = [
        "price", "area",
        "center_distance_m",
        "nearest_university_m",
        "nearest_hospital_m",
        "nearest_metro_m",
        "nearest_flood_m",
        "universities_1km",
        "schools_1km",
        "hospitals_1km",
        "bus_stops_1km",
        "parks_1km",
        "metro_stations_1km",
        "flood_points_1km",
        "total_pois_1km"
    ]

    def correlation(cols):
        cols = [c for c in cols if c in df.columns]
        matrix = df[cols].corr(method="pearson")
        return {
            "columns": cols,
            "values": json.loads(
                matrix.to_json(orient="values")
            )
        }

    return {
        "rooms": json.loads(
            df.to_json(orient="records")
        ),
        "basic_correlation": correlation(basic),
        "gis_correlation": correlation(gis)
    }
