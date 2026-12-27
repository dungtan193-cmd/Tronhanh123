from pathlib import Path
import pandas as pd
import sys

ROOT = Path(__file__).resolve().parents[1]

sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "backend"))

from database.connection import ket_noi_db

df = pd.read_csv(
    ROOT / "data/housing/housing_1000.csv"
)

conn = ket_noi_db()
cur = conn.cursor()

try:
    cur.execute("""
        SELECT
            column_name,
            data_type,
            numeric_precision,
            numeric_scale
        FROM information_schema.columns
        WHERE table_schema = 'public'
          AND table_name = 'rooms'
          AND numeric_precision IS NOT NULL
        ORDER BY ordinal_position;
    """)

    columns = cur.fetchall()

    print("=" * 60)
    print("KIEM TRA KIEU DU LIEU DATABASE")
    print("=" * 60)

    for name, dtype, precision, scale in columns:

        print(name, dtype, precision, scale)

        if name not in df.columns:
            continue

        if dtype != "numeric":
            continue

        if precision is None or scale is None:
            continue

        limit = 10 ** (precision - scale)

        values = pd.to_numeric(
            df[name], errors="coerce"
        )

        invalid = df[
            values.abs().round(scale) >= limit
        ]

        if len(invalid):

            print("COT BI TRAN:", name)
            print("GIOI HAN:", limit)
            print("SO MAU BI LOI:", len(invalid))

            fields = list(dict.fromkeys([
                "source_id",
                "district",
                "area",
                "sale_price_per_m2",
                "sale_price",
                "price",
                name
            ]))

            print(
                invalid[fields].to_string(index=False)
            )

    print("=" * 60)
    print("THONG KE DU LIEU")
    print("=" * 60)

    fields = [
        "area",
        "price",
        "sale_price",
        "sale_price_per_m2",
        "length",
        "width"
    ]

    print(df[fields].describe().to_string())

    print("=" * 60)
    print("KIEM TRA HOAN THANH")
    print("CHUA THAY DOI DATABASE")
    print("=" * 60)

finally:
    cur.close()
    conn.close()
