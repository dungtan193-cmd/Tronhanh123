from pathlib import Path
import pandas as pd
import numpy as np
import re

ROOT = Path(__file__).resolve().parents[1] / "data" / "housing"
SOURCE = ROOT / "VN_housing_dataset.csv.zip"
SEED = 42

raw = pd.read_csv(SOURCE)

print("Du lieu goc:", len(raw))

raw["source_id"] = np.arange(len(raw))

raw = raw.drop_duplicates(
    subset=[
        c for c in raw.columns
        if c not in ["Unnamed: 0", "source_id"]
    ]
).copy()

def number(value):
    if pd.isna(value):
        return np.nan

    text = str(value).strip().replace(",", ".")
    match = re.search(r"\d+(?:\.\d+)?", text)

    return float(match.group()) if match else np.nan

def price_number(value):
    if pd.isna(value):
        return np.nan

    text = str(value).lower().strip()
    value = number(text)

    if "tỷ" in text or "tỉ" in text:
        return value * 1_000_000_000

    if "triệu" in text:
        return value * 1_000_000

    if "nghìn" in text or "ngàn" in text:
        return value * 1_000

    if "đ" in text:
        return value

    return np.nan

df = pd.DataFrame({
    "source_id": raw["source_id"],
    "recorded_date": pd.to_datetime(
        raw["Ngày"], errors="coerce"
    ),
    "address": raw["Địa chỉ"],
    "district": raw["Quận"],
    "ward": raw["Huyện"],
    "house_type": raw["Loại hình nhà ở"],
    "legal_status": raw["Giấy tờ pháp lý"],
    "floors": raw["Số tầng"].map(number),
    "bedrooms": raw["Số phòng ngủ"].map(number),
    "area": raw["Diện tích"].map(number),
    "length": raw["Dài"].map(number),
    "width": raw["Rộng"].map(number),
    "sale_price_per_m2": raw["Giá/m2"].map(
        price_number
    )
})

df.loc[
    raw["Số phòng ngủ"].astype(str).str.contains(
        "nhiều hơn", case=False, na=False
    ),
    "bedrooms"
] = np.nan

df = df.dropna(
    subset=[
        "district",
        "address",
        "area",
        "sale_price_per_m2"
    ]
)

df = df[
    (df["area"] > 0) &
    (df["sale_price_per_m2"] > 0)
].copy()

df["district"] = df["district"].str.strip()

df["district"] = df["district"].str.replace(
    r"^(Quận|Huyện|Thị xã)\s+",
    "",
    regex=True
)

for col in [
    "floors", "bedrooms", "length", "width"
]:
    df.loc[df[col] <= 0, col] = np.nan

df["sale_price"] = (
    df["area"] * df["sale_price_per_m2"]
)

df["rental_yield"] = 0.03

df["price"] = (
    df["sale_price"] * df["rental_yield"] / 12
).round(0)

df["price_per_m2"] = (
    df["price"] / df["area"]
)

df["price_source"] = "estimated_from_sale"

df["latitude"] = np.nan
df["longitude"] = np.nan

df = df[
    np.isfinite(df["price"]) &
    (df["price"] > 0)
].copy()

df.to_csv(
    ROOT / "housing_clean.csv",
    index=False,
    encoding="utf-8-sig"
)

print("Du lieu sau lam sach:", len(df))

# Phan bo han ngach can bang theo quan huyen
counts = df.groupby("district").size()

quota = {
    district: 0
    for district in counts.index
}

remaining = 1000

if len(df) < 1000:
    raise RuntimeError("Khong du 1000 mau hop le")

while remaining > 0:
    for district in counts.index:

        if remaining == 0:
            break

        if quota[district] < counts[district]:
            quota[district] += 1
            remaining -= 1

# Lay mau trong tung khu vuc, trai deu theo gia
parts = []
rng = np.random.default_rng(SEED)

for district, n in quota.items():

    group = df[
        df["district"] == district
    ].sort_values("price").reset_index(drop=True)

    bins = np.array_split(
        np.arange(len(group)), n
    )

    selected = [
        int(rng.choice(b))
        for b in bins if len(b)
    ]

    parts.append(group.iloc[selected])

sample = pd.concat(
    parts, ignore_index=True
).sample(
    frac=1, random_state=SEED
).reset_index(drop=True)

sample.insert(
    0, "sample_id", np.arange(1, 1001)
)

# Chia train/test theo khu vuc
groups = sample.groupby("district")

sizes = groups.size()

test_quota = (
    sizes * 0.2
).astype(int)

remaining = 200 - int(test_quota.sum())

remainders = (
    sizes * 0.2 - test_quota
).sort_values(ascending=False)

for district in remainders.index:
    if remaining == 0:
        break

    if test_quota[district] < sizes[district] - 1:
        test_quota[district] += 1
        remaining -= 1

if remaining != 0:
    raise RuntimeError("Khong chia du 200 mau test")

test_parts = []

for district, group in groups:

    n = int(test_quota[district])

    if n > 0:
        test_parts.append(
            group.sample(n=n, random_state=SEED)
        )

test = pd.concat(test_parts)

sample["split"] = np.where(
    sample["sample_id"].isin(test["sample_id"]),
    "test",
    "train"
)

train = sample[sample["split"] == "train"]
test = sample[sample["split"] == "test"]

assert len(sample) == 1000
assert len(train) == 800
assert len(test) == 200

assert set(train["source_id"]).isdisjoint(
    set(test["source_id"])
)

sample.to_csv(
    ROOT / "housing_1000.csv",
    index=False,
    encoding="utf-8-sig"
)

train.to_csv(
    ROOT / "housing_train_800.csv",
    index=False,
    encoding="utf-8-sig"
)

test.to_csv(
    ROOT / "housing_test_200.csv",
    index=False,
    encoding="utf-8-sig"
)

distribution = pd.crosstab(
    sample["district"],
    sample["split"]
)

distribution["total"] = distribution.sum(axis=1)

distribution.to_csv(
    ROOT / "district_distribution.csv",
    encoding="utf-8-sig"
)

print(distribution.to_string())

print("=" * 60)
print("BUOC 114 HOAN THANH")
print("Tong so mau:", len(sample))
print("Train:", len(train))
print("Test:", len(test))
print("So khu vuc:", sample["district"].nunique())
print("Gia thue: quy doi 3%/nam")
print("Khong tao du lieu gia")
print("=" * 60)
