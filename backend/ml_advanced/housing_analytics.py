from pathlib import Path
import json

import numpy as np
import pandas as pd

import matplotlib
matplotlib.use("Agg")

import matplotlib.pyplot as plt
import seaborn as sns
import squarify

from scipy.stats import spearmanr
from statsmodels.stats.multitest import multipletests

from backend.ml_advanced.housing_pipeline import (
    load_dataset,
    spatial_subset
)

ROOT = Path(__file__).resolve().parents[2]
OUTPUT = ROOT / "data/housing/analytics"

OUTPUT.mkdir(parents=True, exist_ok=True)

plt.rcParams["font.family"] = "DejaVu Sans"
plt.rcParams["axes.unicode_minus"] = False

sns.set_theme(style="whitegrid")

df = load_dataset()
spatial = spatial_subset(df)

df["price_million"] = df["price"] / 1e6
df["price_m2_thousand"] = df["price_per_m2"] / 1000

spatial["price_million"] = spatial["price"] / 1e6
spatial["price_m2_thousand"] = (
    spatial["price_per_m2"] / 1000
)

NOTE = (
    "Nguon: VN Housing 2019-2020 | "
    "Gia thue uoc tinh tu gia ban, ty suat 3%/nam"
)

def save_chart(fig, filename):

    fig.text(
        0.5, 0.015,
        NOTE,
        ha="center",
        fontsize=9,
        color="#64748b"
    )

    fig.tight_layout(rect=[0, 0.04, 1, 1])

    fig.savefig(
        OUTPUT / filename,
        dpi=160,
        bbox_inches="tight",
        facecolor="white"
    )

    plt.close(fig)

    print("DA TAO:", filename, flush=True)


# =====================================================
# 1. BOXPLOT
# =====================================================

order = (
    df.groupby("district")["price_million"]
    .median()
    .sort_values()
    .index
)

fig, ax = plt.subplots(figsize=(15, 12))

sns.boxplot(
    data=df,
    x="price_million",
    y="district",
    order=order,
    color="#60a5fa",
    ax=ax
)

ax.set_title(
    "Phân bố giá thuê ước tính theo quận/huyện",
    fontsize=18,
    fontweight="bold"
)

ax.set_xlabel("Giá thuê (triệu đồng/tháng)")
ax.set_ylabel("Quận/huyện")

save_chart(fig, "boxplot.png")


# =====================================================
# 2. VIOLIN PLOT
# =====================================================

counts = df["district"].value_counts()

valid_districts = counts[
    counts >= 10
].index

violin_df = df[
    df["district"].isin(valid_districts)
].copy()

violin_order = [
    d for d in order
    if d in valid_districts
]

fig, ax = plt.subplots(figsize=(15, 12))

sns.violinplot(
    data=violin_df,
    x="price_million",
    y="district",
    order=violin_order,
    inner="quartile",
    cut=0,
    color="#34d399",
    ax=ax
)

ax.set_title(
    "Mật độ phân bố giá thuê ước tính",
    fontsize=18,
    fontweight="bold"
)

ax.set_xlabel("Giá thuê (triệu đồng/tháng)")
ax.set_ylabel("Quận/huyện có ít nhất 10 mẫu")

save_chart(fig, "violin.png")


# =====================================================
# 3. TREEMAP
# =====================================================

districts = (
    df.groupby("district")
    .agg(
        total=("room_id", "count"),
        average_price=("price", "mean"),
        median_price=("price", "median")
    )
    .reset_index()
    .sort_values("total", ascending=False)
)

labels = [
    f"{row.district}\n{row.total} mẫu"
    if row.total >= 8 else ""
    for row in districts.itertuples()
]

colors = plt.cm.Blues(
    np.linspace(0.35, 0.85, len(districts))
)

fig, ax = plt.subplots(figsize=(16, 10))

squarify.plot(
    sizes=districts["total"],
    label=labels,
    color=colors,
    alpha=0.95,
    pad=True,
    text_kwargs={"fontsize": 10},
    ax=ax
)

ax.set_title(
    "Cơ cấu 1.000 mẫu theo khu vực",
    fontsize=18,
    fontweight="bold"
)

ax.axis("off")

save_chart(fig, "treemap.png")


# =====================================================
# 4. SPATIAL HEATMAP
# =====================================================

fig, ax = plt.subplots(figsize=(13, 10))

heat = ax.hexbin(
    spatial["longitude"],
    spatial["latitude"],
    C=spatial["price_m2_thousand"],
    reduce_C_function=np.median,
    gridsize=25,
    cmap="YlOrRd",
    mincnt=1
)

fig.colorbar(
    heat,
    ax=ax,
    label="Trung vị giá thuê (nghìn đồng/m²/tháng)"
)

ax.set_title(
    "Phân bố không gian giá thuê - 192 mẫu cấp đường",
    fontsize=17,
    fontweight="bold"
)

ax.set_xlabel("Kinh độ")
ax.set_ylabel("Vĩ độ")

ax.set_aspect(
    1 / np.cos(
        np.deg2rad(spatial["latitude"].mean())
    )
)

save_chart(fig, "spatial_heatmap.png")


# =====================================================
# 5. CORRELATION HEATMAP
# =====================================================

basic_columns = {
    "price": "Giá thuê",
    "area": "Diện tích",
    "floors": "Số tầng",
    "bedrooms": "Phòng ngủ",
    "length": "Chiều dài",
    "width": "Chiều rộng"
}

corr = (
    df[list(basic_columns)]
    .rename(columns=basic_columns)
    .corr(method="spearman", min_periods=10)
)

fig, ax = plt.subplots(figsize=(10, 8))

sns.heatmap(
    corr,
    annot=True,
    fmt=".2f",
    cmap="RdBu_r",
    center=0,
    vmin=-1,
    vmax=1,
    square=True,
    ax=ax
)

ax.set_title(
    "Ma trận tương quan Spearman - 1.000 mẫu",
    fontsize=16,
    fontweight="bold"
)

save_chart(fig, "correlation_heatmap.png")


# =====================================================
# 6. GIS CORRELATION HEATMAP
# =====================================================

gis_columns = {
    "price_per_m2": "Giá thuê/m²",
    "area": "Diện tích",
    "center_distance_m": "Cách trung tâm",
    "nearest_university_m": "Cách đại học",
    "nearest_hospital_m": "Cách bệnh viện",
    "nearest_metro_m": "Cách metro",
    "universities_1km": "Số đại học",
    "bus_stops_1km": "Số trạm bus",
    "total_pois_1km": "Tổng POI"
}

gis_corr = (
    spatial[list(gis_columns)]
    .rename(columns=gis_columns)
    .corr(method="spearman", min_periods=10)
)

fig, ax = plt.subplots(figsize=(13, 10))

sns.heatmap(
    gis_corr,
    annot=True,
    fmt=".2f",
    cmap="RdBu_r",
    center=0,
    vmin=-1,
    vmax=1,
    ax=ax
)

ax.set_title(
    "Tương quan đặc trưng GIS - 192 mẫu",
    fontsize=16,
    fontweight="bold"
)

save_chart(fig, "gis_correlation_heatmap.png")


# =====================================================
# 7. HYPOTHESIS TESTING
# =====================================================

# Gom theo toa do de han che viec lap lai
# cung mot vi tri dai dien duong.

test_columns = [
    "price_per_m2",
    "center_distance_m",
    "nearest_university_m",
    "nearest_metro_m",
    "total_pois_1km"
]

locations = (
    spatial.groupby(
        ["latitude", "longitude"]
    )[test_columns]
    .median()
    .reset_index()
)

hypotheses = [
    (
        "H1",
        "Khoảng cách đến trung tâm",
        "center_distance_m"
    ),
    (
        "H2",
        "Khoảng cách đến đại học",
        "nearest_university_m"
    ),
    (
        "H3",
        "Khoảng cách đến metro",
        "nearest_metro_m"
    ),
    (
        "H4",
        "Tổng tiện ích trong 1 km",
        "total_pois_1km"
    )
]

results = []

for code, label, feature in hypotheses:

    subset = locations[
        [feature, "price_per_m2"]
    ].dropna()

    if (
        len(subset) < 10
        or subset[feature].nunique() < 2
        or subset["price_per_m2"].nunique() < 2
    ):
        continue

    rho, p = spearmanr(
        subset[feature],
        subset["price_per_m2"]
    )

    results.append({
        "hypothesis": code,
        "feature": feature,
        "label": label,
        "sample_size": int(len(subset)),
        "spearman_rho": float(rho),
        "p_value": float(p)
    })

if results:

    adjusted = multipletests(
        [r["p_value"] for r in results],
        alpha=0.05,
        method="holm"
    )[1]

    for result, p_adjusted in zip(
        results, adjusted
    ):

        result["p_adjusted"] = float(p_adjusted)
        result["alpha"] = 0.05

        result["reject_h0"] = bool(
            p_adjusted < 0.05
        )

        result["conclusion"] = (
            "Bác bỏ H0"
            if result["reject_h0"]
            else "Chưa đủ bằng chứng bác bỏ H0"
        )

pd.DataFrame(results).to_csv(
    OUTPUT / "hypothesis_tests.csv",
    index=False,
    encoding="utf-8-sig"
)

districts.to_csv(
    OUTPUT / "district_statistics.csv",
    index=False,
    encoding="utf-8-sig"
)

corr.to_csv(
    OUTPUT / "correlation_matrix.csv",
    encoding="utf-8-sig"
)

gis_corr.to_csv(
    OUTPUT / "gis_correlation_matrix.csv",
    encoding="utf-8-sig"
)

summary = {
    "dataset": "HOUSING_1000_V1",
    "total_samples": int(len(df)),
    "spatial_samples": int(len(spatial)),
    "unique_spatial_locations": int(len(locations)),
    "district_count": int(df["district"].nunique()),
    "hypothesis_tests": results,
    "price_source": "estimated_from_sale",
    "analysis_note": (
        "Exploratory analysis. "
        "Historical estimated rent and approximate "
        "road coordinates. Correlation does not "
        "establish causation."
    ),
    "charts": [
        "boxplot.png",
        "violin.png",
        "treemap.png",
        "spatial_heatmap.png",
        "correlation_heatmap.png",
        "gis_correlation_heatmap.png"
    ]
}

(OUTPUT / "summary.json").write_text(
    json.dumps(
        summary,
        ensure_ascii=False,
        indent=2
    ),
    encoding="utf-8"
)

print("=" * 60)
print("BUOC 119.2 HOAN THANH")
print("=" * 60)

print("Tong mau:", len(df))
print("Mau GIS:", len(spatial))
print("Vi tri GIS phan biet:", len(locations))

print("KET QUA KIEM DINH:")

for result in results:

    print(
        result["hypothesis"],
        "| rho =", round(result["spearman_rho"], 4),
        "| p =", round(result["p_value"], 6),
        "| p_holm =", round(result["p_adjusted"], 6),
        "| Reject H0 =", result["reject_h0"]
    )

print("Thu muc ket qua:", OUTPUT)
print("=" * 60)
