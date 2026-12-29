import { GeoJSON } from "react-leaflet";

// Isochrone: lớp bản đồ thời gian tiếp cận; cùng nhãn này dùng ở phần tính vùng backend.
// GeoJSON: mỗi vùng 5, 10 hoặc 15 phút được vẽ từ một Feature riêng.
export default function IsochroneLayer({
  data,
  minutes
}) {
  // Chuẩn hóa đầu vào thành danh sách để hỗ trợ chọn một hoặc nhiều mốc phút.
  const selected = Array.isArray(minutes) ? minutes : [minutes];
  // Chưa có dữ liệu hoặc chưa chọn mốc thời gian thì không vẽ lớp nào.
  if (!data || !selected.length) return null;

  // Giữ lại các mốc người dùng chọn và xếp vùng lớn bên dưới vùng nhỏ.
  const features = (data.features || [])
    .filter(feature => selected.includes(Number(feature.properties.minutes)))
    .sort((a, b) => Number(b.properties.minutes) - Number(a.properties.minutes));

  return (
    <>
      {/*ISOCHRONE – PHÂN TÍCH VÙNG ĐI BỘ */}
      {/*Show code 3: Vẽ vùng lên bản đồ */}
      {features.map(feature => (
        <GeoJSON
          key={`${feature.properties.minutes}-${JSON.stringify(data.origin)}`}
          data={feature}
          style={{
            color: feature.properties.color,
            weight: 2,
            opacity: 0.9,
            fillColor: feature.properties.color,
            fillOpacity: 0.14
          }}
          interactive={false}
        />
      ))}
    </>
  );
}
