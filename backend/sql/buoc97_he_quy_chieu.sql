BEGIN;

CREATE EXTENSION IF NOT EXISTS postgis;

-- POI: WGS84 sang UTM Zone 48N
ALTER TABLE osm_pois
ADD COLUMN IF NOT EXISTS geom_utm
geometry(Point, 32648)
GENERATED ALWAYS AS (
    ST_Transform(geom, 32648)
) STORED;

-- Room geometry in WGS84
ALTER TABLE rooms
ADD COLUMN IF NOT EXISTS geom_wgs84
geometry(Point, 4326)
GENERATED ALWAYS AS (
    CASE
        WHEN latitude BETWEEN -90 AND 90
         AND longitude BETWEEN -180 AND 180
        THEN ST_SetSRID(
            ST_MakePoint(longitude, latitude),
            4326
        )
        ELSE NULL
    END
) STORED;

-- Room geometry in UTM
ALTER TABLE rooms
ADD COLUMN IF NOT EXISTS geom_utm
geometry(Point, 32648)
GENERATED ALWAYS AS (
    CASE
        WHEN latitude BETWEEN -90 AND 90
         AND longitude BETWEEN -180 AND 180
        THEN ST_Transform(
            ##hệ tọa độ
            ST_SetSRID(
                ST_MakePoint(longitude, latitude),
                4326
            ),
            32648
        )
        ELSE NULL
    END
) STORED;

-- Spatial indexes
CREATE INDEX IF NOT EXISTS idx_osm_pois_geom_utm
ON osm_pois USING GIST (geom_utm);

CREATE INDEX IF NOT EXISTS idx_rooms_geom_wgs84
ON rooms USING GIST (geom_wgs84);

CREATE INDEX IF NOT EXISTS idx_rooms_geom_utm
ON rooms USING GIST (geom_utm);

COMMIT;

ANALYZE rooms;
ANALYZE osm_pois;

SELECT
    category,
    COUNT(*) AS total,
    COUNT(geom_utm) AS utm_ready
FROM osm_pois
GROUP BY category
ORDER BY total DESC;

SELECT
    id,
    latitude,
    longitude,
    ST_SRID(geom_wgs84) AS srid_wgs84,
    ST_SRID(geom_utm) AS srid_utm,
    ROUND(ST_X(geom_utm)::numeric, 2) AS easting_m,
    ROUND(ST_Y(geom_utm)::numeric, 2) AS northing_m
FROM rooms
WHERE geom_utm IS NOT NULL
ORDER BY id
LIMIT 10;
