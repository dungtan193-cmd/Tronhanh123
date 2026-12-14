import { useEffect, useState } from "react";
import { GeoJSON, useMap } from "react-leaflet";

export default function ChiDuongGIS({
    api,
    roomId,
    poi,
    mode,
    onResult,
    historicRental = false,
}) {
    const map = useMap();
    const [route, setRoute] = useState(null);

    const poiId = poi?.id;

    useEffect(() => {
        setRoute(null);

        if (!roomId || !poiId || !mode) {
            onResult(null);
            return;
        }

        const controller = new AbortController();

        onResult({
            loading: true
        });

        const loadRoute = async () => {
            try {
                const response = await fetch(
                    `${api}/api/routing/${historicRental ? "references" : "rooms"}/${roomId}/pois/${poiId}?mode=${mode}`,
                    {
                        signal: controller.signal
                    }
                );

                const data = await response.json();

                if (!response.ok || !data.success) {
                    throw new Error(
                        typeof data.detail === "string"
                            ? data.detail
                            : "Routing failed"
                    );
                }

                if (controller.signal.aborted) return;

                setRoute(data.route);

                onResult({
                    loading: false,
                    data
                });

                const points = [
                    ...(data.route.start_connector?.coordinates || []),
                    ...(data.route.geometry?.coordinates || []),
                    ...(data.route.end_connector?.coordinates || [])
                ];

                if (points.length > 1) {
                    map.fitBounds(
                        points.map(([lon, lat]) => [lat, lon]),
                        {
                            padding: [40, 40],
                            maxZoom: 17
                        }
                    );
                }

            } catch (error) {

                if (error.name === "AbortError") return;
                if (controller.signal.aborted) return;

                onResult({
                    loading: false,
                    error: error.message
                });
            }
        };

        loadRoute();

        return () => controller.abort();

    }, [api, roomId, poiId, mode, map, onResult]);

    if (!route) return null;

    return (
        <>
            {route.geometry && (
                <GeoJSON
                    key={`${roomId}-${poiId}-${mode}-road`}
                    data={route.geometry}
                    style={{
                        color: "#2563eb",
                        weight: 6,
                        opacity: 0.9
                    }}
                    interactive={false}
                />
            )}

            {route.start_connector && (
                <GeoJSON
                    key={`${roomId}-${poiId}-${mode}-start`}
                    data={route.start_connector}
                    style={{
                        color: "#2563eb",
                        weight: 3,
                        dashArray: "6 8"
                    }}
                    interactive={false}
                />
            )}

            {route.end_connector && (
                <GeoJSON
                    key={`${roomId}-${poiId}-${mode}-end`}
                    data={route.end_connector}
                    style={{
                        color: "#2563eb",
                        weight: 3,
                        dashArray: "6 8"
                    }}
                    interactive={false}
                />
            )}
        </>
    );
}
