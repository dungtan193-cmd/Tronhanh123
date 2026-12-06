import json
import joblib
import shap
import numpy as np
import pandas as pd
import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt

from backend.ml_advanced.housing_pipeline_v2 import (
    load_dataset, split_dataset, FEATURES,
    NUMERIC_FEATURES, CATEGORICAL_FEATURES, OUTPUT
)

df = load_dataset()
train, test = split_dataset(df)

bundle = joblib.load(OUTPUT / "advanced_models.joblib")

SCALE = bundle["scale"]

folder = OUTPUT / "shap"
folder.mkdir(exist_ok=True)

all_values = {}
all_bases = {}
all_predictions = {}
all_adjustments = {}

for name in bundle["model_names"]:

    print("SHAP:", name, flush=True)

    pipeline = bundle["models"][name]

    pre = pipeline.named_steps["preprocessor"]
    model = pipeline.named_steps["model"]

    X = pre.transform(df[FEATURES])

    explainer = shap.TreeExplainer(model)

    values = np.asarray(
        explainer.shap_values(X)
    ) * SCALE

    base = float(
        np.asarray(explainer.expected_value).reshape(-1)[0]
    ) * SCALE

    grouped = np.zeros((len(df), len(FEATURES)))

    grouped[:, :len(NUMERIC_FEATURES)] = (
        values[:, :len(NUMERIC_FEATURES)]
    )

    encoder = pre.named_transformers_[
        "categorical"
    ].named_steps["encoder"]

    offset = len(NUMERIC_FEATURES)

    for i, categories in enumerate(encoder.categories_):

        count = len(categories)

        grouped[:, len(NUMERIC_FEATURES) + i] = (
            values[:, offset:offset + count].sum(axis=1)
        )

        offset += count

    assert offset == values.shape[1]

    raw = pipeline.predict(df[FEATURES]) * SCALE

    np.testing.assert_allclose(
        base + grouped.sum(axis=1),
        raw,
        rtol=1e-4,
        atol=100
    )

    pred = np.maximum(0, raw)

    all_values[name] = grouped
    all_bases[name] = base
    all_predictions[name] = pred
    all_adjustments[name] = pred - raw

names = bundle["model_names"]
weights = bundle["meta"].coef_

all_values["Stacking"] = sum(
    w * all_values[n]
    for w, n in zip(weights, names)
)

all_bases["Stacking"] = float(
    bundle["meta"].intercept_ * SCALE
    + sum(
        w * all_bases[n]
        for w, n in zip(weights, names)
    )
)

base_predictions = np.column_stack([
    all_predictions[n] for n in names
])

raw_stack = bundle["meta"].predict(
    base_predictions / SCALE
) * SCALE

all_predictions["Stacking"] = np.maximum(0, raw_stack)

all_adjustments["Stacking"] = (
    sum(
        w * all_adjustments[n]
        for w, n in zip(weights, names)
    )
    + all_predictions["Stacking"] - raw_stack
)

mask = df["dataset_split"].eq("test").to_numpy()

for name, values in all_values.items():

    key = name.lower()
    base = all_bases[name]
    pred = all_predictions[name]
    adjustment = all_adjustments[name]

    np.testing.assert_allclose(
        base + values.sum(axis=1) + adjustment,
        pred,
        rtol=1e-4,
        atol=100
    )

    importance = pd.DataFrame({
        "feature": FEATURES,
        "mean_abs_shap_vnd": np.abs(values[mask]).mean(axis=0)
    })

    importance = importance.sort_values(
        "mean_abs_shap_vnd",
        ascending=False
    )

    importance.to_csv(
        folder / f"{key}_importance.csv",
        index=False
    )

    rows = []

    for i, room in df.iterrows():

        total = np.abs(values[i]).sum()

        for j, feature in enumerate(FEATURES):

            value = values[i, j]

            rows.append({
                "room_id": int(room["room_id"]),
                "feature": feature,
                "feature_value": room[feature],
                "shap_vnd": float(value),
                "contribution_percent": float(
                    value / total * 100 if total else 0
                ),
                "base_value": base,
                "prediction": float(pred[i]),
                "clipping_adjustment": float(adjustment[i])
            })

    pd.DataFrame(rows).to_csv(
        folder / f"{key}_local.csv",
        index=False,
        encoding="utf-8-sig"
    )

    plt.figure()

    shap.summary_plot(
        values[mask],
        feature_names=FEATURES,
        max_display=24,
        show=False
    )

    plt.tight_layout()

    plt.savefig(
        folder / f"{key}_summary.png",
        dpi=160,
        bbox_inches="tight"
    )

    plt.close("all")

    i = int(np.flatnonzero(mask)[0])

    explanation = shap.Explanation(
        values=np.append(values[i], adjustment[i]),
        base_values=base,
        feature_names=FEATURES + ["clipping_adjustment"]
    )

    shap.plots.waterfall(
        explanation,
        max_display=15,
        show=False
    )

    plt.savefig(
        folder / f"{key}_waterfall.png",
        dpi=160,
        bbox_inches="tight"
    )

    plt.close("all")

    print("COMPLETE:", name)

comparison = pd.concat([
    pd.read_csv(OUTPUT / "model_comparison.csv"),
    pd.read_csv(OUTPUT / "dnn_comparison.csv")
], ignore_index=True)

gwr_path = OUTPUT.parent / "models/gwr_comparison.csv"

if not gwr_path.exists():
    matches = list(OUTPUT.parent.rglob("gwr_comparison.csv"))
    if len(matches) == 1:
        gwr_path = matches[0]

if gwr_path.exists():

    gwr = pd.read_csv(gwr_path)

    gwr = gwr[gwr["model"].isin(["GWR", "OLS"])]

    comparison = pd.concat(
        [comparison, gwr],
        ignore_index=True
    )

else:
    print("WARNING: GWR comparison file not found")

comparison.to_csv(
    OUTPUT / "final_comparison.csv",
    index=False
)

print("\n===== FINAL COMPARISON =====")
print(comparison.to_string(index=False))

print("\nSHAP FEATURES:", len(FEATURES))
print("SHAP SAMPLES:", len(df))
print("BUOC 134-135 HOAN THANH")
