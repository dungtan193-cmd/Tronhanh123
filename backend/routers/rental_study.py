"""Read-only web access to the anonymized dataset, its analyses and model."""
from functools import lru_cache
from hashlib import sha256
import io
import json
from pathlib import Path
from contextlib import closing

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import FileResponse
import joblib
import numpy as np
import pandas as pd
from pydantic import BaseModel, Field

from backend.rental_study_data import (
    AMENITIES, CITIES, DATA, KINDS, LOCAL_FEATURES, NEARBY_FEATURES, district_key, key, rental_kind, street_key, within,
)
from database.connection import ket_noi_db

router = APIRouter(prefix="/api/rental-study", tags=["Dữ liệu thuê ba thành phố"])


def existing(name):
    path = DATA / name
    if not path.is_file():
        raise HTTPException(503, "Bộ dữ liệu hoặc kết quả phân tích đang được chuẩn bị.")
    return path


@lru_cache(maxsize=1)
def read_dataset(path: Path, _version: int):
    data = path.read_bytes()
    return pd.read_csv(io.BytesIO(data)), sha256(data).hexdigest()


def dataset():
    path = existing("rentals.csv")
    return read_dataset(path, path.stat().st_mtime_ns)


@lru_cache(maxsize=2)
def read_json(path: Path, _version: int):
    return json.loads(path.read_text(encoding="utf-8"))


def artifact(name):
    path = existing(name)
    return read_json(path, path.stat().st_mtime_ns)


@lru_cache(maxsize=1)
def read_model(path: Path, _version: int):
    return joblib.load(path)


def city_rows(city, frame):
    if city not in CITIES:
        raise HTTPException(404, "Thành phố không nằm trong bộ dữ liệu.")
    return frame.loc[frame.city.eq(city)]


@router.get("/meta")
def metadata():
    frame, _ = dataset()
    source = artifact("source.json")
    return {
        "total": len(frame),
        "cities": [{"id": code, "label": config["label"], "n": int(frame.city.eq(code).sum()),
                    "center": config["center"], "landmark": config["landmark"]} for code, config in CITIES.items()],
        "period": [int(frame.year.min()), int(frame.year.max())],
        "source": {name: source[name] for name in (
            "source", "source_license", "downloaded", "osm_timestamp", "boundaries", "boundary_year", "boundary_license")},
        "audit": source["audit"],
        "kinds": KINDS,
    }


@router.get("/download")
def download_clean():
    return FileResponse(existing("rentals.csv"), media_type="text/csv", filename="tronhanh123-gia-thue-5000.csv")


@router.get("/cities/{city}")
def city_data(city: str):
    frame, _ = dataset()
    rows = city_rows(city, frame)
    fields = ["id", "district", "ward", "street", "kind", "posted_at", "year", "price_vnd", "area_m2",
              "unit_price", "latitude", "longitude", "geocode_level", "center_km", "university_km",
              "university_name", "universities_1km", *NEARBY_FEATURES]
    # Pandas serializes unavailable coordinates as JSON null.
    return {
        "districts": sorted(rows.district.unique()),
        "rows": json.loads(rows[fields].to_json(orient="records", force_ascii=False)),
        "campuses": sorted(set(artifact("source.json")["universities"][city])),
    }


def listing_row(frame, listing_id):
    matching = frame.loc[frame.id.eq(listing_id)]
    if matching.empty:
        raise HTTPException(404, "Không tìm thấy tin thuê tham khảo này.")
    return matching.iloc[0]


@router.get("/listings/{listing_id}")
def reference_listing(listing_id: str):
    frame, _ = dataset()
    row = listing_row(frame, listing_id)
    kind = KINDS[row.kind]
    city_name = CITIES[row.city]["label"]
    address = ", ".join(dict.fromkeys(
        value for value in (row.street, row.ward, row.district, city_name) if pd.notna(value) and value
    ))
    return {"data": {
        "id": listing_id, "city": row.city, "city_label": city_name,
        "title": f"{kind} {row.area_m2:g} m² · {row.district}",
        "address": address, "district": row.district, "type": kind, "kind": row.kind,
        "street": row.street if pd.notna(row.street) else "", "price": int(row.price_vnd),
        "area": float(row.area_m2), "created_at": row.posted_at, "status": "da_duyet",
        "description": "Tin thuê lịch sử từ Vietnam House Rent Dataset (Kaggle), phục vụ tham khảo và phân tích.",
        "is_reference": True, "historic_rental": True, "geocode_level": row.geocode_level,
        "latitude": float(row.latitude) if pd.notna(row.latitude) else None,
        "longitude": float(row.longitude) if pd.notna(row.longitude) else None,
        "center_km": float(row.center_km) if pd.notna(row.center_km) else None,
        "university_km": float(row.university_km) if pd.notna(row.university_km) else None,
        "universities_1km": int(row.universities_1km) if pd.notna(row.universities_1km) else None,
        "university_name": row.university_name if pd.notna(row.university_name) else "",
        "amenities": {feature: bool(row[feature]) for feature in AMENITIES},
    }}


@router.get("/listings/{listing_id}/nearby")
def reference_nearby(listing_id: str, radius_m: int = Query(1000, ge=100, le=5000)):
    # Lấy tin tham khảo; radius_m bị giới hạn 100–5.000 m ngay tại tham số API.
    frame, _ = dataset()
    row = listing_row(frame, listing_id)
    # Không có tọa độ thì không chạy GIS query; trả danh sách rỗng dễ hiểu cho giao diện.
    if pd.isna(row.latitude) or pd.isna(row.longitude):
        return {"radius_m": radius_m, "total": 0, "data": []}

    # Chuẩn hóa điểm phòng thành số thực cho ST_MakePoint.
    latitude, longitude = float(row.latitude), float(row.longitude)
    conn = ket_noi_db()
    if conn is None:
        raise HTTPException(503, "Chưa kết nối được dữ liệu tiện ích bản đồ.")
    with closing(conn), conn, conn.cursor() as cursor:
        # Tạo một điểm geography từ vị trí tin, sau đó đo và lọc mọi tiện ích xung quanh.
        cursor.execute("""
            -- rental_location là điểm xuất phát ở SRID 4326, ép geography để đo bằng mét.
            WITH rental_location AS (
                SELECT ST_SetSRID(ST_MakePoint(%s, %s), 4326)::geography AS point
            )
            -- Trả thông tin POI và khoảng cách đường chim bay chính xác tới tin.
            SELECT p.id, p.name, p.category, p.subcategory,
                   ST_Y(p.geom) AS latitude, ST_X(p.geom) AS longitude,
                   ROUND(ST_Distance(p.geom::geography, r.point)::numeric, 1) AS distance_m
            -- Ghép từng POI với điểm phòng để dùng trong lọc bán kính.
            FROM osm_pois AS p CROSS JOIN rental_location AS r
            -- ST_DWithin lọc theo bán kính mét; chỉ nhận nhóm tiện ích được ứng dụng hỗ trợ.
            WHERE ST_DWithin(p.geom::geography, r.point, %s)
              AND p.category IN ('university', 'hospital', 'bus_stop', 'park', 'school', 'metro_station', 'flood_point')
            -- Sắp gần trước; ID phá hòa để thứ tự ổn định giữa các lần gọi.
            ORDER BY distance_m, p.id
            LIMIT 500
        """, (longitude, latitude, radius_m))
        points = [{
            "id": row[0], "name": row[1], "category": row[2], "subcategory": row[3],
            "latitude": float(row[4]), "longitude": float(row[5]), "distance_m": float(row[6]),
        } for row in cursor.fetchall()]
    return {"radius_m": radius_m, "total": len(points), "data": points}


@router.get("/cities/{city}/results")
def city_results(city: str):
    if city not in CITIES:
        raise HTTPException(404, "Thành phố không nằm trong bộ dữ liệu.")
    _, digest = dataset()
    result = artifact("results.json")
    if digest != result["dataset_sha256"]:
        raise HTTPException(503, "Kết quả cần được cập nhật theo phiên bản dữ liệu mới.")
    return {
        **result["statistics"][city], "metrics": result["metrics"][city], "all_metrics": result["metrics"]["all"],
        "train": result["train"], "test": result["test"], "params": result["params"], "cv_folds": result["cv_folds"],
        "cv_metrics": [row for row in result.get("cv_metrics", []) if row["city"] == city],
        "spatial_comparison": result.get("spatial_comparison", {}).get(city), "gwr": result.get("gwr"),
        "shap_summary": result.get("shap_summary", {}).get(city),
        "anomaly_filter": result.get("anomaly_filter"),
        "ols": result["ols"],
        "anomalies": result["anomalies"][city],
        "errors": {k: [r for r in groups if r["city"] == city] for k, groups in result["error"]["groups"].items()},
        "largest_errors": [r for r in result["error"]["largest"] if r["city"] == city],
        "predictions": [r for r in result["error"]["points"] if r["city"] == city],
    }


@router.get("/cities/{city}/price-anomalies")
def city_price_anomalies(city: str):
    """Score the city's historical listings with the fitted Isolation Forest."""
    frame, digest = dataset()
    rows = city_rows(city, frame).copy()
    anomaly = model_for_dataset(digest).get("anomaly")
    if not anomaly:
        raise HTTPException(503, "Mô hình Isolation Forest chưa sẵn sàng.")

    references = rows.set_index(["city", "district"]).index.map(anomaly["district_medians"]).to_numpy(dtype=float)
    fallback = rows["city"].map(anomaly["city_medians"]).to_numpy(dtype=float)
    references = np.where(np.isfinite(references), references, fallback)
    unit_prices = rows["unit_price"].to_numpy(dtype=float)
    areas = rows["area_m2"].to_numpy(dtype=float)
    valid = np.isfinite(unit_prices) & (unit_prices > 0) & np.isfinite(areas) & (areas > 0) & np.isfinite(references) & (references > 0)

    inputs = np.column_stack((
        np.log(unit_prices[valid]),
        np.log(areas[valid]),
        np.log(unit_prices[valid] / references[valid]),
    ))
    scores = anomaly["estimator"].decision_function(inputs)
    threshold = float(anomaly["threshold"])
    flagged = rows.loc[valid, [
        "id", "district", "ward", "street", "kind", "posted_at", "price_vnd", "area_m2", "unit_price",
    ]].copy()
    flagged["district_reference"] = references[valid]
    flagged["deviation_percent"] = (unit_prices[valid] / references[valid] - 1) * 100
    flagged["score"] = scores
    flagged = flagged.loc[flagged["score"] < threshold].sort_values("score")

    return {
        "algorithm": "Isolation Forest",
        "threshold": threshold,
        "total_evaluated": int(valid.sum()),
        "flagged": len(flagged),
        "features": ["log đơn giá/m²", "log diện tích", "log tỷ lệ đơn giá so với trung vị quận/huyện"],
        "data": json.loads(flagged.to_json(orient="records", force_ascii=False)),
    }


class RentalInput(BaseModel):
    city: str = Field(max_length=8)
    district: str = Field(min_length=1, max_length=45)
    street: str = Field(default="", max_length=120)
    kind: str = Field(max_length=20)
    area_m2: float = Field(ge=5, le=600, allow_inf_nan=False)
    amenities: list[str] = Field(default_factory=list, max_length=len(AMENITIES))
    explain: bool = False


def rental_features(payload, frame, names):
    rows = city_rows(payload.city, frame)
    district_rows = rows.loc[rows.district.eq(payload.district)]
    if district_rows.empty or payload.kind not in KINDS or set(payload.amenities).difference(AMENITIES):
        raise HTTPException(422, "Kiểm tra quận/huyện, loại hình và tiện ích.")
    street = street_key(payload.street.split(",")[0]) if payload.street.strip() else ""
    matching = district_rows.loc[
        district_rows.geocode_level.eq("street") & district_rows.street.fillna("").map(street_key).eq(street)
    ] if street else district_rows.iloc[:0]
    coords = matching if not matching.empty else district_rows
    features = {
        "city": payload.city, "district": payload.district, "kind": payload.kind,
        "area_m2": payload.area_m2, "year": round(float(rows.year.median())), "month": round(float(rows.month.median())),
        **{k: int(k in payload.amenities) for k in AMENITIES},
    }
    for field in ("center_km", *LOCAL_FEATURES):
        column = (coords if field == "center_km" else matching)[field].dropna()
        features[field] = float(column.median()) if not column.empty else np.nan
    return pd.DataFrame([features], columns=names), "street" if not matching.empty else "district_median"


def explain_stack(pipeline, frame):
    import shap

    # Ridge is linear in the three log-price predictions, so their TreeSHAP values
    # combine using the fitted Ridge coefficients in the same log-price space.
    weights = pipeline.final_estimator_.coef_
    base = float(pipeline.final_estimator_.intercept_)
    contributions = dict.fromkeys(frame.columns, 0.0)
    for estimator, weight in zip(pipeline.estimators_, weights):
        prepare = estimator.named_steps["prepare"]
        explainer = shap.TreeExplainer(estimator.named_steps["model"])
        transformed = prepare.transform(frame)
        values = np.asarray(explainer.shap_values(transformed)).reshape(-1)
        base += float(weight) * float(np.asarray(explainer.expected_value).reshape(-1)[0])
        for name, value in zip(prepare.get_feature_names_out(), values):
            transform, feature = name.split("__", 1)
            if transform == "category":
                feature = next(f for f in ("city", "district", "kind") if feature.startswith(f + "_"))
            contributions[feature] += float(weight * value)
    feature_rows = []
    for feature, contribution in sorted(contributions.items(), key=lambda pair: abs(pair[1]), reverse=True):
        value = frame.iloc[0][feature]
        if pd.isna(value):
            value = None
        elif hasattr(value, "item"):
            value = value.item()
        feature_rows.append({"feature": feature, "feature_value": value, "log_contribution": float(contribution)})
    return {
        "base_log_unit": base, "prediction_log_unit": float(pipeline.predict(frame)[0]),
        "features": feature_rows,
    }


def model_for_dataset(digest):
    path = existing("model.joblib")
    model = read_model(path, path.stat().st_mtime_ns)
    if digest != model["dataset_sha256"]:
        raise HTTPException(503, "Mô hình cần được huấn luyện lại theo phiên bản dữ liệu mới.")
    return model


def price_estimate(pipeline, inputs, level, explain):
    unit_price = float(np.exp(pipeline.predict(inputs)[0]))
    return {
        "model": "Stacking", "unit_price": round(unit_price, 2), "monthly_price": round(unit_price * 1000 * inputs.area_m2.iloc[0]),
        "reference_year": int(inputs.year.iloc[0]), "location_level": level,
        "explanation": explain_stack(pipeline, inputs) if explain else None,
    }


def score_listing_anomaly(model_bundle, city, district, area_m2, price_vnd):
    anomaly = model_bundle.get("anomaly")
    if not anomaly or area_m2 <= 0 or price_vnd <= 0:
        return None
    unit_price = float(price_vnd) / 1000 / float(area_m2)
    reference = anomaly["district_medians"].get((city, district), anomaly["city_medians"].get(city))
    if not reference or unit_price <= 0:
        return None
    features = np.array([[np.log(unit_price), np.log(float(area_m2)), np.log(unit_price / reference)]])
    score = float(anomaly["estimator"].decision_function(features)[0])
    return {
        "flagged": score < anomaly["threshold"],
        "score": round(score, 5),
        "unit_price": round(unit_price, 2),
        "district_reference": round(float(reference), 2),
    }


@router.post("/predict")
def predict(payload: RentalInput):
    frame, digest = dataset()
    model = model_for_dataset(digest)
    inputs, level = rental_features(payload, frame, model["features"])
    return price_estimate(model["pipeline"], inputs, level, payload.explain)


@router.get("/listings/{listing_id}/explanation")
def explain_reference_listing(listing_id: str):
    frame, digest = dataset()
    row = listing_row(frame, listing_id)
    model = model_for_dataset(digest)
    inputs = frame.loc[[row.name], model["features"]].copy()
    if row.geocode_level not in ("street", "ward"):
        inputs.loc[:, list(LOCAL_FEATURES)] = np.nan
    return price_estimate(model["pipeline"], inputs, row.geocode_level, True)


def _city_for_room(address, district, latitude, longitude):
    if latitude is not None and longitude is not None:
        for city, settings in CITIES.items():
            if within((float(latitude), float(longitude)), settings["bounds"]):
                return city
    normalized = key(address)
    aliases = {
        "hn": ("ha noi", "hanoi"),
        "hcm": ("ho chi minh", "sai gon", "saigon"),
        "dn": ("da nang", "danang"),
    }
    matches = [city for city, names in aliases.items() if any(name in normalized for name in names)]
    if len(matches) == 1:
        return matches[0]
    district_matches = [city for city, settings in CITIES.items()
                        if any(district_key(name) == district_key(district or "") for name in settings["districts"])]
    return district_matches[0] if len(district_matches) == 1 else None


@router.get("/rooms/{room_id}/explanation")
def explain_user_room(room_id: int, request: Request):
    """Explain a published user listing with the multi-city rental model."""
    conn = ket_noi_db()
    if conn is None:
        raise HTTPException(503, "Chưa kết nối được cơ sở dữ liệu phòng.")
    with closing(conn), conn.cursor() as cursor:
        cursor.execute("""
            SELECT title, address, district, area, latitude, longitude, description,
                   status, is_active, COALESCE(to_jsonb(r)->>'dataset_batch' = 'HOUSING_1000_V1', FALSE), user_id, price
            FROM rooms AS r WHERE id = %s
        """, (room_id,))
        row = cursor.fetchone()
    if row is None or row[8] is not True:
        raise HTTPException(404, "Không tìm thấy tin phòng đã duyệt.")
    if row[9]:
        raise HTTPException(422, "Tin này thuộc bộ dữ liệu nhà 1.000 mẫu.")
    if row[7] != "da_duyet" and row[10] != request.session.get("user_id") and request.session.get("role") != "quan_tri":
        raise HTTPException(404, "Không tìm thấy tin phòng đã duyệt.")

    title, address, district, area, latitude, longitude, description = row[:7]
    city = _city_for_room(address or "", district, latitude, longitude)
    if city is None:
        raise HTTPException(422, "Chưa xác định được thành phố từ địa chỉ hoặc tọa độ tin đăng.")

    frame, digest = dataset()
    districts = frame.loc[frame.city.eq(city), "district"].dropna().unique()
    selected_district = next((name for name in districts if district_key(name) == district_key(district or "")), None)
    if selected_district is None:
        raise HTTPException(422, "Quận/huyện của tin chưa có nhóm dữ liệu tham chiếu để so sánh.")

    kind = rental_kind(key(title or ""))
    if kind == "other":
        kind = "room"
    normalized_text = key(f"{title or ''} {description or ''}")
    amenities = [name for name, terms in AMENITIES.items() if any(term in normalized_text for term in terms)]
    payload = RentalInput(city=city, district=selected_district, street="", kind=kind,
                          area_m2=float(area), amenities=amenities, explain=True)
    result = predict(payload)
    result["anomaly"] = score_listing_anomaly(
        model_for_dataset(digest), city, selected_district, float(area), float(row[11] or 0),
    )
    return {**result, "city": city, "district": selected_district,
            "kind": kind, "used_listing_amenities": bool(amenities)}
