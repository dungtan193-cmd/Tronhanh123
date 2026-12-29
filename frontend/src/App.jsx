import ChiDuongGIS from "./components/ChiDuongGIS";
import IsochroneLayer from "./components/IsochroneLayer";
import BanDoChonViTri from "./components/BanDoChonViTri";
import GISAnalysis from './pages/GISAnalysis'

import { lazy, Suspense, useEffect, useMemo, useRef, useState } from 'react'
//Khai báo thư viện — dòng 7–9
//maplayer
//Show code 1: Nhập thư viện
import { MapContainer, TileLayer, Marker, Popup, Circle,
  CircleMarker, useMap, useMapEvents } from 'react-leaflet'
import L from 'leaflet'
//Các thành phần liên quan trực tiếp đến Map Layer:
//- MapContainer: Khởi tạo bản đồ để chứa các lớp dữ liệu.
// TileLayer: Tải và hiển thị lớp bản đồ nền.
// L: Cho phép sử dụng các chức năng của Leaflet.
// leaflet.css: Định dạng giao diện bản đồ.
import 'leaflet/dist/leaflet.css'
import './App.css'
import './RentalDirectory.css'
const API = 'http://localhost:8000'
const CumGhimPhong = lazy(() => import('./components/CumGhimPhong'))
const RoomDetailPage = lazy(() => import('./components/RoomDetailPage'))
const PriceExplanation = lazy(() => import('./components/PriceExplanation'))
const DashboardAI = lazy(() => import('./DashboardAI'))
const SupportChat = lazy(() => import('./components/SupportChat'))
const SupportInbox = lazy(() => import('./components/SupportChat').then(module => ({ default: module.SupportInbox })))
const RoomNotifications = lazy(() => import('./components/RoomNotifications'))

const HA_NOI = [21.0285, 105.8542]
const TAM_BA_THANH_PHO = [17.2, 106.4]
const THANH_PHO_TAT_CA = { ten: 'Cả 3 thành phố', tam: TAM_BA_THANH_PHO }
const THANH_PHO = {
  hn: { ten: 'Hà Nội', tam: HA_NOI, phamVi: [[20.50, 105.10], [21.45, 106.14]], viDu: 'Cầu Giấy' },
  hcm: { ten: 'TP.HCM', tam: [10.7721, 106.6983], phamVi: [[10.30, 106.32], [11.21, 107.14]], viDu: 'Quận 1' },
  dn: { ten: 'Đà Nẵng', tam: [16.0600, 108.2270], phamVi: [[15.83, 107.72], [16.29, 108.43]], viDu: 'Hải Châu' },
}
const MA_TAT_CA_THANH_PHO = Object.keys(THANH_PHO)
const CAC_THANH_PHO_THEO_LUA_CHON = {
  all: MA_TAT_CA_THANH_PHO,
  hn: ['hn'],
  hcm: ['hcm'],
  dn: ['dn'],
}
const LOAI_HINH_CHO_THUE = { room: 'Phòng trọ', apartment: 'Căn hộ', house: 'Nhà nguyên căn', other: 'Nhà cho thuê' }
const MA_TIN_THAM_KHAO = /^(hn|hcm|dn)-\d{5}$/
// khai báo bán kính
// Radius search: bán kính lọc 5.000 mét đường chim bay quanh điểm người dùng chọn.
// bước 1 khai báo hằng số bán kính và thời gian quét tiện ích.
const BAN_KINH_LOC_M = 5000
const THOI_GIAN_QUET_MS = 30_000
//khai báo bản đồ
// maplayer: tích hợp ảnh bản đồ nền Esri vào Leaflet; Leaflet điền mức zoom và chỉ số ô.
//Show code 2: Nguồn bản đồ
const ESRI_TILES = 'https://server.arcgisonline.com/ArcGIS/rest/services/World_Street_Map/MapServer/tile/{z}/{y}/{x}'
//const: Khai báo biến không được gán lại.
// ESRI_TILES: Biến chứa đường dẫn tải bản đồ.
// z: Mức thu phóng.
// y: Hàng của ô ảnh.
// x: Cột của ô ảnh.
const ESRI_ATTRIBUTION = 'Tiles &copy; Esri &mdash; Source: Esri, HERE, Garmin, OpenStreetMap contributors, and the GIS user community'

const MUC_GIA = [
  ['all', 'Tất cả'], ['under3', 'Dưới 3 triệu'], ['3to5', '3–5 triệu'], ['over5', 'Trên 5 triệu'],
]

const MUC_DIEN_TICH = [
  ['all', 'Tất cả'], ['under20', 'Dưới 20 m²'], ['20to30', '20–30 m²'],
  ['30to50', 'Trên 30–50 m²'], ['over50', 'Trên 50 m²'],
]

const DINH_DANG_SO = new Intl.NumberFormat('vi-VN')
const duongDanPhong = (id) => MA_TIN_THAM_KHAO.test(id) ? `/phong-tham-khao/${id}` : `/phong/${id}`
const duongDanThanhPho = (city, query = {}) => `/?${new URLSearchParams({ city, ...query })}`
const chuanHoaTimKiemGIS = (value) => (value || '')
  .replace(/[đĐ]/g, character => character === 'đ' ? 'd' : 'D')
  .normalize('NFD').replace(/\p{M}/gu, '')
  .toLocaleLowerCase('vi').replace(/[^a-z0-9]+/g, ' ').trim()
const chuanHoaTimKiem = (value) => (value || '').normalize('NFD').replace(/\p{M}/gu, '')
  .toLocaleLowerCase('vi').replaceAll('đ', 'd').replace(/[^a-z0-9]+/g, ' ').trim()
const FORM_TIN_DANG_TRONG = {
  title: '', address: '', district: '', price: '', area: '', description: '',
  latitude: '', longitude: '', contact_name: '', contact_phone: '',
}

const GHIM = L.divIcon({
  className: 'tronhanh-map-pin',
  html: '<span class="tronhanh-map-pin-body" aria-hidden="true"></span>',
  iconSize: [32, 34],
  iconAnchor: [16, 27],
  popupAnchor: [0, -25],
})

function SuKienChonViTri({ onChange }) {
  useMapEvents({ click(event) { onChange(event.latlng.lat, event.latlng.lng) } })
  return null
}
//Point Visualization – Định vị và ghim phòng trọ
//Show code 1: Kiểm tra tọa độ
const coToaDoHopLe = (phong) => {
  if (phong.latitude === null || phong.latitude === undefined || phong.latitude === '' ||
      phong.longitude === null || phong.longitude === undefined || phong.longitude === '') return false
  const lat = Number(phong.latitude)
  const lng = Number(phong.longitude)
  return Number.isFinite(lat) && Number.isFinite(lng) && Math.abs(lat) <= 90 && Math.abs(lng) <= 180
}
//coToaDoHopLe: Hàm kiểm tra tọa độ phòng.
// null, undefined, '': Các trường hợp không có dữ liệu.
// return false: Trả về tọa độ không hợp lệ.
// Number(): Chuyển sang kiểu số.
// Number.isFinite(): Kiểm tra số hữu hạn.
// Math.abs(): Tính giá trị tuyệt đối.
// &&: Yêu cầu tất cả điều kiện đều đúng.
function thanhPhoTinDang(phong) {
  const diaChi = chuanHoaTimKiem(phong.address).replace(/\s+viet nam$/, '')
  if (/\b(?:ho chi minh|hcm|sai gon)$/.test(diaChi)) return 'hcm'
  if (/\bda nang$/.test(diaChi)) return 'dn'
  if (/\bha noi$/.test(diaChi)) return 'hn'
  if (coToaDoHopLe(phong)) {
    const lat = Number(phong.latitude)
    const lon = Number(phong.longitude)
    return Object.keys(THANH_PHO).find((ma) => {
      const [[nam, tay], [bac, dong]] = THANH_PHO[ma].phamVi
      return lat >= nam && lat <= bac && lon >= tay && lon <= dong
    }) || 'hn'
  }
  return 'hn'
}

function hienThiTinThamKhao(row, city) {
  const loai = LOAI_HINH_CHO_THUE[row.kind] || LOAI_HINH_CHO_THUE.other
  return {
    id: row.id,
    title: `${loai} ${row.area_m2} m² · ${row.district}`,
    address: [...new Set([row.street, row.ward, row.district, THANH_PHO[city].ten].filter(Boolean))].join(', '),
    district: row.district, price: row.price_vnd, area: row.area_m2,
    created_at: row.posted_at, date: new Date(row.posted_at).toLocaleDateString('vi-VN'),
    latitude: row.latitude, longitude: row.longitude, historic_rental: true,
  }
}


// Bản đồ chọn tọa độ cho cả đăng tin và chỉnh sửa tin.
function BanDoChonViTriCu({ latitude, longitude, onChange }) {
  const hasPosition = latitude !== '' && latitude != null && longitude !== '' && longitude != null &&
    Number.isFinite(Number(latitude)) && Number.isFinite(Number(longitude))
  const position = hasPosition ? [Number(latitude), Number(longitude)] : null
  return (
    <div style={{ margin: '12px 0 18px' }}>
      <p style={{ marginBottom: 8, color: '#475569', fontSize: 14 }}>
        Nhấp vào bản đồ để chọn vị trí phòng trọ. Kéo ghim để điều chỉnh.
      </p>
      <MapContainer key={hasPosition ? 'selected' : 'empty'} center={position || HA_NOI}
        zoom={hasPosition ? 15 : 11} scrollWheelZoom style={{ height: 300, width: '100%', borderRadius: 10, zIndex: 0 }}>

        <TileLayer attribution={ESRI_ATTRIBUTION} url={ESRI_TILES} maxZoom={19} />
        <SuKienChonViTri onChange={onChange} />
        {position && <Marker position={position} icon={GHIM} draggable
          eventHandlers={{ dragend: (event) => {
            const point = event.target.getLatLng()
            onChange(point.lat, point.lng)
          } }} />}
      </MapContainer>
      <p style={{ margin: '9px 0', fontSize: 13, color: hasPosition ? '#166534' : '#92400e' }}>
        {hasPosition ? `Đã chọn: ${Number(latitude).toFixed(6)}, ${Number(longitude).toFixed(6)}` : 'Chưa chọn vị trí trên bản đồ.'}
      </p>
    </div>
  )
}

const mediaUrl = (path) => {
  if (!path) return ''
  if (/^https?:\/\//i.test(path)) return path
  return `${API}${path.startsWith('/') ? '' : '/'}${path}`
}

const tien = (value) =>
  Number(value || 0).toLocaleString('vi-VN') + ' VNĐ'

const giaTrieu = (value) =>
  (Number(value || 0) / 1000000).toFixed(1) + ' triệu/tháng'

const styles = {
  overlay: {
    position: 'fixed',
    inset: 0,
    background: 'rgba(15,23,42,.72)',
    zIndex: 9999,
    display: 'flex',
    justifyContent: 'center',
    alignItems: 'center',
    padding: 15,
  },
  modal: {
    background: '#fff',
    color: '#1f2937',
    borderRadius: 14,
    width: 'min(920px, 100%)',
    maxHeight: '94vh',
    overflowY: 'auto',
    padding: 24,
    position: 'relative',
  },
  close: {
    position: 'absolute',
    right: 15,
    top: 12,
    border: 0,
    background: '#f1f5f9',
    borderRadius: '50%',
    width: 35,
    height: 35,
    fontSize: 24,
    cursor: 'pointer',
    zIndex: 2,
  },
  button: {
    border: 0,
    borderRadius: 8,
    padding: '10px 16px',
    background: '#2563eb',
    color: 'white',
    cursor: 'pointer',
  },
  input: {
    width: '100%',
    padding: 11,
    border: '1px solid #d1d5db',
    borderRadius: 7,
    margin: '6px 0 14px',
    boxSizing: 'border-box',
  },
}


// BƯỚC 85.7: Tiện ích GIS từ PostGIS / OpenStreetMap.
const NHAN_POI_GIS = {
  university: '🎓 Đại học', hospital: '🏥 Bệnh viện',
  bus_stop: '🚌 Trạm xe buýt', park: '🌳 Công viên', school: '🏫 Trường học',
  metro_station: '🚇 Ga metro',
  flood_point: '🌊 Điểm nguy cơ ngập lụt',
}
const MAU_POI_GIS = {
  university: '#2563eb', hospital: '#dc2626', bus_stop: '#ea580c',
  park: '#16a34a', school: '#7c3aed',
  metro_station: '#0891b2',
  flood_point: '#be123c',
}
const dinhDangKhoangCachGIS = (met) => {
  const n = Number(met)
  if (!Number.isFinite(n)) return 'Chưa rõ khoảng cách'
  return n >= 1000 ? `${(n / 1000).toFixed(2)} km` : `${Math.round(n)} m`
}

function DieuHuongBanDoGIS({ diemDuocChon }) {
  const map = useMap()
  useEffect(() => {
    if (!diemDuocChon) return
    const lat = Number(diemDuocChon.latitude)
    const lng = Number(diemDuocChon.longitude)
    if (!Number.isFinite(lat) || !Number.isFinite(lng)) return
    map.flyTo([lat, lng], Math.max(map.getZoom(), 17), { duration: 0.7 })
  }, [map, diemDuocChon])
  return null
}

const tenPOIGIS = (poi) => {
  const ten = typeof poi.name === 'string' ? poi.name.trim() : ''
  return ten || `${(NHAN_POI_GIS[poi.category] || '📌 Tiện ích').replace(/^[^\p{L}\p{N}]+/u, '')} (chưa có tên)`
}

// POI visualization: lấy tiện ích OSM/PostGIS quanh phòng để hiển thị trên bản đồ chi tiết.
function TienIchGIS({ phong }) {
  const [tomTat, setTomTat] = useState(null)
  const [diemGan, setDiemGan] = useState([])
  const [dangTai, setDangTai] = useState(true)
  const [loi, setLoi] = useState('')
  
  // BUOC_100_ISOCHRONE
  const [isoMinutes, setIsoMinutes] = useState([5, 10, 15])
  const [isoData, setIsoData] = useState(null)
  const [isoLoading, setIsoLoading] = useState(false)
  const [isoError, setIsoError] = useState('')

  useEffect(() => {
    setIsoMinutes([5, 10, 15])
    setIsoData(null)
    setIsoError('')
    setIsoLoading(false)
  }, [phong.id, phong.latitude, phong.longitude])

  useEffect(() => {
    if (!isoMinutes.length || isoData) return

    const controller = new AbortController()

    setIsoLoading(true)
    setIsoError('')

    const endpoint = phong.historic_rental ? 'references' : 'rooms'
    fetch(
      `${API}/api/isochrone/${endpoint}/${phong.id}`,
      { signal: controller.signal }
    )
      .then(async response => {
        const payload = await response.json()
        if (!response.ok) {
          throw new Error(payload.detail || 'Không tải được vùng tiếp cận.')
        }
        return payload
      })
      .then(result => {
        if (!controller.signal.aborted) {
          setIsoData(result.data)
        }
      })
      .catch(error => {
        if (!controller.signal.aborted) {
          setIsoError(error.message || 'Không tải được vùng tiếp cận.')
        }
      })
      .finally(() => {
        if (!controller.signal.aborted) {
          setIsoLoading(false)
        }
      })

    return () => controller.abort()
  }, [
    isoMinutes,
    isoData,
    phong.historic_rental,
    phong.id,
    phong.latitude,
    phong.longitude
  ])

  const isoFeatures = (isoData?.features || []).filter(
    item => isoMinutes.includes(Number(item.properties.minutes))
  )

  const isoControls = (
    <div style={{
      margin: '12px 0',
      padding: 12,
      border: '1px solid #d1d5db',
      borderRadius: 10
    }}>
      <strong>Vùng tiếp cận khi đi bộ</strong>
      <p style={{ margin: '6px 0 0', color: '#64748b', fontSize: 13 }}>
        Bật từng lớp 5, 10 hoặc 15 phút; có thể bật cả ba để so sánh vùng đi bộ.
      </p>

      <div style={{
        display: 'flex',
        flexWrap: 'wrap',
        gap: 8,
        marginTop: 10
      }}>
        {[5, 10, 15].map(minutes => (
          <button
            key={minutes}
            type="button"
            aria-pressed={isoMinutes.includes(minutes)}
            onClick={() => setIsoMinutes(current => current.includes(minutes)
              ? current.filter(value => value !== minutes)
              : [...current, minutes].sort((a, b) => a - b))}
            style={{
              padding: '8px 14px',
              borderRadius: 8,
              cursor: 'pointer',
              border: '1px solid #d1d5db',
              background: isoMinutes.includes(minutes)
                ? ({ 5: '#16a34a', 10: '#2563eb', 15: '#ca8a04' }[minutes])
                : '#ffffff',
              color: isoMinutes.includes(minutes) ? '#ffffff' : '#111827'
            }}
          >
            {minutes} phút
          </button>
        ))}
        <button
          type="button"
          onClick={() => setIsoMinutes([])}
          disabled={!isoMinutes.length}
          style={{
            padding: '8px 14px',
            borderRadius: 8,
            cursor: isoMinutes.length ? 'pointer' : 'not-allowed',
            border: '1px solid #d1d5db',
            background: '#ffffff',
            color: '#111827'
          }}
        >
          Tắt vùng
        </button>
      </div>

      {isoMinutes.length > 0 && isoLoading && (
        <p>Đang tính ba vùng tiếp cận theo mạng đường...</p>
      )}

      {isoMinutes.length > 0 && isoError && (
        <p style={{ color: '#dc2626' }}>{isoError}</p>
      )}

      {isoFeatures.length > 0 && (
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(130px, 1fr))', gap: 8, marginTop: 10 }}>
          {isoFeatures.map(feature => (
            <div key={feature.properties.minutes} style={{ borderLeft: `4px solid ${feature.properties.color}`, padding: '6px 9px', background: '#f8fafc' }}>
              <strong>{feature.properties.minutes} phút</strong>
              <div>Diện tích: {feature.properties.area_km2} km²</div>
              <div>Nút đường: {feature.properties.reachable_nodes}</div>
            </div>
          ))}
        </div>
      )}
    </div>
  )

  const [loaiLoc, setLoaiLoc] = useState('all')
  const [diemDuocChon, setDiemDuocChon] = useState(null)

  

    // BUOC_100_ROUTING_UI
    const [routeMode, setRouteMode] = useState("walk");
    const [routeEnabled, setRouteEnabled] = useState(true);
    const [routeResult, setRouteResult] = useState(null);
    const [routeSearch, setRouteSearch] = useState('');

    useEffect(() => {
        setRouteResult(null);
        setRouteSearch('');
    }, [phong.id]);

    const routePoi = diemGan.find(
        p => String(p.id) === String(diemDuocChon?.id)
    ) || diemGan.find(
        p => String(p.id) === String(diemDuocChon)
    ) || null;
    const routeSearchResults = useMemo(() => {
        const query = chuanHoaTimKiemGIS(routeSearch);
        if (!query) return [];
        return diemGan.filter(poi => chuanHoaTimKiemGIS(
            `${tenPOIGIS(poi)} ${NHAN_POI_GIS[poi.category] || poi.category || ''}`
        ).includes(query)).slice(0, 8);
    }, [diemGan, routeSearch]);

    const routingControls = (
        <div style={{
            margin: "14px 0",
            padding: "15px",
            border: "1px solid #dbeafe",
            borderRadius: "12px",
            background: "#f8fafc"
        }}>

            <div style={{
                fontWeight: 700,
                fontSize: "16px",
                marginBottom: "12px"
            }}>
                {"\uD83D\uDDFA\uFE0F Ch\u1EC9 \u0111\u01B0\u1EDDng \u0111\u1EBFn ti\u1EC7n \u00EDch"}
            </div>

            <div style={{
                display: "flex",
                flexWrap: "wrap",
                gap: "8px"
            }}>

                {[
                    ["walk", "\uD83D\uDEB6 \u0110i b\u1ED9"],
                    ["motorcycle", "\uD83D\uDEF5 Xe m\u00E1y"],
                    ["car", "\uD83D\uDE97 \u00D4 t\u00F4"]
                ].map(([value, label]) => (
                    <button
                        type="button"
                        key={value}
                        onClick={() => {
                            setRouteMode(value);
                            setRouteEnabled(true);
                        }}
                        style={{
                            padding: "9px 15px",
                            borderRadius: "8px",
                            cursor: "pointer",
                            border: "1px solid #cbd5e1",
                            background:
                                routeEnabled && routeMode === value
                                    ? "#2563eb"
                                    : "#ffffff",
                            color:
                                routeEnabled && routeMode === value
                                    ? "#ffffff"
                                    : "#334155",
                            fontWeight: 600
                        }}
                    >
                        {label}
                    </button>
                ))}

                <button
                    type="button"
                    onClick={() => {
                        setRouteEnabled(false);
                        setRouteResult(null);
                        setDiemDuocChon(null);
                        setRouteSearch('');
                    }}
                    style={{
                        padding: "9px 15px",
                        border: "1px solid #cbd5e1",
                        borderRadius: "8px",
                        background: "#ffffff",
                        color: "#dc2626",
                        cursor: "pointer"
                    }}
                >
                    {"X\u00F3a tuy\u1EBFn \u0111\u01B0\u1EDDng"}
                </button>

            </div>

            <p style={{
                fontSize: "13px",
                color: "#64748b",
                marginTop: "12px"
            }}>
                Tìm theo tên hoặc loại tiện ích rồi chọn kết quả; bạn cũng có thể bấm trực tiếp lên tiện ích trên bản đồ.
            </p>

            <label style={{ display: 'block', marginBottom: 8, fontSize: 13, fontWeight: 600, color: '#334155' }}>
                Tìm tiện ích gần phòng
                <input
                    type="search"
                    value={routeSearch}
                    onChange={event => setRouteSearch(event.target.value)}
                    placeholder="Ví dụ: bệnh viện, trường học, trạm xe buýt..."
                    aria-label="Tìm tiện ích gần phòng"
                    style={{
                        display: 'block',
                        width: '100%',
                        boxSizing: 'border-box',
                        marginTop: 6,
                        padding: '10px 12px',
                        border: '1px solid #cbd5e1',
                        borderRadius: 8,
                        background: '#fff',
                        fontSize: 14,
                    }}
                />
            </label>

            {routeSearch.trim() && (
                <div style={{ marginBottom: 10 }}>
                    {routeSearchResults.length ? (
                        <div style={{ display: 'grid', gap: 6 }}>
                            {routeSearchResults.map(poi => (
                                <button
                                    type="button"
                                    key={poi.id}
                                    onClick={() => {
                                        setRouteEnabled(true);
                                        setDiemDuocChon({ ...poi });
                                        setRouteSearch('');
                                    }}
                                    style={{
                                        display: 'flex',
                                        justifyContent: 'space-between',
                                        alignItems: 'center',
                                        gap: 10,
                                        width: '100%',
                                        padding: '9px 11px',
                                        border: '1px solid #dbeafe',
                                        borderRadius: 8,
                                        background: '#fff',
                                        color: '#0f172a',
                                        textAlign: 'left',
                                        cursor: 'pointer',
                                    }}
                                >
                                    <span>
                                        <strong style={{ display: 'block', fontSize: 13 }}>{tenPOIGIS(poi)}</strong>
                                        <small style={{ color: '#64748b' }}>{NHAN_POI_GIS[poi.category] || poi.category}</small>
                                    </span>
                                    <span style={{ flexShrink: 0, color: '#2563eb', fontWeight: 700, fontSize: 12 }}>
                                        {dinhDangKhoangCachGIS(poi.distance_m)} · Chỉ đường
                                    </span>
                                </button>
                            ))}
                        </div>
                    ) : (
                        <p style={{ margin: '6px 0', color: '#64748b', fontSize: 13 }}>
                            Không tìm thấy tiện ích phù hợp trong bán kính 1 km.
                        </p>
                    )}
                </div>
            )}

            <select
                value={routePoi?.id || ""}
                onChange={e => {
                    const selected = diemGan.find(
                        p => String(p.id) === e.target.value
                    );

                    setRouteEnabled(true);
                    setDiemDuocChon(selected || null);
                }}
                style={{
                    width: "100%",
                    padding: "10px",
                    border: "1px solid #cbd5e1",
                    borderRadius: "8px",
                    marginBottom: "10px"
                }}
            >
                <option value="">
                    {"Ch\u1ECDn \u0111\u1ECBa \u0111i\u1EC3m c\u1EA7n \u0111\u1EBFn"}
                </option>

                {diemGan.map(poi => (
                    <option key={poi.id} value={poi.id}>
                        {tenPOIGIS(poi)}
                    </option>
                ))}
            </select>

            {routeEnabled && routeResult?.loading && (
                <p style={{color: "#2563eb"}}>
                    {"\u0110ang t\u00EDnh tuy\u1EBFn \u0111\u01B0\u1EDDng..."}
                </p>
            )}

            {routeEnabled && routeResult?.error && (
                <p style={{color: "#dc2626"}}>
                    {"Kh\u00F4ng t\u00ECm \u0111\u01B0\u1EE3c tuy\u1EBFn \u0111\u01B0\u1EDDng ph\u00F9 h\u1EE3p."}
                </p>
            )}

            {routeEnabled && routeResult?.data && (
                <div style={{
                    background: "#ffffff",
                    padding: "15px",
                    borderRadius: "10px",
                    border: "1px solid #bfdbfe"
                }}>

                    <div style={{
                        display: "flex",
                        flexDirection: "column",
                        gap: "8px",
                        marginBottom: "15px"
                    }}>

                        <div style={{
                            color: "#dc2626",
                            fontWeight: 600
                        }}>
                            {"\uD83D\uDCCD Xu\u1EA5t ph\u00E1t: "}
                            {routeResult.data.room_title}
                        </div>

                        <div style={{
                            paddingLeft: "10px",
                            color: "#64748b"
                        }}>
                            {"\u2193"}
                        </div>

                        <div style={{
                            color: "#16a34a",
                            fontWeight: 600
                        }}>
                            {"\uD83C\uDFC1 \u0110i\u1EC3m \u0111\u1EBFn: "}
                            {routeResult.data.poi_name ||
                                tenPOIGIS(routePoi || {})}
                        </div>

                    </div>

                    <div style={{
                        display: "grid",
                        gridTemplateColumns: "1fr 1fr",
                        gap: "12px",
                        marginTop: "15px"
                    }}>

                        <div>
                            <div style={{color: "#64748b"}}>
                                {"Qu\u00E3ng \u0111\u01B0\u1EDDng"}
                            </div>

                            <strong style={{
                                fontSize: "23px",
                                color: "#2563eb"
                            }}>
                                {routeResult.data.route.distance_m >= 1000
                                    ? (
                                        routeResult.data.route.distance_m / 1000
                                    ).toFixed(2) + " km"
                                    : Math.round(
                                        routeResult.data.route.distance_m
                                    ) + " m"}
                            </strong>
                        </div>

                        <div>
                            <div style={{color: "#64748b"}}>
                                {"Th\u1EDDi gian d\u1EF1 ki\u1EBFn"}
                            </div>

                            <strong style={{
                                fontSize: "23px",
                                color: "#16a34a"
                            }}>
                                {routeResult.data.route.duration_minutes}
                                {" ph\u00FAt"}
                            </strong>
                        </div>

                    </div>

                    <p style={{
                        color: "#64748b",
                        fontSize: "12px",
                        marginTop: "12px"
                    }}>
                        {routeResult.data.route_note || "Th\u1EDDi gian \u01B0\u1EDBc t\u00EDnh, ch\u01B0a t\u00EDnh t\u1EAFc \u0111\u01B0\u1EDDng."}
                    </p>

                    {routeResult.data.poi_category === "flood_point" && (
                        <p style={{color: "#b45309"}}>
                            {"C\u1EA3nh b\u00E1o: \u0110\u00E2y l\u00E0 \u0111i\u1EC3m nguy c\u01A1 ng\u1EADp, kh\u00F4ng ph\u1EA3i \u0111i\u1EC3m \u0111\u1EBFn khuy\u1EBFn ngh\u1ECB."}
                        </p>
                    )}

                </div>
            )}

        </div>
    );

// B??C 93.58: T? c?p nh?t ti?n ?ch sau khi OSM ??ng b?.
  useEffect(() => {
    const controller = new AbortController()
    let dangChay = false

    setDangTai(true)
    setTomTat(null)
    setDiemGan([])
    setLoi('')
    setLoaiLoc('all')
    setDiemDuocChon(null)

    const taiGIS = async () => {
      if (dangChay || controller.signal.aborted) return
      dangChay = true

      try {
        if (phong.historic_rental) {
          const response = await fetch(
            `${API}/api/rental-study/listings/${phong.id}/nearby?radius_m=1000`,
            { signal: controller.signal, cache: 'no-store' },
          )
          const result = await response.json()
          if (!response.ok) {
            throw new Error(result.detail || 'Không tải được tiện ích gần phòng.')
          }
          if (controller.signal.aborted) return

          const points = Array.isArray(result.data) ? result.data : []
          const count = (category) => points.filter(point => point.category === category).length
          const nearest = (category) => points
            .filter(point => point.category === category && Number.isFinite(Number(point.distance_m)))
            .sort((left, right) => Number(left.distance_m) - Number(right.distance_m))[0]
          const nearestUniversity = nearest('university')
          const nearestMetro = nearest('metro_station')
          const nearestFlood = nearest('flood_point')

          setTomTat({
            latitude: Number(phong.latitude),
            longitude: Number(phong.longitude),
            total_pois_1km: points.length,
            universities_1km: phong.universities_1km ?? count('university'),
            hospitals_1km: count('hospital'),
            bus_stops_1km: count('bus_stop'),
            parks_1km: count('park'),
            schools_1km: count('school'),
            metro_stations_1km: count('metro_station'),
            flood_points_1km: count('flood_point'),
            university_name: phong.university_name || nearestUniversity?.name,
            nearest_university_distance_m: phong.university_km != null
              ? Number(phong.university_km) * 1000
              : nearestUniversity?.distance_m,
            nearest_metro: nearestMetro?.name,
            nearest_metro_m: nearestMetro?.distance_m,
            nearest_flood_m: nearestFlood?.distance_m,
            amenities: phong.amenities || {},
          })
          setDiemGan(points)
          setLoi('')
        } else {
      
          const [resTomTat, resDiemGan] = await Promise.all([
            fetch(`${API}/api/gis-v2/rooms/${phong.id}/summary`, {
              signal: controller.signal,
              cache: 'no-store',
            }),
            //Phân tích tiện ích xung quanh – Proximity Analysis
            //Show code 5: Nhận và hiển thị tiện ích
            //- API: Địa chỉ Backend.
// phong.id: Mã phòng đang xem.
// nearby: Đường dẫn API truy vấn tiện ích.
// radius_m=1000: Bán kính 1 km.
// limit=3000: Giới hạn kết quả.
            fetch(`${API}/api/gis-v2/rooms/${phong.id}/nearby?radius_m=1000&limit=3000`, {
              signal: controller.signal,
              cache: 'no-store',
            }),
          ])

          const [jsonTomTat, jsonDiemGan] = await Promise.all([
            resTomTat.json(),
            resDiemGan.json(),
          ])
          if (!resTomTat.ok || jsonTomTat.status !== 'success') {
            throw new Error(jsonTomTat.detail || 'Không tải được thống kê GIS.')
          }
          if (!resDiemGan.ok || jsonDiemGan.status !== 'success') {
            throw new Error(jsonDiemGan.detail || 'Không tải được tiện ích gần phòng.')
          }
          if (controller.signal.aborted) return
          setTomTat(jsonTomTat.data)
          setDiemGan(Array.isArray(jsonDiemGan.data) ? jsonDiemGan.data : [])
          setLoi('')
        }
      } catch (err) {
        if (!controller.signal.aborted) {
          setLoi(String(err.message || 'Không tải được thông kê GIS.'))
        }
      } finally {
        dangChay = false
        if (!controller.signal.aborted) setDangTai(false)
      }
    }

    taiGIS()

   
    const intervalId = phong.historic_rental ? null : setInterval(taiGIS, 30000)

    return () => {
      if (intervalId) clearInterval(intervalId)
      controller.abort()
    }
  }, [phong.id, phong.historic_rental, phong.latitude, phong.longitude, phong.amenities, phong.universities_1km, phong.university_km, phong.university_name])

  const toaDoPhong = tomTat && Number.isFinite(Number(tomTat.latitude)) &&
    Number.isFinite(Number(tomTat.longitude))
    ? [Number(tomTat.latitude), Number(tomTat.longitude)] : null
  const danhSachHienThi = loaiLoc === 'all'
    ? diemGan : diemGan.filter((poi) => poi.category === loaiLoc)
  const chonLoaiGIS = (loai) => { setLoaiLoc(loai); setDiemDuocChon(null) }
  const toaDoPOI = danhSachHienThi.filter((poi) =>
    poi.latitude != null && poi.longitude != null &&
    Number.isFinite(Number(poi.latitude)) && Number.isFinite(Number(poi.longitude)))

  return (
    <section className="gis-room-section" aria-label="Tiện ích GIS quanh phòng">
      <style>{`
/* BƯỚC 85.7: GIS trong chi tiết phòng */
.gis-room-section { margin: 24px 0; padding: 18px; border: 1px solid #dbeafe; border-radius: 14px; background: #f8fbff; color: #1e293b; }
.gis-room-section h3 { margin: 0 0 6px; }
.gis-room-subtitle, .gis-room-credit { color: #64748b; font-size: 12px; line-height: 1.5; margin: 6px 0 14px; }
.gis-room-stats { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 10px; margin: 15px 0; }
.gis-room-stats > div { display: flex; flex-direction: column; align-items: center; gap: 3px; padding: 12px 5px; border: 1px solid #dbeafe; border-radius: 10px; background: white; text-align: center; }
.gis-room-stats strong { font-size: 21px; color: #1d4ed8; }
.gis-room-stats span { font-size: 12px; color: #475569; }
.gis-room-nearest { padding: 12px; background: #eff6ff; border-radius: 8px; line-height: 1.6; }
.gis-room-filter { display: flex; flex-wrap: wrap; align-items: center; gap: 10px; margin: 14px 0; font-weight: 600; }
.gis-room-filter select { max-width: 100%; padding: 8px 12px; border: 1px solid #cbd5e1; border-radius: 8px; background: white; color: #1e293b; }
.gis-room-map { border-radius: 12px; overflow: hidden; border: 1px solid #cbd5e1; margin: 12px 0 18px; }
.gis-room-list { max-height: 360px; overflow-y: auto; padding: 10px 12px; background: white; border-radius: 10px; border: 1px solid #e2e8f0; }
.gis-room-list > strong { display: block; margin-bottom: 8px; }
.gis-room-list-item { display: flex; justify-content: space-between; gap: 12px; align-items: baseline; padding: 9px 0; border-top: 1px solid #f1f5f9; font-size: 13px; }
.gis-room-list-item strong { white-space: nowrap; color: #1d4ed8; }
.gis-room-list-item button { background: transparent; border: 0; padding: 0; color: inherit; font: inherit; text-align: left; cursor: pointer; flex: 1; }
.gis-room-list-item button:hover, .gis-room-list-item button:focus-visible { color: #1d4ed8; text-decoration: underline; }
.gis-room-list-item.is-selected { background: #eff6ff; border-radius: 5px; }
.gis-room-message { color: #92400e; background: #fffbeb; padding: 12px; border-radius: 8px; }
@media (max-width: 520px) { .gis-room-section { padding: 12px; } .gis-room-stats { grid-template-columns: repeat(2, minmax(0, 1fr)); } }
`}</style>
      <h3>📍 Tiện ích xung quanh phòng (GIS)</h3>
      <p className="gis-room-subtitle">{phong.historic_rental
        ? 'Dữ liệu tiện ích OpenStreetMap quanh vị trí tham khảo · Bán kính 1 km · Khoảng cách đường chim bay'
        : 'Dữ liệu OpenStreetMap qua PostGIS · Bán kính 1 km · Khoảng cách đường chim bay'}</p>
      {phong.historic_rental && <p className="gis-room-message">Tin thuộc dữ liệu lịch sử phục vụ tham khảo; vị trí và giá thuê không xác nhận phòng còn trống.</p>}
      {dangTai && <p>Đang tải dữ liệu tiện ích gần phòng...</p>}
      {!dangTai && loi && <p className="gis-room-message">{loi}</p>}
      {!dangTai && !loi && tomTat && (
        <>
          <div className="gis-room-stats">
            <div><strong>{tomTat.total_pois_1km ?? 0}</strong><span>Tổng tiện ích</span></div>
            <div><strong>{tomTat.universities_1km ?? 0}</strong><span>Đại học</span></div>
            <div><strong>{tomTat.hospitals_1km ?? 0}</strong><span>Bệnh viện</span></div>
            <div><strong>{tomTat.bus_stops_1km ?? 0}</strong><span>Trạm xe buýt</span></div>
            <div><strong>{tomTat.parks_1km ?? 0}</strong><span>Công viên</span></div>
            <div><strong>{tomTat.schools_1km ?? 0}</strong><span>Trường học</span></div>
            <div><strong>{tomTat.metro_stations_1km ?? 0}</strong><span>Metro</span></div>
            <div><strong>{tomTat.flood_points_1km ?? 0}</strong><span>Nguy cơ ngập</span></div>

          </div>
          <p className="gis-room-nearest"><strong>🎓 Đại học gần nhất:</strong>{' '}
            {tomTat.university_name
              ? `${tomTat.university_name} (${dinhDangKhoangCachGIS(tomTat.nearest_university_distance_m)})`
              : 'Chưa có dữ liệu'}</p>
          
          <p className="gis-room-nearest">
            <strong>🚇 Metro gần nhất:</strong>{' '}
            {tomTat.nearest_metro_m == null
              ? 'Chưa có dữ liệu'
              : `${tomTat.nearest_metro || 'Metro'} (${dinhDangKhoangCachGIS(tomTat.nearest_metro_m)})`}
          </p>

          <p className="gis-room-nearest">
            <strong>🌊 Vị trí nguy cơ ngập gần nhất:</strong>{' '}
            {tomTat.nearest_flood_m == null
              ? 'Chưa có dữ liệu'
              : dinhDangKhoangCachGIS(tomTat.nearest_flood_m)}
          </p>

          {phong.historic_rental && (
            <p className="gis-room-nearest"><strong>Tiện nghi được ghi nhận:</strong>{' '}
              {[
                ['furnished', 'Có nội thất'],
                ['air_conditioned', 'Điều hòa'],
                ['private_bathroom', 'Vệ sinh riêng'],
                ['parking', 'Chỗ để xe'],
              ].filter(([key]) => tomTat.amenities?.[key]).map(([, label]) => label).join(' · ') || 'Tin không ghi nhận tiện nghi cụ thể.'}
            </p>
          )}

          <label className="gis-room-filter">Lọc điểm tiện ích:{' '}
            <select value={loaiLoc} onChange={(e) => chonLoaiGIS(e.target.value)}>
              <option value="all">Tất cả ({diemGan.length} điểm hiển thị)</option>
              {Object.entries(NHAN_POI_GIS).map(([key, label]) =>
                <option key={key} value={key}>{label}</option>)}
            </select>
          </label>
          {routingControls}
          {isoControls}
          {toaDoPhong && (
            <div className="gis-room-map">
              <div className="gis-room-map-legend" aria-label="Chú giải bản đồ tiện ích">
                <span className="gis-room-map-legend-item"><i className="gis-room-map-legend-home" />Phòng đang xem</span>
                {Object.entries(MAU_POI_GIS).filter(([category]) => toaDoPOI.some(poi => poi.category === category)).map(([category, color]) => (
                  <span className="gis-room-map-legend-item" key={category}>
                    <i style={{ backgroundColor: color }} />{NHAN_POI_GIS[category]}
                  </span>
                ))}
                {routeEnabled && routeResult?.data?.route?.geometry && <span className="gis-room-map-legend-item"><i className="gis-room-map-legend-route" />Tuyến theo mạng đường</span>}
                {isoMinutes.map(minutes => <span className="gis-room-map-legend-item" key={`iso-${minutes}`}>
                  <i style={{ backgroundColor: ({ 5: '#16a34a', 10: '#2563eb', 15: '#ca8a04' }[minutes]) }} />Vùng đi bộ {minutes} phút
                </span>)}
              </div>
              
              <MapContainer key={`gis-${phong.id}`} center={toaDoPhong} zoom={15}
                scrollWheelZoom style={{ width: '100%', height: 320 }}>
                <DieuHuongBanDoGIS diemDuocChon={diemDuocChon} />
            
                <TileLayer url={ESRI_TILES} attribution={ESRI_ATTRIBUTION} />

    {/* ISOCHRONE – PHÂN TÍCH VÙNG ĐI BỘ */}
    {/* Show code 1: Tích hợp vùng đi bộ */}
    <IsochroneLayer
      data={isoData}
      minutes={isoMinutes}
    />
{/*Show code 1: Tích hợp chức năng chỉ đường*/}
    {/* DIJKSTRA – TÌM ĐƯỜNG TỐI ƯU */}
    <ChiDuongGIS
        api={API}
        roomId={phong.id}
        poi={routeEnabled ? routePoi : null}
        mode={routeMode}
        onResult={setRouteResult}
        historicRental={Boolean(phong.historic_rental)}
    />
    {/* ChiDuongGIS: Thành phần chỉ đường.
- roomId: Phòng trọ xuất phát.
- poi: Tiện ích cần đến.
- mode: Phương tiện di chuyển.
- onResult: Nhận kết quả tuyến đường.*/}

                <Marker position={toaDoPhong} icon={GHIM}>
                  <Popup><strong>🏠 {phong.title}</strong><div>Vị trí phòng trọ</div></Popup>
                </Marker>

                {/* Proximity Analysis để phân tích những tiện ích trong bán kính 1 km. */}
                {/*Show code 6: Hiển thị tiện ích */}
                {/*- toaDoPOI: Danh sách tiện ích đã nhận và lọc.
                    - .map(): Duyệt từng tiện ích.
                      - Marker: Tạo ghim.
                        - position: Tọa độ tiện ích */}
                {toaDoPOI.map((poi) => (
                  <Marker key={poi.id} ref={(marker) => { if (marker && diemDuocChon?.id === poi.id)
                     marker.openPopup() }} position={[Number(poi.latitude), Number(poi.longitude)]}
 
                    icon={L.divIcon({
                      className: 'gis-poi-pin',
                      html: `<span style="display:block;width:14px;height:14px;border:2px solid white;border-radius:50%;background:${MAU_POI_GIS[poi.category] || '#64748b'};box-shadow:0 1px 5px #0005"></span>`,
                      iconSize: [18, 18], iconAnchor: [9, 9],
                    })}>
                    <Popup><strong>{tenPOIGIS(poi)}</strong>
                      <div>{NHAN_POI_GIS[poi.category] || poi.category}</div>
                      <div>Cách phòng {dinhDangKhoangCachGIS(poi.distance_m)}</div>
                    </Popup>
                  </Marker>
                ))}
              </MapContainer>
            </div>
          )}
          <div className="gis-room-list">
            <strong>Điểm tiện ích gần phòng ({danhSachHienThi.length})</strong>
            {danhSachHienThi.length === 0 && <p>Không có điểm phù hợp trong dữ liệu hiện tại.</p>}
            {danhSachHienThi.slice(0, 20).map((poi) => (
              <div className={`gis-room-list-item ${diemDuocChon?.id === poi.id ? 'is-selected' : ''}`} key={poi.id}>
                <button type="button" title="Xem vị trí trên bản đồ" onClick={() => setDiemDuocChon({ ...poi })}>
                  {NHAN_POI_GIS[poi.category] || '📌 Tiện ích'} · {tenPOIGIS(poi)}
                </button>
                <strong>{dinhDangKhoangCachGIS(poi.distance_m)}</strong>
              </div>
            ))}
            {danhSachHienThi.length > 20 &&
              <p className="gis-room-subtitle">Đang hiển thị 20 điểm gần nhất trong danh sách; các điểm khác có thể xem trên bản đồ.</p>}
          </div>
          <p className="gis-room-credit">Nguồn: © OpenStreetMap contributors (ODbL). Dữ liệu tiện ích có thể chưa đầy đủ.</p>
        </>
      )}
    </section>
  )
}

function VungLocTrenBanDo({ dangChon, dangQuet, tam, onChonTam }) {
  
  const vongLoc = useRef(null)
  // RADIUS SEARCH – TÌM KIẾM THEO BÁN KÍNH
  //Show code 2: Lấy tọa độ người dùng chọn
  const map = useMapEvents({
    click(event) {
      if (dangChon) {
        // Chuẩn hóa điểm bấm theo vùng bản đồ đang hiển thị.
        const { lat, lng } = map.wrapLatLng(event.latlng)
        // Gửi vĩ độ/kinh độ về trạng thái lọc của trang tìm phòng.
        onChonTam({ lat, lng })
      }
    },
  })
// useMapEvents(): Bắt sự kiện trên bản đồ.
// click(event): Xử lý sự kiện bấm chuột.
// event.latlng: Lấy tọa độ vị trí vừa bấm.
// onChonTam(): Truyền tọa độ về hàm lưu tâm.
  useEffect(() => {
    // Đóng popup ghim khi người dùng đang chọn tâm lọc.
    if (dangChon) map.closePopup()
  }, [dangChon, map])

  useEffect(() => {
    // Thêm thước đo mét/km; gỡ điều khiển khi component bị hủy.
    const thangDo = L.control.scale({ metric: true, imperial: false }).addTo(map)
    return () => thangDo.remove()
  }, [map])

  useEffect(() => {
    // Khi có tâm lọc, căn bản đồ để vùng bán kính nằm trong khung nhìn.
    if (tam) map.fitBounds(L.latLng(tam).toBounds(BAN_KINH_LOC_M * 2), { padding: [24, 24], animate: false })
  }, [map, tam])

  useEffect(() => {
    // Lấy vòng tròn Leaflet; bỏ qua nếu chưa quét hoặc vòng chưa tồn tại.
    const vong = vongLoc.current
    if (!dangQuet || !vong) return

    // Tạo lớp phủ DOM trên pane Leaflet để CSS vẽ hiệu ứng quét.
    const luotQuet = L.DomUtil.create('div', 'rental-radius-sweep leaflet-zoom-hide', map.getPanes().overlayPane)
    // Ẩn lớp trang trí khỏi trình đọc màn hình.
    luotQuet.setAttribute('aria-hidden', 'true')
    // Truyền thời lượng quét sang CSS animation.
    luotQuet.style.setProperty('--sweep-duration', `${THOI_GIAN_QUET_MS}ms`)

    // Cập nhật vị trí/kích thước lớp quét để khớp vòng tròn sau khi bản đồ đổi khung.
    const canhTheoVong = () => {
      // Đọc góc tây bắc của vòng tròn.
      const bounds = vong.getBounds()
      // Đổi góc tây bắc từ tọa độ địa lý sang pixel Leaflet.
      const corner = map.latLngToLayerPoint(bounds.getNorthWest())
      // Tính kích thước lớp phủ từ hai góc pixel đối diện.
      const size = map.latLngToLayerPoint(bounds.getSouthEast()).subtract(corner)
      // Đặt lớp phủ tại góc tây bắc của vòng tròn.
      L.DomUtil.setPosition(luotQuet, corner)
      // Cho lớp phủ vừa chiều rộng và chiều cao vòng tròn.
      luotQuet.style.width = `${size.x}px`
      luotQuet.style.height = `${size.y}px`
    }

    // Căn lớp quét ngay ở lần hiển thị đầu.
    canhTheoVong()
    // Căn lại khi zoom, kéo, reset khung nhìn hoặc đổi kích thước.
    map.on('zoomend viewreset moveend resize', canhTheoVong)
    return () => {
      // Gỡ listener cũ để tránh giữ tham chiếu sau khi đổi tâm.
      map.off('zoomend viewreset moveend resize', canhTheoVong)
      // Xóa lớp phủ khi hiệu ứng quét kết thúc.
      luotQuet.remove()
    }
  }, [map, tam, dangQuet])

  return tam && (
    <>
      {/* Radius search: vòng tròn xanh biểu diễn phạm vi lọc 5 km. */}
      <Circle ref={vongLoc} center={tam} radius={BAN_KINH_LOC_M} interactive={false}
        pathOptions={{ className: 'rental-radius-circle', color: '#2563eb', fillColor: '#3b82f6', fillOpacity: 0.15, weight: 2 }} />
      {/* Chấm xanh đậm là tâm được dùng để lọc các phòng. */}
      <CircleMarker center={tam} radius={5} interactive={false}
        pathOptions={{ color: '#fff', fillColor: '#1d4ed8', fillOpacity: 1, weight: 2 }} />
    </>
  )
}
//ghim phong tro
// POINT VISUALIZATION – GHIM PHÒNG TRỌ
//Show code 2: Xử lý ghim phòng
function GhimPhongTro({ phong }) {
  // Chuyển vĩ độ từ dữ liệu sang kiểu số Leaflet cần.
  const viDo = Number(phong.latitude)
  // Chuyển kinh độ từ dữ liệu sang kiểu số Leaflet cần.
  const kinhDo = Number(phong.longitude)
  // Ghép tọa độ theo thứ tự [vĩ độ, kinh độ] và giữ mảng ổn định giữa các lần render.
  const toaDo = useMemo(() => [viDo, kinhDo], [viDo, kinhDo])

  return (
    // Marker đặt ghim tại tọa độ phòng và nâng lên khi rê chuột.
    <Marker icon={GHIM} title={phong.title} riseOnHover position={toaDo}>
      {/* Popup có tên, địa chỉ, giá và liên kết mở trang chi tiết. */}
      <Popup>
        <div style={{ minWidth: 180, maxWidth: 250, color: '#1f2937' }}>
          <strong>{phong.title}</strong>
          <p style={{ margin: '6px 0' }}>{phong.address}</p>
          {phong.historic_rental && <p>Tin tham khảo</p>}
          <p style={{ margin: '6px 0', color: '#dc2626', fontWeight: 700 }}>{giaTrieu(phong.price)}</p>
          <a href={duongDanPhong(phong.id)} style={{ ...styles.button, padding: '7px 12px', display: 'inline-block', color: '#fff' }}>
            Xem chi tiết
          </a>
        </div>
      </Popup>
    </Marker>
  )
}

function QuangCaoPhong({ viTri, anh, tieuDe, hanhDong, onClick }) {
  return (
    <aside className={`rental-ad rental-ad--${viTri}`} aria-label={`Quảng cáo ${tieuDe}`}>
      <button type="button" onClick={onClick}>
        <img src={anh} alt="" width="512" height="768" />
        <span className="rental-ad-copy">
          <span className="rental-ad-caption">Quảng cáo</span>
          <strong>{tieuDe}</strong>
          <span className="rental-ad-action">{hanhDong} <span aria-hidden="true">↗</span></span>
        </span>
      </button>
    </aside>
  )
}

function LienHeTinDang({ form, setForm, taiKhoan }) {
  return (
    <fieldset className="listing-contact-fields">
      <legend>Thông tin liên hệ</legend>
      <p>Thông tin sẽ hiển thị sau khi tin được duyệt. Để trống để dùng thông tin tài khoản.</p>
      <label>
        Tên người liên hệ
        <input name="contact_name" autoComplete="name" style={styles.input} maxLength={100}
          placeholder={taiKhoan?.full_name || 'Nhập tên người liên hệ'} value={form.contact_name}
          onChange={event => setForm(previous => ({ ...previous, contact_name: event.target.value }))} />
      </label>
      <label>
        Số điện thoại liên hệ
        <input name="contact_phone" type="tel" autoComplete="tel" style={styles.input} maxLength={25}
          placeholder={taiKhoan?.phone || 'Nhập số điện thoại liên hệ'} value={form.contact_phone}
          onChange={event => setForm(previous => ({ ...previous, contact_phone: event.target.value }))} />
      </label>
    </fieldset>
  )
}

function TrangTimPhong() {
  const mauThamKhao = window.location.pathname.match(/^\/phong-tham-khao\/((?:hn|hcm|dn)-\d{5})\/?$/)?.[1]
  const chiTietId = mauThamKhao || window.location.pathname.match(/^\/phong\/(\d+)\/?$/)?.[1]
  const [thanhPho, setThanhPho] = useState(() => {
    const city = mauThamKhao?.split('-')[0] || new URLSearchParams(window.location.search).get('city')
    return city === 'all' || Object.hasOwn(THANH_PHO, city) ? city : 'all'
  })
  const khuVucThanhPho = thanhPho === 'all' ? THANH_PHO_TAT_CA : THANH_PHO[thanhPho]
  const trangDanhSach = chiTietId ? duongDanThanhPho(thanhPho) : ''
  const [openChat, setOpenChat] = useState(null)
  const dangNhapDeChat = useRef(null)
  // Thông báo và xác nhận riêng của ứng dụng, không dùng hộp thoại trình duyệt.
  const [appNotice, setAppNotice] = useState(null)
  const [appConfirm, setAppConfirm] = useState(null)
  const confirmResolver = useRef(null)

  const thongBaoApp = (message, type = 'info') => {
    setAppNotice({ message: String(message), type })
  }

  const hoiXacNhan = (message) => new Promise((resolve) => {
    confirmResolver.current = resolve
    setAppConfirm(String(message))
  })

  const traLoiXacNhan = (accepted) => {
    const resolve = confirmResolver.current
    confirmResolver.current = null
    setAppConfirm(null)
    if (resolve) resolve(accepted)
  }
  const [showMap, setShowMap] = useState(() => window.location.hash === '#ban-do')
  const [dangChonTam, setDangChonTam] = useState(false)
  const [tamVungLoc, setTamVungLoc] = useState(null)
  const [tamDaQuet, setTamDaQuet] = useState(null)
  useEffect(() => {
    if (!tamVungLoc) return
    const giamChuyenDong = window.matchMedia('(prefers-reduced-motion: reduce)').matches
    const henGio = window.setTimeout(() => setTamDaQuet(tamVungLoc), giamChuyenDong ? 0 : THOI_GIAN_QUET_MS)
    return () => window.clearTimeout(henGio)
  }, [tamVungLoc])
//Lưu tọa độ tâm
  const chonTamVung = (point) => {
    setTamVungLoc(point)
    setTamDaQuet(null)
    setDangChonTam(false)
    setTrangHienTai(1)
  }
  const xoaVung = () => {
    setTamVungLoc(null)
    setTamDaQuet(null)
    setDangChonTam(false)
    setTrangHienTai(1)
  }

  // BƯỚC 74: Thống kê các tin đã duyệt từ PostgreSQL
  const [showStats, setShowStats] = useState(false)

  const moThongKe = () => {
    setShowStats(true)
    window.setTimeout(() => document.getElementById('thong-ke-phong')?.scrollIntoView({ behavior: 'smooth' }), 50)
  }


  // DANH SÁCH PHÒNG
  const [tinDang, setTinDang] = useState([])
  const [dangTaiTinDang, setDangTaiTinDang] = useState(true)
  const [loiTinDang, setLoiTinDang] = useState('')
  const lanTaiTinDang = useRef(0)
  const [cacBoDuLieu, setCacBoDuLieu] = useState({})
  const [loiBoDuLieu, setLoiBoDuLieu] = useState(null)
  const [lanThuLai, setLanThuLai] = useState(0)
  const danhSachMaThanhPho = CAC_THANH_PHO_THEO_LUA_CHON[thanhPho]
  const tinThamKhao = useMemo(() => {
    if (thanhPho !== 'all') return cacBoDuLieu[thanhPho]
    if (!danhSachMaThanhPho.every((code) => Array.isArray(cacBoDuLieu[code]))) return null
    return danhSachMaThanhPho.flatMap((code) => cacBoDuLieu[code])
  }, [cacBoDuLieu, danhSachMaThanhPho, thanhPho])
  const loiTaiPhong = loiBoDuLieu?.thanhPho === thanhPho ? loiBoDuLieu.thongBao : ''
  const dangTaiPhong = !tinThamKhao && !loiTaiPhong
  const phongTro = useMemo(() => [
    ...tinDang.filter((phong) => thanhPho === 'all' || phong.city === thanhPho),
    ...(tinThamKhao || []),
  ], [tinDang, tinThamKhao, thanhPho])
  const stats = useMemo(() => {
    const rows = phongTro.filter((phong) => Number.isFinite(Number(phong.price)) && Number.isFinite(Number(phong.area)))
    const total = rows.length
    const average = (items, field) => items.length
      ? items.reduce((sum, item) => sum + Number(item[field]), 0) / items.length
      : 0
    const byPrice = [
      { label: 'Dưới 3 triệu', count: 0 },
      { label: '3–5 triệu', count: 0 },
      { label: 'Trên 5 triệu', count: 0 },
    ]
    const districts = new Map()
    rows.forEach((room) => {
      const price = Number(room.price)
      const bucket = price < 3_000_000 ? 0 : price <= 5_000_000 ? 1 : 2
      byPrice[bucket].count += 1
      const district = room.district || 'Chưa rõ khu vực'
      if (!districts.has(district)) districts.set(district, [])
      districts.get(district).push(room)
    })
    return {
      total_rooms: total,
      average_price: average(rows, 'price'),
      average_area: average(rows, 'area').toFixed(1),
      min_price: rows.length ? Math.min(...rows.map((room) => Number(room.price))) : 0,
      max_price: rows.length ? Math.max(...rows.map((room) => Number(room.price))) : 0,
      by_price: byPrice,
      by_district: [...districts.entries()]
        .map(([district, items]) => ({ district, count: items.length, average_price: average(items, 'price') }))
        .sort((a, b) => b.count - a.count)
        .slice(0, 12),
    }
  }, [phongTro])
  const statsLoading = dangTaiTinDang || dangTaiPhong
  const statsError = loiTinDang || loiTaiPhong

  // TÌM KIẾM
  const [tuKhoa, setTuKhoa] = useState(() => new URLSearchParams(window.location.search).get('q') ?? '')
  const [khuVuc, setKhuVuc] = useState('')
  const [khoangGia, setKhoangGia] = useState(() => new URLSearchParams(window.location.search).get('gia') === 'under3' ? 'under3' : 'all')
  const [khoangDienTich, setKhoangDienTich] = useState('all')
  const [moBoLoc, setMoBoLoc] = useState(() => window.location.hash === '#bo-loc' || window.matchMedia('(min-width: 861px)').matches)
  const [sapXep, setSapXep] = useState('new')
  const [trangHienTai, setTrangHienTai] = useState(1)
  const [daLuu, setDaLuu] = useState([])
  const [phongYeuThich, setPhongYeuThich] = useState([])
  const [showFavorites, setShowFavorites] = useState(false)
  const [dangTaiYeuThich, setDangTaiYeuThich] = useState(false)
  const [loiYeuThich, setLoiYeuThich] = useState('')
  const [dangXuLyYeuThich, setDangXuLyYeuThich] = useState([])

  // TÀI KHOẢN
  const [nguoiDung, setNguoiDung] = useState(null)
  const [showLogin, setShowLogin] = useState(false)
  const [loaiForm, setLoaiForm] = useState('login')
  const [dangXuLy, setDangXuLy] = useState(false)
  const [thongBao, setThongBao] = useState('')

  const [usernameEmail, setUsernameEmail] = useState('')
  const [password, setPassword] = useState('')

  const [fullName, setFullName] = useState('')
  const [username, setUsername] = useState('')
  const [email, setEmail] = useState('')
  const [phone, setPhone] = useState('')
  const [registerPassword, setRegisterPassword] = useState('')

  // HỒ SƠ CÁ NHÂN VÀ ĐỔI MẬT KHẨU
  const [showProfile, setShowProfile] = useState(false)
  const [profileTab, setProfileTab] = useState('info')
  const [profileForm, setProfileForm] = useState({ full_name: '', email: '', phone: '' })
  const [passwordForm, setPasswordForm] = useState({ old_password: '', new_password: '', confirm_password: '' })
  const [profileBusy, setProfileBusy] = useState(false)
  const [profileMessage, setProfileMessage] = useState('')
  const [profileError, setProfileError] = useState('')

  // ĐĂNG TIN
  const [showPost, setShowPost] = useState(false)
  const [formDangTin, setFormDangTin] = useState(FORM_TIN_DANG_TRONG)
  const [anhDaChon, setAnhDaChon] = useState([])
  const [videoDaChon, setVideoDaChon] = useState(null)
  const [anhXemTruoc, setAnhXemTruoc] = useState([])
  const [videoXemTruoc, setVideoXemTruoc] = useState('')

  // QUẢN LÝ TIN ĐĂNG CỦA TÔI
  const [showMyRooms, setShowMyRooms] = useState(false)
  const [myRooms, setMyRooms] = useState([])
  const [loadingMyRooms, setLoadingMyRooms] = useState(false)
  const [myRoomsError, setMyRoomsError] = useState('')
  const [editingRoom, setEditingRoom] = useState(null)
  const [editForm, setEditForm] = useState(FORM_TIN_DANG_TRONG)
  const [savingEdit, setSavingEdit] = useState(false)
  const [deletingRoomId, setDeletingRoomId] = useState(null)

  // ADMIN
  const [showAdmin, setShowAdmin] = useState(false)
  const [danhSachChoDuyet, setDanhSachChoDuyet] = useState([])
  const [dangTaiTinChoDuyet, setDangTaiTinChoDuyet] = useState(false)
  const [loiAdmin, setLoiAdmin] = useState('')
  const [thongBaoAdmin, setThongBaoAdmin] = useState('')
  const [xacNhanTin, setXacNhanTin] = useState(null)
  const [dangXuLyTin, setDangXuLyTin] = useState(false)
  const [adminTab, setAdminTab] = useState('rooms')
  const [adminUsers, setAdminUsers] = useState([])
  const [loadingAdminUsers, setLoadingAdminUsers] = useState(false)
  const [adminUsersError, setAdminUsersError] = useState('')
  const [adminUsersMessage, setAdminUsersMessage] = useState('')
  const [processingUserId, setProcessingUserId] = useState(null)

  const [anhLoiCard, setAnhLoiCard] = useState([])

  const taiDanhSachPhong = async () => {
    const lanTai = ++lanTaiTinDang.current
    setDangTaiTinDang(true)
    setLoiTinDang('')

    try {
      const response = await fetch(`${API}/api/rooms?include_reference=false`, { cache: 'no-store' })
      if (!response.ok) throw new Error('Chưa tải được tin do người dùng đăng.')

      const result = await response.json()
      const rooms = Array.isArray(result.data) ? result.data : []
      if (lanTai !== lanTaiTinDang.current) return
      setTinDang(
        rooms
          .filter((phong) => phong.status === 'da_duyet')
          .map((phong) => ({
            ...phong,
            city: thanhPhoTinDang(phong),
            title: phong.title || '',
            address: phong.address || '',
            price: Number(phong.price),
            area: Number(phong.area),
            images: Array.isArray(phong.images)
              ? phong.images
              : [],
            type: 'Phòng trọ',
            date: phong.created_at
              ? new Date(phong.created_at).toLocaleDateString('vi-VN')
              : 'Mới cập nhật',
          }))
      )
    } catch (error) {
      if (lanTai === lanTaiTinDang.current) setLoiTinDang(error.message)
    } finally {
      if (lanTai === lanTaiTinDang.current) setDangTaiTinDang(false)
    }
  }

  const taiThongKe = () => {
    void taiDanhSachPhong()
    setCacBoDuLieu((previous) => {
      const next = { ...previous }
      danhSachMaThanhPho.forEach((code) => delete next[code])
      return next
    })
    setLoiBoDuLieu(null)
    setLanThuLai((value) => value + 1)
  }

  useEffect(() => {
    if (!chiTietId) taiDanhSachPhong()

    fetch(`${API}/api/auth/me`, {
      credentials: 'include',
    })
      .then(async (response) => {
        if (!response.ok) return
        const data = await response.json()
        setNguoiDung(data.user || data.thong_tin || data)
      })
      .catch(() => {})
  }, [chiTietId])

  useEffect(() => {
    if (chiTietId) return
    const canTai = danhSachMaThanhPho.filter((code) => !Array.isArray(cacBoDuLieu[code]))
    if (canTai.length === 0) return
    const controller = new AbortController()
    Promise.all(canTai.map(async (code) => {
      const response = await fetch(`${API}/api/rental-study/cities/${code}`, { signal: controller.signal })
      if (!response.ok) throw new Error(`Chưa tải được tin tham khảo tại ${THANH_PHO[code].ten}.`)
      const data = await response.json()
      return [code, data.rows.map((row) => hienThiTinThamKhao(row, code))]
    }))
      .then((entries) => {
        if (!controller.signal.aborted) {
          setCacBoDuLieu((prev) => ({ ...prev, ...Object.fromEntries(entries) }))
          setLoiBoDuLieu(null)
        }
      })
      .catch(() => {
        if (!controller.signal.aborted) setLoiBoDuLieu({ thanhPho, thongBao: 'Chưa tải được đủ tin tham khảo tại khu vực đã chọn.' })
      })
    return () => controller.abort()
  }, [chiTietId, thanhPho, cacBoDuLieu, danhSachMaThanhPho, lanThuLai])

  // Đồng bộ các cửa sổ riêng tư khi phiên đăng nhập thay đổi trên máy chủ.
  useEffect(() => {
    if (!nguoiDung?.id) return

    let active = true
    let checking = false

    const kiemTraTaiKhoan = async () => {
      if (checking || document.visibilityState === 'hidden') return
      checking = true
      try {
        const response = await fetch(`${API}/api/auth/me`, {
          credentials: 'include',
          cache: 'no-store',
        })
        if (!active) return
        // Chỉ xử lý khi máy chủ xác nhận phiên không còn hợp lệ;
        // không đăng xuất vì lỗi mạng hoặc lỗi máy chủ tạm thời.
        if (!response.ok && response.status !== 401 && response.status !== 403) return
        const data = await response.json().catch(() => ({}))
        if (!active) return
        const nextUser = response.ok ? data.user : null
        if (response.ok && (!nextUser?.id || (nextUser.id === nguoiDung.id && nextUser.role === nguoiDung.role))) return
        const detail = String(data.detail || data.message || '')
        const biKhoa = response.status === 403 && /khóa|khoá|locked|inactive|vô hiệu|disabled/i.test(detail)

        setNguoiDung(nextUser)
        setOpenChat(null)
        setShowProfile(false)
        setShowPost(false)
        setShowMyRooms(false)
        setMyRooms([])
        setEditingRoom(null)
        setShowFavorites(false)
        setDaLuu([])
        setPhongYeuThich([])
        setShowAdmin(false)
        setDanhSachChoDuyet([])
        setAppConfirm(null)
        if (confirmResolver.current) {
          confirmResolver.current(false)
          confirmResolver.current = null
        }
        setShowLogin(false)
        if (nextUser) {
          thongBaoApp('Phiên đăng nhập của trình duyệt đã chuyển sang tài khoản khác.')
        } else {
          thongBaoApp(biKhoa
            ? 'Tài khoản của bạn đã bị khóa. Vui lòng liên hệ quản trị viên.'
            : 'Phiên đăng nhập đã hết hạn. Vui lòng đăng nhập lại.', 'error')
        }
      } catch {
        // Mất kết nối tạm thời: không tự ý đăng xuất.
      } finally {
        checking = false
      }
    }

    const timer = window.setInterval(kiemTraTaiKhoan, 10000)
    const onVisible = () => { if (document.visibilityState === 'visible') kiemTraTaiKhoan() }
    document.addEventListener('visibilitychange', onVisible)
    return () => {
      active = false
      window.clearInterval(timer)
      document.removeEventListener('visibilitychange', onVisible)
    }
  }, [nguoiDung?.id, nguoiDung?.role])

  useEffect(() => {
    const urls = anhDaChon.map((file) => URL.createObjectURL(file))
    setAnhXemTruoc(urls)

    return () => {
      urls.forEach((url) => URL.revokeObjectURL(url))
    }
  }, [anhDaChon])

  useEffect(() => {
    if (!videoDaChon) {
      setVideoXemTruoc('')
      return
    }

    const url = URL.createObjectURL(videoDaChon)
    setVideoXemTruoc(url)
    return () => URL.revokeObjectURL(url)
  }, [videoDaChon])

  // DANH SÁCH ẢNH CỦA MỘT PHÒNG
  const layAnhPhong = (phong) => {
    if (!phong) return []

    const danhSach = Array.isArray(phong.images)
      ? phong.images.filter(Boolean)
      : []

    if (danhSach.length > 0) return danhSach
    return phong.image ? [phong.image] : []
  }

  // Lọc và phân trang trên cùng một danh sách tin thật cùng tin tham khảo.
  const SO_PHONG_MOI_TRANG = 6
  const danhSachPhong = useMemo(() => {
    const tuKhoaChuanHoa = chuanHoaTimKiem(tuKhoa)
    const khuVucChuanHoa = chuanHoaTimKiem(khuVuc)

    return phongTro
      .filter((phong) => {
        const noiDung = chuanHoaTimKiem(`${phong.title || ''} ${phong.address || ''} ${phong.district || ''}`)
        const khopTuKhoa = !tuKhoaChuanHoa || noiDung.includes(tuKhoaChuanHoa)
        const khopKhuVuc = !khuVucChuanHoa || noiDung.includes(khuVucChuanHoa)
        const gia = Number(phong.price) / 1_000_000
        const khopGia = khoangGia === 'all' ||
          (khoangGia === 'under3' && gia < 3) ||
          (khoangGia === '3to5' && gia >= 3 && gia <= 5) ||
          (khoangGia === 'over5' && gia > 5)
        const dienTich = Number(phong.area)
        const khopDienTich = khoangDienTich === 'all' ||
          (khoangDienTich === 'under20' && dienTich < 20) ||
          (khoangDienTich === '20to30' && dienTich >= 20 && dienTich <= 30) ||
          (khoangDienTich === '30to50' && dienTich > 30 && dienTich <= 50) ||
          (khoangDienTich === 'over50' && dienTich > 50)

        return khopTuKhoa && khopKhuVuc && khopGia && khopDienTich
      })
      .sort((a, b) => {
        if (sapXep === 'low') return Number(a.price) - Number(b.price)
        if (sapXep === 'high') return Number(b.price) - Number(a.price)
        if (sapXep === 'area_small') return Number(a.area) - Number(b.area)
        if (sapXep === 'area_large') return Number(b.area) - Number(a.area)
        if (sapXep === 'old') return new Date(a.created_at || 0) - new Date(b.created_at || 0)
        return new Date(b.created_at || 0) - new Date(a.created_at || 0)
      })
  }, [phongTro, tuKhoa, khuVuc, khoangGia, khoangDienTich, sapXep])

  const danhSachKhuVuc = useMemo(() => [...new Set(phongTro.map((phong) => phong.district?.trim()).filter(Boolean))]
    .sort((a, b) => a.localeCompare(b, 'vi')), [phongTro])
  const dangQuetVung = Boolean(tamVungLoc && (!tamDaQuet ||
    tamDaQuet.lat !== tamVungLoc.lat || tamDaQuet.lng !== tamVungLoc.lng))
  //RADIUS SEARCH – TÌM KIẾM THEO BÁN KÍNH
  //Show code 3: Tính khoảng cách và lọc phòng
  const phongTrongVung = tamVungLoc && !dangQuetVung
    ? danhSachPhong.filter((phong) => coToaDoHopLe(phong) &&
      L.latLng(tamVungLoc.lat, tamVungLoc.lng).distanceTo(L.latLng(Number(phong.latitude),
       Number(phong.longitude))) <= BAN_KINH_LOC_M)
    : null
    // filter(): Lọc danh sách phòng.
    // L.latLng(): Tạo đối tượng tọa độ.
    // distanceTo(): Tính khoảng cách giữa tâm và phòng bằng công thức Haversine.
    // BAN_KINH_LOC_M: Bán kính 5.000 mét, khai báo tại dòng 38.
    // <=: Giữ lại phòng có khoảng cách nhỏ hơn hoặc bằng bán kính.
  const ketQuaHienThi = tamVungLoc ? (phongTrongVung || []) : danhSachPhong
  const tongKetQua = ketQuaHienThi.length
  const tongSoTrang = Math.max(1, Math.ceil(tongKetQua / SO_PHONG_MOI_TRANG))
  const trangDangXem = Math.min(trangHienTai, tongSoTrang)
  const phongTrangHienTai = ketQuaHienThi.slice(
    (trangDangXem - 1) * SO_PHONG_MOI_TRANG,
    trangDangXem * SO_PHONG_MOI_TRANG,
  )
  const dangTaiDanhSach = dangTaiTinDang || dangTaiPhong
  const loiDanhSach = loiTinDang || loiTaiPhong

  useEffect(() => {
    setTrangHienTai(1)
  }, [tuKhoa, khuVuc, khoangGia, khoangDienTich, sapXep, thanhPho])

  const chuyenTrang = (trangMoi) => {
    if (trangMoi < 1 || trangMoi > tongSoTrang || trangMoi === trangDangXem) return
    setTrangHienTai(trangMoi)
    document.getElementById('danh-sach-phong')?.scrollIntoView({ behavior: 'smooth', block: 'start' })
  }
//hiển thị kết quả quét
  const phongTrenBanDo = (tamVungLoc ? (phongTrongVung || []) : danhSachPhong).filter(coToaDoHopLe)
  const thongBaoVung = dangQuetVung
    ? 'Đang quét phòng trong bán kính 5 km…'
    : `${DINH_DANG_SO.format(phongTrenBanDo.length)} phòng trong bán kính 5 km theo khoảng cách đường chim bay`
  const dangLoc = Boolean(tamVungLoc || tuKhoa.trim() || khuVuc.trim() || khoangGia !== 'all' || khoangDienTich !== 'all')
  const xoaBoLoc = () => {
    setTuKhoa('')
    setKhuVuc('')
    setKhoangGia('all')
    setKhoangDienTich('all')
    xoaVung()
  }

  // YÊU THÍCH: ĐỌC VÀ GHI TRỰC TIẾP VÀO POSTGRESQL
  const taiPhongYeuThich = async () => {
    setDangTaiYeuThich(true)
    setLoiYeuThich('')
    try {
      const response = await fetch(`${API}/api/favorites`, {
        credentials: 'include',
      })
      const data = await response.json()
      if (!response.ok) {
        throw new Error(data.detail || 'Không tải được phòng yêu thích!')
      }
      const rooms = Array.isArray(data.data) ? data.data : []
      setPhongYeuThich(rooms)
      setDaLuu(rooms.map((room) => Number(room.room_id)))
    } catch (error) {
      setLoiYeuThich(error.message)
    } finally {
      setDangTaiYeuThich(false)
    }
  }

  useEffect(() => {
    if (nguoiDung?.id) {
      taiPhongYeuThich()
    } else {
      setDaLuu([])
      setPhongYeuThich([])
      setShowFavorites(false)
      setLoiYeuThich('')
    }
  }, [nguoiDung?.id])

  const toggleLuu = async (id) => {
    if (!nguoiDung) {
      moForm('login')
      setThongBao('Vui lòng đăng nhập để lưu phòng yêu thích!')
      return
    }
    if (dangXuLyYeuThich.includes(id)) return

    const daYeuThich = daLuu.includes(id)
    setDangXuLyYeuThich((prev) => [...prev, id])
    try {
      const response = await fetch(`${API}/api/favorites/${id}`, {
        method: daYeuThich ? 'DELETE' : 'POST',
        credentials: 'include',
      })
      const data = await response.json()
      if (!response.ok) {
        throw new Error(data.detail || 'Không cập nhật được phòng yêu thích!')
      }
      await taiPhongYeuThich()
    } catch (error) {
      thongBaoApp(error.message)
    } finally {
      setDangXuLyYeuThich((prev) => prev.filter((item) => item !== id))
    }
  }

  const moPhongYeuThich = () => {
    if (!nguoiDung) {
      moForm('login')
      setThongBao('Vui lòng đăng nhập để xem phòng đã lưu!')
      return
    }
    setShowFavorites(true)
    taiPhongYeuThich()
  }

  const moForm = (loai) => {
    dangNhapDeChat.current = null
    setLoaiForm(loai)
    setThongBao('')
    setShowLogin(true)
  }

  const dongFormDangNhap = () => {
    dangNhapDeChat.current = null
    setShowLogin(false)
  }

  const moChatHoTro = (channel) => {
    if (nguoiDung) {
      setOpenChat(channel)
    } else {
      moForm('login')
      dangNhapDeChat.current = channel
      setThongBao(channel === 'ai' ? 'Vui lòng đăng nhập để dùng Trợ lý AI.' : 'Vui lòng đăng nhập trước khi chat hỗ trợ.')
    }
  }

  const moDangTin = () => {
    if (nguoiDung) {
      setShowPost(true)
    } else {
      moForm('login')
      setThongBao('Vui lòng đăng nhập để đăng tin!')
    }
  }

  // ĐĂNG NHẬP
  const xuLyDangNhap = async (event) => {
    event.preventDefault()
    setDangXuLy(true)
    setThongBao('Đang kiểm tra tài khoản...')

    try {
      const response = await fetch(`${API}/api/auth/login`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        credentials: 'include',
        body: JSON.stringify({
          username_email: usernameEmail,
          password,
        }),
      })

      const data = await response.json()

      if (!response.ok) {
        throw new Error(
          data.detail || data.message || 'Đăng nhập thất bại!'
        )
      }

      let user = data.user || data.thong_tin || data.data

      if (!user || !user.id) {
        const meResponse = await fetch(`${API}/api/auth/me`, {
          credentials: 'include',
        })

        if (meResponse.ok) {
          const meData = await meResponse.json()
          user = meData.user || meData.thong_tin || meData
        }
      }

      if (!user || !user.id) {
        throw new Error('Không lấy được thông tin tài khoản!')
      }

      setNguoiDung(user)
      setShowLogin(false)
      setShowAdmin(false)
      if (dangNhapDeChat.current) {
        setOpenChat(user.role === 'quan_tri' ? 'support' : dangNhapDeChat.current)
        dangNhapDeChat.current = null
      }
      setUsernameEmail('')
      setPassword('')
      setThongBao('')
      thongBaoApp(`Xin chào ${user.full_name || user.username}!`)
    } catch (error) {
      setThongBao(error.message)
    } finally {
      setDangXuLy(false)
    }
  }

  // ĐĂNG KÝ
  const xuLyDangKy = async (event) => {
    event.preventDefault()

    if (registerPassword.length < 6) {
      setThongBao('Mật khẩu phải có ít nhất 6 ký tự!')
      return
    }

    setDangXuLy(true)
    setThongBao('Đang tạo tài khoản...')

    try {
      const response = await fetch(`${API}/api/auth/register`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        credentials: 'include',
        body: JSON.stringify({
          full_name: fullName,
          username,
          email,
          phone,
          password: registerPassword,
        }),
      })

      const data = await response.json()

      if (!response.ok) {
        throw new Error(
          data.detail || data.message || 'Đăng ký thất bại!'
        )
      }

      thongBaoApp(data.message || 'Đăng ký thành công!')

      setUsernameEmail(username)
      setPassword('')
      setFullName('')
      setUsername('')
      setEmail('')
      setPhone('')
      setRegisterPassword('')
      setThongBao('')
      setLoaiForm('login')
    } catch (error) {
      setThongBao(error.message)
    } finally {
      setDangXuLy(false)
    }
  }

  // MỞ HỒ SƠ VỚI THÔNG TIN MỚI NHẤT
  const moHoSo = async () => {
    if (!nguoiDung) return
    setProfileTab('info')
    setProfileMessage('')
    setProfileError('')
    setPasswordForm({ old_password: '', new_password: '', confirm_password: '' })
    setProfileForm({
      full_name: nguoiDung.full_name || '',
      email: nguoiDung.email || '',
      phone: nguoiDung.phone || '',
    })
    setShowProfile(true)
    try {
      const response = await fetch(`${API}/api/auth/me`, { credentials: 'include' })
      const data = await response.json()
      if (!response.ok) throw new Error(data.detail || 'Không tải được thông tin tài khoản!')
      const user = data.user
      if (user?.id) {
        setNguoiDung(user)
        setProfileForm({ full_name: user.full_name || '', email: user.email || '', phone: user.phone || '' })
      }
    } catch (error) {
      setProfileError(error.message)
    }
  }

  const luuHoSo = async (event) => {
    event.preventDefault()
    if (profileBusy) return
    setProfileBusy(true)
    setProfileMessage('')
    setProfileError('')
    try {
      const response = await fetch(`${API}/api/auth/profile`, {
        method: 'PUT',
        credentials: 'include',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          full_name: profileForm.full_name.trim(),
          email: profileForm.email.trim(),
          phone: profileForm.phone.trim(),
        }),
      })
      const data = await response.json()
      if (!response.ok) throw new Error(typeof data.detail === 'string' ? data.detail : 'Không thể cập nhật hồ sơ!')
      setNguoiDung(data.user)
      setProfileForm({ full_name: data.user.full_name || '', email: data.user.email || '', phone: data.user.phone || '' })
      setProfileMessage(data.message || 'Cập nhật hồ sơ thành công!')
    } catch (error) {
      setProfileError(error.message)
    } finally {
      setProfileBusy(false)
    }
  }

  const doiMatKhau = async (event) => {
    event.preventDefault()
    if (profileBusy) return
    setProfileMessage('')
    setProfileError('')
    if (passwordForm.new_password !== passwordForm.confirm_password) {
      setProfileError('Xác nhận mật khẩu mới không khớp!')
      return
    }
    if (passwordForm.new_password.length < 6 || new TextEncoder().encode(passwordForm.new_password).length > 72) {
      setProfileError('Mật khẩu mới cần ít nhất 6 ký tự và tối đa 72 byte!')
      return
    }
    setProfileBusy(true)
    try {
      const response = await fetch(`${API}/api/auth/change-password`, {
        method: 'PUT',
        credentials: 'include',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          old_password: passwordForm.old_password,
          new_password: passwordForm.new_password,
        }),
      })
      const data = await response.json()
      if (!response.ok) throw new Error(typeof data.detail === 'string' ? data.detail : 'Đổi mật khẩu thất bại!')
      setPasswordForm({ old_password: '', new_password: '', confirm_password: '' })
      setShowProfile(false)
      setNguoiDung(null)
      setOpenChat(null)
      setShowMyRooms(false)
      setMyRooms([])
      setEditingRoom(null)
      setShowFavorites(false)
      setDaLuu([])
      setPhongYeuThich([])
      setShowAdmin(false)
      setDanhSachChoDuyet([])
      setShowLogin(true)
      setLoaiForm('login')
      setUsernameEmail('')
      setPassword('')
      setThongBao('Đổi mật khẩu thành công! Vui lòng đăng nhập lại bằng mật khẩu mới.')
    } catch (error) {
      setProfileError(error.message)
    } finally {
      setProfileBusy(false)
    }
  }

  // ĐĂNG XUẤT
  const xuLyDangXuat = async () => {
    try {
      const response = await fetch(`${API}/api/auth/logout`, {
        method: 'POST',
        credentials: 'include',
      })

      if (!response.ok) {
        throw new Error('Đăng xuất không thành công!')
      }

      setNguoiDung(null)
      setOpenChat(null)
      setShowProfile(false)
      setPasswordForm({ old_password: '', new_password: '', confirm_password: '' })
      setShowMyRooms(false)
      setMyRooms([])
      setEditingRoom(null)
      setDaLuu([])
      setPhongYeuThich([])
      setShowFavorites(false)
      setShowAdmin(false)
      setDanhSachChoDuyet([])
      thongBaoApp('Bạn đã đăng xuất thành công!')
    } catch (error) {
      thongBaoApp(error.message)
    }
  }

  // QUẢN LÝ TIN ĐĂNG CỦA TÔI
  const taiTinCuaToi = async () => {
    setLoadingMyRooms(true)
    setMyRoomsError('')
    try {
      const response = await fetch(`${API}/api/rooms/my`, { credentials: 'include' })
      const data = await response.json()
      if (!response.ok) throw new Error(data.detail || 'Không thể tải tin đăng của bạn!')
      setMyRooms(Array.isArray(data.data) ? data.data : [])
    } catch (error) {
      setMyRoomsError(error.message)
    } finally {
      setLoadingMyRooms(false)
    }
  }

  const moTinCuaToi = () => {
    if (!nguoiDung) {
      moForm('login')
      setThongBao('Vui lòng đăng nhập để quản lý tin đăng!')
      return
    }
    setShowMyRooms(true)
    taiTinCuaToi()
  }

  const moSuaTin = (room) => {
    setEditingRoom(room)
    setEditForm({
      title: room.title || '', address: room.address || '',
      district: room.district || '', price: String(room.price ?? ''),
      area: String(room.area ?? ''), description: room.description || '',
      latitude: room.latitude ?? '', longitude: room.longitude ?? '',
      contact_name: room.contact_name ?? '', contact_phone: room.contact_phone ?? '',
    })
  }

  const luuSuaTin = async (event) => {
    event.preventDefault()
    if (!editingRoom || savingEdit) return
    setSavingEdit(true)
    try {
      const response = await fetch(`${API}/api/rooms/${editingRoom.id}`, {
        method: 'PUT',
        credentials: 'include',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          ...editForm,
          title: editForm.title.trim(),
          address: editForm.address.trim(),
          district: editForm.district.trim(),
          description: editForm.description.trim(),
          price: Number(editForm.price),
          area: Number(editForm.area),
          latitude: editForm.latitude === '' ? null : Number(editForm.latitude),
          longitude: editForm.longitude === '' ? null : Number(editForm.longitude),
        }),
      })
      const data = await response.json()
      if (!response.ok) throw new Error(typeof data.detail === 'string' ? data.detail : 'Không thể cập nhật tin đăng!')
      setEditingRoom(null)
      await Promise.all([taiTinCuaToi(), taiDanhSachPhong(), taiPhongYeuThich()])
      thongBaoApp(data.message || 'Đã cập nhật tin! Tin đang chờ duyệt lại.')
    } catch (error) {
      thongBaoApp(error.message)
    } finally {
      setSavingEdit(false)
    }
  }

  const xoaTinCuaToi = async (room) => {
    if (deletingRoomId !== null) return
    if (!(await hoiXacNhan(`Bạn chắc chắn muốn xóa vĩnh viễn tin #${room.id}: "${room.title}"?`))) return
    setDeletingRoomId(room.id)
    try {
      const response = await fetch(`${API}/api/rooms/${room.id}`, {
        method: 'DELETE', credentials: 'include',
      })
      const data = await response.json()
      if (!response.ok) throw new Error(data.detail || 'Không thể xóa tin đăng!')
      await Promise.all([taiTinCuaToi(), taiDanhSachPhong(), taiPhongYeuThich()])
      thongBaoApp(data.message || 'Đã xóa tin đăng!')
    } catch (error) {
      thongBaoApp(error.message)
    } finally {
      setDeletingRoomId(null)
    }
  }

  const nhanTrangThai = (status) => ({
    da_duyet: '✓ Đã duyệt', cho_duyet: '⏳ Chờ duyệt',
    tu_choi: '✕ Bị từ chối', bi_tu_choi: '✕ Bị từ chối',
  }[status] || status || 'Không xác định')

  // ADMIN: TẢI TIN CHỜ DUYỆT
  const taiTinChoDuyet = async () => {
    setDangTaiTinChoDuyet(true)
    setLoiAdmin('')

    try {
      const response = await fetch(
        `${API}/api/admin/rooms/pending`,
        { credentials: 'include' }
      )

      const data = await response.json()

      if (!response.ok) {
        throw new Error(
          data.detail || 'Không tải được danh sách tin!'
        )
      }

      setDanhSachChoDuyet(data.data || [])
    } catch (error) {
      setLoiAdmin(error.message)
    } finally {
      setDangTaiTinChoDuyet(false)
    }
  }

  // ADMIN: DANH SÁCH TÀI KHOẢN VÀ KHÓA / MỞ KHÓA
  const taiNguoiDungAdmin = async () => {
    setLoadingAdminUsers(true)
    setAdminUsersError('')
    try {
      const response = await fetch(`${API}/api/admin/users`, { credentials: 'include' })
      const data = await response.json()
      if (!response.ok) throw new Error(data.detail || 'Không tải được danh sách tài khoản!')
      setAdminUsers(Array.isArray(data.data) ? data.data : [])
    } catch (error) {
      setAdminUsersError(error.message)
    } finally {
      setLoadingAdminUsers(false)
    }
  }

  const doiTrangThaiTaiKhoan = async (user) => {
    if (processingUserId !== null || user.role === 'quan_tri' || user.id === nguoiDung?.id) return
    const isActive = user.is_active !== false
    const action = isActive ? 'lock' : 'unlock'
    const verb = isActive ? 'khóa' : 'mở khóa'
    if (!(await hoiXacNhan(`Bạn có chắc muốn ${verb} tài khoản ${user.username}?`))) return
    setProcessingUserId(user.id)
    setAdminUsersError('')
    setAdminUsersMessage('')
    try {
      const response = await fetch(`${API}/api/admin/users/${user.id}/${action}`, {
        method: 'PUT', credentials: 'include',
      })
      const data = await response.json()
      if (!response.ok) throw new Error(data.detail || `Không thể ${verb} tài khoản!`)
      setAdminUsersMessage(data.message || `Đã ${verb} tài khoản ${user.username}!`)
      await taiNguoiDungAdmin()
    } catch (error) {
      setAdminUsersError(error.message)
    } finally {
      setProcessingUserId(null)
    }
  }

  const moQuanTri = () => {
    if (nguoiDung?.role !== 'quan_tri') {
      thongBaoApp('Bạn không có quyền quản trị viên!')
      return
    }

    setThongBaoAdmin('')
    setAdminTab('rooms')
    setShowAdmin(true)
    taiTinChoDuyet()
  }

  const xuLyTinDang = (roomId, hanhDong) => {
    setXacNhanTin({
      roomId,
      hanhDong,
      tenHanhDong: hanhDong === 'approve'
        ? 'duyệt'
        : 'từ chối',
    })
  }

  const xacNhanXuLyTin = async () => {
    if (!xacNhanTin || dangXuLyTin) return

    const { roomId, hanhDong, tenHanhDong } = xacNhanTin

    setDangXuLyTin(true)
    setLoiAdmin('')

    try {
      const response = await fetch(
        `${API}/api/admin/rooms/${roomId}/${hanhDong}`,
        {
          method: 'PUT',
          credentials: 'include',
        }
      )

      const data = await response.json()

      if (!response.ok) {
        throw new Error(
          data.detail || `${tenHanhDong} tin thất bại!`
        )
      }

      setXacNhanTin(null)
      setThongBaoAdmin(
        data.message || `${tenHanhDong} tin thành công!`
      )

      await taiTinChoDuyet()
      await taiDanhSachPhong()
    } catch (error) {
      setLoiAdmin(error.message)
      setXacNhanTin(null)
    } finally {
      setDangXuLyTin(false)
    }
  }

  // CHỌN ẢNH ĐĂNG TIN
  const xuLyChonAnh = (event) => {
    const files = Array.from(event.target.files || [])

    if (anhDaChon.length + files.length > 6) {
      thongBaoApp('Chỉ được chọn tối đa 6 ảnh!')
      event.target.value = ''
      return
    }

    const hopLe = ['image/jpeg', 'image/png', 'image/webp']

    if (files.some((file) => !hopLe.includes(file.type))) {
      thongBaoApp('Chỉ hỗ trợ ảnh JPG, PNG, WEBP!')
      event.target.value = ''
      return
    }

    if (files.some((file) => file.size > 10 * 1024 * 1024)) {
      thongBaoApp('Mỗi ảnh tối đa 10MB!')
      event.target.value = ''
      return
    }

    setAnhDaChon((prev) => [...prev, ...files])
    event.target.value = ''
  }

  const xuLyChonVideo = (event) => {
    const file = event.target.files?.[0]
    if (!file) return

    if (!['video/mp4', 'video/webm'].includes(file.type)) {
      thongBaoApp('Chỉ hỗ trợ video MP4 hoặc WEBM!')
      event.target.value = ''
      return
    }

    if (file.size > 100 * 1024 * 1024) {
      thongBaoApp('Video tối đa 100MB!')
      event.target.value = ''
      return
    }

    setVideoDaChon(file)
    event.target.value = ''
  }

  const xoaAnh = (index) => {
    setAnhDaChon((prev) =>
      prev.filter((_, i) => i !== index)
    )
  }

  // GỬI TIN ĐĂNG
  const xuLyDangTin = async (event) => {
    event.preventDefault()

    if (!nguoiDung) {
      setShowPost(false)
      moForm('login')
      return
    }

    setDangXuLy(true)

    try {
      const formData = new FormData()

      Object.entries(formDangTin).forEach(([key, value]) => {
        if ((key === 'latitude' || key === 'longitude') && value === '') return
        formData.append(key, value)
      })

      anhDaChon.forEach((anh) => {
        formData.append('images', anh)
      })

      if (videoDaChon) {
        formData.append('video', videoDaChon)
      }

      const response = await fetch(`${API}/api/rooms`, {
        method: 'POST',
        credentials: 'include',
        body: formData,
      })

      const data = await response.json()

      if (!response.ok) {
        throw new Error(data.detail || 'Đăng tin thất bại!')
      }

      thongBaoApp(data.message || 'Đăng tin thành công!')

      setFormDangTin(FORM_TIN_DANG_TRONG)

      setAnhDaChon([])
      setVideoDaChon(null)
      setShowPost(false)

      // Admin đăng tin xong sẽ thấy phòng ngay
      await taiDanhSachPhong()
      if (showMyRooms) await taiTinCuaToi()
    } catch (error) {
      thongBaoApp(error.message)
    } finally {
      setDangXuLy(false)
    }
  }

  return (
    <div className="website rental-home" id="trang-chu">

      {/* HEADER */}
      <header className="header">
        <div className="header-container">
          <a className="logo" href={`${trangDanhSach}#trang-chu`} aria-label="Tronhanh123, trang chủ">
            <span className="logo-icon" aria-hidden="true">T</span>
            <span>
              Tronhanh<span className="logo-highlight">123</span>
            </span>
          </a>

          <div className="rental-search-controls">
            <form className="rental-search" role="search" onSubmit={(event) => {
              event.preventDefault()
              if (chiTietId) window.location.assign(`${duongDanThanhPho(thanhPho, { q: tuKhoa.trim() })}#danh-sach-phong`)
              else document.getElementById('danh-sach-phong')?.scrollIntoView({ block: 'start' })
            }}>
              <span aria-hidden="true">⌕</span>
              <input type="search" aria-label="Tìm theo tên phòng hoặc khu vực"
                placeholder="Tìm theo tên phòng hoặc khu vực" value={tuKhoa} onChange={(event) => setTuKhoa(event.target.value)} />
              <button type="submit">Tìm kiếm</button>
            </form>
            {chiTietId ? <a className="rental-filter-trigger" href="/#bo-loc">Bộ lọc</a> : (
              <button type="button" className="rental-filter-trigger" aria-controls="bo-loc" aria-expanded={moBoLoc}
                onClick={() => {
                  setMoBoLoc(true)
                  document.getElementById('bo-loc')?.scrollIntoView({ block: 'start' })
                }}>
                Bộ lọc
              </button>
            )}
          </div>

          <div className="header-actions">
            <button type="button" className="header-icon-button header-favorites-button" title="Tin đã lưu"
              aria-label={daLuu.length > 0 ? `Tin đã lưu (${daLuu.length})` : 'Tin đã lưu'} onClick={moPhongYeuThich}>
              <span className="header-heart" aria-hidden="true">♡</span>
            </button>
            {nguoiDung ? (
              <>
                <Suspense fallback={null}>
                  <RoomNotifications key={nguoiDung.id} onPending={moQuanTri} onApproved={moTinCuaToi} />
                </Suspense>
                <button type="button" className="login-button" onClick={moHoSo}>
                  Tài khoản
                </button>

                <button type="button" className="login-button" onClick={moTinCuaToi}>
                  Tin đăng của tôi
                </button>

                {nguoiDung.role === 'quan_tri' && (
                  <button
                    className="login-button"
                    onClick={moQuanTri}
                  >
                    Quản trị viên
                  </button>
                )}

                <button
                  className="login-button"
                  onClick={xuLyDangXuat}
                >
                  Đăng xuất
                </button>
              </>
            ) : (
              <>
                <button type="button" className="login-button" onClick={() => moForm('register')}>Đăng ký</button>
                <button type="button" className="login-button" onClick={() => moForm('login')}>Đăng nhập</button>
              </>
            )}

            <button type="button" className="post-button" onClick={moDangTin}>+ Đăng tin</button>
          </div>
        </div>
        <nav className="navigation rental-navigation" aria-label="Điều hướng chính">
          <a className="active" href={`${trangDanhSach}#danh-sach`}>Tìm phòng trọ</a>
          <a href={`${trangDanhSach}#ban-do`} onClick={() => { if (!chiTietId) setShowMap(true) }}>Bản đồ</a>
          <a href="/du-lieu-thue">Trung tâm phân tích</a>
          <button type="button" onClick={moDangTin}>Cho thuê phòng</button>
        </nav>
      </header>

      <div className="rental-shell">
        {chiTietId ? (
          <Suspense fallback={<main className="rental-directory" role="status">Đang mở trang chi tiết…</main>}>
            <RoomDetailPage api={API} roomId={chiTietId} mediaUrl={mediaUrl} getImages={layAnhPhong} formatPrice={giaTrieu}
              saved={daLuu.includes(Number(chiTietId))} saving={dangXuLyYeuThich.includes(Number(chiTietId))}
              onSave={() => toggleLuu(Number(chiTietId))}
              renderAnalysis={room => <>
                <Suspense fallback={<p role="status">Đang tải phần giải thích giá…</p>}>
                  <PriceExplanation room={room} api={API} />
                </Suspense>
                 {/*  Proximity Analysis để phân tích những tiện ích trong bán kính 1 km.*/}
                 {/*  Show code 1: Tích hợp tiện ích vào trang chi tiết*/}
                {room.status === 'da_duyet' && <TienIchGIS phong={room} />}
              </>} />
            {/*  room.status: Trạng thái phòng trọ.
- TienIchGIS: Thành phần hiển thị chức năng tiện ích.
- phong={room}: Truyền thông tin phòng vào thành phần GIS.*/}
          </Suspense>
        ) : (
        <main className="rental-directory" id="danh-sach">
          <header className="rental-intro">
            <p className="rental-breadcrumb"><a href="#trang-chu">Trang chủ</a><span aria-hidden="true">/</span>Tìm phòng trọ</p>
            <h1>Tìm phòng trọ phù hợp với bạn</h1>
            <p>Khám phá tin đăng và dữ liệu tham khảo theo khu vực, giá thuê và diện tích.</p>
            <label className="rental-city-picker">
              <span className="rental-city-picker-icon" aria-hidden="true">⌖</span>
              <span className="rental-city-picker-content">
                <span className="rental-city-picker-label">Khu vực đang xem</span>
                <select aria-label="Chọn thành phố" value={thanhPho} onChange={(event) => {
                setThanhPho(event.target.value)
                setTuKhoa('')
                setKhuVuc('')
                setKhoangGia('all')
                setKhoangDienTich('all')
                setTamVungLoc(null)
                setTamDaQuet(null)
                setDangChonTam(false)
                setTrangHienTai(1)
                window.history.replaceState(null, '', duongDanThanhPho(event.target.value))
              }}>
                <option value="all">Cả 3 thành phố</option>
                {Object.entries(THANH_PHO).map(([code, city]) => <option key={code} value={code}>{city.ten}</option>)}
                </select>
              </span>
              <span className="rental-city-picker-chevron" aria-hidden="true">⌄</span>
            </label>
            <p style={{ marginTop: 10, padding: 10, borderRadius: 8, background: '#fff7ed', color: '#7c4a03', fontSize: 13 }}>
              Bộ dữ liệu gồm 5.000 tin thuê lịch sử tại 3 thành phố để tham khảo, học tập và phân tích; đây không phải tin còn phòng hoặc giá thuê hiện tại.
            </p>
          </header>

          <aside className="directory-sidebar">
            <details className="directory-panel" id="bo-loc" open={moBoLoc} onToggle={(event) => setMoBoLoc(event.currentTarget.open)}>
              <summary>Bộ lọc tìm kiếm</summary>
              <div className="directory-filter-body">
                <div className="filter-group">
                  <label htmlFor="loc-khu-vuc">Quận/huyện hoặc khu vực</label>
                  <input id="loc-khu-vuc" placeholder="Ví dụ Cầu Giấy" value={khuVuc}
                    onChange={(event) => setKhuVuc(event.target.value)} />
                </div>
                <fieldset className="directory-filter-group">
                  <legend>Giá thuê mỗi tháng</legend>
                  <div className="directory-filter-options">
                    {MUC_GIA.map(([id, nhan]) => (
                      <button key={id} type="button" aria-pressed={khoangGia === id} onClick={() => setKhoangGia(id)}>{nhan}</button>
                    ))}
                  </div>
                </fieldset>
                <fieldset className="directory-filter-group">
                  <legend>Diện tích</legend>
                  <div className="directory-filter-options">
                    {MUC_DIEN_TICH.map(([id, nhan]) => (
                      <button key={id} type="button" aria-pressed={khoangDienTich === id} onClick={() => setKhoangDienTich(id)}>{nhan}</button>
                    ))}
                  </div>
                </fieldset>
                <button className="clear-filter" type="button" onClick={xoaBoLoc}>Xóa bộ lọc</button>
              </div>
            </details>

            <section className="directory-panel directory-tools" id="tien-ich" aria-labelledby="tieu-de-tien-ich">
              <h2 id="tieu-de-tien-ich">Tiện ích tìm phòng</h2>
              <a href="#ban-do" onClick={() => setShowMap(true)}>Bản đồ tìm phòng <span aria-hidden="true">↗</span></a>
              <button type="button" onClick={moThongKe}>Thống kê phòng trọ <span aria-hidden="true">↗</span></button>
              <button type="button" onClick={moPhongYeuThich}>Phòng đã lưu ({daLuu.length}) <span aria-hidden="true">↗</span></button>
              <details id="du-doan-gia">
                <summary>Giá thuê tham khảo</summary>
                <p>Mở chi tiết một tin để xem giá dự đoán theo diện tích và vị trí. <a href="#danh-sach-phong">Xem danh sách phòng</a></p>
              </details>
            </section>
          </aside>

          <div className="directory-content">
            {danhSachKhuVuc.length > 0 && (
              <section className="directory-panel district-picker" aria-labelledby="tieu-de-khu-vuc">
                <h2 id="tieu-de-khu-vuc">Tìm theo quận, huyện</h2>
                <div className="district-options">
                  <button type="button" aria-pressed={!khuVuc.trim()} onClick={() => setKhuVuc('')}>Tất cả khu vực</button>
                  {danhSachKhuVuc.map(khu => (
                    <button key={khu} type="button" aria-pressed={khuVuc === khu} onClick={() => setKhuVuc(khu)}>{khu}</button>
                  ))}
                </div>
              </section>
            )}

            {/* BẢN ĐỒ WEBGIS: dùng cùng danh sách phòng đã lọc với các thẻ phòng. */}
            <section className="directory-panel directory-map" id="ban-do" data-picking-center={dangChonTam || undefined}>
              <div style={{ padding: '16px 20px', display: 'flex', alignItems: 'center', justifyContent: 'space-between', flexWrap: 'wrap', gap: 12 }}>
                <div>
                  <h2 style={{ margin: '0 0 5px', fontSize: 21 }}>📍 Bản đồ tìm phòng trọ</h2>
                  <p className="rental-map-summary" role="status" data-within-radius={Boolean(tamVungLoc) || undefined}
                    data-map-error={Boolean(tamVungLoc && loiDanhSach) || undefined}>
                    {tamVungLoc ? thongBaoVung : `${phongTrenBanDo.length} / ${danhSachPhong.length} phòng có tọa độ trong kết quả tìm kiếm`}
                  </p>
                </div>
                <button type="button" className="rental-map-toggle" aria-expanded={showMap} onClick={() => {
                  setShowMap(!showMap)
                  if (showMap) setDangChonTam(false)
                }}>
                  {showMap ? 'Ẩn bản đồ' : 'Hiện bản đồ'}
                </button>
              </div>
              {showMap && (
                <>
                  <div style={{ padding: '0 20px 14px', display: 'flex', gap: 8, flexWrap: 'wrap', alignItems: 'center' }}>
                    <button type="button" style={{ ...styles.button, background: dangChonTam ? '#b45309' : '#2563eb' }}
                      onClick={() => setDangChonTam((prev) => !prev)}>
                      {dangChonTam ? 'Hủy chọn vị trí' : tamVungLoc ? 'Đổi vị trí' : 'Lọc bán kính 5 km'}
                    </button>
                    {tamVungLoc && <button type="button" style={{ ...styles.button, background: '#64748b' }} onClick={xoaVung}>Xóa vùng</button>}
                    <span role="status" style={{ fontSize: 13, color: '#475569' }}>
                      {dangChonTam ? 'Bấm một điểm trên bản đồ để chọn tâm vùng lọc.'
                        : !dangQuetVung && 'Chọn ghim để xem phòng hoặc chọn cụm số để phóng to.'}
                    </span>
                  </div>
                  <div className="rental-map-legend" aria-label="Chú giải bản đồ tìm phòng">
                    <span><i className="rental-map-legend-pin" />Ghim: một phòng cho thuê</span>
                    <span><i className="rental-map-legend-cluster">12</i>Số trong cụm: số phòng được gom</span>
                    {tamVungLoc && <>
                      <span><i className="rental-map-legend-center" />Chấm giữa: tâm vùng lọc</span>
                      <span><i className="rental-map-legend-radius" />Vòng tròn: bán kính 5 km, khoảng cách đường chim bay</span>
                    </>}
                  </div>
                  {/* maplayer: React Leaflet tạo khung bản đồ tương tác theo thành phố đang chọn. */}
                  {/*Show code 3: Tích hợp bản đồ*/}
                  <MapContainer key={thanhPho} center={khuVucThanhPho.tam} zoom={thanhPho === 'all' ? 5 : 10} 
                  scrollWheelZoom style={{ height: 420, width: '100%', zIndex: 0 }}>
                  {/* MapContainer	Khởi tạo đối tượng bản đồ
                      key={thanhPho}	Khởi tạo lại bản đồ khi đổi thành phố
                      center	Tọa độ trung tâm bản đồ
                      zoom	Mức thu phóng ban đầu
                      scrollWheelZoom	Tắt zoom bằng con lăn
                      style	Thiết lập kích thước
                      TileLayer	Tích hợp bản đồ nền
                      attribution	Ghi nguồn bản đồ
                      url	Đường dẫn tải bản đồ Esri
                      maxZoom	Giới hạn mức thu phóng*/} 
                    <TileLayer attribution={ESRI_ATTRIBUTION} url={ESRI_TILES} maxZoom={19} />
                    {/* RADIUS SEARCH – TÌM KIẾM THEO BÁN KÍNH */}
                     {/* Show code 1: Tích hợp vùng tìm kiếm */}
                    <VungLocTrenBanDo dangChon={dangChonTam} dangQuet={dangQuetVung} tam={tamVungLoc} onChonTam={chonTamVung} />
                    {/*dangChon: Trạng thái chọn tâm.
- dangQuet: Trạng thái quét.
- tam: Tọa độ trung tâm.
- onChonTam: Hàm xử lý khi chọn tâm.*/} 
                    <Suspense fallback={null}>
                      {/* Marker Clustering – Gom cụm phòng trọ*/}
                      {/*Show code 2: Tích hợp các ghim*/}
                      <CumGhimPhong>
                        {phongTrenBanDo.map((phong) => (
                          <GhimPhongTro key={phong.id} phong={phong} />
                        ))}
                      </CumGhimPhong>
                      {/*// <CumGhimPhong>: gom các ghim phòng gần nhau thành cụm.
// phongTrenBanDo.map(...): duyệt qua danh sách phòng cần hiện trên bản đồ.
// (phong): đại diện cho phòng đang được xử lý ở lượt hiện tại.
// <GhimPhongTro />: tạo ghim bản đồ cho phòng đó.
// key={phong.id}: dùng mã phòng để React nhận diện từng ghim.
// phong={phong}: truyền thông tin phòng vào GhimPhongTro.
// ))}: kết thúc phần tạo ghim và vòng lặp map.
// </CumGhimPhong>: kết thúc vùng gom ghim.*/} 
                    </Suspense>
                  </MapContainer>
                  {!tamVungLoc && !dangTaiPhong && !loiTaiPhong && phongTrenBanDo.length === 0 && (
                    <p style={{ margin: 0, padding: 14, color: '#92400e', background: '#fffbeb' }}>
                      Chưa có phòng nào trong kết quả tìm kiếm được gắn tọa độ. Bản đồ vẫn hoạt động; các phòng cũ cần cập nhật vĩ độ và kinh độ để hiện điểm đánh dấu.
                    </p>
                  )}
                </>
              )}
            </section>

            {/* BƯỚC 74: THỐNG KÊ TỪ DỮ LIỆU TIN ĐĂNG ĐÃ DUYỆT */}
            {showStats && (
              <section id="thong-ke-phong" style={{ background: '#fff', border: '1px solid #e2e8f0', borderRadius: 14, padding: 22, marginBottom: 24 }}>
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 10 }}>
                  <div>
                    <h2 style={{ margin: '0 0 6px' }}>📊 Thống kê phòng trọ Tronhanh123</h2>
                    <p style={{ margin: 0, color: '#64748b', fontSize: 13 }}>Tổng hợp tin tham khảo và tin người dùng đã duyệt tại {khuVucThanhPho.ten}; tin tham khảo không phải giá thuê hiện tại.</p>
                  </div>
                  <div style={{ display: 'flex', gap: 8 }}>
                    <button type="button" style={styles.button} onClick={taiThongKe} disabled={statsLoading}>↻ Cập nhật</button>
                    <button type="button" style={{ ...styles.button, background: '#64748b' }} onClick={() => setShowStats(false)}>Đóng</button>
                  </div>
                </div>
                {statsLoading && <p>Đang tải thống kê...</p>}
                {statsError && <p role="alert" style={{ color: '#dc2626' }}>{statsError}</p>}
                {stats && !statsLoading && !statsError && (
                  <>
                    <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(170px, 1fr))', gap: 12, margin: '20px 0' }}>
                      {[
                        ['Số phòng đã duyệt', stats.total_rooms.toLocaleString('vi-VN')],
                        ['Giá thuê trung bình', tien(stats.average_price)],
                        ['Diện tích trung bình', `${stats.average_area} m²`],
                        ['Giá thấp nhất', tien(stats.min_price)],
                        ['Giá cao nhất', tien(stats.max_price)],
                      ].map(([label, value]) => (
                        <div key={label} style={{ border: '1px solid #e2e8f0', background: '#f8fafc', padding: 15, borderRadius: 10 }}>
                          <p style={{ margin: '0 0 8px', color: '#64748b', fontSize: 13 }}>{label}</p>
                          <strong style={{ fontSize: 19, overflowWrap: 'anywhere' }}>{value}</strong>
                        </div>
                      ))}
                    </div>
                    {stats.total_rooms === 0 ? <p>Chưa có phòng đã duyệt để thống kê.</p> : (
                      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(270px, 1fr))', gap: 26 }}>
                        <div>
                          <h3>Phân bố theo mức giá</h3>
                          {stats.by_price.map((item) => (
                            <div key={item.label} style={{ marginBottom: 15 }}>
                              <div style={{ display: 'flex', justifyContent: 'space-between', gap: 8, fontSize: 14, marginBottom: 5 }}>
                                <span>{item.label}</span><strong>{item.count} phòng</strong>
                              </div>
                              <div style={{ background: '#e2e8f0', borderRadius: 20, height: 13, overflow: 'hidden' }}>
                                <div style={{ width: `${100 * item.count / stats.total_rooms}%`, background: '#2563eb', height: '100%', borderRadius: 20 }} />
                              </div>
                            </div>
                          ))}
                        </div>
                        <div>
                          <h3>Số phòng theo khu vực (tối đa 12)</h3>
                          {stats.by_district.map((item) => (
                            <div key={item.district} style={{ marginBottom: 15 }}>
                              <div style={{ display: 'flex', justifyContent: 'space-between', gap: 8, fontSize: 14, marginBottom: 5 }}>
                                <span>{item.district}</span><strong>{item.count} phòng</strong>
                              </div>
                              <div style={{ background: '#e2e8f0', borderRadius: 20, height: 13, overflow: 'hidden' }}>
                                <div style={{ width: `${100 * item.count / stats.total_rooms}%`, background: '#16a34a', height: '100%', borderRadius: 20 }} />
                              </div>
                              <small style={{ color: '#64748b' }}>Giá TB: {tien(item.average_price)}</small>
                            </div>
                          ))}
                        </div>
                      </div>
                    )}
                  </>
                )}
              </section>
            )}

            {/* THẺ PHÒNG TRỌ */}
            <section className="room-section" id="danh-sach-phong" aria-labelledby="tieu-de-danh-sach">
              <div className="room-toolbar">
                <h2 id="tieu-de-danh-sach">Danh sách phòng trọ</h2>

                <select
                  aria-label="Sắp xếp phòng trọ"
                  value={sapXep}
                  onChange={(event) =>
                    setSapXep(event.target.value)
                  }
                >
                  <option value="new">Mới đăng nhất</option>
                  <option value="old">Cũ nhất</option>
                  <option value="low">Giá thấp đến cao</option>
                  <option value="high">Giá cao đến thấp</option>
                  <option value="area_small">Diện tích nhỏ đến lớn</option>
                  <option value="area_large">Diện tích lớn đến nhỏ</option>
                </select>
              </div>

              {loiTaiPhong && (
                <p style={{ color: '#dc3545' }}>
                  {loiTaiPhong}
                </p>
              )}

              {dangTaiPhong && (
                <p>Đang tải danh sách phòng trọ...</p>
              )}

              {!dangTaiPhong && !loiTaiPhong && !dangTaiDanhSach && !loiDanhSach && (
                <p role="status" style={{ margin: '8px 0 16px', color: '#475569', fontSize: 14 }}>
                  {dangLoc
                    ? `${DINH_DANG_SO.format(tongKetQua)} phòng phù hợp với bộ lọc`
                    : `${DINH_DANG_SO.format(tongKetQua)} tin trong danh sách`}
                </p>
              )}
              {loiDanhSach && <p role="alert" style={{ color: '#dc2626' }}>{loiDanhSach}</p>}
              {!dangTaiPhong && dangTaiDanhSach && <p>{tamVungLoc ? 'Đang tải phòng trong vùng lọc…' : 'Đang tải trang phòng trọ…'}</p>}
              <div className="room-grid">
                {!dangTaiDanhSach && !loiDanhSach && phongTrangHienTai.length > 0 ? (
                  phongTrangHienTai.map((phong) => {
                    const danhSachAnh = layAnhPhong(phong)
                    const anhDau = danhSachAnh[0]
                    const anhBiLoi = anhLoiCard.includes(phong.id)

                    return (
                      <article
                        className="room-card"
                        key={phong.id}
                      >
                        <div className="room-image">
                          <a className="room-image-trigger" href={duongDanPhong(phong.id)} aria-label={`Xem phòng ${phong.title}`}>
                            <img
                              src={anhDau && !anhBiLoi ? mediaUrl(anhDau) : '/quang-cao-tim-phong.webp'}
                              alt=""
                              loading="lazy"
                              onError={() =>
                                setAnhLoiCard((prev) =>
                                  prev.includes(phong.id)
                                    ? prev
                                    : [...prev, phong.id]
                                )
                              }
                            />
                            {(!anhDau || anhBiLoi) && <span className="image-label">Ảnh minh họa</span>}
                          </a>

                          {!phong.historic_rental && <button
                            className={`favorite-button ${
                              daLuu.includes(phong.id) ? 'saved' : ''
                            }`}
                            type="button"
                            aria-label={daLuu.includes(phong.id) ? 'Bỏ lưu phòng' : 'Lưu phòng'}
                            disabled={dangXuLyYeuThich.includes(phong.id)}
                            onClick={() => toggleLuu(phong.id)}
                          >
                            {daLuu.includes(phong.id) ? '♥' : '♡'}
                          </button>}
                        </div>

                        <div className="room-info">
                          <h3><a className="room-title-action" href={duongDanPhong(phong.id)}>{phong.title}</a></h3>
                          {phong.historic_rental && <span style={{ display: 'inline-block', margin: '0 0 8px', padding: '3px 8px', borderRadius: 999, background: '#fff7ed', color: '#9a3412', fontSize: 12 }}>Tin tham khảo · dữ liệu lịch sử</span>}
                          <div className="room-details">
                            <strong>{giaTrieu(phong.price)}</strong>
                            <span>{phong.area} m²</span>
                          </div>
                          <p className="room-address">{phong.address}</p>
                          {phong.description && <p className="room-description">{phong.description}</p>}

                          <div className="room-footer">
                            <span>{phong.date}</span>

                            <a href={duongDanPhong(phong.id)}>
                              Xem chi tiết →
                            </a>
                          </div>
                        </div>
                      </article>
                    )
                  })
                ) : (
                  !dangTaiPhong && !loiTaiPhong && !dangTaiDanhSach && !loiDanhSach && (
                    <div className="no-result">
                      <strong>Không tìm thấy phòng trọ phù hợp.</strong>
                      <p style={{ margin: '10px 0' }}>
                        {tamVungLoc ? 'Hãy thử đổi vị trí trên bản đồ hoặc điều chỉnh bộ lọc tìm kiếm.'
                          : 'Hãy thử thay đổi từ khóa, khu vực, mức giá hoặc diện tích.'}
                      </p>
                      {dangLoc && <button type="button" style={styles.button} onClick={xoaBoLoc}>Xóa tất cả bộ lọc</button>}
                    </div>
                  )
                )}
              </div>

              {!dangTaiPhong && !dangTaiDanhSach && !loiTaiPhong && !loiDanhSach && tongKetQua > 0 && (
                <nav aria-label="Phân trang phòng trọ" style={{ marginTop: 24, padding: '20px 12px', borderTop: '1px solid #e2e8f0', width: '100%', display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 12, clear: 'both' }}>
                  <p style={{ margin: 0, color: '#64748b', fontSize: 14 }}>
                    Hiển thị {(trangDangXem - 1) * SO_PHONG_MOI_TRANG + 1}–{Math.min(trangDangXem * SO_PHONG_MOI_TRANG, tongKetQua)} / {tongKetQua} phòng · Trang {trangDangXem}/{tongSoTrang}
                  </p>
                  {tongSoTrang > 1 && (
                    <div style={{ display: 'flex', flexWrap: 'wrap', justifyContent: 'center', gap: 8 }}>
                      <button type="button" disabled={trangDangXem === 1} onClick={() => chuyenTrang(trangDangXem - 1)}
                        style={{ ...styles.button, background: trangDangXem === 1 ? '#94a3b8' : '#2563eb', opacity: trangDangXem === 1 ? 0.65 : 1 }}>
                        ← Trang trước
                      </button>
                      {Array.from(
                        {
                          length: Math.min(
                            5,
                            tongSoTrang -
                            Math.floor((trangDangXem - 1) / 5) * 5
                          )
                        },
                        (_, i) =>
                          Math.floor((trangDangXem - 1) / 5) * 5 + i + 1
                      ).map((trang) => (
                        <button key={trang} type="button" aria-label={`Trang ${trang}`} aria-current={trang === trangDangXem ? 'page' : undefined}
                          onClick={() => chuyenTrang(trang)}
                          style={{ ...styles.button, minWidth: 40, background: trang === trangDangXem ? '#1d4ed8' : '#e2e8f0', color: trang === trangDangXem ? '#fff' : '#334155' }}>
                          {trang}
                        </button>
                      ))}
                      <button type="button" disabled={trangDangXem === tongSoTrang} onClick={() => chuyenTrang(trangDangXem + 1)}
                        style={{ ...styles.button, background: trangDangXem === tongSoTrang ? '#94a3b8' : '#2563eb', opacity: trangDangXem === tongSoTrang ? 0.65 : 1 }}>
                        Trang sau →
                      </button>
                    </div>
                  )}
                </nav>
              )}
            </section>

          </div>
        </main>
        )}
        <QuangCaoPhong viTri="left" anh="/quang-cao-tim-phong.webp" tieuDe="Phòng dưới 3 triệu" hanhDong="Xem phòng"
          onClick={() => {
            if (chiTietId) {
              window.location.assign('/?gia=under3#danh-sach-phong')
              return
            }
            xoaBoLoc()
            setKhoangGia('under3')
            document.getElementById('danh-sach-phong')?.scrollIntoView({ block: 'start' })
          }} />
        <QuangCaoPhong viTri="right" anh="/quang-cao-dang-tin.webp" tieuDe="Có phòng cho thuê?" hanhDong="Đăng tin" onClick={moDangTin} />
      </div>

      {/* FOOTER */}
      <footer className="footer">
        <div className="footer-content">
          <div className="logo footer-logo">
            <span className="logo-icon">T</span>
            <span>
              Tronhanh<span className="logo-highlight">123</span>
            </span>
          </div>
          <p>Nền tảng tìm kiếm và cho thuê phòng trọ.</p>
          <p>© 2026 Tronhanh123. All rights reserved.</p>
        </div>
      </footer>

      {/* HỒ SƠ CÁ NHÂN */}
      {showProfile && nguoiDung && (
        <div style={{ ...styles.overlay, zIndex: 10003 }} onClick={() => { if (!profileBusy) setShowProfile(false) }}>
          <div style={{ ...styles.modal, maxWidth: 550 }} onClick={(event) => event.stopPropagation()}>
            <button type="button" style={styles.close} disabled={profileBusy} onClick={() => setShowProfile(false)} aria-label="Đóng">×</button>
            <h2>👤 Tài khoản cá nhân</h2>
            <p style={{ color: '#64748b' }}>Tên đăng nhập: <strong>{nguoiDung.username}</strong></p>
            <div style={{ display: 'flex', gap: 10, margin: '18px 0', flexWrap: 'wrap' }}>
              <button type="button" style={{ ...styles.button, background: profileTab === 'info' ? '#2563eb' : '#64748b' }}
                onClick={() => { setProfileTab('info'); setProfileError(''); setProfileMessage('') }}>Thông tin cá nhân</button>
              <button type="button" style={{ ...styles.button, background: profileTab === 'password' ? '#2563eb' : '#64748b' }}
                onClick={() => { setProfileTab('password'); setProfileError(''); setProfileMessage('') }}>Đổi mật khẩu</button>
            </div>
            {profileError && <p role="alert" style={{ color: '#dc2626' }}>{profileError}</p>}
            {profileMessage && <p role="status" style={{ color: '#15803d' }}>{profileMessage}</p>}
            {profileTab === 'info' ? (
              <form onSubmit={luuHoSo}>
                <label>Họ và tên</label>
                <input style={styles.input} required maxLength={150} value={profileForm.full_name}
                  onChange={(event) => setProfileForm((prev) => ({ ...prev, full_name: event.target.value }))} />
                <label>Email</label>
                <input style={styles.input} type="email" required maxLength={255} value={profileForm.email}
                  onChange={(event) => setProfileForm((prev) => ({ ...prev, email: event.target.value }))} />
                <label>Số điện thoại</label>
                <input style={styles.input} type="tel" maxLength={30} value={profileForm.phone}
                  onChange={(event) => setProfileForm((prev) => ({ ...prev, phone: event.target.value }))} />
                <button type="submit" style={styles.button} disabled={profileBusy}>
                  {profileBusy ? 'Đang lưu...' : 'Lưu thông tin'}
                </button>
              </form>
            ) : (
              <form onSubmit={doiMatKhau}>
                <label>Mật khẩu hiện tại</label>
                <input style={styles.input} type="password" autoComplete="current-password" required value={passwordForm.old_password}
                  onChange={(event) => setPasswordForm((prev) => ({ ...prev, old_password: event.target.value }))} />
                <label>Mật khẩu mới</label>
                <input style={styles.input} type="password" autoComplete="new-password" required minLength={6} value={passwordForm.new_password}
                  onChange={(event) => setPasswordForm((prev) => ({ ...prev, new_password: event.target.value }))} />
                <label>Xác nhận mật khẩu mới</label>
                <input style={styles.input} type="password" autoComplete="new-password" required minLength={6} value={passwordForm.confirm_password}
                  onChange={(event) => setPasswordForm((prev) => ({ ...prev, confirm_password: event.target.value }))} />
                <p style={{ fontSize: 13, color: '#64748b' }}>Sau khi đổi mật khẩu thành công, bạn sẽ cần đăng nhập lại.</p>
                <button type="submit" style={styles.button} disabled={profileBusy}>
                  {profileBusy ? 'Đang đổi...' : 'Xác nhận đổi mật khẩu'}
                </button>
              </form>
            )}
          </div>
        </div>
      )}

      {/* QUẢN LÝ TIN ĐĂNG CỦA TÔI */}
      {showMyRooms && (
        <div style={styles.overlay} onClick={() => { if (!savingEdit && deletingRoomId === null) setShowMyRooms(false) }}>
          <div style={styles.modal} onClick={(event) => event.stopPropagation()}>
            <button type="button" style={styles.close} onClick={() => setShowMyRooms(false)} aria-label="Đóng">×</button>
            <h2>🏠 Tin đăng của tôi</h2>
            <p>Xem và quản lý tin thuộc tài khoản của bạn, kể cả tin đang chờ duyệt.</p>
            <button type="button" style={{ ...styles.button, margin: '12px 0 20px' }} onClick={taiTinCuaToi} disabled={loadingMyRooms}>
              ↻ Tải lại danh sách
            </button>
            {loadingMyRooms && <p>Đang tải tin đăng...</p>}
            {myRoomsError && <p style={{ color: '#dc2626' }}>{myRoomsError}</p>}
            {!loadingMyRooms && !myRoomsError && myRooms.length === 0 && <p>Bạn chưa đăng tin nào.</p>}
            {myRooms.map((room) => {
              const anh = layAnhPhong(room)[0]
              return (
                <article key={room.id} style={{ display: 'flex', gap: 16, flexWrap: 'wrap', border: '1px solid #e5e7eb', borderRadius: 12, padding: 16, marginBottom: 14 }}>
                  <div style={{ width: 150, height: 115, background: '#f1f5f9', borderRadius: 8, overflow: 'hidden', display: 'grid', placeItems: 'center' }}>
                    {anh ? <img src={mediaUrl(anh)} alt={room.title} style={{ width: '100%', height: '100%', objectFit: 'cover' }} /> : '🏠'}
                  </div>
                  <div style={{ flex: 1, minWidth: 210 }}>
                    <h3 style={{ margin: '0 0 8px' }}>{room.title}</h3>
                    <p style={{ margin: '5px 0' }}>Mã tin: #{room.id} · {nhanTrangThai(room.status)}</p>
                    <p style={{ margin: '5px 0' }}>📍 {room.address}</p>
                    <p style={{ margin: '5px 0' }}><strong>{giaTrieu(room.price)}</strong> · {room.area} m²</p>
                    <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8, marginTop: 12 }}>
                      <a href={duongDanPhong(room.id)} style={styles.button}>Xem chi tiết</a>
                      <button type="button" style={{ ...styles.button, background: '#0f766e' }} onClick={() => moSuaTin(room)}>✎ Chỉnh sửa</button>
                      <button type="button" style={{ ...styles.button, background: '#dc2626' }} disabled={deletingRoomId !== null} onClick={() => xoaTinCuaToi(room)}>
                        {deletingRoomId === room.id ? 'Đang xóa...' : '🗑 Xóa tin'}
                      </button>
                    </div>
                  </div>
                </article>
              )
            })}
          </div>
        </div>
      )}

      {/* FORM CHỈNH SỬA TIN ĐĂNG */}
      {editingRoom && (
        <div style={{ ...styles.overlay, zIndex: 10002 }} onClick={() => { if (!savingEdit) setEditingRoom(null) }}>
          <div style={{ ...styles.modal, maxWidth: 600 }} onClick={(event) => event.stopPropagation()}>
            <button type="button" style={styles.close} disabled={savingEdit} onClick={() => setEditingRoom(null)}>×</button>
            <h2>Chỉnh sửa tin #{editingRoom.id}</h2>
              <p style={{ color: '#b45309' }}>{nguoiDung?.role === 'quan_tri' ? 'Tin của Admin được duyệt tự động sau khi chỉnh sửa.' : 'Sau khi lưu, tin sẽ chuyển về Chờ duyệt để Admin kiểm tra lại.'} Ảnh và video được giữ nguyên.</p>
            <form onSubmit={luuSuaTin}>
              {[
                ['title', 'Tiêu đề phòng trọ', 'text'],
                ['address', 'Địa chỉ', 'text'],
                ['district', 'Quận / Huyện', 'text'],
                ['price', 'Giá thuê (VNĐ/tháng)', 'number'],
                ['area', 'Diện tích (m²)', 'number'],
              ].map(([key, label, type]) => (
                <div key={key}>
                  <label>{label}</label>
                  <input style={styles.input} type={type} min={type === 'number' ? 1 : undefined}
                    step={key === 'area' ? '0.1' : undefined} required
                    value={editForm[key]} onChange={(event) => setEditForm((prev) => ({ ...prev, [key]: event.target.value }))} />
                </div>
              ))}
              <LienHeTinDang form={editForm} setForm={setEditForm} taiKhoan={nguoiDung} />
              <label>📍 Chọn vị trí phòng trọ trên bản đồ</label>
              <BanDoChonViTri
                  address={editForm.address || ""}
                  value={
                    editForm.latitude != null &&
                    editForm.longitude != null &&
                    editForm.latitude !== "" &&
                    editForm.longitude !== ""
                      ? {
                          latitude: Number(editForm.latitude),
                          longitude: Number(editForm.longitude),
                        }
                      : null
                  }
                  onChange={({ latitude, longitude }) =>
                    setEditForm((prev) => ({
                      ...prev,
                      latitude,
                      longitude,
                    }))
                  }
                />
              <label>Mô tả phòng trọ</label>
              <textarea style={styles.input} rows={5} required value={editForm.description}
                onChange={(event) => setEditForm((prev) => ({ ...prev, description: event.target.value }))} />
              <div style={{ display: 'flex', gap: 10, flexWrap: 'wrap' }}>
                <button type="submit" style={styles.button} disabled={savingEdit}>{savingEdit ? 'Đang lưu...' : 'Lưu thay đổi'}</button>
                <button type="button" style={{ ...styles.button, background: '#64748b' }} disabled={savingEdit} onClick={() => setEditingRoom(null)}>Hủy</button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* DANH SÁCH PHÒNG YÊU THÍCH */}
      {showFavorites && (
        <div style={styles.overlay} onClick={() => setShowFavorites(false)}>
          <div style={styles.modal} onClick={(event) => event.stopPropagation()}>
            <button type="button" style={styles.close} onClick={() => setShowFavorites(false)} aria-label="Đóng">×</button>
            <h2>♥ Phòng trọ đã lưu ({daLuu.length})</h2>
            <p>Danh sách được lưu theo tài khoản của bạn trong PostgreSQL.</p>
            <button type="button" style={{ ...styles.button, marginBottom: 18 }} onClick={taiPhongYeuThich} disabled={dangTaiYeuThich}>
              ↻ Tải lại danh sách
            </button>
            {dangTaiYeuThich && <p>Đang tải phòng yêu thích...</p>}
            {loiYeuThich && <p style={{ color: '#dc2626' }}>{loiYeuThich}</p>}
            {!dangTaiYeuThich && !loiYeuThich && phongYeuThich.length === 0 && (
              <p>Bạn chưa lưu phòng trọ nào. Hãy bấm ♡ trên phòng bạn quan tâm.</p>
            )}
            {phongYeuThich.map((phong) => {
              const anh = layAnhPhong(phong)[0]
              return (
                <article key={phong.room_id} style={{ display: 'flex', gap: 15, padding: 14, border: '1px solid #e5e7eb', borderRadius: 12, marginBottom: 12, flexWrap: 'wrap' }}>
                  <div style={{ width: 140, height: 105, borderRadius: 8, overflow: 'hidden', background: '#e2e8f0', display: 'grid', placeItems: 'center' }}>
                    {anh ? <img src={mediaUrl(anh)} alt={phong.title} style={{ width: '100%', height: '100%', objectFit: 'cover' }} /> : '🏠'}
                  </div>
                  <div style={{ flex: 1, minWidth: 170 }}>
                    <h3 style={{ margin: '0 0 8px' }}>{phong.title}</h3>
                    <p style={{ margin: '0 0 8px' }}>📍 {phong.address}</p>
                    <strong style={{ color: '#dc2626' }}>{giaTrieu(phong.price)}</strong>
                    <p style={{ margin: '6px 0' }}>{phong.area} m²</p>
                    <div style={{ display: 'flex', gap: 10, flexWrap: 'wrap', marginTop: 10 }}>
                      <a href={duongDanPhong(phong.room_id)} style={styles.button}>Xem chi tiết</a>
                      <button type="button" disabled={dangXuLyYeuThich.includes(phong.room_id)} onClick={() => toggleLuu(phong.room_id)} style={{ ...styles.button, background: '#64748b' }}>♥ Bỏ lưu</button>
                    </div>
                  </div>
                </article>
              )
            })}
          </div>
        </div>
      )}

      {/* ======================================= */}
      {/* QUẢN TRỊ VIÊN */}
      {/* ======================================= */}
      {showAdmin && (
        <div
          style={styles.overlay}
          onClick={() => setShowAdmin(false)}
        >
          <div
            style={styles.modal}
            onClick={(event) => event.stopPropagation()}
          >
            <button
              style={styles.close}
              onClick={() => setShowAdmin(false)}
            >
              ×
            </button>

            <h2>Quản trị hệ thống</h2>
            <p>Quản trị viên: {nguoiDung?.username}</p>
            <div style={{ display: 'flex', gap: 10, flexWrap: 'wrap', margin: '16px 0' }}>
              <button type="button" style={{ ...styles.button, background: adminTab === 'rooms' ? '#2563eb' : '#64748b' }} onClick={() => setAdminTab('rooms')}>Quản lý tin đăng</button>
              <button type="button" style={{ ...styles.button, background: adminTab === 'users' ? '#2563eb' : '#64748b' }} onClick={() => { setAdminTab('users'); taiNguoiDungAdmin() }}>Quản lý người dùng</button>
              <button type="button" style={{ ...styles.button, background: adminTab === 'support' ? '#2563eb' : '#64748b' }} onClick={() => setAdminTab('support')}>Chat hỗ trợ</button>
            </div>
            {adminTab === 'support' && nguoiDung?.role === 'quan_tri' && (
              <Suspense fallback={<p role="status">Đang mở hộp thư…</p>}><SupportInbox /></Suspense>
            )}
            {adminTab === 'rooms' && (<>

            <div
              style={{
                display: 'flex',
                justifyContent: 'space-between',
                alignItems: 'center',
                flexWrap: 'wrap',
                gap: 10,
                margin: '20px 0',
              }}
            >
              <strong>
                Tin đang chờ duyệt: {danhSachChoDuyet.length}
              </strong>

              <button
                style={styles.button}
                onClick={taiTinChoDuyet}
                disabled={dangTaiTinChoDuyet}
              >
                ↻ Tải lại danh sách
              </button>
            </div>

            {thongBaoAdmin && (
              <p style={{ color: 'green' }}>
                {thongBaoAdmin}
              </p>
            )}

            {loiAdmin && (
              <p style={{ color: 'red' }}>{loiAdmin}</p>
            )}

            {dangTaiTinChoDuyet ? (
              <p>Đang tải danh sách...</p>
            ) : danhSachChoDuyet.length === 0 ? (
              <p>Hiện không có tin đăng đang chờ duyệt.</p>
            ) : (
              danhSachChoDuyet.map((tin) => (
                <article
                  key={tin.id}
                  style={{
                    border: '1px solid #e5e7eb',
                    borderRadius: 10,
                    padding: 16,
                    marginBottom: 16,
                  }}
                >
                  <h3>{tin.title}</h3>
                  <p><strong>Mã tin:</strong> {tin.id}</p>
                  <p><strong>Người đăng:</strong> {tin.user_id}</p>
                  <p><strong>Địa chỉ:</strong> {tin.address}</p>
                  <p><strong>Khu vực:</strong> {tin.district}</p>
                  <p><strong>Giá:</strong> {tien(tin.price)}</p>
                  <p><strong>Diện tích:</strong> {tin.area} m²</p>
                  <p><strong>Mô tả:</strong> {tin.description}</p>

                  {tin.images?.length > 0 && (
                    <div
                      style={{
                        display: 'grid',
                        gridTemplateColumns:
                          'repeat(auto-fill, minmax(130px, 1fr))',
                        gap: 10,
                        margin: '12px 0',
                      }}
                    >
                      {tin.images.map((anh, index) => (
                        <a
                          key={index}
                          href={mediaUrl(anh)}
                          target="_blank"
                          rel="noreferrer"
                        >
                          <img
                            src={mediaUrl(anh)}
                            alt={`Ảnh ${index + 1}`}
                            style={{
                              width: '100%',
                              height: 110,
                              objectFit: 'cover',
                              borderRadius: 8,
                            }}
                          />
                        </a>
                      ))}
                    </div>
                  )}

                  {tin.video && (
                    <video
                      src={mediaUrl(tin.video)}
                      controls
                      style={{
                        width: '100%',
                        maxHeight: 280,
                      }}
                    />
                  )}

                  <div
                    style={{
                      display: 'flex',
                      gap: 10,
                      marginTop: 18,
                    }}
                  >
                    <button
                      style={{
                        ...styles.button,
                        background: '#16a34a',
                      }}
                      onClick={() =>
                        xuLyTinDang(tin.id, 'approve')
                      }
                    >
                      ✓ Duyệt tin
                    </button>

                    <button
                      style={{
                        ...styles.button,
                        background: '#dc2626',
                      }}
                      onClick={() =>
                        xuLyTinDang(tin.id, 'reject')
                      }
                    >
                      ✕ Từ chối
                    </button>
                  </div>
                </article>
              ))
            )}
            </>)}
            {adminTab === 'users' && (
              <div>
                <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 12, flexWrap: 'wrap', margin: '20px 0' }}>
                  <strong>Danh sách người dùng ({adminUsers.length})</strong>
                  <button type="button" style={styles.button} disabled={loadingAdminUsers || processingUserId !== null} onClick={taiNguoiDungAdmin}>↻ Tải lại danh sách</button>
                </div>
                {adminUsersMessage && <p role="status" style={{ color: '#15803d' }}>{adminUsersMessage}</p>}
                {adminUsersError && <p role="alert" style={{ color: '#dc2626' }}>{adminUsersError}</p>}
                {loadingAdminUsers && <p>Đang tải danh sách người dùng...</p>}
                {!loadingAdminUsers && !adminUsersError && adminUsers.length === 0 && <p>Chưa có tài khoản nào.</p>}
                <div style={{ overflowX: 'auto' }}>
                  <table style={{ width: '100%', borderCollapse: 'collapse', minWidth: 690, textAlign: 'left' }}>
                    <thead><tr style={{ background: '#f1f5f9' }}>
                      {['ID', 'Tài khoản', 'Họ tên / Liên hệ', 'Vai trò', 'Số tin', 'Trạng thái', 'Thao tác'].map((name) => <th key={name} style={{ padding: 10, borderBottom: '1px solid #e5e7eb' }}>{name}</th>)}
                    </tr></thead>
                    <tbody>
                      {adminUsers.map((user) => (
                        <tr key={user.id}>
                          <td style={{ padding: 10, borderBottom: '1px solid #e5e7eb' }}>{user.id}</td>
                          <td style={{ padding: 10, borderBottom: '1px solid #e5e7eb' }}>{user.username}</td>
                          <td style={{ padding: 10, borderBottom: '1px solid #e5e7eb' }}>
                            <strong>{user.full_name || 'Chưa cập nhật'}</strong>
                            <div style={{ fontSize: 13, color: '#64748b' }}>{user.email}</div>
                            <div style={{ fontSize: 13, color: '#64748b' }}>{user.phone || ''}</div>
                          </td>
                          <td style={{ padding: 10, borderBottom: '1px solid #e5e7eb' }}>{user.role === 'quan_tri' ? 'Admin' : 'Người dùng'}</td>
                          <td style={{ padding: 10, borderBottom: '1px solid #e5e7eb' }}>{user.so_tin_dang ?? 0}</td>
                          <td style={{ padding: 10, borderBottom: '1px solid #e5e7eb', color: user.is_active === false ? '#dc2626' : '#15803d' }}>
                            {user.is_active === false ? 'Đã khóa' : 'Hoạt động'}
                          </td>
                          <td style={{ padding: 10, borderBottom: '1px solid #e5e7eb' }}>
                            {user.role === 'quan_tri' || user.id === nguoiDung?.id ? (
                              <span style={{ color: '#64748b' }}>Không áp dụng</span>
                            ) : (
                              <button type="button" style={{ ...styles.button, background: user.is_active === false ? '#15803d' : '#dc2626', padding: '8px 12px' }} disabled={processingUserId !== null || loadingAdminUsers} onClick={() => doiTrangThaiTaiKhoan(user)}>
                                {processingUserId === user.id ? 'Đang xử lý...' : user.is_active === false ? 'Mở khóa' : 'Khóa'}
                              </button>
                            )}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            )}
          </div>
        </div>
      )}

      {/* XÁC NHẬN DUYỆT / TỪ CHỐI */}
      {xacNhanTin && (
        <div
          style={{ ...styles.overlay, zIndex: 10001 }}
          onClick={() => {
            if (!dangXuLyTin) setXacNhanTin(null)
          }}
        >
          <div
            style={{
              ...styles.modal,
              maxWidth: 420,
              textAlign: 'center',
            }}
            onClick={(event) => event.stopPropagation()}
          >
            <h2>
              Xác nhận {xacNhanTin.tenHanhDong} tin?
            </h2>

            <p>
              Bạn có chắc muốn {xacNhanTin.tenHanhDong}
              {' '}tin đăng này không?
            </p>

            <div
              style={{
                display: 'flex',
                gap: 12,
                justifyContent: 'center',
                marginTop: 20,
              }}
            >
              <button
                style={{
                  ...styles.button,
                  background: '#64748b',
                }}
                disabled={dangXuLyTin}
                onClick={() => setXacNhanTin(null)}
              >
                Hủy
              </button>

              <button
                style={{
                  ...styles.button,
                  background:
                    xacNhanTin.hanhDong === 'approve'
                      ? '#16a34a'
                      : '#dc2626',
                }}
                disabled={dangXuLyTin}
                onClick={xacNhanXuLyTin}
              >
                {dangXuLyTin ? 'Đang xử lý...' : 'Xác nhận'}
              </button>
            </div>
          </div>
        </div>
      )}

      {/* ======================================= */}
      {/* FORM ĐĂNG TIN */}
      {/* ======================================= */}
      {showPost && (
        <div
          style={styles.overlay}
          onClick={() => setShowPost(false)}
        >
          <div
            style={{
              ...styles.modal,
              maxWidth: 600,
            }}
            onClick={(event) => event.stopPropagation()}
          >
            <button
              style={styles.close}
              onClick={() => setShowPost(false)}
            >
              ×
            </button>

            <h2>Đăng tin phòng trọ</h2>
            <p>Điền thông tin phòng trọ của bạn</p>

            <form onSubmit={xuLyDangTin}>
              {[
                ['title', 'Tiêu đề phòng trọ', 'text'],
                ['address', 'Địa chỉ', 'text'],
                ['district', 'Quận / Huyện', 'text'],
                ['price', 'Giá thuê (VNĐ/tháng)', 'number'],
                ['area', 'Diện tích (m²)', 'number'],
              ].map(([key, label, type]) => (
                <div key={key}>
                  <label>{label}</label>

                  <input
                    style={styles.input}
                    type={type}
                    min={type === 'number' ? 1 : undefined}
                    step={key === 'area' ? '0.1' : undefined}
                    value={formDangTin[key]}
                    onChange={(event) =>
                      setFormDangTin((prev) => ({
                        ...prev,
                        [key]: event.target.value,
                      }))
                    }
                    required
                  />
                </div>
              ))}

              <LienHeTinDang form={formDangTin} setForm={setFormDangTin} taiKhoan={nguoiDung} />
              <label>📍 Chọn vị trí phòng trọ trên bản đồ</label>
              <BanDoChonViTri
                  address={formDangTin.address}//GEOCODING – CHUYỂN ĐỊA CHỈ THÀNH TỌA ĐỘ
                  value={
                    formDangTin.latitude != null &&
                    formDangTin.longitude != null &&
                    formDangTin.latitude !== '' &&
                    formDangTin.longitude !== ''
                      ? {
                          latitude: Number(formDangTin.latitude),
                          longitude: Number(formDangTin.longitude),
                        }
                      : null
                  }
                  //GEOCODING – CHUYỂN ĐỊA CHỈ THÀNH TỌA ĐỘ
                  //Show code 1: Tích hợp chức năng chọn vị trí
                  onChange={({ latitude, longitude }) =>
                    setFormDangTin((prev) => ({
                      ...prev,
                      latitude,
                      longitude,
                    }))
                  }
                  // onChange: chạy khi tọa độ được chọn hoặc thay đổi.
                  // ({ latitude, longitude }): lấy vĩ độ và kinh độ từ dữ liệu gửi lên.
                  // setFormDangTin((prev) => ...): cập nhật form dựa trên trạng thái trước đó.
                  // ...prev: giữ nguyên các thông tin khác trong form.
                  // latitude, longitude: cập nhật tọa độ mới vào form.
                  // });: kết thúc object trạng thái và lệnh cập nhật.
                />
              <label>Mô tả phòng trọ</label>
              <textarea
                style={styles.input}
                rows={4}
                value={formDangTin.description}
                onChange={(event) =>
                  setFormDangTin((prev) => ({
                    ...prev,
                    description: event.target.value,
                  }))
                }
                required
              />

              <label>Ảnh phòng trọ (tối đa 6 ảnh)</label>
              <input
                style={styles.input}
                type="file"
                accept="image/jpeg,image/png,image/webp"
                multiple
                onChange={xuLyChonAnh}
              />

              <p>Đã chọn {anhDaChon.length}/6 ảnh.</p>

              {anhXemTruoc.length > 0 && (
                <div
                  style={{
                    display: 'grid',
                    gridTemplateColumns: 'repeat(3, 1fr)',
                    gap: 10,
                    marginBottom: 15,
                  }}
                >
                  {anhXemTruoc.map((url, index) => (
                    <div
                      key={url}
                      style={{ position: 'relative' }}
                    >
                      <img
                        src={url}
                        alt={`Ảnh ${index + 1}`}
                        style={{
                          width: '100%',
                          height: 100,
                          objectFit: 'cover',
                          borderRadius: 8,
                        }}
                      />

                      <button
                        type="button"
                        onClick={() => xoaAnh(index)}
                        style={{
                          position: 'absolute',
                          top: 3,
                          right: 3,
                          background: '#dc2626',
                          color: 'white',
                          border: 0,
                          borderRadius: '50%',
                          width: 26,
                          height: 26,
                          cursor: 'pointer',
                        }}
                      >
                        ×
                      </button>
                    </div>
                  ))}
                </div>
              )}

              <label>Video phòng trọ (tối đa 1 video)</label>
              <input
                style={styles.input}
                type="file"
                accept="video/mp4,video/webm"
                onChange={xuLyChonVideo}
              />

              {videoXemTruoc && (
                <div style={{ marginBottom: 15 }}>
                  <video
                    src={videoXemTruoc}
                    controls
                    style={{
                      width: '100%',
                      maxHeight: 230,
                    }}
                  />

                  <button
                    type="button"
                    onClick={() => setVideoDaChon(null)}
                  >
                    Xóa video
                  </button>
                </div>
              )}

              <p style={{ color: '#64748b', fontSize: 14 }}>
                {nguoiDung?.role === 'quan_tri'
                  ? 'Tin của Admin được duyệt tự động.'
                  : 'Tin sẽ chờ quản trị viên duyệt trước khi hiển thị.'}
              </p>

              <button
                type="submit"
                style={{
                  ...styles.button,
                  width: '100%',
                }}
                disabled={dangXuLy}
              >
                {dangXuLy
                  ? 'Đang gửi tin...'
                  : 'Gửi tin đăng'}
              </button>
            </form>
          </div>
        </div>
      )}

      {/* ======================================= */}
      {/* ĐĂNG NHẬP / ĐĂNG KÝ */}
      {/* ======================================= */}
      {showLogin && (
        <div
          style={styles.overlay}
          onClick={dongFormDangNhap}
        >
          <div
            style={{
              ...styles.modal,
              maxWidth: 450,
            }}
            onClick={(event) => event.stopPropagation()}
          >
            <button
              style={styles.close}
              onClick={dongFormDangNhap}
            >
              ×
            </button>

            <h2>
              {loaiForm === 'login'
                ? 'Đăng nhập'
                : 'Tạo tài khoản'}
            </h2>

            <p>Chào mừng bạn đến với Tronhanh123</p>

            <div
              style={{
                display: 'flex',
                gap: 10,
                margin: '18px 0',
              }}
            >
              <button
                type="button"
                style={{
                  ...styles.button,
                  background:
                    loaiForm === 'login'
                      ? '#2563eb'
                      : '#64748b',
                }}
                onClick={() => {
                  setLoaiForm('login')
                  setThongBao('')
                }}
              >
                Đăng nhập
              </button>

              <button
                type="button"
                style={{
                  ...styles.button,
                  background:
                    loaiForm === 'register'
                      ? '#2563eb'
                      : '#64748b',
                }}
                onClick={() => {
                  setLoaiForm('register')
                  setThongBao('')
                }}
              >
                Đăng ký
              </button>
            </div>

            {loaiForm === 'login' ? (
              <form onSubmit={xuLyDangNhap}>
                <label htmlFor="login-username">Tên đăng nhập hoặc email</label>
                <input
                  id="login-username"
                  autoComplete="username"
                  style={styles.input}
                  value={usernameEmail}
                  onChange={(event) =>
                    setUsernameEmail(event.target.value)
                  }
                  required
                />

                <label htmlFor="login-password">Mật khẩu</label>
                <input
                  id="login-password"
                  autoComplete="current-password"
                  style={styles.input}
                  type="password"
                  value={password}
                  onChange={(event) =>
                    setPassword(event.target.value)
                  }
                  required
                />

                {thongBao && (
                  <p style={{ color: '#dc2626' }}>
                    {thongBao}
                  </p>
                )}

                <button
                  type="submit"
                  style={{
                    ...styles.button,
                    width: '100%',
                  }}
                  disabled={dangXuLy}
                >
                  {dangXuLy
                    ? 'Đang đăng nhập...'
                    : 'Đăng nhập'}
                </button>
              </form>
            ) : (
              <form onSubmit={xuLyDangKy}>
                {[
                  ['Họ và tên', fullName, setFullName, 'text'],
                  ['Tên đăng nhập', username, setUsername, 'text'],
                  ['Email', email, setEmail, 'email'],
                  ['Số điện thoại', phone, setPhone, 'tel'],
                  [
                    'Mật khẩu',
                    registerPassword,
                    setRegisterPassword,
                    'password',
                  ],
                ].map(([label, value, setter, type]) => (
                  <div key={label}>
                    <label>{label}</label>

                    <input
                      style={styles.input}
                      type={type}
                      value={value}
                      minLength={
                        type === 'password' ? 6 : undefined
                      }
                      onChange={(event) =>
                        setter(event.target.value)
                      }
                      required
                    />
                  </div>
                ))}

                {thongBao && (
                  <p style={{ color: '#dc2626' }}>
                    {thongBao}
                  </p>
                )}

                <button
                  type="submit"
                  style={{
                    ...styles.button,
                    width: '100%',
                  }}
                  disabled={dangXuLy}
                >
                  {dangXuLy
                    ? 'Đang đăng ký...'
                    : 'Tạo tài khoản'}
                </button>
              </form>
            )}
          </div>
        </div>
      )}

      {(!nguoiDung || ['nguoi_thue', 'chu_tro', 'quan_tri'].includes(nguoiDung.role)) && (
        <Suspense fallback={null}>
          <SupportChat key={nguoiDung?.id ?? 'guest'} openChannel={nguoiDung ? openChat : null}
            signedIn={Boolean(nguoiDung)} isAdmin={nguoiDung?.role === 'quan_tri'}
            onOpen={moChatHoTro} onClose={() => setOpenChat(null)} />
        </Suspense>
      )}

      {/* THÔNG BÁO CỦA ỨNG DỤNG */}
      {appNotice && (
        <div role="alert" style={{ position: 'fixed', top: 22, right: 22, zIndex: 20010,
          width: 'min(400px, calc(100vw - 44px))', background: '#fff', color: '#1e293b',
          borderLeft: `5px solid ${appNotice.type === 'error' ? '#dc2626' : '#2563eb'}`,
          boxShadow: '0 12px 35px rgba(0,0,0,.22)', borderRadius: 12,
          padding: '17px 45px 17px 18px', boxSizing: 'border-box' }}>
          <strong style={{ display: 'block', marginBottom: 6 }}>Thông báo Tronhanh123</strong>
          <div style={{ overflowWrap: 'anywhere' }}>{appNotice.message}</div>
          <button type="button" aria-label="Đóng thông báo" onClick={() => setAppNotice(null)}
            style={{ position: 'absolute', top: 8, right: 10, border: 0,
              background: 'transparent', cursor: 'pointer', fontSize: 24 }}>×</button>
        </div>
      )}

      {/* HỘP THOẠI XÁC NHẬN CỦA ỨNG DỤNG */}
      {appConfirm !== null && (
        <div style={{ ...styles.overlay, zIndex: 20020 }} onClick={() => traLoiXacNhan(false)}>
          <div role="dialog" aria-modal="true" aria-labelledby="app-confirm-title"
            style={{ ...styles.modal, maxWidth: 440 }} onClick={(event) => event.stopPropagation()}>
            <h2 id="app-confirm-title" style={{ marginTop: 0 }}>Xác nhận thao tác</h2>
            <p style={{ lineHeight: 1.6, margin: '18px 0 25px' }}>{appConfirm}</p>
            <div style={{ display: 'flex', justifyContent: 'flex-end', gap: 12 }}>
              <button type="button" style={{ ...styles.button, background: '#64748b' }}
                onClick={() => traLoiXacNhan(false)}>Hủy</button>
              <button type="button" style={styles.button}
                onClick={() => traLoiXacNhan(true)}>Xác nhận</button>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}

export default function App() {
  if (/^\/du-lieu-thue\/?$/.test(window.location.pathname)) {
    return <Suspense fallback={<p role="status">Đang mở Trung tâm phân tích…</p>}><DashboardAI /></Suspense>
  }
  return window.location.pathname === '/gis-analysis' ? <GISAnalysis /> : <TrangTimPhong />
}

