from pathlib import Path
from datetime import datetime
import pandas as pd
import numpy as np
import shutil

ROOT = Path(__file__).resolve().parents[1] / "data" / "housing"
SEED = 42
rng = np.random.default_rng(SEED)

clean = pd.read_csv(ROOT / "housing_clean.csv")
old = pd.read_csv(ROOT / "housing_1000.csv")

pool = clean[
    clean["area"].between(10, 500) &
    clean["price"].between(500000, 100000000) &
    clean["sale_price_per_m2"].between(
        1000000, 500000000
    )
].copy()

pool = pool.drop_duplicates(
    subset=["source_id"]
)

if len(pool) < 1000:
    raise RuntimeError(
        "Khong du 1000 mau hop le"
    )

print("So mau nguon hop le:", len(pool))

# Lam sach thuoc tinh phu
limits = {
    "length": (1, 100),
    "width": (1, 50),
    "floors": (1, 20),
    "bedrooms": (1, 20)
}

for col, (low, high) in limits.items():

    pool[col] = pd.to_numeric(
        pool[col], errors="coerce"
    )

    pool.loc[
        ~pool[col].between(low, high),
        col
    ] = np.nan

# Phan bo can bang theo kha nang cua tung khu vuc
counts = pool.groupby("district").size()

quota = {
    district: 0
    for district in counts.index
}

remaining = 1000

while remaining > 0:

    allocated = 0

    for district in counts.index:

        if remaining == 0:
            break

        if quota[district] < counts[district]:

            quota[district] += 1
            remaining -= 1
            allocated += 1

    if allocated == 0:
        raise RuntimeError(
            "Khong the phan bo du 1000 mau"
        )

# Lay mau trai deu theo gia trong tung khu vuc
parts = []

for district, n in quota.items():

    if n == 0:
        continue

    group = pool[
        pool["district"] == district
    ].sort_values(
        ["price", "source_id"]
    ).reset_index(drop=True)

    bins = np.array_split(
        np.arange(len(group)), n
    )

    indices = [
        int(rng.choice(b))
        for b in bins
        if len(b)
    ]

    parts.append(group.iloc[indices])

sample = pd.concat(
    parts, ignore_index=True
)

sample = sample.sample(
    frac=1,
    random_state=SEED
).reset_index(drop=True)

sample.insert(
    0, "sample_id",
    np.arange(1, 1001)
)

# Chia train/test theo khu vuc
sizes = sample.groupby("district").size()

test_quota = (
    sizes * 0.2
).astype(int)

remaining = 200 - int(test_quota.sum())

remainders = (
    sizes * 0.2 - test_quota
).sort_values(ascending=False)

while remaining > 0:

    allocated = 0

    for district in remainders.index:

        if remaining == 0:
            break

        if test_quota[district] < sizes[district] - 1:

            test_quota[district] += 1
            remaining -= 1
            allocated += 1

    if allocated == 0:
        raise RuntimeError(
            "Khong the chia du 200 mau test"
        )

test_ids = []

for district, group in sample.groupby("district"):

    n = int(test_quota[district])

    if n > 0:

        selected = group.sample(
            n=n,
            random_state=SEED
        )

        test_ids.extend(
            selected["sample_id"].tolist()
        )

sample["split"] = np.where(
    sample["sample_id"].isin(test_ids),
    "test",
    "train"
)

sample = sample[old.columns]

train = sample[
    sample["split"] == "train"
].copy()

test = sample[
    sample["split"] == "test"
].copy()

# Kiem tra truoc khi ghi file
assert len(sample) == 1000
assert len(train) == 800
assert len(test) == 200

assert sample["source_id"].is_unique

assert set(train["source_id"]).isdisjoint(
    set(test["source_id"])
)

assert sample["price"].between(
    500000, 100000000
).all()

assert sample["area"].between(
    10, 500
).all()

distribution = pd.crosstab(
    sample["district"],
    sample["split"]
)

distribution["total"] = (
    distribution.sum(axis=1)
)

# Sao luu
backup = ROOT / (
    "backup_1155_" +
    datetime.now().strftime("%Y%m%d_%H%M%S")
)

backup.mkdir(
    parents=True,
    exist_ok=True
)

files = {
    "housing_1000.csv": sample,
    "housing_train_800.csv": train,
    "housing_test_200.csv": test
}

for name in list(files) + [
    "district_distribution.csv"
]:

    if (ROOT / name).exists():

        shutil.copy2(
            ROOT / name,
            backup / name
        )

# Ghi du lieu moi
for name, data in files.items():

    data.to_csv(
        ROOT / name,
        index=False,
        encoding="utf-8-sig"
    )

distribution.to_csv(
    ROOT / "district_distribution.csv",
    encoding="utf-8-sig"
)

print("=" * 60)
print("PHAN BO DU LIEU MOI")
print("=" * 60)

print(distribution.to_string())

missing_districts = sorted(
    set(old["district"]) -
    set(sample["district"])
)

print(
    "Khu vuc khong con mau hop le:",
    missing_districts
)

print("=" * 60)
print("THONG KE DU LIEU")
print("=" * 60)

print(
    sample[
        ["area", "price", "sale_price_per_m2"]
    ].describe().to_string()
)

print("=" * 60)
print("BUOC 115.5 HOAN THANH")
print("Tong so mau:", len(sample))
print("Train:", len(train))
print("Test:", len(test))
print("So khu vuc:", sample["district"].nunique())
print("Gia thap nhat:", sample["price"].min())
print("Gia cao nhat:", sample["price"].max())
print("Khong trung lap train/test")
print("BACKUP:", backup)
print("=" * 60)
