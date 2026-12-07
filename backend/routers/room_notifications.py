from contextlib import closing
from functools import lru_cache
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Response
from psycopg2.extras import RealDictCursor
from pydantic import BaseModel, PositiveInt

from backend.routers.auth import kiem_tra_tai_khoan
from database.connection import ket_noi_db


router = APIRouter(prefix="/api/room-notifications", tags=["Thông báo tin đăng"])
User = Annotated[dict, Depends(kiem_tra_tai_khoan)]
SCHEMA = Path(__file__).resolve().parents[1] / "sql" / "thong_bao_tin_dang.sql"


class DaDoc(BaseModel):
    id: PositiveInt | None = None


def ket_noi():
    conn = ket_noi_db()
    if conn is None:
        raise HTTPException(503, "Thông báo đang tạm gián đoạn. Vui lòng thử lại.")
    return conn


@lru_cache(maxsize=1)
def tao_bang_thong_bao():
    with closing(ket_noi()) as conn, conn, conn.cursor() as cursor:
        cursor.execute("SELECT pg_advisory_xact_lock(hashtext('tronhanh_room_notifications_schema'))")
        cursor.execute(SCHEMA.read_text(encoding="utf-8"))


def con_tro_thong_bao(response: Response):
    response.headers["Cache-Control"] = "no-store"
    tao_bang_thong_bao()
    with closing(ket_noi()) as conn, conn, conn.cursor(cursor_factory=RealDictCursor) as cursor:
        yield cursor


Cursor = Annotated[RealDictCursor, Depends(con_tro_thong_bao, scope="function")]


@router.get("")
def xem_thong_bao(user: User, cursor: Cursor):
    cursor.execute("""
        SELECT id, room_id, kind, room_title, created_at, read_at,
               COUNT(*) FILTER (WHERE read_at IS NULL) OVER () AS unread
        FROM room_notifications
        WHERE recipient_id = %s AND (kind = 'room_approved' OR %s)
        ORDER BY id DESC
        LIMIT 30
    """, (user["id"], user["role"] == "quan_tri"))
    items = cursor.fetchall()
    unread = items[0]["unread"] if items else 0
    for item in items:
        del item["unread"]
    return {"items": items, "unread": unread}


@router.post("/read")
def danh_dau_da_doc(selection: DaDoc, user: User, cursor: Cursor):
    cursor.execute("""
        UPDATE room_notifications SET read_at = NOW()
        WHERE recipient_id = %s AND (kind = 'room_approved' OR %s)
          AND read_at IS NULL AND (%s IS NULL OR id = %s)
    """, (user["id"], user["role"] == "quan_tri", selection.id, selection.id))
    return {"success": True}
