"""Fit and audit the models and statistics on the shared rental dataset."""
from collections import defaultdict
import argparse
import csv
from hashlib import sha256
from itertools import combinations
import json
import math
from pathlib import Path
from tempfile import TemporaryDirectory

from catboost import CatBoostRegressor
import joblib
from lightgbm import LGBMRegressor
import numpy as np
import pandas as pd
from scipy import stats
from sklearn.cluster import KMeans
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import IsolationForest, StackingRegressor
from sklearn.impute import SimpleImputer
from sklearn.linear_model import RidgeCV
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score, silhouette_score
from sklearn.model_selection import StratifiedGroupKFold
from sklearn.neighbors import BallTree
from sklearn.pipeline import Pipeline, make_pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler
import statsmodels.formula.api as smf
from statsmodels.stats.diagnostic import het_breuschpagan
from statsmodels.stats.multitest import multipletests
from statsmodels.stats.outliers_influence import variance_inflation_factor
from threadpoolctl import threadpool_limits
from xgboost import XGBRegressor

from backend.rental_study_data import (
    AMENITIES, CITIES, DATA, LOCAL_FEATURES, add_nearby_features, publish, street_key, ward_key, write_rentals,
)

SEED = 42
NUMERIC = ["area_m2", "year", "month", "center_km", *LOCAL_FEATURES, *AMENITIES]
CATEGORICAL = ["city", "district", "kind"]
FEATURES = NUMERIC + CATEGORICAL
METRIC_UNIT = "nghìn đồng/m²/tháng"
GWR_FEATURES = ("area_m2", "center_km", "university_km", "hospital_km", "schools_1km", "year")
GWR_BANDWIDTHS = (64, 128, 256)


def regression(model, numeric=NUMERIC):
    preprocessor = ColumnTransformer([
        ("numeric", make_pipeline(SimpleImputer(strategy="median", keep_empty_features=True), StandardScaler()), numeric),
        ("category", OneHotEncoder(handle_unknown="ignore", sparse_output=False), CATEGORICAL),
    ])
    return Pipeline([("prepare", preprocessor), ("model", model)])


def geo_groups(data):
    parents = {}

    def find(key):
        while key in parents:
            key = parents[key]
        return key

    areas = []
    for row in data.itertuples():
        street = street_key(row.street) if pd.notna(row.street) else ""
        ward = ward_key(row.ward) if pd.notna(row.ward) else ""
        locality = street if row.geocode_level == "street" else ward if row.geocode_level == "ward" else ""
        area = (row.city, row.district, row.geocode_level, locality)
        areas.append(area)
        if pd.notna(row.latitude) and pd.notna(row.longitude):
            # Road segments, alternate ward spellings and fallback points can share a coordinate.
            point = (row.city, row.latitude, row.longitude)
            a, b = find(area), find(point)
            if a != b:
                parents[b] = a
    identifiers = {}
    return np.asarray([identifiers.setdefault(find(area), len(identifiers)) for area in areas])


def geo_folds(data, n):
    groups = geo_groups(data)
    splitter = StratifiedGroupKFold(n_splits=n, shuffle=True, random_state=SEED)
    return list(splitter.split(data, data.city, groups)), groups


def measures(actual, predicted):
    return {
        "mae": float(mean_absolute_error(actual, predicted)),
        "rmse": float(np.sqrt(mean_squared_error(actual, predicted))),
        "r2": float(r2_score(actual, predicted)),
    }


def base_estimators():
    return [
        ("xgb", regression(XGBRegressor(n_estimators=130, max_depth=4, learning_rate=0.045, subsample=0.9,
                                        colsample_bytree=0.9, random_state=SEED, n_jobs=1))),
        ("lgb", regression(LGBMRegressor(n_estimators=130, max_depth=5, num_leaves=17, learning_rate=0.045,
                                        random_state=SEED, n_jobs=1, verbosity=-1))),
        ("cat", regression(CatBoostRegressor(iterations=130, depth=5, learning_rate=0.045, random_seed=SEED,
                                             thread_count=1, verbose=False, allow_writing_files=False))),
    ]


def stacking_model(cv):
    return StackingRegressor(
        estimators=base_estimators(), final_estimator=RidgeCV(alphas=[0.01, 0.1, 1, 10]), cv=cv, n_jobs=1,
    )


def grouped_cv_metrics(train, x_train, n_splits=5):
    """Evaluate the base learners and their stack on held-out geographic groups."""
    folds, _ = geo_folds(train, n_splits)
    rows = []
    model_names = (("xgb", "XGBoost"), ("lgb", "LightGBM"), ("cat", "CatBoost"))
    for fold_number, (fit_indices, valid_indices) in enumerate(folds, start=1):
        fold_train = train.iloc[fit_indices].reset_index(drop=True)
        fold_valid = train.iloc[valid_indices].reset_index(drop=True)
        x_fit = x_train.iloc[fit_indices].reset_index(drop=True)
        x_valid = x_train.iloc[valid_indices].reset_index(drop=True)
        inner_folds, _ = geo_folds(fold_train, n_splits)
        model = stacking_model(inner_folds)
        model.fit(x_fit, np.log(fold_train.unit_price))
        predictions = {
            label: np.exp(model.named_estimators_[name].predict(x_valid))
            for name, label in model_names
        }
        predictions["Stacking"] = np.exp(model.predict(x_valid))
        actual = fold_valid.unit_price.to_numpy()
        for city in ("all", *CITIES):
            mask = np.ones(len(fold_valid), dtype=bool) if city == "all" else fold_valid.city.eq(city).to_numpy()
            for model_name, values in predictions.items():
                rows.append({
                    "fold": fold_number, "city": city, "model": model_name, "n": int(mask.sum()),
                    **measures(actual[mask], values[mask]),
                })
        print(f"Completed geographic CV fold {fold_number}/{n_splits}", flush=True)
    return rows


def ols(train, test):
    columns = ["center_km", "university_km", "area_m2", "year"]

    def design(data, medians):
        data = data.copy()
        data[columns] = data[columns].fillna(medians)
        data["log_unit"] = np.log(data.unit_price)
        data["log_area"] = np.log(data.area_m2)
        data["year_centered"] = data.year - round(float(medians["year"]))
        return data

    medians = train[columns].median()
    # A level absent from training uses the most common known level for this descriptive baseline.
    test = test.copy()
    for col in ("city", "kind"):
        test.loc[~test[col].isin(train[col]), col] = train[col].mode().iloc[0]
    fitting, held_out = design(train, medians), design(test, medians)
    fitted = smf.ols("log_unit ~ center_km + university_km + log_area + year_centered + C(kind) + C(city)", data=fitting).fit()
    bp = float(het_breuschpagan(fitted.resid, fitted.model.exog)[1])
    inference = fitted.get_robustcov_results(cov_type="HC3") if bp < 0.05 else fitted
    intervals = np.asarray(inference.conf_int())
    coefficients = []
    for i, name in enumerate(fitted.model.exog_names):
        estimate = float(inference.params.iloc[i] if hasattr(inference.params, "iloc") else inference.params[i])
        lower, upper = map(float, intervals[i])
        coefficients.append({"term": name, "estimate": estimate, "low": lower, "high": upper,
                             "percent_per_km": 100 * math.expm1(estimate) if name.endswith("_km") else None})
    vif = [{"term": name, "vif": float(variance_inflation_factor(fitted.model.exog, i))}
           for i, name in enumerate(fitted.model.exog_names) if name != "Intercept"]
    return np.exp(fitted.predict(held_out).to_numpy()), {
        "adjusted_r2": float(fitted.rsquared_adj), "breusch_pagan_p": bp,
        "se": "HC3" if bp < 0.05 else "OLS", "coefficients": coefficients, "vif": vif,
    }


def correlations(data):
    # Pearson/Spearman: gộp tin trùng tọa độ bằng trung vị để một vị trí đại diện không bị đếm lặp.
    # Pearson đo liên hệ tuyến tính; Spearman đo liên hệ theo thứ hạng giữa đơn giá và khoảng cách.
    # Bỏ tin thiếu tọa độ, rồi gộp tin cùng vị trí bằng trung vị của giá và khoảng cách.
    x = data.dropna(subset=["latitude", "longitude"]).groupby(["latitude", "longitude"], as_index=False)[
        ["unit_price", "center_km", "university_km"]].median()
    # Dùng seed cố định để lần bootstrap sau có thể lặp lại cùng kết quả.
    rng = np.random.default_rng(SEED)
    # Danh sách kết quả tương quan sẽ trả về giao diện.
    output = []
    # Đo riêng khoảng cách tới đại học và khoảng cách tới trung tâm.
    for feature in ("university_km", "center_km"):
        # Chỉ giữ cặp đơn giá/khoảng cách đầy đủ và chuyển thành mảng số.
        pair = x[["unit_price", feature]].dropna().to_numpy()
        # Bỏ phép kiểm định nếu ít hơn 4 vị trí hoặc khoảng cách không thay đổi.
        if len(pair) < 4 or np.unique(pair[:, 1]).size < 2:
            continue
        # Tách hai cột thành biến giá y và biến khoảng cách.
        y, distance = pair.T
        # Pearson: tính hệ số tương quan tuyến tính giữa đơn giá và khoảng cách.
        pearson = stats.pearsonr(y, distance)
        # Lấy khoảng tin cậy 95% cho hệ số Pearson.
        lo, hi = pearson.confidence_interval(0.95)
        # Ghi hệ số, p-value và khoảng tin cậy Pearson vào kết quả.
        output.append({"feature": feature, "method": "Pearson", "n": len(y), "coefficient": float(pearson.statistic),
                       "p": float(pearson.pvalue), "low": float(lo), "high": float(hi)})
        # Spearman: đo xu hướng đồng biến/nghịch biến theo thứ hạng, không đòi hỏi tuyến tính.
        rho = stats.spearmanr(y, distance)
        # Tạo mẫu bootstrap để ước lượng khoảng tin cậy 95% cho hệ số Spearman.
        samples = []
        # Lấy mẫu lại các vị trí 300 lần có hoàn lại để ước lượng độ bất định.
        for _ in range(300):
            # Sinh chỉ số bootstrap rồi tính Spearman trên mẫu tương ứng.
            i = rng.integers(0, len(y), size=len(y))
            value = stats.spearmanr(y[i], distance[i]).statistic
            # Chỉ lưu hệ số hữu hạn; dữ liệu suy biến có thể sinh NaN.
            if np.isfinite(value):
                samples.append(value)
        # Phân vị 2,5% và 97,5% tạo khoảng bootstrap 95%.
        lo, hi = map(float, np.quantile(samples, [0.025, 0.975]))
        # Ghi hệ số Spearman và khoảng tin cậy vào cùng cấu trúc kết quả.
        output.append({"feature": feature, "method": "Spearman", "n": len(y), "coefficient": float(rho.statistic),
                       "p": float(rho.pvalue), "low": lo, "high": hi})
    # Điều chỉnh p-value theo Holm để hạn chế kết luận dương tính giả khi thử nhiều cặp.
    if output:
        # Ghép từng p-value gốc với p-value đã điều chỉnh tương ứng.
        for row, p in zip(output, multipletests([r["p"] for r in output], method="holm")[1]):
            row["p_holm"] = float(p)
    return output


def district_test(data):
    groups = {name: np.log(g.unit_price.to_numpy()) for name, g in data.groupby("district") if len(g) >= 10}
    if len(groups) < 2:
        return None
    entries = list(groups.values())
    test = stats.kruskal(*entries)
    count = sum(map(len, entries))
    pairs = []
    for (left, a), (right, b) in combinations(groups.items(), 2):
        u = stats.mannwhitneyu(a, b, alternative="two-sided")
        pairs.append({"a": left, "b": right, "p": float(u.pvalue),
                      "rank_biserial": float(2 * u.statistic / (len(a) * len(b)) - 1)})
    for pair, p in zip(pairs, multipletests([r["p"] for r in pairs], method="holm")[1]):
        pair["p_holm"] = float(p)
    return {"groups": len(groups), "n": count,
            "non_normal_groups": sum(1 for values in entries if stats.normaltest(values).pvalue < 0.05),
            "levene_p": float(stats.levene(*entries, center="median").pvalue),
            "statistic": float(test.statistic), "p": float(test.pvalue),
            "epsilon2": max(0.0, float((test.statistic - len(groups) + 1) / (count - len(groups)))),
            "significant_pairs": sum(p["p_holm"] < 0.05 for p in pairs),
            "pairs": sorted(pairs, key=lambda p: p["p_holm"])[:10]}


def apriori(data):
    q1, q3 = data.unit_price.quantile([0.25, 0.75])
    item_rows = defaultdict(set)
    for i, row in enumerate(data.itertuples()):
        rent = "thấp" if row.unit_price <= q1 else "cao" if row.unit_price >= q3 else "trung bình"
        area = "<20" if row.area_m2 < 20 else "20–35" if row.area_m2 <= 35 else "35–60" if row.area_m2 <= 60 else ">60"
        campus = ("<1" if row.university_km < 1 else "1–3" if row.university_km <= 3 else ">3"
                  ) if pd.notna(row.university_km) else "chưa định vị"
        items = [f"Đơn giá={rent}", f"Diện tích={area}", f"Đại học={campus}", f"Loại={row.kind}"]
        items.extend(f"Tiện ích={name}" for name in AMENITIES if getattr(row, name))
        for item in items:
            item_rows[item].add(i)
    n = len(data)
    supports = (0.15, 0.10, 0.05)
    minimum = math.ceil(n * min(supports))
    items = sorted(item for item, matches in item_rows.items() if len(matches) >= minimum)
    counts = {(item,): len(item_rows[item]) for item in items}
    for length in (2, 3):
        for selected in combinations(items, length):
            if any(group not in counts for group in combinations(selected, length - 1)):
                continue
            matches = len(set.intersection(*(item_rows[item] for item in selected)))
            if matches >= minimum:
                counts[selected] = matches
    rules = []
    for selected, count in counts.items():
        for target in ("Đơn giá=cao", "Đơn giá=thấp"):
            if len(selected) < 2 or target not in selected:
                continue
            antecedent = tuple(item for item in selected if item != target)
            confidence = count / counts[antecedent]
            lift = confidence / (counts[(target,)] / n)
            if lift > 1:
                rules.append({"items": list(antecedent), "target": target, "support": count / n,
                              "confidence": confidence, "lift": lift, "n": count})
    return {"q1": float(q1), "q3": float(q3), "n": n, "max_items": 3,
            "thresholds": [{"support": threshold, "itemsets": sum(v / n >= threshold for v in counts.values())}
                           for threshold in supports],
            "rules": sorted(rules, key=lambda r: (r["lift"], r["support"]), reverse=True)[:12]}


# KMeans: gom tin theo vĩ độ, kinh độ và log đơn giá sau khi chuẩn hóa các thang đo.
# Thử k từ 2 đến 6; chọn số cụm có Silhouette cao nhất để tô màu trên bản đồ.
def clusters(data):
    # Chỉ dùng tin có tọa độ; mỗi dòng tương ứng một tin được phân cụm.
    points = data.dropna(subset=["latitude", "longitude"]).copy()
    # Không phân cụm khi số điểm quá ít để chỉ số Silhouette có ý nghĩa.
    if len(points) < 30:
        return None
    # K-MEANS – PHÂN CỤM KHÔNG GIAN
    #Show code 2: Chuẩn bị đầu vào
    X = points[["latitude", "longitude"]].assign(log_unit=np.log(points.unit_price))
    # Chuẩn hóa tọa độ và giá về cùng thang đo để một biến không lấn át biến kia.
    scaled = StandardScaler().fit_transform(X)
    trials, best = [], None
    # K-MEANS – PHÂN CỤM KHÔNG GIAN
    #Show code 3: Thực hiện thuật toán
    for k in range(2, 7):
        # Khởi tạo KMeans với k cụm; n_init thử nhiều tâm khởi tạo, seed giữ kết quả ổn định.
        model = KMeans(n_clusters=k, n_init=5, random_state=SEED)
        # Huấn luyện và gán mỗi tin vào một cụm.
        labels = model.fit_predict(scaled)
        # Silhouette cao hơn biểu thị các cụm tách biệt và gọn hơn trong dữ liệu này.
        value = float(silhouette_score(scaled, labels, sample_size=min(len(labels), 900), random_state=SEED))
        # Lưu Silhouette và inertia để xem chất lượng từng giá trị k đã thử.
        trials.append({"k": k, "silhouette": value, "inertia": float(model.inertia_)})
        # Giữ cấu hình có Silhouette cao nhất làm kết quả cuối cùng.
        if best is None or value > best[0]:
            best = (value, k, labels)
    # Gắn nhãn của cấu hình tốt nhất vào từng tin để bản đồ tô màu theo cụm.
    points["cluster"] = best[2] + 1
    # Tóm tắt quy mô, trung vị đơn giá/khoảng cách và các quận tiêu biểu của mỗi cụm.
    groups = []
    for number, group in points.groupby("cluster"):
        groups.append({"cluster": int(number), "n": len(group), "unit_median": float(group.unit_price.median()),
                       "university_median": float(group.university_km.median()),
                       "districts": group.district.value_counts().head(3).index.tolist()})
    return {"k": best[1], "silhouette": best[0], "trials": trials, "groups": groups,
            "members": {r.id: int(r.cluster) for r in points.itertuples()}}


def error_groups(test, actual, values):
    table = test[["id", "city", "district", "kind", "geocode_level"]].copy()
    table["actual"] = actual
    table["prediction"] = values
    table["residual"] = values - actual
    table["error"] = table.residual.abs()
    groups = {}
    for column in ("district", "kind", "geocode_level"):
        grouped = table.groupby(["city", column]).error.agg(["count", "mean"]).reset_index()
        groups[column] = [{"city": r["city"], "group": r[column], "n": int(r["count"]), "mae": float(r["mean"])}
                          for r in grouped.to_dict("records")]
    return {"groups": groups, "largest": table.nlargest(10, "error").round(3).to_dict("records"),
            "points": table[["city", "actual", "prediction", "residual"]].round(3).to_dict("records")}


def anomaly_inputs(frame, district_medians, city_medians):
    reference = frame.set_index(["city", "district"]).index.map(district_medians).to_numpy(dtype=float)
    reference = np.where(np.isnan(reference), frame.city.map(city_medians), reference)
    return np.column_stack((np.log(frame.unit_price), np.log(frame.area_m2), np.log(frame.unit_price / reference)))


def anomaly_report(train, test):
    reference = train.groupby(["city", "district"]).unit_price.median()
    fallback = train.groupby("city").unit_price.median()
    estimator = IsolationForest(n_estimators=120, contamination=0.08, random_state=SEED, n_jobs=1)
    district_medians = reference.to_dict()
    city_medians = fallback.to_dict()
    estimator.fit(anomaly_inputs(train, district_medians, city_medians))
    training_scores = estimator.decision_function(anomaly_inputs(train, district_medians, city_medians))
    training_inliers = training_scores >= 0
    anomaly = estimator.decision_function(anomaly_inputs(test, district_medians, city_medians))
    result = {}
    for city in CITIES:
        rows = test.loc[test.city.eq(city), ["id", "district", "price_vnd", "area_m2", "unit_price"]].copy()
        rows["score"] = anomaly[test.city.eq(city).to_numpy()]
        flagged = rows[rows.score < 0]
        result[city] = {"n": len(rows), "flagged": len(flagged), "examples": flagged.nsmallest(12, "score").round(4).to_dict("records")}
    return result, {
        "estimator": estimator,
        "district_medians": district_medians,
        "city_medians": city_medians,
        "threshold": 0.0,
    }, training_inliers


def _gwr_design(fit_frame, query_frame):
    medians = fit_frame.loc[:, GWR_FEATURES].median().fillna(0)
    scaler = StandardScaler()
    fit = scaler.fit_transform(fit_frame.loc[:, GWR_FEATURES].fillna(medians))
    query = scaler.transform(query_frame.loc[:, GWR_FEATURES].fillna(medians))
    return np.column_stack((np.ones(len(fit)), fit)), np.column_stack((np.ones(len(query)), query))


def _gwr_predict(train, train_y, query, neighbors):
    train_coordinates = np.radians(train[["latitude", "longitude"]].to_numpy(dtype=float))
    query_coordinates = np.radians(query[["latitude", "longitude"]].to_numpy(dtype=float))
    tree = BallTree(train_coordinates, metric="haversine")
    distances, indices = tree.query(query_coordinates, k=min(neighbors, len(train)))
    train_design = np.stack(train["_gwr_design"].to_numpy())
    query_design = np.stack(query["_gwr_design"].to_numpy())
    local_x = train_design[indices]
    local_y = train_y[indices]
    bandwidth = np.maximum(distances[:, -1:], 1e-9)
    relative = np.minimum(distances / bandwidth, 1.0)
    weights = np.square(1.0 - np.square(relative))
    gram = np.einsum("nki,nkj,nk->nij", local_x, local_x, weights, optimize=True)
    rhs = np.einsum("nki,nk,nk->ni", local_x, local_y, weights, optimize=True)
    gram += np.eye(local_x.shape[-1])[None, :, :] * 1e-7
    coefficients = np.linalg.solve(gram, rhs[..., None])[..., 0]
    return np.einsum("ni,ni->n", query_design, coefficients)


def gwr_report(train, test, x_train, x_test, predictions):
    train_mask = train.geocode_level.isin(("street", "ward")) & train.latitude.notna() & train.longitude.notna()
    test_mask = test.geocode_level.isin(("street", "ward")) & test.latitude.notna() & test.longitude.notna()
    spatial_train = train.loc[train_mask].reset_index(drop=True).copy()
    spatial_x = x_train.loc[train_mask].reset_index(drop=True)
    spatial_test = test.loc[test_mask].reset_index(drop=True).copy()
    spatial_test_x = x_test.loc[test_mask].reset_index(drop=True)
    if len(spatial_train) < max(GWR_BANDWIDTHS) or not len(spatial_test):
        raise ValueError("Not enough road/ward-located rentals for a fair GWR comparison")

    folds, _ = geo_folds(spatial_train, 5)
    cv_mae = {}
    for bandwidth in GWR_BANDWIDTHS:
        errors = []
        for fit_indices, valid_indices in folds:
            fit_rows = spatial_train.iloc[fit_indices].reset_index(drop=True).copy()
            valid_rows = spatial_train.iloc[valid_indices].reset_index(drop=True).copy()
            fit_design, valid_design = _gwr_design(
                spatial_x.iloc[fit_indices].reset_index(drop=True),
                spatial_x.iloc[valid_indices].reset_index(drop=True),
            )
            fit_rows["_gwr_design"] = list(fit_design)
            valid_rows["_gwr_design"] = list(valid_design)
            log_prediction = _gwr_predict(fit_rows, np.log(fit_rows.unit_price.to_numpy()), valid_rows, bandwidth)
            errors.append(mean_absolute_error(valid_rows.unit_price, np.exp(log_prediction)))
        cv_mae[bandwidth] = float(np.mean(errors))

    selected_bandwidth = min(cv_mae, key=cv_mae.get)
    fit_design, query_design = _gwr_design(spatial_x, spatial_test_x)
    spatial_train["_gwr_design"] = list(fit_design)
    spatial_test["_gwr_design"] = list(query_design)
    gwr_prediction = np.exp(_gwr_predict(
        spatial_train, np.log(spatial_train.unit_price.to_numpy()), spatial_test, selected_bandwidth,
    ))
    spatial_actual = spatial_test.unit_price.to_numpy()
    comparison = {}
    for city in ("all", *CITIES):
        mask = np.ones(len(spatial_test), dtype=bool) if city == "all" else spatial_test.city.eq(city).to_numpy()
        rows = []
        for name, values in predictions.items():
            rows.append({"model": name, "n": int(mask.sum()), **measures(spatial_actual[mask], values[test_mask][mask])})
        rows.append({"model": "GWR", "n": int(mask.sum()), **measures(spatial_actual[mask], gwr_prediction[mask])})
        comparison[city] = {"n": int(mask.sum()), "metrics": rows}
    return comparison, {
        "method": "GWR cục bộ, kernel bisquare thích nghi",
        "features": list(GWR_FEATURES),
        "bandwidth_neighbors": int(selected_bandwidth),
        "cv_folds": 5,
        "cv_mae_by_bandwidth": {str(k): v for k, v in cv_mae.items()},
        "train_samples": len(spatial_train),
        "test_samples": len(spatial_test),
        "test_location_levels": ["street", "ward"],
    }


def shap_summary_report(stack, x_test, test, sample_limit=240):
    import shap

    sample = test.sample(n=min(sample_limit, len(test)), random_state=SEED).sort_index()
    positions = sample.index.to_numpy()
    sample_x = x_test.iloc[positions].reset_index(drop=True)
    sample_meta = sample.reset_index(drop=True)
    raw_values = {feature: [] for feature in FEATURES}
    for estimator, weight in zip(stack.estimators_, stack.final_estimator_.coef_):
        prepare = estimator.named_steps["prepare"]
        transformed = prepare.transform(sample_x)
        explanation = shap.TreeExplainer(estimator.named_steps["model"]).shap_values(transformed)
        names = prepare.get_feature_names_out()
        matrix = np.asarray(explanation)
        for index, encoded_name in enumerate(names):
            transform, feature = encoded_name.split("__", 1)
            if transform == "category":
                feature = next(name for name in CATEGORICAL if feature.startswith(name + "_"))
            raw_values[feature] = (
                np.asarray(raw_values[feature]) + matrix[:, index] * weight
                if len(raw_values[feature]) else matrix[:, index] * weight
            )

    summaries = {}
    for city in ("all", *CITIES):
        mask = np.ones(len(sample_meta), dtype=bool) if city == "all" else sample_meta.city.eq(city).to_numpy()
        ranked = sorted(FEATURES, key=lambda feature: float(np.mean(np.abs(raw_values[feature][mask]))), reverse=True)[:10]
        summaries[city] = {
            "method": "TreeSHAP tổng hợp cho Stacking",
            "test_samples": int((test.city.eq(city)).sum()) if city != "all" else len(test),
            "shown_samples": int(mask.sum()),
            "features": [{
                "feature": feature,
                "mean_abs_impact": float(np.mean(np.abs(raw_values[feature][mask]))),
                "points": [{
                    "impact": float(raw_values[feature][idx]),
                    "value": (None if pd.isna(sample_meta.iloc[idx][feature]) else
                              sample_meta.iloc[idx][feature].item() if hasattr(sample_meta.iloc[idx][feature], "item") else
                              sample_meta.iloc[idx][feature]),
                } for idx in np.flatnonzero(mask)],
            } for feature in ranked],
        }
    return summaries


def run(directory=DATA):
    dataset = directory / "rentals.csv"
    frame = pd.read_csv(dataset)
    if len(frame) != 5000 or frame.id.nunique() != len(frame):
        raise ValueError("Expected 5,000 unique rental ads")
    groups = geo_groups(frame)
    splits = (pair for seed in range(SEED, SEED + 12)
              for pair in StratifiedGroupKFold(n_splits=5, shuffle=True, random_state=seed).split(frame, frame.city, groups))
    targets = frame.city.value_counts() / 5

    def distance_to_split(pair):
        counts = frame.iloc[pair[1]].city.value_counts().reindex(targets.index, fill_value=0)
        return abs(len(pair[1]) - len(frame) / 5), float((counts - targets).abs().sum())

    tr, te = min(splits, key=distance_to_split)
    assert set(groups[tr]).isdisjoint(groups[te])
    train_pool, test = frame.iloc[tr].reset_index(drop=True), frame.iloc[te].reset_index(drop=True)
    anomalies, anomaly_bundle, training_inliers = anomaly_report(train_pool, test)
    train = train_pool.loc[training_inliers].reset_index(drop=True)
    train_positions = tr[training_inliers]
    y = np.log(train.unit_price)
    inputs = frame[FEATURES].copy()
    inputs.loc[~frame.geocode_level.isin(["street", "ward"]), list(LOCAL_FEATURES)] = np.nan
    x_train, x_test = inputs.iloc[train_positions].reset_index(drop=True), inputs.iloc[te].reset_index(drop=True)
    actual = test.unit_price.to_numpy()
    removed_anomalies = int((~training_inliers).sum())
    print(f"Training pool {len(train_pool)}; removed {removed_anomalies} anomalies; fit {len(train)} / test {len(test)}", flush=True)
    _, diagnostics = ols(train, test)
    predictions = {}
    cv, _ = geo_folds(train, 5)
    cv_metrics = grouped_cv_metrics(train, x_train)
    stack = stacking_model(cv)
    stack.fit(x_train, y)
    for name, label in (("xgb", "XGBoost"), ("lgb", "LightGBM"), ("cat", "CatBoost")):
        predictions[label] = np.exp(stack.named_estimators_[name].predict(x_test))
    stacked = np.exp(stack.predict(x_test))
    predictions["Stacking"] = stacked
    print("Fit models. Evaluating statistical tests, association rules and spatial clusters", flush=True)
    metrics = {}
    for city in ("all", *CITIES):
        mask = np.ones(len(test), dtype=bool) if city == "all" else test.city.eq(city).to_numpy()
        metrics[city] = [{"model": name, "n": int(mask.sum()), **measures(actual[mask], values[mask])}
                         for name, values in predictions.items()]
    analyses = {}
    for city in CITIES:
        subset = frame[frame.city.eq(city)]
        analyses[city] = {"correlations": correlations(subset), "district_test": district_test(subset),
                          "association": apriori(subset), "clusters": clusters(subset)}
    spatial_comparison, gwr_summary = gwr_report(train, test, x_train, x_test, predictions)
    print("GWR selected bandwidth", gwr_summary["bandwidth_neighbors"], flush=True)
    shap_summary = shap_summary_report(stack, x_test, test)
    result = {
        "dataset_sha256": sha256(dataset.read_bytes()).hexdigest(), "unit": METRIC_UNIT,
        "train_pool": len(train_pool), "train": len(train), "removed_anomalies": removed_anomalies, "test": len(test),
        "anomaly_filter": {"method": "Isolation Forest", "pool_samples": len(train_pool),
                           "removed": removed_anomalies, "used_for_training": len(train)},
        "cv_folds": len(cv), "cv_metrics": cv_metrics, "metrics": metrics,
        "spatial_comparison": spatial_comparison,
        "gwr": gwr_summary, "shap_summary": shap_summary, "ols": diagnostics, "statistics": analyses,
        "params": {"ridge_alpha": float(stack.final_estimator_.alpha_)},
        "error": error_groups(test, actual, stacked), "anomalies": anomalies,
    }
    publish(directory / "model.joblib", lambda p: joblib.dump({"pipeline": stack, "features": FEATURES,
                                                           "dataset_sha256": result["dataset_sha256"],
                                                           "anomaly": anomaly_bundle}, p, compress=3))
    publish(directory / "results.json", lambda p: p.write_text(json.dumps(result, ensure_ascii=False, allow_nan=False), encoding="utf-8"))
    print(json.dumps({"test": len(test), "stacking_mae": round(metrics["all"][-1]["mae"], 2)}, ensure_ascii=False))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--refresh-gis", action="store_true", help="Recalculate local GIS features before training.")
    args = parser.parse_args()
    with threadpool_limits(limits=2):
        if args.refresh_gis:
            with (DATA / "rentals.csv").open(encoding="utf-8-sig", newline="") as stream:
                rows = list(csv.DictReader(stream))
            add_nearby_features(rows)
            with TemporaryDirectory(dir=DATA) as tmp:
                staged = Path(tmp)
                write_rentals(staged / "rentals.csv", rows)
                run(staged)
                for name in ("model.joblib", "results.json", "rentals.csv"):
                    (staged / name).replace(DATA / name)
        else:
            run()
