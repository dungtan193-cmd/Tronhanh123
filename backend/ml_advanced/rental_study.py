"""Fit and audit the models and statistics on the shared rental dataset."""
from collections import defaultdict
from hashlib import sha256
from itertools import combinations
import json
import math

from catboost import CatBoostRegressor
import joblib
from lightgbm import LGBMRegressor
import numpy as np
import pandas as pd
from scipy import stats
from sklearn.base import clone
from sklearn.cluster import KMeans
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import IsolationForest, StackingRegressor
from sklearn.impute import SimpleImputer
from sklearn.inspection import permutation_importance
from sklearn.linear_model import RidgeCV
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score, silhouette_score
from sklearn.model_selection import GridSearchCV, StratifiedGroupKFold
from sklearn.neighbors import KNeighborsRegressor
from sklearn.pipeline import Pipeline, make_pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler
from sklearn.tree import DecisionTreeRegressor
import statsmodels.formula.api as smf
from statsmodels.stats.diagnostic import het_breuschpagan
from statsmodels.stats.multitest import multipletests
from statsmodels.stats.outliers_influence import variance_inflation_factor
from threadpoolctl import threadpool_limits
from xgboost import XGBRegressor

from backend.rental_study_data import AMENITIES, CITIES, DATA, publish, street_key, ward_key

SEED = 42
NUMERIC = ["area_m2", "year", "month", "center_km", "university_km", "universities_1km", *AMENITIES]
CATEGORICAL = ["city", "district", "kind"]
FEATURES = NUMERIC + CATEGORICAL
METRIC_UNIT = "nghìn đồng/m²/tháng"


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


def score(estimator, X, y):
    return -mean_absolute_error(np.exp(y), np.exp(estimator.predict(X)))


def measures(actual, predicted):
    return {
        "mae": float(mean_absolute_error(actual, predicted)),
        "rmse": float(np.sqrt(mean_squared_error(actual, predicted))),
        "r2": float(r2_score(actual, predicted)),
    }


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
    # Collapse coincident geocodes to medians so a district or street proxy is counted once.
    x = data.dropna(subset=["latitude", "longitude"]).groupby(["latitude", "longitude"], as_index=False)[
        ["unit_price", "center_km", "university_km"]].median()
    rng = np.random.default_rng(SEED)
    output = []
    for feature in ("university_km", "center_km"):
        pair = x[["unit_price", feature]].dropna().to_numpy()
        if len(pair) < 4 or np.unique(pair[:, 1]).size < 2:
            continue
        y, distance = pair.T
        pearson = stats.pearsonr(y, distance)
        lo, hi = pearson.confidence_interval(0.95)
        output.append({"feature": feature, "method": "Pearson", "n": len(y), "coefficient": float(pearson.statistic),
                       "p": float(pearson.pvalue), "low": float(lo), "high": float(hi)})
        rho = stats.spearmanr(y, distance)
        samples = []
        for _ in range(300):
            i = rng.integers(0, len(y), size=len(y))
            value = stats.spearmanr(y[i], distance[i]).statistic
            if np.isfinite(value):
                samples.append(value)
        lo, hi = map(float, np.quantile(samples, [0.025, 0.975]))
        output.append({"feature": feature, "method": "Spearman", "n": len(y), "coefficient": float(rho.statistic),
                       "p": float(rho.pvalue), "low": lo, "high": hi})
    if output:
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


def clusters(data):
    points = data.dropna(subset=["latitude", "longitude"]).copy()
    if len(points) < 30:
        return None
    X = points[["latitude", "longitude"]].assign(log_unit=np.log(points.unit_price))
    scaled = StandardScaler().fit_transform(X)
    trials, best = [], None
    for k in range(2, 7):
        model = KMeans(n_clusters=k, n_init=5, random_state=SEED)
        labels = model.fit_predict(scaled)
        value = float(silhouette_score(scaled, labels, sample_size=min(len(labels), 900), random_state=SEED))
        trials.append({"k": k, "silhouette": value, "inertia": float(model.inertia_)})
        if best is None or value > best[0]:
            best = (value, k, labels)
    points["cluster"] = best[2] + 1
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


def anomaly_report(train, test):
    reference = train.groupby(["city", "district"]).unit_price.median()
    fallback = train.groupby("city").unit_price.median()

    def inputs(frame):
        comparison = frame.set_index(["city", "district"]).index.map(reference).to_numpy(dtype=float)
        comparison = np.where(np.isnan(comparison), frame.city.map(fallback), comparison)
        return np.column_stack((np.log(frame.unit_price), np.log(frame.area_m2), np.log(frame.unit_price / comparison)))

    estimator = IsolationForest(n_estimators=120, contamination=0.08, random_state=SEED, n_jobs=1)
    estimator.fit(inputs(train))
    anomaly = estimator.decision_function(inputs(test))
    result = {}
    for city in CITIES:
        rows = test.loc[test.city.eq(city), ["id", "district", "price_vnd", "area_m2", "unit_price"]].copy()
        rows["score"] = anomaly[test.city.eq(city).to_numpy()]
        flagged = rows[rows.score < 0]
        result[city] = {"n": len(rows), "flagged": len(flagged), "examples": flagged.nsmallest(12, "score").round(4).to_dict("records")}
    return result


def run():
    dataset = DATA / "rentals.csv"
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
    train, test = frame.iloc[tr].reset_index(drop=True), frame.iloc[te].reset_index(drop=True)
    y = np.log(train.unit_price)
    x_train, x_test = train[FEATURES], test[FEATURES]
    actual = test.unit_price.to_numpy()
    print(f"Train {len(train)} / test {len(test)}, location groups separated", flush=True)
    references = train.groupby(["city", "district"]).unit_price.median()
    fallback = train.groupby("city").unit_price.median()
    baseline = test.set_index(["city", "district"]).index.map(references).to_numpy(dtype=float)
    ols_values, diagnostics = ols(train, test)
    predictions = {"Trung vị quận": np.where(np.isnan(baseline), test.city.map(fallback), baseline), "OLS": ols_values}
    cv, _ = geo_folds(train, 4)
    tree = GridSearchCV(regression(DecisionTreeRegressor(random_state=SEED, min_samples_leaf=8)),
                        {"model__max_depth": [4, 7, 10]}, cv=cv, scoring=score, n_jobs=1)
    knn = GridSearchCV(regression(KNeighborsRegressor(weights="distance", n_jobs=1)),
                        {"model__n_neighbors": [10, 25, 45]}, cv=cv, scoring=score, n_jobs=1)
    for name, tuning in (("Cây hồi quy", tree), ("k-NN", knn)):
        tuning.fit(x_train, y)
        predictions[name] = np.exp(tuning.predict(x_test))
    base = [
        ("xgb", regression(XGBRegressor(n_estimators=130, max_depth=4, learning_rate=0.045, subsample=0.9,
                                        colsample_bytree=0.9, random_state=SEED, n_jobs=1))),
        ("lgb", regression(LGBMRegressor(n_estimators=130, max_depth=5, num_leaves=17, learning_rate=0.045,
                                        random_state=SEED, n_jobs=1, verbosity=-1))),
        ("cat", regression(CatBoostRegressor(iterations=130, depth=5, learning_rate=0.045, random_seed=SEED,
                                             thread_count=1, verbose=False, allow_writing_files=False))),
    ]
    stack = StackingRegressor(estimators=base, final_estimator=RidgeCV(alphas=[0.01, 0.1, 1, 10]), cv=cv, n_jobs=1)
    stack.fit(x_train, y)
    for name, label in (("xgb", "XGBoost"), ("lgb", "LightGBM"), ("cat", "CatBoost")):
        predictions[label] = np.exp(stack.named_estimators_[name].predict(x_test))
    stacked = np.exp(stack.predict(x_test))
    predictions["Stacking"] = stacked
    print("Fit models. Evaluating statistical tests, association rules and spatial clusters", flush=True)
    importance = permutation_importance(stack, x_test, np.log(actual), scoring=score, random_state=SEED, n_repeats=3, n_jobs=1)
    no_amenities = regression(clone(tree.best_estimator_.named_steps["model"]), [c for c in NUMERIC if c not in AMENITIES])
    no_amenities.fit(x_train, y)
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
    result = {
        "dataset_sha256": sha256(dataset.read_bytes()).hexdigest(), "unit": METRIC_UNIT, "train": len(train), "test": len(test),
        "cv_folds": len(cv), "metrics": metrics, "ols": diagnostics, "statistics": analyses,
        "params": {"tree": tree.best_params_["model__max_depth"], "knn": knn.best_params_["model__n_neighbors"],
                   "ridge_alpha": float(stack.final_estimator_.alpha_)},
        "importance": sorted([{"feature": f, "delta_mae": float(v)} for f,v in zip(FEATURES, importance.importances_mean)],
                             key=lambda row: row["delta_mae"], reverse=True),
        "error": error_groups(test, actual, stacked), "anomalies": anomaly_report(train, test),
        "ablation": {"mae_with_amenities": float(mean_absolute_error(actual, predictions["Cây hồi quy"])),
                     "mae_without_amenities": float(mean_absolute_error(actual, np.exp(no_amenities.predict(x_test))))},
    }
    publish(DATA / "model.joblib", lambda p: joblib.dump({"pipeline": stack, "features": FEATURES,
                                                           "dataset_sha256": result["dataset_sha256"]}, p, compress=3))
    publish(DATA / "results.json", lambda p: p.write_text(json.dumps(result, ensure_ascii=False, allow_nan=False), encoding="utf-8"))
    print(json.dumps({"test": len(test), "stacking_mae": round(metrics["all"][-1]["mae"], 2)}, ensure_ascii=False))


if __name__ == "__main__":
    with threadpool_limits(limits=2):
        run()
