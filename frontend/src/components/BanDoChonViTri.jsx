
import { useEffect, useRef, useState } from "react";
import {
  MapContainer,
  TileLayer,
  Marker,
  useMap,
  useMapEvents
} from "react-leaflet";
import L from "leaflet";
import "leaflet/dist/leaflet.css";

const HANOI = [21.0285, 105.8542];

const markerIcon = L.icon({
  iconUrl: "https://unpkg.com/leaflet@1.9.4/dist/images/marker-icon.png",
  iconRetinaUrl: "https://unpkg.com/leaflet@1.9.4/dist/images/marker-icon-2x.png",
  shadowUrl: "https://unpkg.com/leaflet@1.9.4/dist/images/marker-shadow.png",
  iconSize: [25, 41],
  iconAnchor: [12, 41]
});


function MapController({ position }) {
  const map = useMap();

  useEffect(() => {
    if (position) {
      map.flyTo(
        [position.latitude, position.longitude],
        17,
        { duration: 1.2 }
      );
    }
  }, [map, position?.latitude, position?.longitude]);

  return null;
}


function Pin({ position, onChange }) {
  useMapEvents({
    click(e) {
      onChange({
        latitude: e.latlng.lat,
        longitude: e.latlng.lng
      });
    }
  });

  if (!position) return null;

  return (
    <Marker
      position={[position.latitude, position.longitude]}
      icon={markerIcon}
      draggable
      eventHandlers={{
        dragend(e) {
          const p = e.target.getLatLng();

          onChange({
            latitude: p.lat,
            longitude: p.lng
          });
        }
      }}
    />
  );
}

// Geocoding: phần chọn ghim lưu tọa độ cho tin; tìm địa chỉ ở hàm searchAddress bên dưới.
export default function BanDoChonViTri({
  address = "",
  value = null,
  onChange
}) {
  const [position, setPosition] = useState(value);
  const [results, setResults] = useState([]);
  const [loading, setLoading] = useState(false);
  const [message, setMessage] = useState("");

  const requestId = useRef(0);

  useEffect(() => {
    setPosition(value);
  }, [value?.latitude, value?.longitude]);

  useEffect(() => {
    requestId.current += 1;
    setResults([]);
    setMessage("");
  }, [address]);

  function choosePosition(point) {
    const selected = {
      latitude: Number(point.latitude),
      longitude: Number(point.longitude)
    };

    setPosition(selected);
    setResults([]);
    setMessage("Đã chọn vị trí. Bạn có thể kéo ghim để chỉnh lại.");
    onChange?.(selected);
  }

  
  async function searchAddress() {
    const q = address.trim();

    if (!q) {
      setMessage("Vui lòng nhập địa chỉ.");
      return;
    }

    const current = ++requestId.current;

    setLoading(true);
    setResults([]);
    setMessage("");

    try {
      // Tạo tham số tìm kiếm giới hạn kết quả ở Việt Nam và tối đa năm địa chỉ.
      const params = new URLSearchParams({
        q,
        format: "jsonv2",
        limit: "5",
        countrycodes: "vn"
      });

      //GEOCODING – CHUYỂN ĐỊA CHỈ THÀNH TỌA ĐỘ
      //Show code 2: Xử lý tìm tọa độ
      const response = await fetch(
        `https://nominatim.openstreetmap.org/search?${params}`
      );
// fetch(): Gửi yêu cầu đến dịch vụ Nominatim.
// params: Chứa địa chỉ cần tìm.
// await: Chờ phản hồi.
      if (!response.ok) {
        throw new Error("Không thể tìm địa chỉ.");
      }

      // Đọc danh sách địa chỉ cùng vĩ độ và kinh độ do Nominatim trả về.
      const data = await response.json();

      if (current !== requestId.current) return;

      if (!data.length) {
        setMessage("Không tìm thấy địa chỉ. Hãy nhập thêm quận và thành phố.");
        return;
      }

      // GEOCODING – CHUYỂN ĐỊA CHỈ THÀNH TỌA ĐỘ
      //Show code 2: Xử lý tìm tọa độ
      const locations = data.map(item => ({
        name: item.display_name,
        latitude: Number(item.lat),
        longitude: Number(item.lon)
      }));
// data.map(): Duyệt kết quả tìm kiếm.
// display_name: Tên địa chỉ.
// lat: Vĩ độ.
// lon: Kinh độ.
      setResults(locations);

      // Chỉ di chuyển bản đồ, chưa lưu ghim chính thức
      setPosition({
        latitude: locations[0].latitude,
        longitude: locations[0].longitude
      });

      setMessage("Đã tìm thấy. Hãy chọn kết quả phù hợp.");
    } catch (error) {
      if (current === requestId.current) {
        setMessage(error.message);
      }
    } finally {
      if (current === requestId.current) {
        setLoading(false);
      }
    }
  }

  return (
    <div style={{ marginTop: 14 }}>
      <button
        type="button"
        onClick={searchAddress}
        disabled={loading}
        style={{
          background: "#2563eb",
          color: "#fff",
          padding: "10px 16px",
          border: "none",
          borderRadius: 8,
          cursor: "pointer"
        }}
      >
        {loading ? "Đang tìm..." : "🔍 Tìm địa chỉ trên bản đồ"}
      </button>

      {message && <p>{message}</p>}

      {results.map((item, index) => (
        <button
          key={index}
          type="button"
          onClick={() => choosePosition(item)}
          style={{
            display: "block",
            width: "100%",
            textAlign: "left",
            padding: 10,
            marginTop: 6,
            border: "1px solid #ddd",
            borderRadius: 6,
            background: "#f8fafc",
            cursor: "pointer"
          }}
        >
          {item.name}
        </button>
      ))}

      <div style={{ marginTop: 12 }}>
        <p style={{ margin: '0 0 8px', color: '#475569', fontSize: 13 }}>
          Bấm bản đồ để đặt ghim vị trí phòng; kéo ghim để điều chỉnh vị trí.
        </p>
        
        <MapContainer
          center={
            position
              ? [position.latitude, position.longitude]
              : HANOI
          }
          zoom={position ? 16 : 12}
          style={{
            height: 380,
            width: "100%",
            borderRadius: 12
          }}
        >
          
          <TileLayer
            attribution="&copy; OpenStreetMap contributors"
            url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
          />

          <MapController position={position} />

          <Pin
            position={position}
            onChange={choosePosition}
          />
        </MapContainer>
      </div>

      {position && (
        <p>
          Vĩ độ: {position.latitude.toFixed(6)}
          {" | "}
          Kinh độ: {position.longitude.toFixed(6)}
        </p>
      )}
    </div>
  );
}
