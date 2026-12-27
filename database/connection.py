
"""Kết nối PostgreSQL dùng cấu hình riêng trên từng máy."""

import os
from pathlib import Path

import psycopg2
from dotenv import load_dotenv


PROJECT_ROOT = Path(__file__).resolve().parents[1]
load_dotenv(PROJECT_ROOT / ".env")

def ket_noi_db():
    try:
        conn = psycopg2.connect(
            host=os.getenv("DB_HOST", "localhost"),
            database=os.getenv("DB_NAME", "tronhanh123"),
            user=os.getenv("DB_USER", "postgres"),
            password=os.getenv("DB_PASSWORD"),
            port=int(os.getenv("DB_PORT", "5432")),
        )
        return conn

    except Exception as e:
        print("Lỗi kết nối database:", e)
        return None


if __name__ == "__main__":
    conn = ket_noi_db()

    if conn:
        print("KẾT NỐI POSTGRESQL THÀNH CÔNG!")
        conn.close()
    else:
        print("KẾT NỐI THẤT BẠI!")
