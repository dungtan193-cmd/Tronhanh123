from contextlib import closing
from functools import lru_cache
from hashlib import sha256
from pathlib import Path
import re
from typing import Annotated
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from psycopg2.extras import RealDictCursor
from pydantic import BaseModel, PositiveInt, StringConstraints, field_validator

from backend.routers.admin import kiem_tra_admin
from backend.routers.auth import kiem_tra_tai_khoan
from database.connection import ket_noi_db


router = APIRouter(prefix="/api/support-chat", tags=["Chat hỗ trợ"])
admin_router = APIRouter(prefix="/admin", dependencies=[Depends(kiem_tra_admin)])
LEGACY_COOKIE = "tronhanh_support"
CHAT_SCHEMA = Path(__file__).resolve().parents[1] / "sql" / "chat_ho_tro.sql"


class LienHe(BaseModel):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=100)]
    phone: Annotated[str, StringConstraints(strip_whitespace=True, max_length=25)]
    email: Annotated[str, StringConstraints(strip_whitespace=True, max_length=254)] = ""

    @field_validator("phone")
    @classmethod
    def so_dien_thoai(cls, value):
        digits = re.sub(r"[ ()-]", "", value)
        if not re.fullmatch(r"\+?[0-9]{8,15}", digits):
            raise ValueError("Vui lòng nhập số điện thoại hợp lệ.")
        return value

    @field_validator("email")
    @classmethod
    def dia_chi_email(cls, value):
        if value and not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", value):
            raise ValueError("Vui lòng nhập email hợp lệ.")
        return value


class TinNhan(BaseModel):
    body: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]


class DaDocDen(BaseModel):
    message_id: PositiveInt


class ThongTinChatCu(BaseModel):
    phone: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=25)]
    email: Annotated[str, StringConstraints(strip_whitespace=True, max_length=254)] = ""


def ket_noi_chat():
    conn = ket_noi_db()
    if conn is None:
        raise HTTPException(503, "Chat hỗ trợ đang tạm gián đoạn. Vui lòng thử lại.")
    return conn


@lru_cache(maxsize=1)
def tao_bang_chat():
    with closing(ket_noi_chat()) as conn, conn, conn.cursor() as cursor:
        cursor.execute("SELECT pg_advisory_xact_lock(hashtext('tronhanh_support_chat_schema'))")
        cursor.execute(CHAT_SCHEMA.read_text(encoding="utf-8"))


def con_tro_chat(response: Response):
    response.headers["Cache-Control"] = "no-store"
    tao_bang_chat()
    with closing(ket_noi_chat()) as conn, conn, conn.cursor(cursor_factory=RealDictCursor) as cursor:
        yield cursor


ChatCursor = Annotated[RealDictCursor, Depends(con_tro_chat, scope="function")]


def kiem_tra_nguoi_chat(user: Annotated[dict, Depends(kiem_tra_tai_khoan)]):
    if user["role"] not in {"nguoi_thue", "chu_tro"}:
        raise HTTPException(403, "Tài khoản quản trị dùng hộp thư hỗ trợ để đọc và trả lời.")
    return user


ChatUser = Annotated[dict, Depends(kiem_tra_nguoi_chat)]
SignedInUser = Annotated[dict, Depends(kiem_tra_tai_khoan)]
AdminId = Annotated[int, Depends(kiem_tra_admin)]


def tim_phien_chat(cursor, user_id):
    cursor.execute("SELECT id FROM support_conversations WHERE user_id = %s", (user_id,))
    row = cursor.fetchone()
    return row["id"] if row else None


def tim_chat_cu(cursor, request):
    token = request.cookies.get(LEGACY_COOKIE)
    if not token:
        return None
    cursor.execute("""
        SELECT id, phone, email FROM support_conversations
        WHERE token_hash = %s AND user_id IS NULL
    """, (sha256(token.encode("utf-8")).hexdigest(),))
    return cursor.fetchone()


def chuan_hoa_so_dien_thoai(phone):
    digits = re.sub(r"[^0-9]", "", phone or "")
    if len(digits) == 11 and digits.startswith("84"):
        return "0" + digits[2:]
    return digits


def thong_tin_chat_khop(legacy, phone, email):
    normalized_phone = chuan_hoa_so_dien_thoai(phone)
    return (
        legacy is not None and bool(normalized_phone)
        and normalized_phone == chuan_hoa_so_dien_thoai(legacy["phone"])
        and (not legacy["email"] or legacy["email"].strip().casefold() == (email or "").strip().casefold())
    )


def lien_ket_chat_cu(cursor, legacy_id, user_id):
    cursor.execute("SELECT id FROM users WHERE id = %s FOR NO KEY UPDATE", (user_id,))
    cursor.execute("""
        SELECT updated_at FROM support_conversations
        WHERE id = %s AND user_id IS NULL AND token_hash IS NOT NULL
        FOR UPDATE
    """, (legacy_id,))
    previous = cursor.fetchone()
    if previous is None:
        return None

    current_id = tim_phien_chat(cursor, user_id)
    if current_id is None:
        cursor.execute("UPDATE support_conversations SET user_id = %s, token_hash = NULL WHERE id = %s", (user_id, legacy_id))
        return legacy_id

    cursor.execute("""
        UPDATE support_conversations SET updated_at = GREATEST(updated_at, %s) WHERE id = %s
    """, (previous["updated_at"], current_id))
    cursor.execute("UPDATE support_messages SET conversation_id = %s WHERE conversation_id = %s", (current_id, legacy_id))
    cursor.execute("UPDATE support_conversations SET token_hash = NULL WHERE id = %s", (legacy_id,))
    return current_id


def doc_tin_nhan(cursor, conversation_id):
    cursor.execute("""
        SELECT id, sender, body, created_at
        FROM support_messages
        WHERE conversation_id = %s
        ORDER BY id DESC
        LIMIT 100
    """, (conversation_id,))
    return {"active": True, "messages": list(reversed(cursor.fetchall()))}


def luu_tin_nhan(cursor, conversation_id, sender, body):
    cursor.execute("""
        UPDATE support_conversations SET updated_at = NOW()
        WHERE id = %s AND user_id IS NOT NULL
    """, (conversation_id,))
    if cursor.rowcount == 0:
        cursor.execute("SELECT id FROM support_conversations WHERE id = %s", (conversation_id,))
        if cursor.fetchone():
            raise HTTPException(409, "Khách cần đăng nhập và khôi phục cuộc chat cũ để nhận phản hồi.")
        raise HTTPException(404, "Cuộc trò chuyện không còn tồn tại.")
    cursor.execute("""
        INSERT INTO support_messages (conversation_id, sender, body)
        VALUES (%s, %s, %s)
    """, (conversation_id, sender, body))
    return {"success": True}


def cap_nhat_da_doc(cursor, conversation_id, user_id, message_id):
    cursor.execute("""
        INSERT INTO support_chat_reads (conversation_id, user_id, last_message_id)
        SELECT conversation_id, %s, MAX(id) FROM support_messages
        WHERE conversation_id = %s AND id <= %s
        GROUP BY conversation_id
        ON CONFLICT (conversation_id, user_id) DO UPDATE
        SET last_message_id = EXCLUDED.last_message_id
        WHERE support_chat_reads.last_message_id < EXCLUDED.last_message_id
    """, (user_id, conversation_id, message_id))
    return {"success": True}


@router.get("/unread")
def so_tin_chua_doc(user: SignedInUser, cursor: ChatCursor):
    is_admin = user["role"] == "quan_tri"
    cursor.execute("""
        SELECT COUNT(*) AS unread
        FROM support_messages AS message
        JOIN support_conversations AS conversation ON conversation.id = message.conversation_id
        LEFT JOIN support_chat_reads AS read_mark
          ON read_mark.conversation_id = conversation.id AND read_mark.user_id = %s
        WHERE message.sender = %s AND (%s OR conversation.user_id = %s)
          AND message.id > COALESCE(read_mark.last_message_id, 0)
    """, (user["id"], "visitor" if is_admin else "support", is_admin, user["id"]))
    return cursor.fetchone()


@router.post("/start")
def bat_dau_chat(contact: LienHe, request: Request, user: ChatUser, cursor: ChatCursor):
    cursor.execute("SELECT id FROM users WHERE id = %s FOR NO KEY UPDATE", (user["id"],))
    legacy = tim_chat_cu(cursor, request)
    if thong_tin_chat_khop(legacy, contact.phone, contact.email):
        lien_ket_chat_cu(cursor, legacy["id"], user["id"])

    if not tim_phien_chat(cursor, user["id"]):
        cursor.execute("""
            INSERT INTO support_conversations (id, user_id, name, phone, email)
            VALUES (%s, %s, %s, %s, %s)
        """, (str(uuid4()), user["id"], contact.name, contact.phone, contact.email or None))
    return {"active": True}


@router.get("/messages")
def tin_nhan_khach(request: Request, user: ChatUser, cursor: ChatCursor):
    legacy = tim_chat_cu(cursor, request)
    if thong_tin_chat_khop(legacy, user.get("phone"), user.get("email")):
        lien_ket_chat_cu(cursor, legacy["id"], user["id"])
        legacy = None

    conversation_id = tim_phien_chat(cursor, user["id"])
    if conversation_id is None:
        return {"active": False, "messages": [], "contact": {
            "name": user.get("full_name"), "phone": user.get("phone"), "email": user.get("email"),
        }, "can_recover": legacy is not None}
    return {**doc_tin_nhan(cursor, conversation_id), "can_recover": legacy is not None}


@router.post("/recover")
def khoi_phuc_chat_cu(contact: ThongTinChatCu, request: Request, user: ChatUser, cursor: ChatCursor):
    legacy = tim_chat_cu(cursor, request)
    if not thong_tin_chat_khop(legacy, contact.phone, contact.email):
        raise HTTPException(409, "Số điện thoại hoặc email chưa khớp với cuộc chat cũ trên trình duyệt này.")
    if lien_ket_chat_cu(cursor, legacy["id"], user["id"]) is None:
        raise HTTPException(409, "Cuộc chat này đã được khôi phục. Vui lòng tải lại cửa sổ chat.")
    return {"active": True}


@router.post("/messages")
def khach_gui_tin(message: TinNhan, user: ChatUser, cursor: ChatCursor):
    conversation_id = tim_phien_chat(cursor, user["id"])
    if conversation_id is None:
        raise HTTPException(409, "Vui lòng bắt đầu cuộc trò chuyện trước khi gửi tin.")
    return luu_tin_nhan(cursor, conversation_id, "visitor", message.body)


@router.post("/read")
def khach_danh_dau_da_doc(read: DaDocDen, user: ChatUser, cursor: ChatCursor):
    conversation_id = tim_phien_chat(cursor, user["id"])
    if conversation_id is None:
        raise HTTPException(404, "Chưa có cuộc trò chuyện.")
    return cap_nhat_da_doc(cursor, conversation_id, user["id"], read.message_id)


@admin_router.get("/conversations")
def danh_sach_chat(admin_id: AdminId, cursor: ChatCursor):
    cursor.execute("""
        SELECT conversation.id, name, phone, email, updated_at, conversation.user_id IS NOT NULL AS linked,
               (SELECT COUNT(*) FROM support_messages AS message
                WHERE message.conversation_id = conversation.id AND message.sender = 'visitor'
                  AND message.id > COALESCE(read_mark.last_message_id, 0)) AS unread
        FROM support_conversations AS conversation
        LEFT JOIN support_chat_reads AS read_mark
          ON read_mark.conversation_id = conversation.id AND read_mark.user_id = %s
        WHERE EXISTS (
            SELECT 1 FROM support_messages WHERE conversation_id = conversation.id
        )
        ORDER BY updated_at DESC
        LIMIT 100
    """, (admin_id,))
    return {"conversations": cursor.fetchall()}


@admin_router.get("/conversations/{conversation_id}/messages")
def admin_doc_tin(conversation_id: UUID, cursor: ChatCursor):
    return doc_tin_nhan(cursor, str(conversation_id))


@admin_router.post("/conversations/{conversation_id}/messages")
def admin_tra_loi(conversation_id: UUID, message: TinNhan, cursor: ChatCursor):
    return luu_tin_nhan(cursor, str(conversation_id), "support", message.body)


@admin_router.post("/conversations/{conversation_id}/read")
def admin_danh_dau_da_doc(conversation_id: UUID, read: DaDocDen, admin_id: AdminId, cursor: ChatCursor):
    return cap_nhat_da_doc(cursor, str(conversation_id), admin_id, read.message_id)


router.include_router(admin_router)
