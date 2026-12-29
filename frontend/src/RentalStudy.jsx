import { useEffect, useMemo, useRef, useState } from 'react'
import L from 'leaflet'
import { Bar, BarChart, CartesianGrid, Cell, ComposedChart, Legend, Line, ReferenceLine, ResponsiveContainer, Scatter, ScatterChart, Tooltip, Treemap, XAxis, YAxis } from 'recharts'
import { CircleMarker, MapContainer, Popup, Rectangle, TileLayer, useMap } from 'react-leaflet'
import 'leaflet/dist/leaflet.css'
import './HousingDashboard.css'

const API = 'http://localhost:8000/api/rental-study'
const UNIT = 'nghìn đ/m²/tháng'
const TABS = { overview: 'Tổng quan', districts: 'Theo quận/huyện', models: 'Định giá bằng AI', market: 'Phân tích thị trường', anomalies: 'Phòng giá bất thường', gis: 'Bản đồ', listings: 'Danh sách tin' }
const REQUIRED_PRICE_MODELS = new Set(['XGBoost', 'LightGBM', 'CatBoost', 'Stacking'])
const MODEL_NAMES = {
  XGBoost: 'XGBoost · cây tăng cường',
  LightGBM: 'LightGBM · cây tăng cường nhanh',
  CatBoost: 'CatBoost · cây tăng cường cho dữ liệu phân loại',
  Stacking: 'Mô hình kết hợp (Stacking)',
  GWR: 'Hồi quy có trọng số địa lý (GWR)',
}
const LOCATION = { street: 'Cấp đường', ward: 'Cấp phường/xã', district: 'Cấp quận/huyện', unmatched: 'Chưa định vị' }
const AMENITIES = { furnished: 'Nội thất', air_conditioned: 'Điều hòa', private_bathroom: 'Vệ sinh riêng', parking: 'Chỗ để xe' }
const CITY_NAMES = { hn: 'Hà Nội', hcm: 'TP.HCM', dn: 'Đà Nẵng' }
const LABELS = { year: 'Năm đăng', month: 'Tháng đăng', area_m2: 'Diện tích', city: 'Thành phố', district: 'Quận/huyện', kind: 'Loại hình', unit_price: 'Đơn giá thuê', price_vnd: 'Giá thuê tháng', log_area: 'Log diện tích', year_centered: 'Năm đăng (đã trừ mốc)', center_km: 'Khoảng cách đến trung tâm', university_km: 'Khoảng cách đến đại học', universities_1km: 'Số cơ sở đại học trong 1 km', hospital_km: 'Khoảng cách đến bệnh viện gần nhất', schools_1km: 'Trường học trong 1 km', bus_stops_1km: 'Điểm dừng xe buýt trong 1 km', parks_1km: 'Công viên trong 1 km', ...AMENITIES }
const GREEN = '#127252'
const BLUE = '#2869a5'
const CLUSTER = ['#0b745d', '#a25031', '#3559af', '#8346a1', '#9b6b12', '#48606a']
const number = new Intl.NumberFormat('vi-VN', { maximumFractionDigits: 2 })
const money = new Intl.NumberFormat('vi-VN', { maximumFractionDigits: 0 })
const fmt = value => Number.isFinite(value) ? number.format(value) : '—'
const pValue = value => !Number.isFinite(value) ? '—' : value < 0.001 ? '< 0,001' : value.toLocaleString('vi-VN', { maximumFractionDigits: 3 })
function label(key) {
  if (key === 'Intercept') return 'Mức cơ sở của nhóm tham chiếu'
  const category = key.match(/^C\((kind|city)\)\[T\.(.+)\]$/)
  if (category?.[1] === 'kind') return `Loại hình: ${({ apartment: 'căn hộ', house: 'nhà nguyên căn', other: 'loại hình khác', room: 'phòng trọ' })[category[2]] || category[2]} (so với nhóm mốc)`
  if (category?.[1] === 'city') return `Thành phố: ${CITY_NAMES[category[2]] || category[2]} (so với Đà Nẵng)`
  return LABELS[key] || key
}
function associationLabel(item, kinds) {
  const [family, value] = item.split('=')
  if (family === 'Đơn giá') return value === 'cao' ? 'Đơn giá cao' : 'Đơn giá thấp'
  if (family === 'Diện tích') {
    const ranges = { '<20': 'dưới 20 m²', '20–35': '20–35 m²', '35–60': '35–60 m²', '>60': 'trên 60 m²' }
    return `Diện tích ${ranges[value] || value}`
  }
  if (family === 'Đại học') {
    const ranges = { '<1': 'dưới 1 km', '1–3': '1–3 km', '>3': 'trên 3 km', 'chưa định vị': 'chưa định vị được' }
    return `Khoảng cách tới đại học ${ranges[value] || value}`
  }
  if (family === 'Loại') return `Loại hình: ${kinds[value] || value}`
  if (family === 'Tiện ích') return `Có ${AMENITIES[value] || value.toLocaleLowerCase('vi')}`
  return `${family}: ${value}`
}
const median = values => quantile(values, 0.5)

function quantile(values, q) {
  if (!values.length) return null
  const ordered = [...values].sort((a, b) => a - b)
  const i = (ordered.length - 1) * q
  const floor = Math.floor(i)
  return ordered[floor] + (ordered[Math.ceil(i)] - ordered[floor]) * (i - floor)
}

function groupBy(rows, field) {
  const groups = new Map()
  for (const row of rows) {
    if (!groups.has(row[field])) groups.set(row[field], [])
    groups.get(row[field]).push(row)
  }
  return [...groups.entries()]
}

async function get(path, options) {
  const res = await fetch(API + path, options)
  if (!res.ok) {
    const error = await res.json().catch(() => ({}))
    throw new Error(typeof error.detail === 'string' ? error.detail : 'Chưa tải được dữ liệu. Hãy thử lại.')
  }
  return res.json()
}

function Table({ headers, rows }) {
  if (!rows.length) return <p className="rs-note">Chưa có đủ dữ liệu để hiển thị bảng này.</p>
  return <div className="rs-table-wrap"><table className="rs-table">
    <thead><tr>{headers.map(h => <th scope="col" key={h}>{h}</th>)}</tr></thead>
    <tbody>{rows.map((row, i) => <tr key={i}>{row.map((cell, j) => <td key={j}>{cell}</td>)}</tr>)}</tbody>
  </table></div>
}

function Panel({ title, note, children, wide = false }) {
  return <section className={'rs-panel' + (wide ? ' rs-wide' : '')}>
    <h2>{title}</h2>{note && <p className="rs-note">{note}</p>}{children}
  </section>
}

function LegendKey({ items }) {
  return <div className="rs-legend" aria-label="Chú giải">
    {items.map(item => <span className="rs-legend-item" key={item.label}>
      <i className={'rs-legend-mark rs-legend-' + (item.shape || 'box')} style={{ backgroundColor: item.shape === 'line' ? 'transparent' : item.color, borderColor: item.color }} aria-hidden="true" />
      {item.label}
    </span>)}
  </div>
}

function histogram(rows, field, log) {
  const values = rows.map(r => log ? Math.log10(r[field]) : r[field]).filter(Number.isFinite)
  if (!values.length) return []
  const low = Math.min(...values)
  const high = Math.max(...values)
  const width = high === low ? 1 : (high - low) / 12
  const bins = Array.from({ length: 12 }, (_, i) => ({ name: fmt(low + i * width), n: 0 }))
  values.forEach(v => { bins[Math.min(11, Math.floor((v - low) / width))].n += 1 })
  return bins
}

function PriceTree({ x, y, width, height, depth, name, value, fill }) {
  if (depth !== 1 || !width || !height) return null
  return <g>
    <rect x={x} y={y} width={width} height={height} fill={fill} stroke="white" strokeWidth={1} />
    <title>{name} · {fmt(value)} tin</title>
    {width >= 88 && height >= 30 && <text x={x + 7} y={y + 18} fill="#102f24" fontSize={11}>{name}</text>}
  </g>
}

function Matrix({ rows }) {
  const variables = ['unit_price', 'area_m2', 'center_km', 'university_km', 'universities_1km']
  const names = ['Đơn giá', 'Diện tích', 'Tới trung tâm', 'Tới đại học', 'Đại học/1 km']
  function correlation(a, b) {
    const pairs = rows.filter(r => Number.isFinite(r[a]) && Number.isFinite(r[b]))
    if (pairs.length < 3) return null
    const x = pairs.reduce((s, r) => s + r[a], 0) / pairs.length
    const y = pairs.reduce((s, r) => s + r[b], 0) / pairs.length
    let dx = 0; let dy = 0; let xy = 0
    for (const row of pairs) {
      dx += (row[a] - x) ** 2
      dy += (row[b] - y) ** 2
      xy += (row[a] - x) * (row[b] - y)
    }
    return dx && dy ? xy / Math.sqrt(dx * dy) : null
  }
  return <>
    <Table headers={['Chỉ tiêu', ...names]} rows={variables.map((a, i) => [names[i], ...variables.map(b => {
      const r = correlation(a, b)
      return <span className="rs-matrix-value" style={{ background: r < 0 ? 'rgba(182,80,49,' + Math.abs(r) * 0.35 + ')' : 'rgba(20,115,82,' + Math.abs(r) * 0.35 + ')' }}>{fmt(r)}</span>
    })])} />
    <LegendKey items={[
      { color: '#b65231', label: 'Âm: hai yếu tố biến động ngược chiều' },
      { color: '#ffffff', label: 'Gần 0: liên hệ tuyến tính yếu' },
      { color: '#147352', label: 'Dương: hai yếu tố biến động cùng chiều' },
    ]} />
    <p className="rs-note">Màu càng đậm thì hệ số tương quan càng mạnh; hệ số nằm trong khoảng −1 đến +1. Tương quan không chứng minh quan hệ nhân quả.</p>
  </>
}

function Overview({ rows, city, meta }) {
  const rents = rows.map(row => row.price_vnd).filter(Number.isFinite)
  const areas = rows.map(row => row.area_m2).filter(Number.isFinite)
  const medianRent = median(rents)
  const districtCount = new Set(rows.map(row => row.district)).size
  const averageArea = areas.length ? areas.reduce((sum, value) => sum + value, 0) / areas.length : null
  const averageRent = rents.length ? rents.reduce((sum, value) => sum + value, 0) / rents.length : null

  return <div className="housing-overview">
    <section className="housing-median" aria-labelledby="housing-median-title">
      <h2 id="housing-median-title">Giá thuê trung vị</h2>
      <p className="housing-median-value">{money.format(medianRent || 0)} <span>đ/tháng</span></p>
      <p>Mức giá giữa của {fmt(rows.length)} tin đang khớp bộ lọc tại {city.label}.</p>
    </section>
    <section className="housing-panel" aria-labelledby="housing-dataset-title">
      <h2 id="housing-dataset-title">Quy mô dữ liệu đang xem</h2>
      <dl className="housing-dataset-stats">
        <div><dt>Tin tại thành phố</dt><dd>{fmt(city.n)}</dd></div>
        <div><dt>Quận/huyện</dt><dd>{fmt(districtCount)}</dd></div>
        <div><dt>Diện tích trung bình</dt><dd>{fmt(averageArea)} <span>m²</span></dd></div>
      </dl>
    </section>
    <section className="housing-panel" aria-labelledby="housing-range-title">
      <h2 id="housing-range-title">Khoảng giá thuê trong bộ lọc</h2>
      <p className="housing-panel-caption">Đơn vị đồng/tháng</p>
      <dl className="housing-price-list">
        <div><dt>Thấp nhất</dt><dd>{money.format(rents.length ? Math.min(...rents) : 0)}</dd></div>
        <div><dt>Trung bình</dt><dd>{money.format(averageRent || 0)}</dd></div>
        <div><dt>Trung vị</dt><dd>{money.format(medianRent || 0)}</dd></div>
        <div><dt>Cao nhất</dt><dd>{money.format(rents.length ? Math.max(...rents) : 0)}</dd></div>
      </dl>
    </section>
    <section className="housing-panel housing-method" aria-labelledby="housing-method-title">
      <h2 id="housing-method-title">Dữ liệu được hiểu như thế nào?</h2>
      <p>Đây là tin cho thuê lịch sử từ Vietnam House Rent Dataset, ghi nhận trong giai đoạn {meta.period[0]}–{meta.period[1]}.</p>
      <p className="housing-method-example">Giá trong biểu đồ là giá thuê được ghi trong bộ dữ liệu, không phải giá chào thuê hiện tại.</p>
      <p>Tổng cộng có {fmt(meta.total)} tin ở Hà Nội, TP.HCM và Đà Nẵng. Dùng các nút thành phố phía trên để chuyển phạm vi phân tích.</p>
    </section>
  </div>
}

function Districts({ rows }) {
  const groups = groupBy(rows, 'district').map(([district, listings]) => ({
    district,
    count: listings.length,
    share: rows.length ? listings.length / rows.length * 100 : 0,
    medianRent: median(listings.map(row => row.price_vnd)),
    medianUnit: median(listings.map(row => row.unit_price)),
  })).sort((a, b) => b.count - a.count)
  const maxCount = Math.max(1, ...groups.map(group => group.count))

  return <div className="housing-districts">
    <section className="housing-panel">
      <h2>Tin cho thuê theo quận/huyện</h2>
      <p className="housing-panel-caption">Thanh dài thể hiện số tin; tỷ lệ tính trên các tin đang khớp bộ lọc.</p>
      <div className="housing-district-list">{groups.map(group => <div className="housing-district-row" key={group.district}>
        <span>{group.district}</span>
        <span className="housing-district-track"><i style={{ width: `${group.count * 100 / maxCount}%` }} /></span>
        <strong>{fmt(group.count)}</strong>
      </div>)}</div>
      <LegendKey items={[{ color: '#2869a5', label: 'Số tin trong khu vực' }]} />
    </section>
    <section className="housing-panel">
      <h2>So sánh mức giá giữa các khu vực</h2>
      <Table headers={['Quận/huyện', 'Số tin', 'Tỷ trọng', 'Giá thuê trung vị', 'Đơn giá trung vị']} rows={groups.map(group => [
        group.district, fmt(group.count), `${fmt(group.share)}%`, `${money.format(group.medianRent || 0)} đ/tháng`, `${fmt(group.medianUnit)} nghìn đ/m²/tháng`,
      ])} />
    </section>
  </div>
}

function Market({ rows, kinds, results }) {
  const [field, setField] = useState('unit_price')
  const [log, setLog] = useState(false)
  const [group, setGroup] = useState('district')
  const selected = useMemo(() => {
    const groups = groupBy(rows, group).sort((a, b) => b[1].length - a[1].length)
    return groups.slice(0, 10).map(([name, records]) => {
      const values = records.map(r => r.unit_price)
      return { name: kinds[name] || name, n: values.length, lo: quantile(values, .05), q1: quantile(values, .25), med: median(values), q3: quantile(values, .75), hi: quantile(values, .95) }
    })
  }, [rows, group, kinds])
  const maxBox = Math.max(1, ...selected.map(item => item.hi))
  const locations = groupBy(rows, 'district').map(([name, groupRows]) => {
    const unit = median(groupRows.map(r => r.unit_price))
    return { name, value: groupRows.length, fill: 'hsl(151 45% ' + (91 - Math.min(unit / 4, 39)) + '%)' }
  }).sort((a, b) => b.value - a.value)
  const periods = groupBy(rows, 'year').sort((a, b) => a[0] - b[0]).map(([year, values]) => ({
    year: String(year), n: values.length, median: median(values.map(r => r.unit_price)),
  }))
  const fieldUnit = { unit_price: UNIT, price_vnd: 'đồng/tháng', area_m2: 'm²' }[field]
  const statistics = results?.association
  return <div className="rs-grid">
    <Panel title="Phân bố tin đăng" note={(log ? 'Trục ngang log₁₀ · ' : 'Trục ngang · ') + fieldUnit + ' · Chiều cao cột là số tin.'}>
      <div className="rs-inline">
        <label>Biến hiển thị <select value={field} onChange={e => setField(e.target.value)}>{['unit_price', 'price_vnd', 'area_m2'].map(f => <option key={f} value={f}>{label(f)}</option>)}</select></label>
        <label className="rs-check"><input type="checkbox" checked={log} onChange={e => setLog(e.target.checked)} /> Thang log</label>
      </div>
      <ResponsiveContainer width="100%" height={240}><BarChart data={histogram(rows, field, log)}>
        <CartesianGrid vertical={false} stroke="#e4ece8" /><XAxis dataKey="name" minTickGap={28} /><YAxis allowDecimals={false} />
        <Tooltip formatter={v => [fmt(v), 'Số tin']} /><Bar dataKey="n" name="Số tin" fill={GREEN} isAnimationActive={false} />
      </BarChart></ResponsiveContainer>
      <LegendKey items={[{ color: GREEN, label: 'Số tin trong mỗi khoảng', shape: 'box' }]} />
    </Panel>
    <Panel title="Phân bố đơn giá theo nhóm" note={'Đơn vị ' + UNIT + '. Hộp từ Q1 đến Q3, vạch đen là trung vị, hai đầu là P5 và P95.'}>
      <label className="rs-field">Nhóm <select value={group} onChange={e => setGroup(e.target.value)}><option value="district">Quận/huyện</option><option value="kind">Loại hình</option></select></label>
      <ul className="rs-box-list">{selected.map(box => <li key={box.name}>
        <span title={box.name}>{box.name}</span><div className="rs-box-track" aria-label={'Trung vị ' + fmt(box.med)}>
          <i style={{ left: box.lo * 100 / maxBox + '%', width: (box.hi - box.lo) * 100 / maxBox + '%' }} />
          <b style={{ left: box.q1 * 100 / maxBox + '%', width: Math.max(0.8, (box.q3 - box.q1) * 100 / maxBox) + '%' }} />
          <em style={{ left: box.med * 100 / maxBox + '%' }} />
        </div><strong>{fmt(box.med)}</strong>
      </li>)}</ul>
      <LegendKey items={[
        { color: '#609079', label: 'Khoảng P5–P95', shape: 'line' },
        { color: '#a6d6bf', label: 'Khoảng Q1–Q3 (50% tin ở giữa)', shape: 'box' },
        { color: '#163f31', label: 'Trung vị', shape: 'line' },
      ]} />
      {group === 'district' && <p className="rs-note">Hiển thị tối đa 10 quận/huyện có nhiều tin nhất trong bộ lọc.</p>}
    </Panel>
    <Panel title="Tỷ trọng nguồn cung theo quận" note={'Diện tích ô là số tin. Xanh đậm hơn thể hiện đơn giá trung vị cao hơn (' + UNIT + ').'}>
      {locations.length > 0 && <ResponsiveContainer width="100%" height={250}><Treemap data={locations} dataKey="value" stroke="#fff" content={<PriceTree />} isAnimationActive={false} /></ResponsiveContainer>}
      <LegendKey items={[
        { color: '#8ccbb0', label: 'Dưới 120 nghìn đ/m²/tháng' },
        { color: '#3c9272', label: '120–199 nghìn đ/m²/tháng' },
        { color: '#0d624a', label: 'Từ 200 nghìn đ/m²/tháng' },
      ]} />
      <p className="rs-note">Ô lớn hơn tương ứng với nhiều tin đăng hơn.</p>
    </Panel>
    <Panel title="Số tin và đơn giá theo năm" note="Đọc đơn giá theo trục bên phải, số tin theo trục bên trái.">
      <ResponsiveContainer width="100%" height={250}><ComposedChart data={periods}>
        <CartesianGrid vertical={false} stroke="#e4ece8" /><XAxis dataKey="year" /><YAxis yAxisId="ads" allowDecimals={false} /><YAxis yAxisId="rent" orientation="right" />
        <Tooltip formatter={v => fmt(v)} /><Legend />
        <Bar yAxisId="ads" dataKey="n" name="Số tin" fill="#a8d8c3" isAnimationActive={false} />
        <Line yAxisId="rent" dataKey="median" stroke={BLUE} name={'Trung vị (' + UNIT + ')'} strokeWidth={2} isAnimationActive={false} />
      </ComposedChart></ResponsiveContainer>
    </Panel>
    <Panel title="Ma trận tương quan Pearson" note="Từng ô thể hiện hệ số tương quan tuyến tính trên các dòng đủ dữ liệu trong bộ lọc hiện tại." wide><Matrix rows={rows} /></Panel>
    {results && <>
      <Panel title="Hồi quy tuyến tính (OLS): mức thay đổi giá theo khoảng cách" note={'OLS định lượng mối liên hệ khi giữ các yếu tố khác cố định. R² hiệu chỉnh = ' + fmt(results.ols.adjusted_r2) + '. Kiểm định Breusch–Pagan có p = ' + pValue(results.ols.breusch_pagan_p) + '; sai số chuẩn dùng ' + results.ols.se + '.'} wide>
        <Table headers={['Yếu tố', 'Hệ số ước tính', 'Khoảng tin cậy 95%', 'Thay đổi mỗi km (%)', 'VIF · trùng lặp thông tin']} rows={results.ols.coefficients.map(r => [
          label(r.term), fmt(r.estimate), fmt(r.low) + ' đến ' + fmt(r.high), fmt(r.percent_per_km), fmt(results.ols.vif.find(v => v.term === r.term)?.vif),
        ])} />
        <p className="rs-note">Hệ số của khoảng cách tới trung tâm cho biết đơn giá thay đổi ước tính bao nhiêu phần trăm khi xa thêm 1 km; đây là mối liên hệ thống kê, không khẳng định quan hệ nhân quả.</p>
      </Panel>
      <Panel title="Giá liên hệ với khoảng cách như thế nào?" note="Kiểm định trên toàn thành phố đang chọn. H₀ là hệ số tương quan bằng 0, H₁ là khác 0. Mức ý nghĩa 5% sau hiệu chỉnh Holm." wide>
        <Table headers={['Khoảng cách', 'Kiểm định', 'Số vị trí', 'Hệ số', 'Khoảng tin cậy 95%', 'p-value', 'p Holm']}
          rows={results.correlations.map(r => [label(r.feature), r.method, fmt(r.n), fmt(r.coefficient), fmt(r.low) + ' đến ' + fmt(r.high), pValue(r.p), pValue(r.p_holm)])} />
      </Panel>
      {results.district_test && <Panel title="Đơn giá có khác giữa các quận?" note={'Kruskal–Wallis · ' + fmt(results.district_test.n) + ' tin ở ' + results.district_test.groups + ' quận có ít nhất 10 tin.'} wide>
        <p>Levene trên log đơn giá có p = {pValue(results.district_test.levene_p)}. Có {fmt(results.district_test.non_normal_groups)} nhóm lệch phân phối chuẩn ở mức 5%. Kiểm định theo hạng cho p = {pValue(results.district_test.p)} và ε² = {fmt(results.district_test.epsilon2)}.</p>
        {results.district_test.p < 0.05 && <Table headers={['Khu vực A', 'Khu vực B', 'p Holm (Mann–Whitney)', 'Tương quan hạng hai nhóm']} rows={results.district_test.pairs.map(p => [p.a, p.b, pValue(p.p_holm), fmt(p.rank_biserial)])} />}
      </Panel>}
      <Panel title="Phân tích luật kết hợp (Apriori)" note={'Nhóm đơn giá thấp: đến phân vị 25 (Q1 = ' + fmt(statistics.q1) + ' nghìn đồng/m²/tháng); nhóm cao: từ phân vị 75 (Q3 = ' + fmt(statistics.q3) + ' nghìn đồng/m²/tháng). Mỗi tổ hợp có tối đa ' + statistics.max_items + ' mục.'} wide>
        <p>Ngưỡng hỗ trợ: {statistics.thresholds.map(s => 'từ ' + fmt(s.support * 100) + '% (' + fmt(s.itemsets) + ' tập yếu tố)').join(' · ')}.</p>
        <Table headers={['Điều kiện trong tin', 'Nhóm giá thuê', 'Độ hỗ trợ', 'Độ tin cậy', 'Hệ số nâng (lần)']}
          rows={statistics.rules.map(r => [r.items.map(item => associationLabel(item, kinds)).join(' và '), r.target.split('=')[1] === 'cao' ? 'Cao' : 'Thấp', fmt(r.support * 100) + '%', fmt(r.confidence * 100) + '%',
          <span className="rs-lift"><i aria-hidden="true" style={{ width: Math.min(100, r.lift * 35) + '%' }} />{fmt(r.lift)}</span>])} />
        <p className="rs-note">Độ hỗ trợ là tỷ lệ tin có đồng thời điều kiện và nhóm giá. Độ tin cậy là tỷ lệ tin thuộc nhóm giá đó khi đã có điều kiện. Hệ số nâng lớn hơn 1 nghĩa là nhóm giá xuất hiện thường xuyên hơn mức trung bình toàn bộ dữ liệu.</p>
      </Panel>
    </>}
  </div>
}


function gridCells(rows, minimumListings = 10) {
  const grid = 0.015
  const cells = new Map()
  for (const r of rows) {
    if (!Number.isFinite(r.latitude) || !Number.isFinite(r.longitude) || !['street', 'ward'].includes(r.geocode_level)) continue
    const y = Math.floor(r.latitude / grid)
    const x = Math.floor(r.longitude / grid)
    const k = y + ',' + x
    if (!cells.has(k)) cells.set(k, { k, bounds: [[y * grid, x * grid], [(y + 1) * grid, (x + 1) * grid]], prices: [] })
    cells.get(k).prices.push(r.unit_price)
  }
  return [...cells.values()].filter(cell => cell.prices.length >= minimumListings).map(cell => ({ ...cell, median: median(cell.prices) }))
}

function spatialPoints(rows, members) {
  const points = new Map()
  for (const r of rows) {
    const n = members?.[r.id]
    if (!n || !Number.isFinite(r.latitude)) continue
    const k = [r.latitude, r.longitude, n].join(',')
    if (!points.has(k)) points.set(k, { k, lat: r.latitude, lon: r.longitude, n, count: 0, district: r.district })
    points.get(k).count++
  }
  return [...points.values()]
}

const MAP_METRICS = {
  area_m2: { label: 'Diện tích phòng', unit: 'm²', format: value => fmt(value) + ' m²' },
  price_vnd: { label: 'Giá thuê tháng', unit: 'đ/tháng', format: value => money.format(value) + ' đ/tháng' },
  unit_price: { label: 'Đơn giá theo m²', unit: UNIT, format: value => fmt(value) + ' ' + UNIT },
  kind: { label: 'Loại hình cho thuê', unit: 'tin', format: value => ({ room: 'Phòng trọ', apartment: 'Căn hộ', house: 'Nhà nguyên căn', other: 'Loại hình khác' })[value] || value },
  university_km: { label: 'Khoảng cách tới đại học', unit: 'km', format: value => fmt(value) + ' km' },
}
const MAP_COLORS = ['#3b0f70', '#8c2981', '#de4968', '#fe9f6d', '#fcfdbf']
const MAP_CENTER = '#1f2937'
const KIND_COLORS = { room: '#0072b2', apartment: '#d55e00', house: '#cc79a7', other: '#e69f00' }
const KIND_LABELS = { room: 'Phòng trọ', apartment: 'Căn hộ', house: 'Nhà nguyên căn', other: 'Loại hình khác' }

function numericBins(values, count = 8) {
  if (!values.length) return []
  const breaks = [...new Set(Array.from({ length: count + 1 }, (_, i) => quantile(values, i / count)))]
  if (breaks.length === 1) return [{ lower: breaks[0], upper: breaks[0], count: values.length }]
  const bins = breaks.slice(1).map((upper, index) => ({ lower: breaks[index], upper, count: 0 }))
  for (const value of values) {
    const index = bins.findIndex(bin => value <= bin.upper)
    bins[index < 0 ? bins.length - 1 : index].count++
  }
  return bins
}


function scaleFor(values, feature) {
  const bins = numericBins(values, 5)
  return {
    bins,
    color(value) {
      const index = bins.findIndex(bin => value <= bin.upper)
      return MAP_COLORS[index < 0 ? MAP_COLORS.length - 1 : index]
    },
    legend: bins.map((bin, index) => ({
      color: MAP_COLORS[index],
      label: bins.length === 1 ? MAP_METRICS[feature].format(bin.upper)
        : index === 0 ? '≤ ' + fmt(bin.upper) + ' ' + MAP_METRICS[feature].unit
          : fmt(bin.lower) + '–' + fmt(bin.upper) + ' ' + MAP_METRICS[feature].unit,
      shape: 'dot',
    })),
  }
}


function aggregateMapPoints(rows) {
  const groups = new Map()
  for (const row of rows) {
    const key = row.latitude.toFixed(5) + ',' + row.longitude.toFixed(5)
    if (!groups.has(key)) groups.set(key, { key, latitude: row.latitude, longitude: row.longitude, rows: [] })
    groups.get(key).rows.push(row)
  }
  return [...groups.values()].map(point => {
    const pointRows = point.rows
    const kinds = groupBy(pointRows, 'kind').sort((a, b) => b[1].length - a[1].length)
    return {
      ...point,
      count: pointRows.length,
      district: pointRows[0].district,
      street: pointRows.find(row => row.street)?.street,
      ward: pointRows.find(row => row.ward)?.ward,
      kind: kinds[0]?.[0],
      area_m2: median(pointRows.map(row => row.area_m2).filter(Number.isFinite)),
      price_vnd: median(pointRows.map(row => row.price_vnd).filter(Number.isFinite)),
      unit_price: median(pointRows.map(row => row.unit_price).filter(Number.isFinite)),
      university_km: median(pointRows.map(row => row.university_km).filter(Number.isFinite)),
    }
  })
}

function mapValue(row, feature) {
  return feature === 'kind' ? row.kind : row[feature]
}

function AttributePoints({ points, feature, scale }) {
  const map = useMap()
  const [zoom, setZoom] = useState(() => map.getZoom())
  useEffect(() => {
    const updateZoom = () => setZoom(map.getZoom())
    map.on('zoomend', updateZoom)
    return () => map.off('zoomend', updateZoom)
  }, [map])

  const zoomScale = 1 + Math.min(.48, Math.max(0, zoom - 10) * .08)
  return points.map(point => {
    const value = mapValue(point, feature)
    const color = feature === 'kind' ? KIND_COLORS[point.kind] || KIND_COLORS.other : scale.color(value)
    const radius = Math.min(5, 3 + Math.sqrt(point.count) * .25) * zoomScale
    return <CircleMarker key={point.key} center={[point.latitude, point.longitude]} radius={radius}
      pathOptions={{ color: '#fff', fillColor: color, fillOpacity: .9, weight: 1.25, className: 'rs-map-data-point' }}>
      <Popup>
        <strong>{[point.street, point.ward, point.district].filter(Boolean).join(', ')}</strong><br />
        {fmt(point.count)} tin tại điểm đại diện<br />
        {MAP_METRICS[feature].label}: {MAP_METRICS[feature].format(value)}
      </Popup>
    </CircleMarker>
  })
}

function FilteredMapViewport({ city, active, points, cells, fallbackPoints, isPricePerArea }) {
  const map = useMap()
  const hadFilters = useRef(false)
  useEffect(() => {
    const wasFiltered = hadFilters.current
    hadFilters.current = active
    if (!active) {
      if (wasFiltered) map.flyTo(city.center, 10, { animate: true, duration: .65 })
      return undefined
    }

    const timer = window.setTimeout(() => {
      const visiblePoints = isPricePerArea ? cells.flatMap(cell => cell.bounds) : points.map(point => [point.latitude, point.longitude])
      const coordinates = visiblePoints.length ? visiblePoints : fallbackPoints.map(point => [point.latitude, point.longitude])
      if (!coordinates.length) return
      const bounds = L.latLngBounds(coordinates)
      if (bounds.isValid()) map.flyToBounds(bounds, { padding: [18, 18], maxZoom: 15.5, animate: true, duration: .65 })
    }, 300)
    return () => window.clearTimeout(timer)
  }, [map, city.center, active, points, cells, fallbackPoints, isPricePerArea])
  return null
}


function AttributeMap({ city, feature, points, cells, fallbackPoints, scale, filtersActive }) {
  const isPricePerArea = feature === 'unit_price'
  return <MapContainer key={city.id} center={city.center} zoom={10} zoomSnap={0.5} zoomDelta={0.5}
    zoomAnimation markerZoomAnimation className="rs-map" scrollWheelZoom>
    <TileLayer url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png" attribution="&copy; <a href='https://www.openstreetmap.org/copyright'>OpenStreetMap</a>" />
    <FilteredMapViewport city={city} active={filtersActive} points={points} cells={cells}
      fallbackPoints={fallbackPoints} isPricePerArea={isPricePerArea} />
    <CircleMarker center={city.center} radius={7} pathOptions={{ color: '#fff', fillColor: MAP_CENTER, fillOpacity: 1, weight: 2 }}>
      <Popup>{city.landmark} · mốc trung tâm</Popup>
    </CircleMarker>
    {isPricePerArea ? cells.map(cell => <Rectangle key={cell.k} bounds={cell.bounds}
      pathOptions={{ color: '#fff', fillColor: scale.color(cell.median), fillOpacity: .78, weight: 1.5 }}>
      <Popup>{fmt(cell.prices.length)} tin · Đơn giá trung vị {fmt(cell.median)} {UNIT}</Popup>
    </Rectangle>) : <AttributePoints points={points} feature={feature} scale={scale} />}
  </MapContainer>
}

function AttributeDistribution({ feature, rows, cells, filtersActive }) {
  const isPricePerArea = feature === 'unit_price'
  const source = isPricePerArea ? cells.map(cell => cell.median) : rows.map(row => row[feature]).filter(Number.isFinite)
  const bins = feature === 'kind'
    ? groupBy(rows, 'kind').map(([kind, items]) => ({ label: KIND_LABELS[kind] || kind, count: items.length, kind }))
      .sort((a, b) => b.count - a.count)
    : numericBins(source, 5)
  if (!bins.length) return <p className="rs-note">Chưa có đủ vị trí phù hợp để vẽ biểu đồ cho chỉ tiêu này.</p>
  const chartRows = bins.map((bin, index) => ({
    label: feature === 'kind' ? bin.label : bins.length === 1
      ? MAP_METRICS[feature].format(bin.lower)
      : fmt(bin.lower) + '–' + fmt(bin.upper),
    count: bin.count,
    kind: bin.kind,
    index,
  }))
  return <>
    <ResponsiveContainer width="100%" height={410}>
      <BarChart data={chartRows} layout="vertical" margin={{ top: 6, right: 12, bottom: 4, left: 0 }}>
        <CartesianGrid stroke="#e4ece8" strokeDasharray="3 3" />
        <XAxis type="number" allowDecimals={false} tick={{ fontSize: 11 }} />
        <YAxis type="category" dataKey="label" width={128} tick={{ fontSize: 10 }} />
        <Tooltip formatter={value => [fmt(value), isPricePerArea ? 'Số ô bản đồ' : 'Số tin']} />
        <Bar dataKey="count" name={isPricePerArea ? 'Số ô bản đồ' : 'Số tin'} fill={GREEN} radius={[0, 4, 4, 0]} isAnimationActive={false}>
          {chartRows.map(row => <Cell key={row.label}
            fill={feature === 'kind' ? KIND_COLORS[row.kind] || GREEN : MAP_COLORS[row.index]} />)}
        </Bar>
      </BarChart>
    </ResponsiveContainer>
    <LegendKey items={feature === 'kind'
      ? chartRows.map(row => ({ color: KIND_COLORS[row.kind] || GREEN, label: row.label }))
      : [{ color: GREEN, label: isPricePerArea ? 'Số ô bản đồ theo khoảng đơn giá' : 'Số tin theo khoảng giá trị' }]} />
    <p className="rs-note">{isPricePerArea
      ? `Mỗi cột là số ô bản đồ trong một khoảng đơn giá. ${filtersActive ? 'Khi lọc, ô có thể chỉ gồm 1 tin phù hợp.' : 'Không lọc, mỗi ô cần ít nhất 10 tin đã định vị tới đường hoặc phường.'}`
      : feature === 'kind' ? 'Mỗi cột là số tin thuộc một loại hình, tính trên các tin đã định vị tới đường hoặc phường.'
        : 'Mỗi cột là số tin thuộc một khoảng giá trị, tính trên các tin đã định vị tới đường hoặc phường.'}</p>
  </>
}

function ClusterMap({ city, rows, clusters }) {
  const points = useMemo(() => spatialPoints(rows, clusters?.members), [rows, clusters])
  return <>
    <MapContainer key={city.id} center={city.center} zoom={10} className="rs-map" scrollWheelZoom>
      <TileLayer url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png" attribution="&copy; <a href='https://www.openstreetmap.org/copyright'>OpenStreetMap</a>" />
      <CircleMarker center={city.center} radius={7} pathOptions={{ color: '#fff', fillColor: MAP_CENTER, fillOpacity: 1, weight: 2 }}>
        <Popup>{city.landmark} · mốc trung tâm</Popup>
      </CircleMarker>
      {points.map(point => <CircleMarker key={point.k} center={[point.lat, point.lon]}
        radius={Math.min(10, 3 + Math.sqrt(point.count))}
        pathOptions={{ color: CLUSTER[point.n - 1], fillColor: CLUSTER[point.n - 1], fillOpacity: .68, weight: 1 }}>
        <Popup>Cụm {point.n} · {point.district} · {fmt(point.count)} tin</Popup>
      </CircleMarker>)}
    </MapContainer>
    <LegendKey items={[
      ...(clusters?.groups || []).map((group, index) => ({
        color: CLUSTER[Number(group.cluster) - 1] || CLUSTER[index], label: 'Cụm ' + group.cluster, shape: 'dot',
      })),
      { color: BLUE, label: 'Mốc trung tâm thành phố', shape: 'dot' },
    ]} />
    <p className="rs-note">Mỗi màu là một cụm K-means. Chấm lớn hơn gom nhiều tin tại cùng vị trí.</p>
  </>
}

// Spatial filter: giữ tin có tọa độ hợp lệ rồi lọc theo quận, loại hình và khoảng giá trị;
// cùng tập kết quả cập nhật bản đồ và biểu đồ phân bố bên cạnh.
function AttributeExplorer({ city, rows }) {
  const [feature, setFeature] = useState('area_m2')
  const [districtFilter, setDistrictFilter] = useState('')
  const [kindFilter, setKindFilter] = useState('')
  const [minFilter, setMinFilter] = useState('')
  const [maxFilter, setMaxFilter] = useState('')
  const mapRows = useMemo(() => rows.filter(row =>
    ['street', 'ward'].includes(row.geocode_level) && Number.isFinite(row.latitude) && Number.isFinite(row.longitude),
  ), [rows])
  const districts = useMemo(() => [...new Set(mapRows.map(row => row.district).filter(Boolean))]
    .sort((a, b) => a.localeCompare(b, 'vi')), [mapRows])
  const activeDistrictFilter = districts.includes(districtFilter) ? districtFilter : ''
  const districtRows = useMemo(() => mapRows.filter(row => !activeDistrictFilter || row.district === activeDistrictFilter), [mapRows, activeDistrictFilter])
  const kinds = useMemo(() => groupBy(districtRows, 'kind').map(([kind]) => kind).filter(Boolean), [districtRows])
  const activeKindFilter = kinds.includes(kindFilter) ? kindFilter : ''
  const minValue = minFilter === '' ? null : Number(minFilter)
  const maxValue = maxFilter === '' ? null : Number(maxFilter)
  const featureRows = useMemo(() => districtRows.filter(row => {
    if (feature === 'kind') return !activeKindFilter || row.kind === activeKindFilter
    const value = row[feature]
    return Number.isFinite(value) && (minValue === null || value >= minValue) && (maxValue === null || value <= maxValue)
  }), [districtRows, feature, activeKindFilter, minValue, maxValue])
  const filtersActive = Boolean(activeDistrictFilter || activeKindFilter || minFilter !== '' || maxFilter !== '')
  const resetFilters = () => {
    setDistrictFilter('')
    setKindFilter('')
    setMinFilter('')
    setMaxFilter('')
  }
  const changeFeature = id => {
    setFeature(id)
    setKindFilter('')
    setMinFilter('')
    setMaxFilter('')
  }
  const points = useMemo(() => aggregateMapPoints(featureRows), [featureRows])
  const fallbackPoints = useMemo(() => aggregateMapPoints(districtRows), [districtRows])
  const cells = useMemo(() => feature === 'unit_price' ? gridCells(featureRows, filtersActive ? 1 : 10) : [], [featureRows, feature, filtersActive])
  const values = feature === 'unit_price' ? cells.map(cell => cell.median)
    : feature === 'kind' ? [] : featureRows.map(row => row[feature]).filter(Number.isFinite)
  const scale = feature === 'kind' ? null : scaleFor(values, feature)
  const categoryLegend = groupBy(featureRows, 'kind').map(([kind]) => ({
    color: KIND_COLORS[kind] || KIND_COLORS.other,
    label: KIND_LABELS[kind] || kind,
    shape: 'dot',
  }))
  const legend = feature === 'kind' ? categoryLegend : scale.legend
  const mappedCount = feature === 'unit_price' ? cells.reduce((sum, cell) => sum + cell.prices.length, 0) : featureRows.length

  return <Panel title="Bản đồ phân bố đặc điểm phòng trọ"
    note="Chọn một chỉ tiêu để cập nhật bản đồ và biểu đồ cùng lúc. Chỉ hiển thị tin được định vị tới cấp đường hoặc phường/xã."
    wide>
    <div className="rs-tabs" aria-label="Chọn nội dung bản đồ">
      {Object.entries(MAP_METRICS).map(([id, metric]) =>
        <button key={id} type="button" aria-pressed={feature === id} onClick={() => changeFeature(id)}>{metric.label}</button>,
      )}
    </div>
    <div className="rs-map-filters" aria-label="Lọc dữ liệu bản đồ">
      <label>Quận/huyện
        <select value={activeDistrictFilter} onChange={event => setDistrictFilter(event.target.value)}>
          <option value="">Tất cả quận/huyện</option>
          {districts.map(district => <option key={district} value={district}>{district}</option>)}
        </select>
      </label>
      {feature === 'kind' ? <label>Loại hình
        <select value={activeKindFilter} onChange={event => setKindFilter(event.target.value)}>
          <option value="">Tất cả loại hình</option>
          {kinds.map(kind => <option key={kind} value={kind}>{KIND_LABELS[kind] || kind}</option>)}
        </select>
      </label> : <div className="rs-map-range">
        <label>Từ ({MAP_METRICS[feature].unit})
          <input type="number" min="0" step={feature === 'price_vnd' ? '100000' : 'any'} value={minFilter}
            placeholder="Không giới hạn" onChange={event => setMinFilter(event.target.value)} />
        </label>
        <label>Đến ({MAP_METRICS[feature].unit})
          <input type="number" min="0" step={feature === 'price_vnd' ? '100000' : 'any'} value={maxFilter}
            placeholder="Không giới hạn" onChange={event => setMaxFilter(event.target.value)} />
        </label>
      </div>}
      <button type="button" className="rs-map-filter-reset" onClick={resetFilters} disabled={!filtersActive}>Bỏ lọc</button>
      {feature !== 'kind' && <p className="rs-map-filter-hint">Nhập cùng một giá trị ở hai ô để lọc đúng giá trị đó, ví dụ 20 m².</p>}
    </div>
    <p className="rs-note rs-map-result-count">{feature === 'unit_price'
      ? `Đang hiển thị ${fmt(cells.length)} ô bản đồ từ ${fmt(featureRows.length)} tin phù hợp.`
      : `Đang hiển thị ${fmt(points.length)} vị trí từ ${fmt(featureRows.length)} tin phù hợp.`}</p>
    <div className="rs-map-analysis-grid">
      <section className="rs-map-analysis-side">
        <h3>{MAP_METRICS[feature].label} trên bản đồ</h3>
        <AttributeMap city={city} feature={feature} points={points} cells={cells} fallbackPoints={fallbackPoints}
          scale={scale} filtersActive={filtersActive} />
        <LegendKey items={[...legend, { color: MAP_CENTER, label: city.landmark + ' · mốc trung tâm', shape: 'dot' }]} />
        <p className="rs-note">{feature === 'unit_price'
          ? `Ô màu là đơn giá trung vị. Có ${fmt(cells.length)} ô${filtersActive ? ', mỗi ô có ít nhất 1 tin sau lọc.' : ', mỗi ô cần ít nhất 10 tin.'}`
          : feature === 'kind' ? `Màu chấm thể hiện loại hình phổ biến nhất, kích thước chấm tăng theo số tin gộp tại điểm. Đang hiển thị ${fmt(points.length)} vị trí từ ${fmt(mappedCount)} tin.`
            : `Màu chấm thể hiện ${MAP_METRICS[feature].label.toLowerCase()}, kích thước chấm tăng theo số tin gộp tại điểm. Đang hiển thị ${fmt(points.length)} vị trí từ ${fmt(mappedCount)} tin.`}</p>
        {feature !== 'unit_price' && <p className="rs-note">Mỗi chấm là một vị trí đại diện. Khi phóng to, các chấm sẽ tách rõ hơn và tăng nhẹ kích thước; bấm vào chấm để xem thông tin phòng.</p>}
        <p className="rs-note">Tọa độ là điểm đại diện của đường hoặc phường/xã, không phải địa chỉ căn nhà đã xác minh.</p>
      </section>
      <section className="rs-map-analysis-side">
        <h3>Phân bố {MAP_METRICS[feature].label.toLowerCase()}</h3>
        <p className="rs-note">{feature === 'kind'
          ? 'Trục ngang là số tin. Mỗi thanh biểu thị một loại hình.'
          : feature === 'unit_price'
            ? 'Trục ngang là số ô bản đồ. Mỗi thanh biểu thị một khoảng đơn giá.'
            : `Trục ngang là số tin. Khoảng giá trị được chia theo phân vị của mẫu đang xem (${MAP_METRICS[feature].unit}).`}</p>
        <AttributeDistribution feature={feature} rows={featureRows} cells={cells} filtersActive={filtersActive} />
      </section>
    </div>
  </Panel>
}

// Pearson/Spearman: mỗi chấm là vị trí tin; đường xanh là hồi quy tuyến tính mô tả xu hướng,
// không chứng minh khoảng cách là nguyên nhân làm giá thay đổi.
function Relation({ rows, feature }) {
  const samples = rows.filter(r => Number.isFinite(r[feature]))
  if (samples.length < 3) return <p className="rs-note">Chưa có đủ điểm đã định vị.</p>
  const points = samples.filter((_, i) => i % Math.max(1, Math.ceil(samples.length / 500)) === 0)
  const mean = points.reduce((s, r) => s + r[feature], 0) / points.length
  const y = points.reduce((s, r) => s + r.unit_price, 0) / points.length
  const sum = points.reduce((s, r) => s + (r[feature] - mean) ** 2, 0)
  const slope = sum ? points.reduce((s, r) => s + (r[feature] - mean) * (r.unit_price - y), 0) / sum : 0
  const trend = [Math.min(...points.map(r => r[feature])), Math.max(...points.map(r => r[feature]))]
    .map(x => ({ [feature]: x, unit_price: y + slope * (x - mean) }))
  return <ResponsiveContainer width="100%" height={240}><ScatterChart>
    <CartesianGrid stroke="#e4ece8" /><XAxis type="number" dataKey={feature} name="Khoảng cách (km)" /><YAxis type="number" dataKey="unit_price" name={UNIT} />
    <Tooltip formatter={v => fmt(v)} /><Legend /><Scatter name="Tin thuê" data={points} fill={GREEN} fillOpacity={.44} isAnimationActive={false} />
    <Scatter name="Xu hướng" data={trend} line={{ stroke: BLUE, strokeWidth: 2 }} shape={() => null} isAnimationActive={false} />
  </ScatterChart></ResponsiveContainer>
}

// KMeans: phần tổng hợp bản đồ có lớp màu cụm; trang này cũng trình bày các phân tích GIS khác.
function GIS({ city, rows, results, campuses }) {
  const cluster = results?.clusters
  return <div className="rs-grid">
    <AttributeExplorer key={city.id} city={city} rows={rows} />
    {['university_km', 'center_km'].map(feature => <Panel key={feature} title={label(feature)} note={'Trục ngang là km, trục dọc là ' + UNIT + '. Đường xanh là xu hướng trong mẫu hiển thị.'}>
      <Relation rows={rows} feature={feature} />
    </Panel>)}
    <Panel title="Độ chi tiết khi định vị" note="Vị trí là điểm đại diện của đường, phường hoặc quận được đối chiếu. Mỗi mức có độ chính xác khác nhau.">
      <Table headers={['Cấp định vị', 'Số tin đang xét', 'Tỷ lệ']} rows={groupBy(rows, 'geocode_level').map(([id, items]) => [
        LOCATION[id], fmt(items.length), fmt(100 * items.length / rows.length) + '%',
      ])} />
      <details><summary>Danh sách {fmt(campuses.length)} cơ sở đại học từ OSM</summary><ul>{campuses.map(name => <li key={name}>{name}</li>)}</ul></details>
    </Panel>
    {/* //K-MEANS – PHÂN CỤM KHÔNG GIAN... */}
      {/* Show code 1: Tích hợp bản đồ phân cụm */}
    {cluster && <Panel title="Phân cụm K-means" note={'Chuẩn hóa tọa độ và log đơn giá. Thành phố này chọn k = ' + cluster.k + ' theo silhouette ' + fmt(cluster.silhouette) + '.'} wide>
      <ClusterMap city={city} rows={rows} clusters={cluster} />
      <p className="rs-note">{cluster.trials.map(t => 'k=' + t.k + ' (' + fmt(t.silhouette) + ')').join(' · ')}</p>
      <Table headers={['Cụm', 'Số tin', 'Đơn giá trung vị', 'Tới đại học (km)', 'Quận tiêu biểu']} rows={cluster.groups.map(g => [g.cluster, fmt(g.n), fmt(g.unit_median), fmt(g.university_median), g.districts.join(', ')])} />
    </Panel>}
  </div>
}

function Predictor({ city, districts, kinds, defaultDistrict }) {
  const [prediction, setPrediction] = useState(null)
  const [area, setArea] = useState(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  async function predict(event) {
    event.preventDefault()
    setLoading(true)
    setError('')
    setPrediction(null)
    const form = new FormData(event.currentTarget)
    const areaM2 = Number(form.get('area'))
    try {
      const response = await get('/predict', {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          city: city.id, district: form.get('district'), street: form.get('street'), kind: form.get('kind'),
          area_m2: Number(form.get('area')), amenities: form.getAll('amenities'), explain: form.has('explain'),
        }),
      })
      setPrediction({ ...response, area_m2: areaM2 })
      setArea(areaM2)
    } catch (e) {
      setError(e.message)
    } finally {
      setLoading(false)
    }
  }
  const explanationRows = prediction?.explanation ? (() => {
    let runningPrice = Math.exp(prediction.explanation.base_log_unit) * 1000 * area
    return prediction.explanation.features.map(feature => {
      const nextPrice = runningPrice * Math.exp(feature.log_contribution)
      const amount = nextPrice - runningPrice
      runningPrice = nextPrice
      return {
        ...feature,
        contribution_vnd: amount,
        contribution_percent: prediction.monthly_price ? amount / prediction.monthly_price * 100 : 0,
      }
    })
  })() : []
  return <Panel title="Thử ước tính giá cho một căn phòng" note="Mô hình kết hợp được huấn luyện trên tin thuê lịch sử của cả ba thành phố. Kết quả chỉ để tham khảo, không phải giá thuê hiện tại." wide>
    <form className="rs-predict" onSubmit={predict}>
      <label>Quận/huyện <select name="district" defaultValue={defaultDistrict || districts[0]}>{districts.map(d => <option key={d}>{d}</option>)}</select></label>
      <label>Đường/phố <input name="street" maxLength={120} placeholder="Nhập tên đường" /></label>
      <label>Loại hình <select name="kind">{Object.entries(kinds).map(([id, name]) => <option key={id} value={id}>{name}</option>)}</select></label>
      <label>Diện tích (m²) <input name="area" type="number" min="5" max="600" step="0.1" defaultValue="35" required /></label>
      <fieldset><legend>Tiện ích</legend>{Object.entries(AMENITIES).map(([id, name]) => <label className="rs-check" key={id}><input type="checkbox" name="amenities" value={id} /> {name}</label>)}</fieldset>
      <label className="rs-check"><input type="checkbox" name="explain" /> Cho biết yếu tố làm giá tăng hoặc giảm (SHAP)</label>
      <button className="rs-button" type="submit" disabled={loading}>{loading ? 'Đang ước tính…' : 'Ước tính giá thuê'}</button>
    </form>
    {error && <p role="alert">{error}</p>}
    {prediction && <div className="rs-prediction" aria-live="polite">
        <strong>Đơn giá ước tính: {fmt(prediction.unit_price)} {UNIT}</strong>
        <p><strong>Giá thuê ước tính: {fmt(prediction.monthly_price)} đ/tháng</strong></p>
        <p className="rs-note">Dựa trên dữ liệu quanh năm {prediction.reference_year}. {prediction.location_level === 'street' ? 'Đã tìm thấy tin cùng tên đường trong quận.' : 'Không khớp được tên đường; mô hình dùng đặc điểm đại diện của quận.'}</p>
      {prediction.explanation && <>
        <p>SHAP cho biết chiều và mức tác động của mỗi yếu tố. Bảng quy đổi mức tác động thành tiền mỗi tháng và tỷ lệ so với giá thuê dự báo.</p>
        <p className="rs-note">Giá nền của mô hình: <strong>{money.format(Math.exp(prediction.explanation.base_log_unit) * 1000 * area)} đ/tháng</strong>. Tiền đóng góp được tính cộng dồn từ giá nền; phần trăm lấy giá dự báo làm mốc nên các tỷ lệ không nhất thiết cộng thành 100%.</p>
        <Table headers={['Yếu tố', 'SHAP (log)', 'Đóng góp (đ/tháng)', 'Tỷ lệ trên giá dự báo']} rows={explanationRows.map(feature => [
          label(feature.feature), fmt(feature.log_contribution),
          `${feature.contribution_vnd > 0 ? '+' : ''}${money.format(feature.contribution_vnd)} đ`,
          `${feature.contribution_percent > 0 ? '+' : ''}${fmt(feature.contribution_percent)}%`,
        ])} />
      </>}
    </div>}
  </Panel>
}

function ShapSummaryPlot({ summary }) {
  const features = summary?.features || []
  if (!features.length) return <p className="rs-note">Chưa có dữ liệu SHAP tổng hợp.</p>
  const impactPercent = value => Math.expm1(value) * 100
  const width = 900
  const left = 230
  const right = 28
  const top = 24
  const row = 38
  const height = top + features.length * row + 58
  const plotWidth = width - left - right
  const max = Math.max(0.001, ...features.flatMap(feature => feature.points.map(point => Math.abs(impactPercent(point.impact)))))
  const x = value => left + ((value + max) / (2 * max)) * plotWidth
  const ticks = [-1, -0.5, 0, 0.5, 1]
  return <>
    <svg viewBox={`0 0 ${width} ${height}`} className="rs-shap-summary" role="img" aria-label="Biểu đồ SHAP tổng hợp của mô hình kết hợp">
      {ticks.map(tick => <g key={tick}>
        <line x1={x(tick * max)} x2={x(tick * max)} y1={top - 10} y2={height - 48} stroke={tick === 0 ? '#64748b' : '#e2e8f0'} strokeDasharray={tick === 0 ? undefined : '3 4'} />
        <text x={x(tick * max)} y={height - 30} textAnchor="middle" fontSize="11" fill="#52616c">{fmt(tick * max)}%</text>
      </g>)}
      {features.map((feature, featureIndex) => {
        const centerY = top + featureIndex * row + row / 2
        return <g key={feature.feature}>
          <text x={left - 12} y={centerY + 4} textAnchor="end" fontSize="12" fill="#18352b">{label(feature.feature)}</text>
          {feature.points.map((point, pointIndex) => {
            const jitter = ((pointIndex * 17 + featureIndex * 11) % 17) - 8
            const positive = point.impact >= 0
            const relativeImpact = impactPercent(point.impact)
            return <circle key={`${feature.feature}-${pointIndex}`} cx={x(relativeImpact)} cy={centerY + jitter} r="2.6" fill={positive ? '#c64d3b' : '#2869a5'} fillOpacity=".56">
              <title>{`${label(feature.feature)} · giá trị: ${point.value ?? 'thiếu dữ liệu'} · tác động ước tính: ${relativeImpact > 0 ? '+' : ''}${fmt(relativeImpact)}%`}</title>
            </circle>
          })}
        </g>
      })}
      <text x={left + plotWidth / 2} y={height - 8} textAnchor="middle" fontSize="12" fill="#52616c">Mức tác động ước tính lên đơn giá (%) · trái: giảm · phải: tăng</text>
    </svg>
    <p className="rs-chart-hint">Mỗi chấm là một tin mẫu. Chấm càng xa vạch 0 thì yếu tố càng tác động mạnh đến dự đoán của tin đó. Các yếu tố được xếp từ ảnh hưởng thường lớn đến nhỏ.</p>
    <LegendKey items={[
      { color: '#2869a5', label: 'Làm giá dự đoán thấp hơn mốc tham chiếu' },
      { color: '#c64d3b', label: 'Làm giá dự đoán cao hơn mốc tham chiếu' },
    ]} />
  </>
}

function Models({ city, districts, results, kinds, defaultDistrict }) {
  const [chart, setChart] = useState('actual')
  const display = chart === 'actual' ? 'actual' : 'residual'
  const stacking = results?.all_metrics.find(row => row.model === 'Stacking')
  const modelMetrics = results?.metrics.filter(row => REQUIRED_PRICE_MODELS.has(row.model)) || []
  const cvMetrics = results?.cv_metrics || []
  const cvSummaryRows = [...REQUIRED_PRICE_MODELS].filter(model => cvMetrics.some(row => row.model === model)).map(model => {
    const rows = cvMetrics.filter(row => row.model === model)
    const summary = key => {
      const values = rows.map(row => row[key]).filter(Number.isFinite)
      if (!values.length) return '—'
      const average = values.reduce((sum, value) => sum + value, 0) / values.length
      const deviation = Math.sqrt(values.reduce((sum, value) => sum + (value - average) ** 2, 0) / values.length)
      return `${fmt(average)} ± ${fmt(deviation)}`
    }
    return [MODEL_NAMES[model] || model, summary('mae'), summary('rmse'), summary('r2')]
  })
  const cvDetailRows = [...cvMetrics]
    .sort((a, b) => a.fold - b.fold || [...REQUIRED_PRICE_MODELS].indexOf(a.model) - [...REQUIRED_PRICE_MODELS].indexOf(b.model))
    .map(row => [row.fold, MODEL_NAMES[row.model] || row.model, fmt(row.n), fmt(row.mae), fmt(row.rmse), fmt(row.r2)])
  const spatialMetrics = results?.spatial_comparison?.metrics.filter(row => REQUIRED_PRICE_MODELS.has(row.model) || row.model === 'GWR') || []
  const predictionValues = (results?.predictions || []).flatMap(row => [row.actual, row.prediction]).filter(Number.isFinite)
  const predictionMin = predictionValues.length ? Math.min(...predictionValues) : 0
  const predictionMax = predictionValues.length ? Math.max(...predictionValues) : 1
  return <div className="rs-grid">
    <Predictor city={city} districts={districts} kinds={kinds} defaultDistrict={defaultDistrict} />
    {results && <>
      <Panel title="Mô hình nào dự đoán sát giá hơn?" note={fmt(results.predictions.length) + ' tin kiểm thử tại ' + city.label + ' — các tin này không được dùng để huấn luyện.'}>
        <Table headers={['Mô hình', 'MAE · sai số TB', 'RMSE · nhạy với sai số lớn', 'R² · mức giải thích']} rows={modelMetrics.map(r => [MODEL_NAMES[r.model] || r.model, fmt(r.mae), fmt(r.rmse), fmt(r.r2)])} />
        <p className="rs-note">MAE và RMSE có đơn vị {UNIT}; hai số này càng thấp càng tốt. R² gần 1 là giải thích biến động tốt; R² gần 0 tương đương đoán theo trung bình, còn số âm kém hơn mốc đó.</p>
        <p className="rs-note">Trên toàn bộ 1.000 tin kiểm thử, mô hình kết hợp có MAE {fmt(stacking?.mae)} {UNIT}. Với phòng 35 m², mức lệch tuyệt đối trung bình tương đương khoảng {fmt((stacking?.mae || 0) * 35)} nghìn đồng/tháng.</p>
        <p className="rs-note">Stacking dùng 5 phần theo nhóm vị trí để tạo dữ liệu huấn luyện cho bước kết hợp các mô hình. Bộ 1.000 tin kiểm thử được giữ riêng để đánh giá cuối cùng.</p>
      </Panel>
      <Panel title="Kiểm định chéo 5 phần theo vị trí" note={`Mỗi lượt giữ lại một phần các khu vực để kiểm tra. Bảng tổng hợp là trung bình ± độ lệch chuẩn qua ${fmt(results.cv_folds)} lượt tại ${city.label}.`} wide>
        <Table headers={['Mô hình', `MAE · ${UNIT}`, `RMSE · ${UNIT}`, 'R²']} rows={cvSummaryRows} />
        <p className="rs-note">MAE và RMSE càng thấp thì sai số càng nhỏ; R² càng cao thì mô hình giải thích biến động giá càng tốt. “±” cho biết kết quả dao động thế nào giữa các lượt.</p>
        <details className="rs-method">
          <summary>Xem điểm số từng lượt kiểm định</summary>
          <Table headers={['Lượt', 'Mô hình', 'Số tin kiểm tra', `MAE · ${UNIT}`, `RMSE · ${UNIT}`, 'R²']} rows={cvDetailRows} />
        </details>
        <p className="rs-note">Các tin cùng khu vực được giữ chung một lượt để hạn chế việc mô hình vừa học vừa kiểm tra trên những địa điểm gần như trùng nhau. Đây là kết quả kiểm định trong tập huấn luyện; bảng phía trên vẫn là đánh giá cuối cùng trên 1.000 tin chưa dùng để huấn luyện.</p>
      </Panel>
      {results.spatial_comparison && <Panel title="Đối chiếu với hồi quy có trọng số địa lý (GWR)" note={`So sánh công bằng trên cùng ${fmt(results.spatial_comparison.n)} tin kiểm thử có vị trí đến cấp đường hoặc phường/xã. GWR dùng ${fmt(results.gwr?.bandwidth_neighbors)} vị trí lân cận, chọn bằng kiểm định chéo ${fmt(results.gwr?.cv_folds)} phần.`}>
        <Table headers={['Mô hình', 'Số tin so sánh', 'MAE', 'RMSE', 'R²']} rows={spatialMetrics.map(row => [MODEL_NAMES[row.model] || row.model, fmt(row.n), fmt(row.mae), fmt(row.rmse), fmt(row.r2)])} />
        <p className="rs-note">Bảng chỉ gồm ba mô hình thành phần, Stacking và GWR. GWR chỉ dùng mẫu có tọa độ đường/phường để tránh coi tọa độ đại diện cấp quận là vị trí chính xác.</p>
      </Panel>}
      <Panel title="Giá dự đoán có gần với giá ghi trong tin không?" note={`Mỗi chấm là một tin dùng để kiểm tra mô hình tại ${city.label}. Chấm càng gần đường chéo thì dự đoán càng sát giá trong tin. Đơn vị: ${UNIT}.`}>
        <div className="rs-tabs">
          <button type="button" aria-pressed={chart === 'actual'} onClick={() => setChart('actual')}>So sánh hai mức giá</button>
          <button type="button" aria-pressed={chart === 'residual'} onClick={() => setChart('residual')}>Xem mức chênh lệch</button>
        </div>
        <p className="rs-chart-hint">{chart === 'actual'
          ? 'Trục ngang: giá ghi trong tin · Trục dọc: giá mô hình dự đoán.'
          : 'Trục ngang: giá mô hình dự đoán · Trục dọc: mức chênh (dự đoán − giá trong tin). Trên 0: dự đoán cao hơn; dưới 0: dự đoán thấp hơn.'}</p>
        <ResponsiveContainer width="100%" height={240}><ScatterChart>
          <CartesianGrid stroke="#e4ece8" />
          <XAxis type="number" dataKey={chart === 'actual' ? 'actual' : 'prediction'}
            domain={chart === 'actual' ? [predictionMin, predictionMax] : ['auto', 'auto']}
            name={chart === 'actual' ? 'Giá trong tin' : 'Giá dự đoán'} />
          <YAxis type="number" dataKey={chart === 'actual' ? 'prediction' : display}
            domain={chart === 'actual' ? [predictionMin, predictionMax] : ['auto', 'auto']}
            name={chart === 'actual' ? 'Giá dự đoán' : 'Mức chênh'} />
          <Tooltip formatter={value => `${fmt(Number(value))} ${UNIT}`} />
          {chart === 'residual' && <ReferenceLine y={0} stroke={BLUE} />}
          {chart === 'actual' && <Scatter name="Dự báo trùng giá trong tin"
            data={[{ actual: predictionMin, prediction: predictionMin }, { actual: predictionMax, prediction: predictionMax }]}
            line={{ stroke: '#64748b', strokeWidth: 2, strokeDasharray: '5 4' }}
            shape={() => null} fill="transparent" isAnimationActive={false} />}
          <Scatter name="Mô hình kết hợp" data={results.predictions} fill={GREEN} fillOpacity={.48} isAnimationActive={false} />
        </ScatterChart></ResponsiveContainer>
        <LegendKey items={chart === 'actual' ? [
          { color: GREEN, label: 'Một chấm: một tin kiểm thử', shape: 'dot' },
          { color: '#64748b', label: 'Đường tham chiếu: dự đoán trùng giá ghi trong tin', shape: 'line' },
        ] : [
          { color: GREEN, label: 'Một chấm: một tin kiểm thử', shape: 'dot' },
          { color: BLUE, label: 'Đường 0: dự đoán đúng bằng giá ghi trong tin', shape: 'line' },
        ]} />
      </Panel>
      {results.shap_summary && <Panel title="Vì sao mô hình dự đoán mức giá này?" note={`Biểu đồ tóm tắt ${fmt(results.shap_summary.shown_samples)} tin mẫu trong ${fmt(results.shap_summary.test_samples)} tin kiểm tra tại ${city.label}.`} wide>
        <ShapSummaryPlot summary={results.shap_summary} />
        <details className="rs-method">
          <summary>Cách phân tích (dành cho phần thuyết trình)</summary>
          <p>Nhóm dùng SHAP (TreeSHAP) để chia mức thay đổi giá dự đoán cho từng yếu tố trong mô hình kết hợp Stacking. Phần trăm trên biểu đồ là mức tác động ước tính so với mốc tham chiếu của mô hình; các phần trăm không cộng trực tiếp thành tổng giá.</p>
          <p className="rs-note">Biểu đồ lấy {fmt(results.shap_summary.shown_samples)} tin đại diện để dễ quan sát. Mô hình được đánh giá trên toàn bộ {fmt(results.shap_summary.test_samples)} tin kiểm tra. SHAP giải thích cách mô hình đưa ra dự đoán, không chứng minh yếu tố đó là nguyên nhân thực tế làm giá thay đổi.</p>
        </details>
      </Panel>}
    </>}
  </div>
}

function PriceAnomaliesView({ cityId, city, rows, response, page, onPage, onRetry }) {
  if (response.cityId !== cityId) {
    return <Panel title="Phòng có giá khác biệt" note={`Đang chấm điểm các tin lịch sử tại ${city.label} bằng Isolation Forest.`} wide>
      <p role="status">Đang phân tích tin đăng…</p>
    </Panel>
  }
  if (response.error) {
    return <Panel title="Phòng có giá khác biệt" wide>
      <p role="alert">{response.error}</p><button type="button" onClick={onRetry}>Thử lại</button>
    </Panel>
  }

  const includedIds = new Set(rows.map(row => row.id))
  const flagged = (response.data?.data || []).filter(row => includedIds.has(row.id))
  const pageSize = 20
  const pages = Math.max(1, Math.ceil(flagged.length / pageSize))
  const visible = flagged.slice((page - 1) * pageSize, page * pageSize)
  const tableRows = visible.map(row => {
    const deviation = row.deviation_percent
    const direction = deviation >= 0 ? 'cao hơn' : 'thấp hơn'
    const reason = `Đơn giá ${direction} trung vị quận/huyện ${fmt(Math.abs(deviation))}%; tổ hợp đơn giá, diện tích và độ lệch khu vực có điểm bất thường ${fmt(row.score)}.`
    return [
      row.id,
      `${kindLabel(row.kind)} · ${row.district}`,
      `${money.format(row.price_vnd)} đ/tháng`,
      `${fmt(row.area_m2)} m²`,
      `${fmt(row.unit_price)} ${UNIT}`,
      `${fmt(row.district_reference)} ${UNIT}`,
      `${deviation > 0 ? '+' : ''}${fmt(deviation)}%`,
      fmt(row.score),
      reason,
    ]
  })

  return <Panel title={`Phòng có giá khác biệt tại ${city.label}`}
    note="Dữ liệu lịch sử từ bộ 5.000 tin thuê (2015–2022), được chấm điểm bằng mô hình Isolation Forest đã huấn luyện. Đây không phải danh sách tin đăng mới theo thời gian thực."
    wide>
    <dl className="rs-stats">
      <div><dt>Số tin được chấm điểm</dt><dd>{fmt(response.data.total_evaluated)}</dd></div>
      <div><dt>Bị thuật toán gắn cờ tại thành phố</dt><dd>{fmt(response.data.flagged)}</dd></div>
      <div><dt>Khớp bộ lọc hiện tại</dt><dd>{fmt(flagged.length)}</dd></div>
    </dl>
    <div className="rs-prediction">
      <strong>Vì sao những tin này bị đánh dấu?</strong>
      <p>Isolation Forest không cần nhãn “tin sai”. Mô hình cô lập từng tin dựa trên tổ hợp log đơn giá/m², log diện tích và log tỷ lệ đơn giá so với trung vị quận/huyện. Điểm dưới {fmt(response.data.threshold)} được gắn cờ; điểm càng thấp thì tổ hợp càng ít gặp.</p>
      <p className="rs-note">Cột “Lệch trung vị” cho biết đơn giá cao hoặc thấp hơn mốc quận/huyện bao nhiêu phần trăm. Đây là dấu hiệu giúp đọc kết quả, không phải kết luận nguyên nhân hay bằng chứng tin sai.</p>
    </div>
    <Table headers={['Mã mẫu', 'Loại hình · khu vực', 'Giá thuê tháng', 'Diện tích', 'Đơn giá/m²', 'Trung vị khu vực', 'Lệch trung vị', 'Điểm IF', 'Lý do gắn cờ']}
      rows={tableRows} />
    {!flagged.length && <p className="rs-note">Không có tin bị gắn cờ khớp bộ lọc đang chọn.</p>}
    {flagged.length > pageSize && <div className="rs-pagination">
      <button type="button" disabled={page <= 1} onClick={() => onPage(page - 1)}>Trang trước</button>
      <span>Trang {page}/{pages}</span>
      <button type="button" disabled={page >= pages} onClick={() => onPage(page + 1)}>Trang sau</button>
    </div>}
  </Panel>
}

function kindLabel(kind) {
  return ({ room: 'Phòng trọ', apartment: 'Căn hộ', house: 'Nhà nguyên căn', other: 'Loại hình khác' })[kind] || kind
}

function Listings({ rows, kinds, page, onPage }) {
  const size = 12
  const pages = Math.max(1, Math.ceil(rows.length / size))
  return <Panel title="Tin cho thuê trong bộ dữ liệu" note="Dữ liệu lịch sử dùng cho phân tích. Khu vực được giữ ở mức đường, phường hoặc quận.">
    <Table headers={['Loại hình và khu vực', 'Tháng đăng', 'Giá thuê tháng', 'Diện tích', 'Đơn giá']} rows={rows.slice((page - 1) * size, page * size).map(r => [
      <div><strong>{kinds[r.kind]} · {r.district}</strong><br /><span>{[r.street, r.ward].filter(Boolean).join(', ') || LOCATION[r.geocode_level]}</span></div>,
      r.posted_at.slice(0, 7), fmt(r.price_vnd) + ' đ', fmt(r.area_m2) + ' m²', fmt(r.unit_price) + ' ' + UNIT,
    ])} />
    <div className="rs-pagination"><button type="button" disabled={page <= 1} onClick={() => onPage(page - 1)}>Trang trước</button><span>Trang {page}/{pages}</span>
      <button type="button" disabled={page >= pages} onClick={() => onPage(page + 1)}>Trang sau</button>
    </div>
  </Panel>
}

export default function RentalStudy() {
  const [cityId, setCityId] = useState('hn')
  const [view, setView] = useState('overview')
  const [district, setDistrict] = useState('')
  const [kind, setKind] = useState('')
  const [price, setPrice] = useState('')
  const [page, setPage] = useState(1)
  const [meta, setMeta] = useState(null)
  const [data, setData] = useState(null)
  const [results, setResults] = useState(null)
  const [error, setError] = useState('')
  const [resultError, setResultError] = useState('')
  const [anomalyState, setAnomalyState] = useState({ cityId: null, data: null, error: '' })
  const [anomalyPage, setAnomalyPage] = useState(1)
  const [revision, setRevision] = useState(0)
  const cached = useRef(new Map())
  useEffect(() => {
    const signal = new AbortController()
    get('/meta', { signal: signal.signal }).then(setMeta).catch(e => { if (e.name !== 'AbortError') setError(e.message) })
    return () => signal.abort()
  }, [revision])
  useEffect(() => {
    const request = new AbortController()
    const load = (path, set, onError) => {
      if (cached.current.has(path)) {
        set(cached.current.get(path))
      } else {
        get(path, { signal: request.signal }).then(value => { cached.current.set(path, value); set(value) })
          .catch(e => { if (e.name !== 'AbortError') onError(e.message) })
      }
    }
    load('/cities/' + cityId, setData, setError)
    load('/cities/' + cityId + '/results', setResults, setResultError)
    return () => request.abort()
  }, [cityId, revision])
  useEffect(() => {
    if (view !== 'anomalies') return
    const request = new AbortController()
    get('/cities/' + cityId + '/price-anomalies', { signal: request.signal })
      .then(data => setAnomalyState({ cityId, data, error: '' }))
      .catch(e => {
        if (e.name !== 'AbortError') setAnomalyState({ cityId, data: null, error: e.message })
      })
    return () => request.abort()
  }, [cityId, view, revision])
  const rows = useMemo(() => (data?.rows || []).filter(r => (!district || r.district === district) && (!kind || r.kind === kind) && (
    !price || (price === 'under3' && r.price_vnd < 3_000_000) || (price === 'from3to7' && r.price_vnd >= 3_000_000 && r.price_vnd <= 7_000_000)
    || (price === 'over7' && r.price_vnd > 7_000_000)
  )), [data, district, kind, price])
  const city = meta?.cities.find(item => item.id === cityId)
  function switchCity(id) {
    if (id === cityId) return
    setData(null); setResults(null); setDistrict(''); setPage(1); setAnomalyPage(1); setError(''); setResultError(''); setCityId(id)
  }
  function retry() {
    cached.current.clear(); setError(''); setResultError(''); setRevision(current => current + 1)
  }
  function filter(set) {
    return event => { set(event.target.value); setPage(1); setAnomalyPage(1) }
  }
  return <section className="rental-study" aria-labelledby="rs-heading">
    {meta && city && <>
      <nav className="housing-city-switch" aria-label="Chọn thành phố">{[...meta.cities].sort((a, b) => ['hn', 'hcm', 'dn'].indexOf(a.id) - ['hn', 'hcm', 'dn'].indexOf(b.id)).map(c => <button key={c.id} type="button" aria-pressed={c.id === cityId} onClick={() => switchCity(c.id)}>{c.label}<small>{fmt(c.n)} tin</small></button>)}</nav>
    </>}
    <header className="housing-page-heading">
      <h2 id="rs-heading">Dữ liệu nhà ở {city?.label || 'ba thành phố'}</h2>
      {meta && <p>Nguồn: Vietnam House Rent Dataset (Kaggle) · Tin cho thuê lịch sử {meta.period[0]}–{meta.period[1]}</p>}
    </header>
    {error && <p role="alert">{error} <button type="button" onClick={retry}>Thử lại</button></p>}
    {meta && <nav className="housing-navigation" aria-label="Nội dung phân tích">{Object.entries(TABS).map(([tab, name]) => <button key={tab} type="button" aria-pressed={view === tab} onClick={() => setView(tab)}>{name}</button>)}</nav>}
    {!error && (!meta || !data) && <p role="status">Đang tải dữ liệu thuê…</p>}
    {meta && data && city && <>
      <div className="rs-filters">
        <label>Quận/huyện <select value={district} onChange={filter(setDistrict)}><option value="">Tất cả quận/huyện</option>{data.districts.map(d => <option key={d}>{d}</option>)}</select></label>
        <label>Loại hình <select value={kind} onChange={filter(setKind)}><option value="">Tất cả loại hình</option>{Object.entries(meta.kinds).map(([id, name]) => <option key={id} value={id}>{name}</option>)}</select></label>
        <label>Giá thuê tháng <select value={price} onChange={filter(setPrice)}><option value="">Tất cả khoảng giá</option><option value="under3">Dưới 3 triệu</option><option value="from3to7">3–7 triệu</option><option value="over7">Trên 7 triệu</option></select></label>
      </div>
      <dl className="rs-stats housing-live-stats" aria-live="polite">
        <div><dt>Số tin đang xét</dt><dd>{fmt(rows.length)}</dd></div>
        <div><dt>Giá thuê trung vị</dt><dd>{fmt(median(rows.map(r => r.price_vnd)))} <small>đ/tháng</small></dd></div>
        <div><dt>Đơn giá trung vị</dt><dd>{fmt(median(rows.map(r => r.unit_price)))} <small>{UNIT}</small></dd></div>
      </dl>
      {resultError && <p role="status">{resultError} <button type="button" onClick={retry}>Thử lại</button></p>}
      {!rows.length && view !== 'models' && <p role="status">Không có tin phù hợp. Hãy đổi bộ lọc.</p>}
      {view === 'overview' && <Overview rows={rows} city={city} meta={meta} />}
      {view === 'districts' && <Districts rows={rows} />}
      {view === 'market' && <Market rows={rows} kinds={meta.kinds} results={results} />}
      {view === 'anomalies' && <PriceAnomaliesView key={cityId} cityId={cityId} city={city} rows={rows}
        response={anomalyState} page={anomalyPage} onPage={setAnomalyPage} onRetry={retry} />}
      {view === 'gis' && <GIS key={cityId} city={city} rows={rows} campuses={data.campuses} results={results} />}
      {view === 'models' && <Models key={cityId} city={city} districts={data.districts} kinds={meta.kinds} results={results} defaultDistrict={district} />}
      {view === 'listings' && <Listings rows={rows} kinds={meta.kinds} page={page} onPage={setPage} />}
    </>}
    {meta && <footer className="rs-note">Nguồn <a href={meta.source.source}>Vietnam House Rent Dataset</a> ({meta.source.source_license}). Ranh giới quận/huyện năm {meta.source.boundary_year} theo <a href={meta.source.boundaries}>geoBoundaries</a>. Đường và trường đại học theo <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>.</footer>}
  </section>
}
