from contextlib import closing
from functools import lru_cache
from hashlib import sha256
import logging
from pathlib import Path
import re
from typing import Annotated
from uuid import UUID, uuid4

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request, Response
from psycopg2.extras import Json, RealDictCursor
from pydantic import BaseModel, PositiveInt, StringConstraints, field_validator

from backend.routers.admin import kiem_tra_admin
from backend.routers.auth import kiem_tra_tai_khoan
from backend.services.support_bot import FALLBACK, danh_sach_huong_dan, nhac_chu_de, tra_cuu_theo_bo_loc, tra_loi
from backend.services.support_openai import api_key, goi_openai
from database.connection import ket_noi_db


router = APIRouter(prefix="/api/support-chat", tags=["Chat hỗ trợ"])
admin_router = APIRouter(prefix="/admin", dependencies=[Depends(kiem_tra_admin)])
LEGACY_COOKIE = "tronhanh_support"
CHAT_SCHEMA = Path(__file__).resolve().parents[1] / "sql" / "chat_ho_tro.sql"
logger = logging.getLogger(__name__)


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


def tim_phien_chat(cursor, user_id, channel="support"):
    cursor.execute("SELECT id FROM support_conversations WHERE user_id = %s AND channel = %s", (user_id, channel))
    row = cursor.fetchone()
    return row["id"] if row else None


def tim_chat_cu(cursor, request):
    token = request.cookies.get(LEGACY_COOKIE)
    if not token:
        return None
    cursor.execute("""
        SELECT id, phone, email FROM support_conversations
        WHERE token_hash = %s AND user_id IS NULL AND channel = 'support'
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
        WHERE id = %s AND user_id IS NULL AND token_hash IS NOT NULL AND channel = 'support'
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


def doc_tin_nhan(cursor, conversation_id, partner):
    cursor.execute("""
        SELECT id, sender, body, links, created_at
        FROM support_messages
        WHERE conversation_id = %s AND sender IN ('visitor', %s)
        ORDER BY id DESC
        LIMIT 100
    """, (conversation_id, partner))
    return {"active": True, "messages": list(reversed(cursor.fetchall()))}


def chen_tin_nhan(cursor, conversation_id, sender, body, links=None):
    cursor.execute("""
        INSERT INTO support_messages (conversation_id, sender, body, links)
        VALUES (%s, %s, %s, %s)
        RETURNING id
    """, (conversation_id, sender, body, Json(links or [])))
    return cursor.fetchone()["id"]


def kiem_tra_phien_ho_tro(cursor, conversation_id):
    cursor.execute("SELECT id FROM support_conversations WHERE id = %s AND channel = 'support'", (conversation_id,))
    if not cursor.fetchone():
        raise HTTPException(404, "Cuộc trò chuyện không còn tồn tại.")


def luu_tin_nhan(cursor, conversation_id, sender, body, channel="support"):
    cursor.execute("""
        UPDATE support_conversations SET updated_at = NOW()
        WHERE id = %s AND user_id IS NOT NULL AND channel = %s
    """, (conversation_id, channel))
    if cursor.rowcount == 0:
        kiem_tra_phien_ho_tro(cursor, conversation_id)
        raise HTTPException(409, "Khách cần đăng nhập và khôi phục cuộc chat cũ để nhận phản hồi.")
    return chen_tin_nhan(cursor, conversation_id, sender, body)


def cap_nhat_da_doc(cursor, conversation_id, user_id, message_id):
    cursor.execute("""
        INSERT INTO support_chat_reads (conversation_id, user_id, last_message_id)
        SELECT conversation_id, %s, id FROM support_messages
        WHERE conversation_id = %s AND id = %s
        ON CONFLICT (conversation_id, user_id) DO UPDATE
        SET last_message_id = EXCLUDED.last_message_id
        WHERE support_chat_reads.last_message_id < EXCLUDED.last_message_id
    """, (user_id, conversation_id, message_id))
    return {"success": True}


def dem_tin_chua_doc(cursor, user_id, channel, sender, admin_inbox=False):
    cursor.execute("""
        SELECT COUNT(*) AS unread
        FROM support_messages AS message
        JOIN support_conversations AS conversation ON conversation.id = message.conversation_id
        LEFT JOIN support_chat_reads AS read_mark
          ON read_mark.conversation_id = conversation.id AND read_mark.user_id = %s
        WHERE conversation.channel = %s AND message.sender = %s
          AND (%s OR conversation.user_id = %s)
          AND message.id > COALESCE(read_mark.last_message_id, 0)
    """, (user_id, channel, sender, admin_inbox, user_id))
    return cursor.fetchone()


@router.get("/unread")
def so_tin_chua_doc(user: SignedInUser, cursor: ChatCursor):
    is_admin = user["role"] == "quan_tri"
    return dem_tin_chua_doc(cursor, user["id"], "support", "visitor" if is_admin else "support", is_admin)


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
    options = {"can_recover": legacy is not None}
    if conversation_id is None:
        return {**options, "active": False, "messages": [], "contact": {
            "name": user.get("full_name"), "phone": user.get("phone"), "email": user.get("email"),
        }}
    return {**doc_tin_nhan(cursor, conversation_id, "support"), **options}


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
    luu_tin_nhan(cursor, conversation_id, "visitor", message.body)
    return {"success": True}


@router.post("/read")
def khach_danh_dau_da_doc(read: DaDocDen, user: ChatUser, cursor: ChatCursor):
    conversation_id = tim_phien_chat(cursor, user["id"])
    if conversation_id is None:
        raise HTTPException(404, "Chưa có cuộc trò chuyện.")
    return cap_nhat_da_doc(cursor, conversation_id, user["id"], read.message_id)


def tra_loi_cuc_bo(cursor, conversation_id, body):
    cursor.execute("SAVEPOINT support_bot_reply")
    try:
        answer, links = tra_loi(cursor, body)
        chen_tin_nhan(cursor, conversation_id, "bot", answer, links)
    except Exception:
        cursor.execute("ROLLBACK TO SAVEPOINT support_bot_reply")
        logger.exception("Không tạo được câu trả lời tự động cho chat hỗ trợ")
    finally:
        cursor.execute("RELEASE SAVEPOINT support_bot_reply")


def tra_loi_qua_openai(conversation_id, user_id, history):
    try:
        result = goi_openai(history)
        with closing(ket_noi_chat()) as conn, conn, conn.cursor(cursor_factory=RealDictCursor) as cursor:
            cursor.execute("""
                SELECT id FROM support_conversations
                WHERE id = %s AND user_id = %s AND channel = 'ai'
                FOR KEY SHARE
            """, (conversation_id, user_id))
            if not cursor.fetchone():
                return
            if result is None:
                tra_loi_cuc_bo(cursor, conversation_id, history[-1]["body"])
                return

            if result.intent == "out_of_scope":
                answer, links = nhac_chu_de(), []
            elif result.intent == "search" and result.search is not None:
                answer, links = tra_cuu_theo_bo_loc(cursor, result.search)
            elif result.intent == "guide":
                guide = danh_sach_huong_dan().get(result.guide_id)
                answer, links = (guide["answer"] if guide else FALLBACK), []
            else:
                answer, links = FALLBACK, []
            chen_tin_nhan(cursor, conversation_id, "bot", answer, links)
    except Exception:
        logger.exception("Không lưu được câu trả lời tự động cho chat hỗ trợ")


@router.get("/ai/messages")
def tin_nhan_ai(user: ChatUser, cursor: ChatCursor):
    conversation_id = tim_phien_chat(cursor, user["id"], "ai")
    thread = doc_tin_nhan(cursor, conversation_id, "bot") if conversation_id else {"active": True, "messages": []}
    return {**thread, "uses_openai": bool(api_key())}


@router.post("/ai/messages")
def khach_hoi_ai(message: TinNhan, background_tasks: BackgroundTasks, user: ChatUser, cursor: ChatCursor):
    conversation_id = tim_phien_chat(cursor, user["id"], "ai")
    if conversation_id is None:
        cursor.execute("""
            INSERT INTO support_conversations (id, user_id, name, phone, channel)
            VALUES (%s, %s, '', '', 'ai')
            ON CONFLICT (user_id, channel) DO NOTHING
        """, (str(uuid4()), user["id"]))
        conversation_id = tim_phien_chat(cursor, user["id"], "ai")

    message_id = luu_tin_nhan(cursor, conversation_id, "visitor", message.body, "ai")
    if api_key():
        cursor.execute("""
            SELECT sender, body FROM support_messages
            WHERE conversation_id = %s AND id <= %s AND sender IN ('visitor', 'bot')
              AND id >= (SELECT MIN(id) FROM support_messages WHERE conversation_id = %s AND sender = 'visitor')
            ORDER BY id DESC LIMIT 6
        """, (conversation_id, message_id, conversation_id))
        history = list(reversed(cursor.fetchall()))
        background_tasks.add_task(tra_loi_qua_openai, conversation_id, user["id"], history)
    else:
        tra_loi_cuc_bo(cursor, conversation_id, message.body)
    return {"success": True}


@router.post("/ai/read")
def danh_dau_ai_da_doc(read: DaDocDen, user: ChatUser, cursor: ChatCursor):
    conversation_id = tim_phien_chat(cursor, user["id"], "ai")
    if conversation_id is None:
        raise HTTPException(404, "Chưa có cuộc trò chuyện.")
    return cap_nhat_da_doc(cursor, conversation_id, user["id"], read.message_id)


@router.get("/ai/unread")
def so_tin_ai_chua_doc(user: ChatUser, cursor: ChatCursor):
    return dem_tin_chua_doc(cursor, user["id"], "ai", "bot")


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
        WHERE conversation.channel = 'support' AND EXISTS (
            SELECT 1 FROM support_messages WHERE conversation_id = conversation.id AND sender IN ('visitor', 'support')
        )
        ORDER BY updated_at DESC
        LIMIT 100
    """, (admin_id,))
    return {"conversations": cursor.fetchall()}


@admin_router.get("/conversations/{conversation_id}/messages")
def admin_doc_tin(conversation_id: UUID, cursor: ChatCursor):
    kiem_tra_phien_ho_tro(cursor, str(conversation_id))
    return doc_tin_nhan(cursor, str(conversation_id), "support")


@admin_router.post("/conversations/{conversation_id}/messages")
def admin_tra_loi(conversation_id: UUID, message: TinNhan, cursor: ChatCursor):
    luu_tin_nhan(cursor, str(conversation_id), "support", message.body)
    return {"success": True}


@admin_router.post("/conversations/{conversation_id}/read")
def admin_danh_dau_da_doc(conversation_id: UUID, read: DaDocDen, admin_id: AdminId, cursor: ChatCursor):
    kiem_tra_phien_ho_tro(cursor, str(conversation_id))
    return cap_nhat_da_doc(cursor, str(conversation_id), admin_id, read.message_id)


router.include_router(admin_router)
