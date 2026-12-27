from pathlib import Path
import urllib.request
import urllib.parse
import subprocess
import json
import time

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
DATA.mkdir(parents=True, exist_ok=True)

SERVERS = [
    "https://overpass.osm.ch/api/interpreter",
    "https://overpass.private.coffee/api/interpreter",
    "https://overpass-api.de/api/interpreter",
]

BBOX = "20.90,105.65,21.15,106.00"

QUERIES = {
    "metro_station": f"""
        [out:json][timeout:25];
        (
            nwr["station"="subway"]({BBOX});
            nwr["railway"="station"]["subway"="yes"]({BBOX});
            nwr["railway"="station"]["station"="light_rail"]({BBOX});
        );
        out center;
    """,

    "flood_point": f"""
        [out:json][timeout:25];
        (
            nwr["hazard"="flood"]({BBOX});
            nwr["hazard"="flooding"]({BBOX});
            nwr["flood_prone"="yes"]({BBOX});
        );
        out center;
    """
}

def fetch_osm(query):

    for server in SERVERS:

        # This server covers Switzerland, not Vietnam.
        if "osm.ch" in server:
            continue

        try:
            print("Connecting:", server, flush=True)

            payload = urllib.parse.urlencode({
                "data": query
            }).encode("utf-8")

            request = urllib.request.Request(
                server,
                data=payload,
                headers={
                    "User-Agent": "Tronhanh123-GIS/1.0",
                    "Content-Type":
                        "application/x-www-form-urlencoded"
                }
            )

            with urllib.request.urlopen(
                request,
                timeout=40
            ) as response:

                data = json.loads(
                    response.read().decode("utf-8")
                )

            if "elements" not in data or data.get("remark"):
                raise ValueError(
                    data.get("remark", "Invalid response")
                )

            return data["elements"]

        except Exception as exc:
            print("Server error:", exc, flush=True)
            time.sleep(2)

    return None


def quote(value):
    if value is None:
        return "NULL"

    return "'" + str(value).replace("'", "''") + "'"


def save_pois(elements, category):

    statements = [
        "BEGIN;",
        "SET LOCAL standard_conforming_strings = on;"
    ]

    for element in elements:

        center = element.get("center", element)
        tags = element.get("tags", {})

        lat = center.get("lat")
        lon = center.get("lon")

        if lat is None or lon is None:
            continue

        lat = float(lat)
        lon = float(lon)

        if not (-90 <= lat <= 90 and -180 <= lon <= 180):
            continue

        osm_type = quote(element["type"])
        osm_id = int(element["id"])
        name = quote(tags.get("name"))
        cat = quote(category)

        tags_json = quote(
            json.dumps(tags, ensure_ascii=False)
        )

        statements.append(f"""
            INSERT INTO osm_pois (
                osm_type,
                osm_id,
                name,
                category,
                subcategory,
                tags,
                geom,
                updated_at
            )
            VALUES (
                {osm_type},
                {osm_id},
                {name},
                {cat},
                {cat},
                {tags_json}::jsonb,
                ST_SetSRID(
                    ST_MakePoint({lon}, {lat}),
                    4326
                ),
                NOW()
            )
            ON CONFLICT (osm_type, osm_id)
            DO UPDATE SET
                name = EXCLUDED.name,
                tags = EXCLUDED.tags,
                geom = EXCLUDED.geom,
                updated_at = NOW()
            WHERE osm_pois.category = EXCLUDED.category;
        """)

    statements.append("COMMIT;")

    subprocess.run(
        [
            "docker", "exec", "-i",
            "postgres_db",
            "psql",
            "-X", "-q",
            "-v", "ON_ERROR_STOP=1",
            "-U", "postgres",
            "-d", "tronhanh123"
        ],
        input="\n".join(statements).encode("utf-8"),
        check=True
    )


print("===== BUOC 96.3 =====")

for category, query in QUERIES.items():

    print("\nCATEGORY:", category, flush=True)

    elements = fetch_osm(query)

    if elements is None:
        print("FAILED: OSM servers unavailable")
        continue

    output = DATA / f"osm_{category}.json"

    output.write_text(
        json.dumps(
            elements,
            ensure_ascii=False,
            indent=2
        ),
        encoding="utf-8"
    )

    print("OSM objects:", len(elements))

    if elements:
        save_pois(elements, category)
        print("DATABASE UPDATED")
    else:
        print("NO MATCHING OSM DATA")

    time.sleep(2)


print("\n===== DATABASE STATISTICS =====")

subprocess.run([
    "docker", "exec",
    "postgres_db",
    "psql",
    "-U", "postgres",
    "-d", "tronhanh123",
    "-c",
    """
    SELECT category, COUNT(*) AS total
    FROM osm_pois
    GROUP BY category
    ORDER BY total DESC;
    """
], check=True)
