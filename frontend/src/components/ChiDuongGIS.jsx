import { useEffect, useState } from "react";
import { GeoJSON, useMap } from "react-leaflet";

// Dijkstra: gọi API để tìm đường từ phòng đến tiện ích theo thời gian di chuyển.
// GeoJSON: nhận hình học tuyến từ API rồi vẽ tuyến đó lên bản đồ Leaflet.
export default function ChiDuongGIS({
    api,
    roomId,
    poi,
    mode,
    onResult,
    historicRental = false,
}) {
    // Lấy bản đồ Leaflet hiện tại để tự căn khung nhìn theo tuyến vừa tìm.
    const map = useMap();
    // route giữ dữ liệu tuyến GeoJSON để các lớp bên dưới vẽ lên bản đồ.
    const [route, setRoute] = useState(null);

    // Lấy mã tiện ích; dấu ?. giúp không lỗi khi người dùng chưa chọn tiện ích.
    const poiId = poi?.id;

    useEffect(() => {
        setRoute(null);

        if (!roomId || !poiId || !mode) {
            onResult(null);
            return;
        }

        // Cho phép hủy yêu cầu cũ nếu người dùng đổi điểm đến hoặc phương tiện.
        const controller = new AbortController();

        onResult({
            loading: true
        });

        // Gửi yêu cầu tính tuyến và nhận kết quả GeoJSON từ backend.
        const loadRoute = async () => {
            try {
                const response = await fetch(
                    `${api}/api/routing/${historicRental ? "references" : "rooms"}/${roomId}/pois/${poiId}?mode=${mode}`,
                    {
                        signal: controller.signal
                    }
                );

                // Đọc JSON gồm thông tin tuyến, thời gian và khoảng cách.
                const data = await response.json();

                if (!response.ok || !data.success) {
                    throw new Error(
                        typeof data.detail === "string"
                            ? data.detail
                            : "Routing failed"
                    );
                }

                if (controller.signal.aborted) return;

                // Lưu tuyến để các lớp GeoJSON phía dưới được hiển thị.
                setRoute(data.route);

                onResult({
                    loading: false,
                    data
                });

                // Ghép điểm nối đầu, tuyến đường và điểm nối cuối để căn toàn tuyến.
                const points = [
                    ...(data.route.start_connector?.coordinates || []),
                    ...(data.route.geometry?.coordinates || []),
                    ...(data.route.end_connector?.coordinates || [])
                ];

                if (points.length > 1) {
                    // Chuyển thứ tự GeoJSON [kinh độ, vĩ độ] sang Leaflet [vĩ độ, kinh độ].
                    // Phóng bản đồ vừa đủ để thấy trọn tuyến đường.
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

        // Hủy fetch cũ khi component đóng hoặc đầu vào tuyến thay đổi.
        return () => controller.abort();

    }, [api, roomId, poiId, mode, map, onResult]);

    if (!route) return null;

    return (
        <>
            {/* DIJKSTRA – TÌM ĐƯỜNG TỐI ƯU */}
             {/* Show code 3: Hiển thị đường đi*/}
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

            {/* GeoJSON: vẽ đoạn nối từ ghim phòng tới nút đường gần nhất. */}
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

            {/* GeoJSON: vẽ đoạn nối từ nút đường gần nhất tới tiện ích. */}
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
