import json
import joblib
import numpy as np
import pandas as pd

from sklearn.compose import ColumnTransformer
from sklearn.preprocessing import StandardScaler, OneHotEncoder
from sklearn.impute import SimpleImputer
from sklearn.pipeline import Pipeline
from sklearn.neural_network import MLPRegressor
from sklearn.model_selection import KFold
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score

from backend.ml_advanced.housing_pipeline_v2 import (
    load_dataset, split_dataset, FEATURES,
    NUMERIC_FEATURES, CATEGORICAL_FEATURES, OUTPUT
)

df = load_dataset()
train, test = split_dataset(df)

SCALE = 1000000

def metrics(y, pred):
    return {
        "MAE": float(mean_absolute_error(y, pred)),
        "RMSE": float(np.sqrt(mean_squared_error(y, pred))),
        "R2": float(r2_score(y, pred))
    }

def build_dnn():

    preprocessor = ColumnTransformer([
        ("numeric", Pipeline([
            ("imputer", SimpleImputer(
                strategy="median",
                keep_empty_features=True
            )),
            ("scaler", StandardScaler())
        ]), NUMERIC_FEATURES),

        ("categorical", OneHotEncoder(
            handle_unknown="ignore",
            sparse_output=False
        ), CATEGORICAL_FEATURES)
    ])

    return Pipeline([
        ("preprocessor", preprocessor),

        ("model", MLPRegressor(
            hidden_layer_sizes=(64, 32, 16),
            activation="relu",
            solver="adam",
            alpha=0.01,
            learning_rate_init=0.001,
            batch_size=32,
            max_iter=500,
            early_stopping=True,
            validation_fraction=0.15,
            n_iter_no_change=30,
            random_state=42
        ))
    ])

cv = KFold(
    n_splits=5,
    shuffle=True,
    random_state=42
)

oof = np.zeros(len(train))
folds = []

for fold, (tr, va) in enumerate(cv.split(train), 1):

    print("DNN FOLD", fold, "/ 5", flush=True)

    model = build_dnn()

    model.fit(
        train.iloc[tr][FEATURES],
        train.iloc[tr]["price"] / SCALE
    )

    pred = np.maximum(
        0,
        model.predict(train.iloc[va][FEATURES]) * SCALE
    )

    oof[va] = pred

    folds.append({
        "fold": fold,
        "model": "DNN",
        **metrics(train.iloc[va]["price"], pred)
    })

model = build_dnn()

model.fit(
    train[FEATURES],
    train["price"] / SCALE
)

pred = np.maximum(
    0,
    model.predict(test[FEATURES]) * SCALE
)

joblib.dump({
    "model": model,
    "features": FEATURES,
    "scale": SCALE
}, OUTPUT / "housing_dnn.joblib")

comparison = pd.DataFrame([
    {
        "model": "DNN",
        "evaluation": "CV_OOF",
        **metrics(train["price"], oof)
    },
    {
        "model": "DNN",
        "evaluation": "HOLDOUT_TEST",
        **metrics(test["price"], pred)
    }
])

comparison.to_csv(
    OUTPUT / "dnn_comparison.csv",
    index=False
)

pd.DataFrame(folds).to_csv(
    OUTPUT / "dnn_fold_metrics.csv",
    index=False
)

for data, predictions, filename in [
    (train, oof, "dnn_oof_predictions.csv"),
    (test, pred, "dnn_test_predictions.csv")
]:

    report = data[["room_id", "price"]].copy()
    report["DNN"] = predictions

    report.to_csv(OUTPUT / filename, index=False)

network = model.named_steps["model"]

summary = {
    "model": "DNN",
    "hidden_layers": [64, 32, 16],
    "activation": "ReLU",
    "optimizer": "Adam",
    "epochs": int(network.n_iter_),
    "loss_curve": [
        float(v) for v in network.loss_curve_
    ],
    "train_samples": len(train),
    "test_samples": len(test),
    "cv_folds": 5
}

with open(
    OUTPUT / "dnn_summary.json",
    "w", encoding="utf-8"
) as f:
    json.dump(summary, f, indent=2)

print("\n===== DNN RESULTS =====")
print(comparison.to_string(index=False))
print("DNN TRAINING COMPLETE")
