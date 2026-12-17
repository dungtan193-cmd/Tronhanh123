import { useEffect, useState } from 'react'
import { Waterfall } from '../CanhBaoGiaAI'

const HOUSING_API = 'http://localhost:8000/api/housing-ai-v2'
const money = value => `${Number(value || 0).toLocaleString('vi-VN', { maximumFractionDigits: 0 })} đ`
const number = value => typeof value === 'number'
  ? value.toLocaleString('vi-VN', { maximumFractionDigits: 2 })
  : value == null ? '—' : String(value)

const labels = {
  area: 'Diện tích', area_m2: 'Diện tích', city: 'Thành phố', district: 'Quận/huyện',
  kind: 'Loại phòng', center_km: 'Khoảng cách đến trung tâm', university_km: 'Cách trường đại học gần nhất',
  hospital_km: 'Cách bệnh viện gần nhất', furnished: 'Có nội thất',
  air_conditioned: 'Có điều hòa', private_bathroom: 'Có vệ sinh riêng', parking: 'Có chỗ để xe',
  year: 'Năm tham chiếu', month: 'Tháng tham chiếu', floors: 'Số tầng', bedrooms: 'Số phòng ngủ',
  length: 'Chiều dài', width: 'Chiều rộng', latitude: 'Vĩ độ', longitude: 'Kinh độ',
  center_distance_m: 'Khoảng cách đến trung tâm', nearest_university_m: 'Cách trường đại học gần nhất',
  nearest_hospital_m: 'Cách bệnh viện gần nhất', nearest_metro_m: 'Cách ga metro gần nhất',
  nearest_flood_m: 'Cách điểm ngập gần nhất', universities_1km: 'Trường đại học trong 1 km',
  schools_1km: 'Trường học trong 1 km', hospitals_1km: 'Bệnh viện trong 1 km',
  bus_stops_1km: 'Điểm dừng xe buýt trong 1 km', parks_1km: 'Công viên trong 1 km',
  metro_stations_1km: 'Ga metro trong 1 km', flood_points_1km: 'Điểm ngập trong 1 km',
  total_pois_1km: 'Tổng tiện ích trong 1 km', ward: 'Phường/xã', house_type: 'Loại hình nhà ở',
  legal_status: 'Tình trạng pháp lý', street: 'Đường'
}
const amenityFeatures = new Set(['furnished', 'air_conditioned', 'private_bathroom', 'parking'])

function showValue(feature, value) {
  if (value == null) return 'Chưa đủ dữ liệu'
  if (typeof value === 'boolean') return value ? 'Có' : 'Không'
  if (amenityFeatures.has(feature) && (value === 0 || value === 1)) return value ? 'Có' : 'Không'
  if (['area', 'area_m2'].includes(feature) && typeof value === 'number') return `${number(value)} m²`
  if (['center_km', 'university_km', 'hospital_km'].includes(feature) && typeof value === 'number') return `${number(value)} km`
  if ((feature.endsWith('_m') || ['length', 'width'].includes(feature)) && typeof value === 'number') return `${number(value)} m`
  if (feature === 'city') return ({ hn: 'Hà Nội', hcm: 'TP. Hồ Chí Minh', dn: 'Đà Nẵng' })[value] || value
  if (feature === 'kind') return ({ room: 'Phòng trọ', apartment: 'Căn hộ', house: 'Nhà nguyên căn', other: 'Loại hình khác' })[value] || value
  return number(value)
}

async function readResponse(response) {
  const result = await response.json().catch(() => ({}))
  if (!response.ok) throw new Error(result.detail || `Máy chủ trả về mã ${response.status}.`)
  return result
}

function FeatureTable({ rows }) {
  return <div className="price-explanation-table-wrap"><table className="price-explanation-table">
    <thead><tr><th>Yếu tố</th><th>Giá trị của phòng</th><th>Ảnh hưởng đến giá dự báo</th><th>Tỷ trọng</th></tr></thead>
    <tbody>{rows.map(row => <tr key={row.feature}>
      <td>{labels[row.feature] || row.feature}</td>
      <td>{showValue(row.feature, row.feature_value)}</td>
      <td className={row.shap_vnd >= 0 ? 'price-effect-up' : 'price-effect-down'}>{row.shap_vnd > 0 ? '+' : ''}{money(row.shap_vnd)}</td>
      <td>{number(row.contribution_percent)}%</td>
    </tr>)}</tbody>
  </table></div>
}

function chartLabels(rows) {
  return rows.map(row => ({ ...row, feature: labels[row.feature] || row.feature }))
}

function HousingExplanation({ room }) {
  const [rows, setRows] = useState(null)
  const [error, setError] = useState('')
  useEffect(() => {
    const controller = new AbortController()
    fetch(`${HOUSING_API}/shap/stacking/local/${room.id}`, {
      credentials: 'include', cache: 'no-store', signal: controller.signal
    }).then(readResponse).then(result => {
      if (!controller.signal.aborted) setRows(result)
    }).catch(reason => {
      if (!controller.signal.aborted) setError(reason.message || 'Không tải được phần giải thích giá.')
    })
    return () => controller.abort()
  }, [room.id])

  if (error) return <p className="price-explanation-error" role="alert">Chưa thể phân tích phòng này: {error}</p>
  if (!rows) return <p role="status">Đang phân tích các yếu tố tạo nên giá…</p>
  if (!rows.length) return <p>Chưa có dữ liệu để giải thích giá phòng này.</p>
  return <>
    <p className="price-explanation-source">Mô hình nhà ở Hà Nội · bộ dữ liệu 1.000 mẫu. Giá thuê được quy đổi từ giá bán trong dữ liệu.</p>
    <p>Giá tin đang xem: <strong>{money(room.price)}/tháng</strong> · Giá mô hình dự báo: <strong>{money(rows[0].prediction)}/tháng</strong></p>
    <FeatureTable rows={[...rows].sort((a, b) => Math.abs(b.shap_vnd) - Math.abs(a.shap_vnd))} />
    <h3>Biểu đồ các yếu tố làm thay đổi giá</h3>
    <Waterfall rows={chartLabels(rows)} />
    <p className="price-explanation-note">Đây là kết quả mô hình tham khảo, không phải giá thuê đã được xác minh.</p>
  </>
}

function RentalExplanation({ room, api }) {
  const [result, setResult] = useState(null)
  const [error, setError] = useState('')
  useEffect(() => {
    const controller = new AbortController()
    const collection = room.historic_rental ? 'listings' : 'rooms'
    const url = `${api}/api/rental-study/${collection}/${encodeURIComponent(room.id)}/explanation`
    fetch(url, {
      credentials: 'include',
      cache: 'no-store', signal: controller.signal
    }).then(readResponse).then(data => {
      if (!controller.signal.aborted) setResult(data)
    }).catch(reason => {
      if (!controller.signal.aborted) setError(reason.message || 'Không tải được phần giải thích giá.')
    })
    return () => controller.abort()
  }, [api, room.id, room.historic_rental])

  if (error) return <p className="price-explanation-error" role="alert">Chưa thể phân tích phòng này: {error}</p>
  if (!result) return <p role="status">Đang phân tích mức giá của phòng…</p>
  const explanation = result.explanation
  if (!explanation?.features?.length) return <p>Chưa có đủ dữ liệu để giải thích giá phòng này.</p>

  const base = Math.exp(explanation.base_log_unit) * 1000 * room.area
  const estimate = Number(result.monthly_price)
  let current = base
  const rows = explanation.features.map(item => {
    const next = current * Math.exp(item.log_contribution)
    const contribution = next - current
    current = next
    return {
      feature: item.feature, feature_value: item.feature_value, shap_vnd: contribution,
      contribution_percent: estimate ? contribution / estimate * 100 : 0,
      base_value: base, prediction: estimate, clipping_adjustment: 0
    }
  })
  if (rows.length) rows[0].clipping_adjustment = estimate - current
  const place = { street: 'đường', ward: 'phường/xã' }[result.location_level]
  return <>
    <p className="price-explanation-source">Mô hình giá thuê từ bộ dữ liệu lịch sử 5.000 tin tại Hà Nội, TP. Hồ Chí Minh và Đà Nẵng.</p>
    <p>Giá tin đang xem: <strong>{money(room.price)}/tháng</strong> · Giá mô hình dự báo: <strong>{money(estimate)}/tháng</strong></p>
    {result.anomaly?.flagged && !room.historic_rental && <div className="price-explanation-anomaly" role="status">
      <strong>Lưu ý: giá tin này khác biệt so với dữ liệu tham khảo.</strong>
      <span>Isolation Forest phát hiện tổ hợp đơn giá, diện tích và khu vực ít gặp trong dữ liệu lịch sử. Đây không phải kết luận tin sai; hãy kiểm tra lại giá và thông tin phòng.</span>
    </div>}
    <p>{place
      ? `Khoảng cách và số tiện ích được tính từ điểm đại diện của ${place} trên bản đồ. Dữ liệu lấy từ OpenStreetMap; khoảng cách tính theo đường chim bay, các tiện ích được đếm trong bán kính 1 km.`
      : 'Vị trí chỉ xác định đến quận/huyện. Chưa đủ dữ liệu để đo các tiện ích quanh phòng.'}
      {!room.historic_rental && ' Tiện nghi trong phòng được nhận diện từ nội dung tin.'}</p>
    {rows.some(row => row.feature_value == null) && <p className="price-explanation-note">Với yếu tố thiếu dữ liệu, mô hình dùng giá trị trung vị trong tập huấn luyện để dự báo.</p>}
    <FeatureTable rows={[...rows].sort((a, b) => Math.abs(b.shap_vnd) - Math.abs(a.shap_vnd))} />
    <h3>Biểu đồ các yếu tố làm thay đổi giá</h3>
    <Waterfall rows={chartLabels(rows)} />
    <p className="price-explanation-note">Các cột thể hiện mức tăng hoặc giảm do từng yếu tố trong mô hình; kết quả chỉ để tham khảo, không xác nhận giá thuê thực tế.</p>
  </>
}

export default function PriceExplanation({ room, api }) {
  const [open, setOpen] = useState(false)
  const housingSample = Boolean(room.is_reference && !room.historic_rental)
  return <details className="room-price-explanation" onToggle={event => setOpen(event.currentTarget.open)}>
    <summary>Vì sao có giá này?</summary>
    {open && <div className="price-explanation-content">
      {housingSample ? <HousingExplanation room={room} /> : <RentalExplanation room={room} api={api} />}
    </div>}
  </details>
}
