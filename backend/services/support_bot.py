"""Trợ lý hỗ trợ chạy cục bộ, tra hướng dẫn và tin đã duyệt của Tronhanh123."""

from decimal import Decimal
from functools import lru_cache
import json
from pathlib import Path
import re
from unicodedata import normalize

from sklearn.feature_extraction.text import TfidfVectorizer


FAQ_PATH = Path(__file__).resolve().parents[2] / "frontend" / "src" / "components" / "support-faq.json"
NUMBER = r"\d{1,4}(?:[.,]\d{1,2})?"
BOUND = {"duoi": "<", "toi da": "<=", "khong qua": "<=", "tren": ">", "tu": ">="}
FALLBACK = (
    "Mình có thể tìm phòng theo khu vực, ngân sách hoặc hướng dẫn bạn đăng tin. "
    "Bạn có thể mở Chat với admin để được quản trị viên hỗ trợ."
)


def chuan_hoa(text):
    stripped = normalize("NFKD", text.casefold().replace("đ", "d")).encode("ascii", "ignore").decode("ascii")
    return " ".join(stripped.split())


@lru_cache(maxsize=1)
def cau_hinh_ho_tro():
    return json.loads(FAQ_PATH.read_text(encoding="utf-8"))


@lru_cache(maxsize=1)
def danh_sach_huong_dan():
    return {entry["id"]: entry for entry in cau_hinh_ho_tro()["guides"]}


def nhac_chu_de():
    return cau_hinh_ho_tro()["outOfScope"]


def chuan_hoa_tu_khoa(text):
    return re.sub(r"[^a-z0-9]+", " ", chuan_hoa(text)).strip()


@lru_cache(maxsize=1)
def huong_dan_chinh_xac():
    return {
        chuan_hoa_tu_khoa(question): entry
        for entry in danh_sach_huong_dan().values()
        for question in entry["questions"]
    }


@lru_cache(maxsize=1)
def mo_hinh_faq():
    examples = list(huong_dan_chinh_xac().items())
    vectorizer = TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5))
    matrix = vectorizer.fit_transform(text for text, _ in examples)
    return vectorizer, matrix, examples


def tim_huong_dan(text):
    vectorizer, matrix, examples = mo_hinh_faq()
    scores = (matrix @ vectorizer.transform([text]).T).toarray().ravel()
    best = int(scores.argmax())
    return examples[best][1] if scores[best] >= 0.29 else None


def loc_theo_so(text, column, unit, multiplier, default_operator):
    def parse(value):
        return Decimal(value.replace(",", ".")) * multiplier

    interval = re.search(rf"\b({NUMBER})\s*(?:{unit})?\s*(?:den|-)\s*({NUMBER})\s*(?:{unit})\b", text)
    if interval:
        low, high = sorted(parse(value) for value in interval.groups())
        return [(f"{column} >= %s", low), (f"{column} <= %s", high)]

    bound = re.search(rf"\b({'|'.join(BOUND)})\s+({NUMBER})\s*(?:{unit})\b", text)
    if bound:
        return [(f"{column} {BOUND[bound[1]]} %s", parse(bound[2]))]
    exact = re.search(rf"\b({NUMBER})\s*(?:{unit})\b", text)
    if exact:
        return [(f"{column} {default_operator} %s", parse(exact[1]))]
    return []


def goi_y_phong(cursor, text, ranges, *, requested_district=None):
    cursor.execute("SELECT DISTINCT district FROM rooms WHERE status = 'da_duyet' AND is_active = TRUE AND district IS NOT NULL")
    districts = {}
    for row in cursor.fetchall():
        name = row["district"].strip()
        key = re.sub(r"^(quan|huyen|thi xa)\s+", "", chuan_hoa(name))
        if key:
            districts.setdefault(key, []).append(row["district"])
    district = None
    if requested_district:
        district = re.sub(r"^(quan|huyen|thi xa)\s+", "", chuan_hoa(requested_district))
        if district == "ha noi":
            district = None
        elif district not in districts:
            return "Chưa tìm thấy tin theo khu vực đó. Bạn có thể thử tên quận/huyện khác ở Hà Nội.", []
    elif text:
        district = next(
            (key for key in sorted(districts, key=len, reverse=True) if re.search(rf"\b{re.escape(key)}\b", text)),
            None,
        )

    conditions = ["r.status = 'da_duyet'", "r.is_active = TRUE", "r.price IS NOT NULL"]
    args = []
    if district:
        conditions.append("r.district = ANY(%s)")
        args.append(districts[district])
    elif re.search(r"\b(?:quan|huyen|thi xa|tai|o)\s+(?!ha noi\b|dau\b)[a-z]", text):
        return "Bạn cho mình tên quận/huyện ở Hà Nội để mình tìm phòng đúng khu vực nhé.", []
    for clause, value in ranges:
        conditions.append(clause)
        args.append(value)
    cursor.execute(f"""
        SELECT r.id, r.title, r.price,
               COALESCE(to_jsonb(r)->>'dataset_batch' = 'HOUSING_1000_V1', FALSE) AS is_reference
        FROM rooms AS r
        WHERE {' AND '.join(conditions)}
        ORDER BY r.price ASC, r.created_at DESC NULLS LAST, r.id DESC
        LIMIT 3
    """, args)
    rooms = cursor.fetchall()
    area = f" tại {min(districts[district], key=len).strip()}" if district else ""
    if not rooms:
        return f"Mình chưa tìm thấy tin phù hợp{area}. Bạn có thể thử mở rộng khoảng giá hoặc chọn quận/huyện lân cận.", []

    links = []
    for room in rooms:
        price = f"{room['price']:,.0f}".replace(",", ".")
        label = f"{room['title']} · {price} đ/tháng"
        if room["is_reference"]:
            label += " · Tin tham khảo"
        links.append({"href": f"/phong/{room['id']}", "label": label})
    return f"Mình tìm thấy {len(links)} gợi ý{area} theo điều kiện bạn nêu.", links


def tra_cuu_theo_bo_loc(cursor, search):
    fields = (
        ("r.price >= %s", search.min_rent_vnd),
        ("r.price <= %s", search.max_rent_vnd),
        ("r.area >= %s", search.min_area_m2),
        ("r.area <= %s", search.max_area_m2),
    )
    ranges = [(clause, value) for clause, value in fields if value is not None]
    return goi_y_phong(cursor, "", ranges, requested_district=search.district)


def tra_loi(cursor, question):
    keywords = chuan_hoa_tu_khoa(question)
    exact = huong_dan_chinh_xac().get(keywords)
    if exact:
        return exact["answer"], []
    if not re.search(cau_hinh_ho_tro()["topicPattern"], keywords):
        return nhac_chu_de(), []

    text = chuan_hoa(question.replace("–", "-").replace("—", "-"))
    faq = tim_huong_dan(keywords)
    ranges = loc_theo_so(text, "r.price", "trieu|tr", 1_000_000, "<=") + loc_theo_so(text, "r.area", "m2", 1, "=")
    asks_for_rooms = re.search(r"\b(tim|kiem|goi y|cho xem|can thue|muon thue|co)\s+(?:giup\s+)?(?:mot\s+)?(?:phong|nha)\b", text)
    asks_for_help = re.search(r"\b(cach|lam sao|huong dan|cho thue|dang tin|sua tin|xoa tin|so dien thoai|gap admin|ban do|da luu|yeu thich)\b", text)
    room_with_budget = ranges and re.match(r"^(phong|nha) tro\b", keywords)
    if (room_with_budget or asks_for_rooms) and not asks_for_help:
        return goi_y_phong(cursor, text, ranges)
    return (faq["answer"] if faq else FALLBACK), []
