"""Prepare the shared, anonymized rental dataset with offline GIS features."""
from collections import Counter, defaultdict
from contextlib import closing
import argparse
import csv
from datetime import date
from hashlib import sha256
import io
import json
import math
from pathlib import Path
import random
import re
import subprocess
import sys
from tempfile import TemporaryDirectory
import unicodedata
from urllib.request import Request, urlopen
import zipfile

import numpy as np
from scipy.spatial import cKDTree
from shapely.geometry import Point, shape
from shapely.prepared import prep

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data" / "housing" / "rentals"
WORK = ROOT / "dist" / "rental-work"
OSM = ROOT / "data" / "osm" / "vietnam-latest.osm.pbf"
KAGGLE = "https://www.kaggle.com/datasets/vanviethieuanh/vietnam-house-rent-dataset"
RENTAL_ARCHIVE = "https://www.kaggle.com/api/v1/datasets/download/vanviethieuanh/vietnam-house-rent-dataset"
BOUNDARY_API = "https://www.geoboundaries.org/api/current/gbOpen/VNM/ADM2/"
BOUNDARY_FILE = (
    "https://www.geoboundaries.org/data/snapshots/"
    "1c423398df24ddf6e730b116567d2181c9782778d0459c3f3b76ca2f9f12b6bc/"
    "gbOpen/VNM/ADM2/geoBoundaries-VNM-ADM2_simplified.geojson"
)
EARTH_KM = 6371.0088
AMENITIES = {
    "furnished": ("noi that", "full do", "day du do"),
    "air_conditioned": ("dieu hoa", "may lanh"),
    "private_bathroom": ("ve sinh rieng", "wc rieng", "khep kin"),
    "parking": ("de xe", "giu xe", "bai xe", "gara"),
}
CITIES = {
    "hcm": {
        "label": "TP.HCM", "quota": 3300, "center": (10.7721, 106.6983), "landmark": "Chợ Bến Thành",
        "bounds": (106.32, 10.30, 107.14, 11.21),
        "districts": [*(f"Quận {i}" for i in range(1, 13)), "Bình Chánh", "Bình Tân", "Bình Thạnh",
                      "Cần Giờ", "Củ Chi", "Gò Vấp", "Hóc Môn", "Nhà Bè", "Phú Nhuận", "Tân Bình",
                      "Tân Phú", "Thủ Đức"],
    },
    "hn": {
        "label": "Hà Nội", "quota": 1000, "center": (21.0287, 105.8523), "landmark": "Hồ Hoàn Kiếm",
        "bounds": (105.10, 20.50, 106.14, 21.45),
        "districts": ["Ba Đình", "Ba Vì", "Bắc Từ Liêm", "Cầu Giấy", "Chương Mỹ", "Đan Phượng", "Đông Anh",
                      "Đống Đa", "Gia Lâm", "Hà Đông", "Hai Bà Trưng", "Hoài Đức", "Hoàn Kiếm", "Hoàng Mai",
                      "Long Biên", "Mê Linh", "Mỹ Đức", "Nam Từ Liêm", "Phú Xuyên", "Phúc Thọ", "Quốc Oai",
                      "Sóc Sơn", "Sơn Tây", "Tây Hồ", "Thạch Thất", "Thanh Oai", "Thanh Trì", "Thanh Xuân",
                      "Thường Tín", "Ứng Hòa"],
    },
    "dn": {
        "label": "Đà Nẵng", "quota": 700, "center": (16.0600, 108.2270), "landmark": "Cầu Rồng",
        "bounds": (107.72, 15.83, 108.43, 16.29),
        "districts": ["Cẩm Lệ", "Hải Châu", "Hòa Vang", "Liên Chiểu", "Ngũ Hành Sơn", "Sơn Trà", "Thanh Khê"],
    },
}
KINDS = {"room": "Phòng trọ", "apartment": "Căn hộ", "house": "Nhà nguyên căn", "other": "Loại hình khác"}
NEARBY_FEATURES = ("hospital_km", "schools_1km", "bus_stops_1km", "parks_1km")
LOCAL_FEATURES = ("university_km", "universities_1km", *NEARBY_FEATURES)
FIELDS = [
    "id", "city", "district", "ward", "street", "kind", "posted_at", "year", "month",
    "price_vnd", "area_m2", "unit_price", *AMENITIES, "latitude", "longitude",
    "geocode_level", "center_km", "university_km", "university_name", "universities_1km", *NEARBY_FEATURES,
]


def key(value):
    normalized = unicodedata.normalize("NFKD", (value or "").casefold().replace("đ", "d"))
    return " ".join(re.findall(r"[a-z0-9]+", "".join(c for c in normalized if not unicodedata.combining(c))))


def district_key(value):
    value = re.sub(r"^(?:quan|q|huyen|h|thi xa|tx|thanh pho|tp) ", "", key(value))
    return str(int(value)) if value.isdecimal() else value


def ward_key(value):
    value = re.sub(r"^(?:phuong|p|xa|thi tran|tt) ", "", key(value))
    return str(int(value)) if value.isdecimal() else value


def street_key(value):
    value = re.sub(r"^(?:so\s+)?\d+[a-z]?(?:[/.-]\d+[a-z]?)*\s+(?=[^0-9])", "", value.strip(), flags=re.I)
    return re.sub(r"^(?:duong|pho) ", "", key(value))


def parse_date(value):
    value = value.strip()
    prefix = re.match(r"^(\d{4})-(\d{1,2})-(\d{1,2})(?:\b|T)", value)
    local = re.fullmatch(r"(\d{1,2})[/-](\d{1,2})[/-](\d{4})", value)
    try:
        if prefix:
            return date(*map(int, prefix.groups()))
        if local:
            day, month, year = map(int, local.groups())
            return date(year, month, day)
    except ValueError:
        return None
    return None


def rental_kind(title):
    if re.search(r"\b(mat bang|van phong|kho xuong|nha xuong|ki ot)\b", title):
        return "other"
    if re.search(r"\b(can ho|chung cu|studio|apartment|penthouse)\b", title):
        return "apartment"
    if re.search(r"\b(phong tro|nha tro|o ghep|phong cho thue|cho thue phong|ky tuc xa)\b", title):
        return "room"
    if re.search(r"\b(nguyen can|biet thu|nha pho|cho thue nha|nha mat tien|nha rieng)\b", title):
        return "house"
    return "other"


def download(url, max_bytes):
    with urlopen(Request(url, headers={"User-Agent": "Mozilla/5.0"}), timeout=30) as response:
        data = response.read(max_bytes + 1)
    if len(data) > max_bytes:
        raise ValueError("Source exceeded download limit")
    return data


def load_ads(raw):
    clean, audit = {}, {}
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        for city, settings in CITIES.items():
            groups = {district_key(d): d for d in settings["districts"]}
            counters, seen, rows = Counter(), set(), []
            with archive.open(f"{city}.csv") as stream:
                for number, item in enumerate(csv.DictReader(io.TextIOWrapper(stream, encoding="utf-8-sig")), 1):
                    counters["raw"] += 1
                    title, address = item["title"].strip(), item["address"].strip()
                    try:
                        price, area = float(item["price"]), float(item["acreage"])
                    except ValueError:
                        counters["invalid_price_or_area"] += 1
                        continue
                    if not (0.2 <= price <= 500 and 5 <= area <= 600):
                        counters["invalid_price_or_area"] += 1
                        continue
                    posted = parse_date(item["published"])
                    if posted is None:
                        counters["unknown_posted_date"] += 1
                        continue
                    parts = [p.strip() for p in address.split(",") if p.strip()]
                    matches = [(i, groups[district_key(p)]) for i, p in enumerate(parts) if district_key(p) in groups]
                    if not title or not matches or re.match(r"^(?:cần\s+)?bán\b", title.casefold()):
                        counters["unrecognized_locality_or_listing"] += 1
                        continue
                    district_index, district = matches[-1]
                    signature = (key(title), key(address), price, area)
                    if signature in seen:
                        counters["duplicate"] += 1
                        continue
                    seen.add(signature)
                    ward = next((p for p in reversed(parts[:district_index])
                                 if re.match(r"^(?:phuong|p|xa|thi tran|tt) ", key(p))), "")
                    ward_is_safe = re.fullmatch(r"[\w .-]{1,32}", ward) and not re.search(r"\d{6,}", ward)
                    features = key(title)
                    rows.append({
                        "id": f"{city}-{number:05}", "city": city, "district": district,
                        "ward": ward if ward_is_safe else "", "kind": rental_kind(features),
                        "posted_at": posted.isoformat(), "year": posted.year, "month": posted.month,
                        "price_vnd": round(price * 1_000_000), "area_m2": area, "unit_price": round(price * 1000 / area, 3),
                        **{name: int(any(re.search(rf"\b{word}\b", features) for word in words))
                           for name, words in AMENITIES.items()},
                        "_roads": tuple(dict.fromkeys(street_key(p) for p in parts[:district_index] if p != ward)),
                    })
            limits = {}
            for kind in KINDS:
                units = [math.log(r["unit_price"]) for r in rows if r["kind"] == kind]
                if len(units) >= 20:
                    lo, hi = np.quantile(units, [0.25, 0.75])
                    limits[kind] = (lo - 1.5 * (hi - lo), hi + 1.5 * (hi - lo))
            kept = []
            for row in rows:
                lo, hi = limits.get(row["kind"], (-math.inf, math.inf))
                if lo <= math.log(row["unit_price"]) <= hi:
                    kept.append(row)
                else:
                    counters["unit_price_outlier"] += 1
            counters["eligible"] = len(kept)
            clean[city], audit[city] = kept, dict(counters)
    return clean, audit


def within(point, bounds):
    lat, lon = point
    x0, y0, x1, y1 = bounds
    return x0 <= lon <= x1 and y0 <= lat <= y1


def district_boundaries():
    shapes = defaultdict(list)
    for feature in json.loads(download(BOUNDARY_FILE, 12_000_000))["features"]:
        shapes[district_key(feature["properties"]["shapeName"])].append(shape(feature["geometry"]))
    result = {}
    for city, settings in CITIES.items():
        for district in settings["districts"]:
            for geom in shapes[district_key(district)]:
                point = geom.representative_point()
                if within((point.y, point.x), settings["bounds"]):
                    result[(city, district)] = (prep(geom), (point.y, point.x))
                    break
    return result


def privacy_coordinate(point):
    return tuple(round(value, 4) for value in point)


def clean_name(value):
    if not value or len(value) > 100 or re.search(r"\d{7,}|@", value):
        return ""
    return value.strip()


def osm_extract(rows):
    wanted_roads = {k for row in rows for k in row["_roads"] if k}
    wanted_wards = {ward_key(row["ward"]) for row in rows if row["ward"]}
    WORK.mkdir(parents=True, exist_ok=True)
    # libosmium can hold the Windows memory-mapped index open until process exit.
    with TemporaryDirectory(dir=WORK, prefix="osm-") as temporary:
        scan = subprocess.run(
            [sys.executable, "-m", "backend.rental_study_data", "--osm-index", (Path(temporary) / "nodes.idx").as_posix()],
            input=json.dumps([sorted(wanted_roads), sorted(wanted_wards)]),
            capture_output=True, text=True, encoding="utf-8", cwd=ROOT,
        )
        if scan.returncode:
            raise RuntimeError(f"OpenStreetMap scan failed: {scan.stderr.strip()}")
        roads, wards, campuses, timestamp = json.loads(scan.stdout)
    return ({tuple(k): v for k, v in roads}, {tuple(k): v for k, v in wards}, campuses, timestamp)


def read_osm(index):
    import osmium

    roads, ward_names = json.load(sys.stdin)
    wanted_roads, wanted_wards = set(roads), set(ward_names)
    road_points, wards, campuses = defaultdict(list), defaultdict(list), defaultdict(list)
    with osmium.io.Reader(str(OSM)) as reader:
        timestamp = reader.header().get("osmosis_replication_timestamp")
    processor = osmium.FileProcessor(str(OSM), osmium.osm.NODE | osmium.osm.WAY)
    processor.with_locations(f"sparse_file_array,{index}").with_filter(osmium.filter.KeyFilter("highway", "place", "amenity"))
    for obj in processor:
        tags = obj.tags
        name = clean_name(tags.get("name:vi") or tags.get("name"))
        if not name:
            continue
        school = tags.get("amenity") == "university"
        road = obj.is_way() and bool(tags.get("highway")) and street_key(name) in wanted_roads
        ward = obj.is_node() and tags.get("place") in ("suburb", "quarter", "village", "neighbourhood", "town") and ward_key(name) in wanted_wards
        if not (road or ward or school):
            continue
        if obj.is_node():
            if not obj.location.valid():
                continue
            point = (obj.location.lat, obj.location.lon)
        else:
            positions = [(n.location.lat, n.location.lon) for n in obj.nodes if n.location.valid()]
            if not positions:
                continue
            if school:
                point = tuple(np.mean(positions, axis=0))
            else:
                point = positions[len(positions) // 2]
        for city, city_config in CITIES.items():
            if not within(point, city_config["bounds"]):
                continue
            if school:
                campuses[city].append((name, point))
            if road:
                road_points[(city, street_key(name))].append((name, point))
            if ward:
                wards[(city, ward_key(name))].append((name, point))
    print(json.dumps([list(road_points.items()), list(wards.items()), campuses, timestamp]))


def haversine(point, target):
    Lat, Lon = np.radians(np.asarray(point)).T
    lat, lon = np.radians(target)
    a = np.sin((Lat - lat) / 2) ** 2 + np.cos(Lat) * math.cos(lat) * np.sin((Lon - lon) / 2) ** 2
    return 2 * EARTH_KM * np.arcsin(np.sqrt(np.clip(a, 0, 1)))


def xyz(points):
    lat, lon = np.radians(np.asarray(points)).T
    return np.column_stack((np.cos(lat) * np.cos(lon), np.cos(lat) * np.sin(lon), np.sin(lat)))


def university_index(values):
    candidates = defaultdict(list)
    filtered = []
    for name, point in sorted(values):
        same_name = candidates[key(name)]
        if any(float(haversine(point, other)) < 0.2 for other in same_name):
            continue
        same_name.append(point)
        filtered.append((name, point))
    if not filtered:
        raise RuntimeError("OSM extract has no named universities for one of the study cities")
    return filtered, cKDTree(xyz([p for _, p in filtered]))


def geocode(rows, boundaries, roads, wards, campuses):
    indexes = {city: university_index(campuses[city]) for city in CITIES}
    for row in rows:
        city, district = row["city"], row["district"]
        boundary = boundaries.get((city, district))
        row.update(street="", latitude=None, longitude=None, geocode_level="unmatched",
                   center_km=None, university_km=None, university_name="", universities_1km=None)
        candidates = row.pop("_roads")
        if boundary is None:
            continue
        geom, point = boundary

        def covered(items):
            return [(name, p) for name, p in items if geom.covers(Point(p[1], p[0]))]

        nearby_wards = covered(wards.get((city, ward_key(row["ward"])), [])) if row["ward"] else []
        level = "district"
        if len(nearby_wards) == 1:
            _, point = nearby_wards[0]
            level = "ward"
        for street in candidates:
            matches = covered(roads.get((city, street), []))
            if matches:
                row["street"], point = min(matches, key=lambda pair: haversine(pair[1], point))
                level = "street"
                break
        point = privacy_coordinate(point)
        nearest, tree = indexes[city]
        vector = xyz([point])[0]
        _, index = tree.query(vector)
        campus, campus_point = nearest[int(index)]
        row.update(latitude=point[0], longitude=point[1], geocode_level=level,
                   center_km=round(float(haversine(point, CITIES[city]["center"])), 3),
                   university_km=round(float(haversine(point, campus_point)), 3), university_name=campus,
                   universities_1km=len(tree.query_ball_point(vector, 2 * math.sin(0.5 / EARTH_KM))))
    return {city: [name for name, _ in index[0]] for city, index in indexes.items()}


def add_nearby_features(rows):
    """Read one PostGIS snapshot per batch. Identical coordinates share the same GIS measurements."""
    from database.connection import ket_noi_db
    from psycopg2.extras import execute_values

    coordinates = {}
    for row in rows:
        row.update(dict.fromkeys(NEARBY_FEATURES))
        if row["geocode_level"] in ("street", "ward") and row["longitude"] not in (None, "") and row["latitude"] not in (None, ""):
            point = (float(row["longitude"]), float(row["latitude"]))
            coordinates.setdefault(point, []).append(row)
    if not coordinates:
        return

    conn = ket_noi_db()
    if conn is None:
        raise RuntimeError("Không kết nối được PostGIS để tính tiện ích.")
    with closing(conn), conn, conn.cursor() as cursor:
        conn.set_session(isolation_level="REPEATABLE READ", readonly=True)
        for city in {r["city"] for group in coordinates.values() for r in group}:
            cursor.execute("""
                SELECT count(DISTINCT category) FROM osm_pois
                WHERE category IN ('hospital','school','bus_stop','park')
                  AND geom && ST_MakeEnvelope(%s,%s,%s,%s,4326)
            """, CITIES[city]["bounds"])
            if cursor.fetchone()[0] != 4:
                raise ValueError(f"Thiếu lớp dữ liệu tiện ích tại {city}.")
        measurements = execute_values(cursor, """
            WITH locations(lon, lat) AS (VALUES %s),
            points AS (SELECT lon, lat, ST_SetSRID(ST_MakePoint(lon, lat),4326)::geography AS g FROM locations)
            SELECT lon, lat, hospital.km, counts.schools, counts.stops, counts.parks
            FROM points CROSS JOIN LATERAL (
                SELECT ST_Distance(p.geom::geography, points.g) / 1000 AS km
                FROM osm_pois p WHERE p.category = 'hospital' AND p.geom IS NOT NULL
                ORDER BY p.geom::geography <-> points.g LIMIT 1
            ) hospital CROSS JOIN LATERAL (
                SELECT count(*) FILTER (WHERE category='school') AS schools,
                       count(*) FILTER (WHERE category='bus_stop') AS stops,
                       count(*) FILTER (WHERE category='park') AS parks
                FROM osm_pois WHERE category IN ('school','bus_stop','park')
                  AND ST_DWithin(geom::geography, points.g, 1000)
            ) counts
        """, list(coordinates), page_size=500, fetch=True)
    for lon, lat, km, schools, stops, parks in measurements:
        for row in coordinates[(float(lon), float(lat))]:
            row.update(hospital_km=round(km, 3), schools_1km=schools, bus_stops_1km=stops, parks_1km=parks)


def write_rentals(path, rows):
    with path.open("w", newline="", encoding="utf-8-sig") as stream:
        writer = csv.DictWriter(stream, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows(rows)


def publish(path, write):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    try:
        write(temporary)
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


def prepare():
    raw = download(RENTAL_ARCHIVE, 4_000_000)
    clean, audit = load_ads(raw)
    total = sum(config["quota"] for config in CITIES.values())
    generator = random.Random(42)
    rows = []
    missing = 0
    surplus = []
    for city, config in CITIES.items():
        selected = generator.sample(clean[city], min(config["quota"], len(clean[city])))
        rows.extend(selected)
        missing += config["quota"] - len(selected)
        ids = {r["id"] for r in selected}
        surplus.extend(r for r in clean[city] if r["id"] not in ids)
        print(f"{city}: {len(clean[city])} eligible, {len(selected)} sampled", flush=True)
    if missing:
        rows.extend(generator.sample(surplus, missing))
    assert len(rows) == total and len({r["id"] for r in rows}) == total
    boundaries = district_boundaries()
    print(f"Geocoding with {len(boundaries)} historical districts and the local OSM extract", flush=True)
    roads, wards, campuses, timestamp = osm_extract(rows)
    catalog = geocode(rows, boundaries, roads, wards, campuses)
    rows.sort(key=lambda r: (r["city"], r["id"]))
    summary = {
        "source": KAGGLE, "source_license": "CC0 1.0", "downloaded": date.today().isoformat(),
        "archive_sha256": sha256(raw).hexdigest(), "osm_timestamp": timestamp,
        "boundaries": BOUNDARY_FILE, "boundary_year": 2020, "boundary_license": "CC BY 3.0 IGO",
        "audit": audit, "universities": catalog,
        "geocoding": {city: dict(Counter(r["geocode_level"] for r in rows if r["city"] == city)) for city in CITIES},
        "total": len(rows),
    }
    print(summary["geocoding"], flush=True)
    add_nearby_features(rows)
    publish(DATA / "rentals.csv", lambda path: write_rentals(path, rows))
    publish(DATA / "source.json", lambda p: p.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--osm-index", help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.osm_index:
        read_osm(args.osm_index)
    else:
        prepare()
