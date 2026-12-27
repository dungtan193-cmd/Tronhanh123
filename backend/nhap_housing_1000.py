from pathlib import Path
import pandas as pd
import numpy as np
import psycopg2
import sys

ROOT = Path(__file__).resolve().parents[1]

sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "backend"))

from database.connection import ket_noi_db

FILE = ROOT / "data/housing/housing_1000.csv"

BATCH = "HOUSING_1000_V1"

df = pd.read_csv(FILE)

assert len(df) == 1000
assert df["source_id"].is_unique
assert (df["split"] == "train").sum() == 800
assert (df["split"] == "test").sum() == 200
assert (df["price"] > 0).all()
assert (df["area"] > 0).all()

def val(value):
    if pd.isna(value):
        return None
    if isinstance(value, np.generic):
        return value.item()
    return value

conn = ket_noi_db()
cur = conn.cursor()

try:

    cur.execute("""
        ALTER TABLE rooms
        ADD COLUMN IF NOT EXISTS source_id BIGINT,
        ADD COLUMN IF NOT EXISTS recorded_date DATE,
        ADD COLUMN IF NOT EXISTS ward TEXT,
        ADD COLUMN IF NOT EXISTS house_type TEXT,
        ADD COLUMN IF NOT EXISTS legal_status TEXT,
        ADD COLUMN IF NOT EXISTS floors DOUBLE PRECISION,
        ADD COLUMN IF NOT EXISTS bedrooms DOUBLE PRECISION,
        ADD COLUMN IF NOT EXISTS length DOUBLE PRECISION,
        ADD COLUMN IF NOT EXISTS width DOUBLE PRECISION,
        ADD COLUMN IF NOT EXISTS sale_price NUMERIC,
        ADD COLUMN IF NOT EXISTS sale_price_per_m2 NUMERIC,
        ADD COLUMN IF NOT EXISTS rental_yield DOUBLE PRECISION,
        ADD COLUMN IF NOT EXISTS price_source TEXT,
        ADD COLUMN IF NOT EXISTS dataset_split TEXT,
        ADD COLUMN IF NOT EXISTS dataset_batch TEXT,
        ADD COLUMN IF NOT EXISTS is_active BOOLEAN
            NOT NULL DEFAULT TRUE;
    """)

    print("Giu nguyen kieu du lieu price de bao toan GIS")

    cur.execute("""
        CREATE UNIQUE INDEX IF NOT EXISTS
        idx_rooms_dataset_source
        ON rooms(dataset_batch, source_id);
    """)

    cur.execute("""
        CREATE INDEX IF NOT EXISTS idx_rooms_district
        ON rooms(district);
    """)

    cur.execute("""
        CREATE INDEX IF NOT EXISTS idx_rooms_active
        ON rooms(is_active);
    """)

    cur.execute("""
        CREATE INDEX IF NOT EXISTS idx_rooms_dataset_split
        ON rooms(dataset_split);
    """)

    cur.execute("""
        SELECT id FROM users
        WHERE username = 'admin123'
          AND role = 'quan_tri'
        LIMIT 1;
    """)

    admin = cur.fetchone()

    if not admin:
        raise RuntimeError("Khong tim thay admin123")

    admin_id = admin[0]

    cur.execute("""
        UPDATE rooms
        SET is_active = FALSE
        WHERE dataset_batch IS NULL;
    """)

    print("So phong cu tam an:", cur.rowcount)

    sql = """
        INSERT INTO rooms (
            user_id,
            title,
            address,
            district,
            price,
            area,
            description,
            status,
            source_id,
            recorded_date,
            ward,
            house_type,
            legal_status,
            floors,
            bedrooms,
            length,
            width,
            sale_price,
            sale_price_per_m2,
            rental_yield,
            price_source,
            dataset_split,
            dataset_batch,
            is_active
        )
        VALUES (
            %s,%s,%s,%s,%s,%s,
            %s,%s,%s,%s,%s,%s,
            %s,%s,%s,%s,%s,%s,
            %s,%s,%s,%s,%s,%s
        )
        ON CONFLICT (dataset_batch, source_id)
        DO UPDATE SET
            title = EXCLUDED.title,
            address = EXCLUDED.address,
            district = EXCLUDED.district,
            price = EXCLUDED.price,
            area = EXCLUDED.area,
            description = EXCLUDED.description,
            recorded_date = EXCLUDED.recorded_date,
            ward = EXCLUDED.ward,
            house_type = EXCLUDED.house_type,
            legal_status = EXCLUDED.legal_status,
            floors = EXCLUDED.floors,
            bedrooms = EXCLUDED.bedrooms,
            length = EXCLUDED.length,
            width = EXCLUDED.width,
            sale_price = EXCLUDED.sale_price,
            sale_price_per_m2 =
                EXCLUDED.sale_price_per_m2,
            rental_yield = EXCLUDED.rental_yield,
            price_source = EXCLUDED.price_source,
            dataset_split = EXCLUDED.dataset_split,
            is_active = TRUE;
    """

    for _, row in df.iterrows():

        title = (
            f"Nha o {row['area']:g} m2 "
            f"tai {row['district']}"
        )

        title = (
            f"Nhà ở {row['area']:g} m² "
            f"tại {row['district']}"
        )

        description = (
            "Dữ liệu tham khảo từ bộ VN_housing_dataset. "
            "Giá thuê được ước tính từ giá bán "
            "với tỷ suất cho thuê 3%/năm. "
            "Không phải tin cho thuê đã được xác minh."
        )

        date = pd.to_datetime(
            row["recorded_date"],
            errors="coerce"
        )

        date = None if pd.isna(date) else date.date()

        cur.execute(sql, (
            admin_id,
            title,
            val(row["address"]),
            val(row["district"]),
            int(row["price"]),
            float(row["area"]),
            description,
            "da_duyet",
            int(row["source_id"]),
            date,
            val(row["ward"]),
            val(row["house_type"]),
            val(row["legal_status"]),
            val(row["floors"]),
            val(row["bedrooms"]),
            val(row["length"]),
            val(row["width"]),
            float(row["sale_price"]),
            float(row["sale_price_per_m2"]),
            0.03,
            "estimated_from_sale",
            row["split"],
            BATCH,
            True
        ))

    cur.execute("""
        SELECT
            COUNT(*),
            COUNT(*) FILTER (
                WHERE dataset_split = 'train'
            ),
            COUNT(*) FILTER (
                WHERE dataset_split = 'test'
            ),
            COUNT(DISTINCT district)
        FROM rooms
        WHERE dataset_batch = %s
          AND is_active = TRUE;
    """, (BATCH,))

    total, train, test, districts = cur.fetchone()

    assert total == 1000
    assert train == 800
    assert test == 200

    conn.commit()

    print("=" * 60)
    print("BUOC 115 HOAN THANH")
    print("Tong du lieu moi:", total)
    print("Train:", train)
    print("Test:", test)
    print("So khu vuc:", districts)
    print("Du lieu cu duoc bao toan")
    print("=" * 60)

except Exception as error:
    conn.rollback()
    print("LOI:", error)
    print("DA HUY TOAN BO THAY DOI DATABASE")
    raise

finally:
    cur.close()
    conn.close()
