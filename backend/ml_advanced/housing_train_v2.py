import json
import time
import joblib
import numpy as np
import pandas as pd

from sklearn.base import clone
from sklearn.compose import ColumnTransformer
from sklearn.preprocessing import OneHotEncoder
from sklearn.impute import SimpleImputer
from sklearn.pipeline import Pipeline
from sklearn.ensemble import IsolationForest
from sklearn.linear_model import RidgeCV
from sklearn.model_selection import KFold
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score

from xgboost import XGBRegressor
from lightgbm import LGBMRegressor
from catboost import CatBoostRegressor

from backend.ml_advanced.housing_pipeline_v2 import (
    load_dataset, split_dataset, FEATURES,
    NUMERIC_FEATURES, CATEGORICAL_FEATURES, OUTPUT
)

start = time.time()
SEED = 42
SCALE = 1000000

df = load_dataset()
train, test = split_dataset(df)

def metrics(y, pred):
    return {
        "MAE": float(mean_absolute_error(y, pred)),
        "RMSE": float(np.sqrt(mean_squared_error(y, pred))),
        "R2": float(r2_score(y, pred))
    }

def anomaly_features(data, reference):

    result = data[NUMERIC_FEATURES].copy()

    ppm = data["price"] / data["area"]

    median = data["district"].map(
        reference["district"]
    ).fillna(reference["global"])

    result["log_price"] = np.log1p(data["price"])
    result["log_price_m2"] = np.log1p(ppm)
    result["district_price_ratio"] = ppm / median

    return result

def fit_anomaly(data):

    ppm = data["price"] / data["area"]

    reference = {
        "district": ppm.groupby(data["district"]).median().to_dict(),
        "global": float(ppm.median())
    }

    model = Pipeline([
        ("imputer", SimpleImputer(
            strategy="median",
            keep_empty_features=True
        )),
        ("model", IsolationForest(
            n_estimators=300,
            contamination=0.10,
            random_state=SEED,
            n_jobs=2
        ))
    ])

    model.fit(anomaly_features(data, reference))

    return model, reference

def detect(data, model, reference):

    x = anomaly_features(data, reference)

    return model.predict(x) == -1

def build_models():

    preprocessor = ColumnTransformer([
        ("numeric", SimpleImputer(
            strategy="median",
            keep_empty_features=True
        ), NUMERIC_FEATURES),

        ("categorical", Pipeline([
            ("imputer", SimpleImputer(
                strategy="most_frequent"
            )),
            ("encoder", OneHotEncoder(
                handle_unknown="ignore",
                sparse_output=False
            ))
        ]), CATEGORICAL_FEATURES)
    ])

    models = {
        "XGBoost": XGBRegressor(
            n_estimators=300,
            max_depth=4,
            learning_rate=0.04,
            subsample=0.85,
            colsample_bytree=0.85,
            random_state=SEED,
            n_jobs=2
        ),

        "LightGBM": LGBMRegressor(
            n_estimators=300,
            max_depth=5,
            num_leaves=15,
            learning_rate=0.04,
            random_state=SEED,
            verbosity=-1,
            n_jobs=2
        ),

        "CatBoost": CatBoostRegressor(
            iterations=300,
            depth=5,
            learning_rate=0.04,
            random_seed=SEED,
            verbose=False,
            thread_count=2,
            allow_writing_files=False
        )
    }

    return {
        name: Pipeline([
            ("preprocessor", clone(preprocessor)),
            ("model", model)
        ])
        for name, model in models.items()
    }

def predict(model, data):
    return np.maximum(
        0, model.predict(data[FEATURES]) * SCALE
    )

names = ["XGBoost", "LightGBM", "CatBoost"]

def fit_stacking(data):

    data = data.reset_index(drop=True)

    oof = np.zeros((len(data), 3))

    cv = KFold(
        n_splits=5,
        shuffle=True,
        random_state=SEED
    )

    for tr, va in cv.split(data):

        a = data.iloc[tr]
        b = data.iloc[va]

        anomaly, reference = fit_anomaly(a)

        clean = a.loc[
            ~detect(a, anomaly, reference)
        ]

        models = build_models()

        for j, name in enumerate(names):

            models[name].fit(
                clean[FEATURES],
                clean["price"] / SCALE
            )

            oof[va, j] = predict(models[name], b)

    meta = RidgeCV(
        alphas=[0.001, 0.01, 0.1, 1, 10, 100]
    )

    meta.fit(
        oof / SCALE,
        data["price"] / SCALE
    )

    anomaly, reference = fit_anomaly(data)

    clean = data.loc[
        ~detect(data, anomaly, reference)
    ]

    models = build_models()

    for model in models.values():

        model.fit(
            clean[FEATURES],
            clean["price"] / SCALE
        )

    return {
        "models": models,
        "meta": meta,
        "anomaly": anomaly,
        "reference": reference,
        "features": FEATURES,
        "clean_samples": len(clean),
        "scale": SCALE,
        "model_names": names
    }

def predict_all(bundle, data):

    base = np.column_stack([
        predict(bundle["models"][name], data)
        for name in names
    ])

    stacking = np.maximum(
        0,
        bundle["meta"].predict(base / SCALE) * SCALE
    )

    return np.column_stack([base, stacking])

all_names = names + ["Stacking"]

outer = KFold(
    n_splits=5,
    shuffle=True,
    random_state=SEED
)

oof = np.zeros((len(train), 4))
fold_results = []

for fold, (tr, va) in enumerate(
    outer.split(train), 1
):

    print("TRAINING FOLD", fold, "/ 5", flush=True)

    bundle = fit_stacking(train.iloc[tr])

    pred = predict_all(bundle, train.iloc[va])

    oof[va] = pred

    for j, name in enumerate(all_names):

        fold_results.append({
            "fold": fold,
            "model": name,
            **metrics(
                train.iloc[va]["price"],
                pred[:, j]
            )
        })

print("TRAINING FINAL MODELS", flush=True)

bundle = fit_stacking(train)

test_pred = predict_all(bundle, test)

comparison = []

for j, name in enumerate(all_names):

    comparison.append({
        "model": name,
        "evaluation": "NESTED_CV_OOF",
        **metrics(train["price"], oof[:, j])
    })

    comparison.append({
        "model": name,
        "evaluation": "HOLDOUT_TEST",
        **metrics(test["price"], test_pred[:, j])
    })

result = pd.DataFrame(comparison)

result.to_csv(
    OUTPUT / "model_comparison.csv",
    index=False
)

pd.DataFrame(fold_results).to_csv(
    OUTPUT / "fold_metrics.csv",
    index=False
)

for data, predictions, filename in [
    (train, oof, "oof_predictions.csv"),
    (test, test_pred, "test_predictions.csv")
]:

    report = data[
        ["room_id", "district", "price"]
    ].copy()

    for j, name in enumerate(all_names):
        report[name] = predictions[:, j]

    report.to_csv(
        OUTPUT / filename,
        index=False,
        encoding="utf-8-sig"
    )

anomalies = df[
    ["room_id", "district", "price", "area", "dataset_split"]
].copy()

anomalies["anomaly_score"] = bundle[
    "anomaly"
].decision_function(
    anomaly_features(df, bundle["reference"])
)

anomalies["is_anomaly"] = (
    anomalies["anomaly_score"] < 0
)

anomalies.to_csv(
    OUTPUT / "anomalies.csv",
    index=False,
    encoding="utf-8-sig"
)

weights = pd.DataFrame({
    "model": names,
    "weight": bundle["meta"].coef_
})

weights.to_csv(
    OUTPUT / "stacking_weights.csv",
    index=False
)

joblib.dump(
    bundle,
    OUTPUT / "advanced_models.joblib"
)

summary = {
    "total_samples": len(df),
    "train_samples": len(train),
    "test_samples": len(test),
    "features": len(FEATURES),
    "clean_train_samples": bundle["clean_samples"],
    "anomalies": int(anomalies["is_anomaly"].sum()),
    "outer_folds": 5,
    "inner_folds": 5,
    "ridge_alpha": float(bundle["meta"].alpha_),
    "ridge_intercept_vnd": float(
        bundle["meta"].intercept_ * SCALE
    ),
    "training_seconds": round(time.time()-start, 2),
    "price_source": "estimated_from_sale",
    "location_source": "simulated_osm"
}

with open(
    OUTPUT / "training_summary.json",
    "w", encoding="utf-8"
) as f:
    json.dump(summary, f, indent=2)

print("\n===== MODEL COMPARISON =====")
print(result.to_string(index=False))

print("\n===== STACKING WEIGHTS =====")
print(weights.to_string(index=False))

print("\n===== TRAINING SUMMARY =====")
print(json.dumps(summary, indent=2))

print("\nBUOC 129-131 HOAN THANH")
