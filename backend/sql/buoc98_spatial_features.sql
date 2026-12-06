BEGIN;

CREATE INDEX IF NOT EXISTS idx_pois_university_utm
ON osm_pois USING GIST (geom_utm)
WHERE category = 'university';

CREATE INDEX IF NOT EXISTS idx_pois_metro_utm
ON osm_pois USING GIST (geom_utm)
WHERE category = 'metro_station';

CREATE INDEX IF NOT EXISTS idx_pois_flood_utm
ON osm_pois USING GIST (geom_utm)
WHERE category = 'flood_point';

CREATE OR REPLACE VIEW vw_room_spatial_features AS

SELECT
    r.id AS room_id,
    r.title,
    r.address,
    r.district,
    r.price,
    r.area,
    r.latitude,
    r.longitude,

    ST_X(r.geom_utm) AS easting_m,
    ST_Y(r.geom_utm) AS northing_m,

    ROUND(
        r.price / NULLIF(r.area, 0),
        2
    ) AS price_per_m2,

    u.name AS nearest_university,
    ROUND(u.distance_m::numeric, 2)
        AS nearest_university_m,

    h.name AS nearest_hospital,
    ROUND(h.distance_m::numeric, 2)
        AS nearest_hospital_m,

    b.name AS nearest_bus_stop,
    ROUND(b.distance_m::numeric, 2)
        AS nearest_bus_stop_m,

    m.name AS nearest_metro,
    ROUND(m.distance_m::numeric, 2)
        AS nearest_metro_m,

    f.name AS nearest_flood_point,
    ROUND(f.distance_m::numeric, 2)
        AS nearest_flood_m,

    k.name AS nearest_park,
    ROUND(k.distance_m::numeric, 2)
        AS nearest_park_m,

    p.universities_1km,
    p.hospitals_1km,
    p.bus_stops_1km,
    p.metro_stations_1km,
    p.parks_1km,
    p.schools_1km,
    p.flood_points_1km,
    p.total_pois_1km,
    p.total_amenities_1km,

    ROUND(
        (p.total_amenities_1km / PI())::numeric,
        2
    ) AS amenity_density_km2

FROM rooms r

LEFT JOIN LATERAL (
    SELECT
        name,
        ST_Distance(
            r.geom_utm, geom_utm
        ) AS distance_m
    FROM osm_pois
    WHERE category = 'university'
      AND geom_utm IS NOT NULL
    ORDER BY geom_utm <-> r.geom_utm
    LIMIT 1
) u ON TRUE

LEFT JOIN LATERAL (
    SELECT
        name,
        ST_Distance(
            r.geom_utm, geom_utm
        ) AS distance_m
    FROM osm_pois
    WHERE category = 'hospital'
      AND geom_utm IS NOT NULL
    ORDER BY geom_utm <-> r.geom_utm
    LIMIT 1
) h ON TRUE

LEFT JOIN LATERAL (
    SELECT
        name,
        ST_Distance(
            r.geom_utm, geom_utm
        ) AS distance_m
    FROM osm_pois
    WHERE category = 'bus_stop'
      AND geom_utm IS NOT NULL
    ORDER BY geom_utm <-> r.geom_utm
    LIMIT 1
) b ON TRUE

LEFT JOIN LATERAL (
    SELECT
        name,
        ST_Distance(
            r.geom_utm, geom_utm
        ) AS distance_m
    FROM osm_pois
    WHERE category = 'metro_station'
      AND geom_utm IS NOT NULL
    ORDER BY geom_utm <-> r.geom_utm
    LIMIT 1
) m ON TRUE

LEFT JOIN LATERAL (
    SELECT
        name,
        ST_Distance(
            r.geom_utm, geom_utm
        ) AS distance_m
    FROM osm_pois
    WHERE category = 'flood_point'
      AND geom_utm IS NOT NULL
    ORDER BY geom_utm <-> r.geom_utm
    LIMIT 1
) f ON TRUE

LEFT JOIN LATERAL (
    SELECT
        name,
        ST_Distance(
            r.geom_utm, geom_utm
        ) AS distance_m
    FROM osm_pois
    WHERE category = 'park'
      AND geom_utm IS NOT NULL
    ORDER BY geom_utm <-> r.geom_utm
    LIMIT 1
) k ON TRUE

LEFT JOIN LATERAL (
    SELECT
        COUNT(*) FILTER (
            WHERE category = 'university'
        ) AS universities_1km,

        COUNT(*) FILTER (
            WHERE category = 'hospital'
        ) AS hospitals_1km,

        COUNT(*) FILTER (
            WHERE category = 'bus_stop'
        ) AS bus_stops_1km,

        COUNT(*) FILTER (
            WHERE category = 'metro_station'
        ) AS metro_stations_1km,

        COUNT(*) FILTER (
            WHERE category = 'park'
        ) AS parks_1km,

        COUNT(*) FILTER (
            WHERE category = 'school'
        ) AS schools_1km,

        COUNT(*) FILTER (
            WHERE category = 'flood_point'
        ) AS flood_points_1km,

        COUNT(*) AS total_pois_1km,

        COUNT(*) FILTER (
            WHERE category IN (
                'university',
                'hospital',
                'bus_stop',
                'metro_station',
                'park',
                'school'
            )
        ) AS total_amenities_1km

    FROM osm_pois

    WHERE ST_DWithin(
        r.geom_utm,
        geom_utm,
        1000
    )
) p ON TRUE

WHERE r.status = 'da_duyet'
AND r.geom_utm IS NOT NULL;

COMMIT;

SELECT COUNT(*) AS total_rooms
FROM vw_room_spatial_features;

SELECT
    room_id,
    nearest_university_m,
    nearest_metro_m,
    nearest_flood_m,
    universities_1km,
    metro_stations_1km,
    flood_points_1km,
    total_amenities_1km,
    amenity_density_km2
FROM vw_room_spatial_features
ORDER BY room_id
LIMIT 10;
