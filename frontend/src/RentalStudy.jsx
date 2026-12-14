import { useEffect, useMemo, useRef, useState } from 'react'
import { Bar, BarChart, CartesianGrid, ComposedChart, Legend, Line, ReferenceLine, ResponsiveContainer, Scatter, ScatterChart, Tooltip, Treemap, XAxis, YAxis } from 'recharts'
import { CircleMarker, MapContainer, Popup, Rectangle, TileLayer } from 'react-leaflet'
import 'leaflet/dist/leaflet.css'
import './HousingDashboard.css'

const API = 'http://localhost:8000/api/rental-study'
const UNIT = 'nghìn đ/m²/tháng'
const TABS = { market: 'Phân tích và trực quan hóa', gis: 'Bản đồ', models: 'Học máy · dự đoán giá', listings: 'Danh sách tin' }
const MODEL_NAMES = {
  'Trung vị quận': 'Mốc so sánh · giá trung vị của quận',
  OLS: 'Hồi quy tuyến tính (OLS)',
  'Cây hồi quy': 'Cây quyết định',
  'k-NN': 'k láng giềng gần nhất (k-NN)',
  XGBoost: 'XGBoost · cây tăng cường',
  LightGBM: 'LightGBM · cây tăng cường nhanh',
  CatBoost: 'CatBoost · cây tăng cường cho dữ liệu phân loại',
  Stacking: 'Mô hình kết hợp (Stacking)',
}
const LOCATION = { street: 'Cấp đường', ward: 'Cấp phường/xã', district: 'Cấp quận/huyện', unmatched: 'Chưa định vị' }
const AMENITIES = { furnished: 'Nội thất', air_conditioned: 'Điều hòa', private_bathroom: 'Vệ sinh riêng', parking: 'Chỗ để xe' }
const CITY_NAMES = { hn: 'Hà Nội', hcm: 'TP.HCM', dn: 'Đà Nẵng' }
const LABELS = { year: 'Năm đăng', month: 'Tháng đăng', area_m2: 'Diện tích', city: 'Thành phố', district: 'Quận/huyện', kind: 'Loại hình', unit_price: 'Đơn giá thuê', price_vnd: 'Giá thuê tháng', log_area: 'Log diện tích', year_centered: 'Năm đăng (đã trừ mốc)', center_km: 'Khoảng cách đến trung tâm', university_km: 'Khoảng cách đến đại học', universities_1km: 'Số cơ sở đại học trong 1 km', ...AMENITIES }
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
  return <Table headers={['Chỉ tiêu', ...names]} rows={variables.map((a, i) => [names[i], ...variables.map(b => {
    const r = correlation(a, b)
    return <span className="rs-matrix-value" style={{ background: r < 0 ? 'rgba(182,80,49,' + Math.abs(r) * 0.35 + ')' : 'rgba(20,115,82,' + Math.abs(r) * 0.35 + ')' }}>{fmt(r)}</span>
  })])} />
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
      {group === 'district' && <p className="rs-note">Hiển thị tối đa 10 quận/huyện có nhiều tin nhất trong bộ lọc.</p>}
    </Panel>
    <Panel title="Tỷ trọng nguồn cung theo quận" note={'Diện tích ô là số tin. Xanh đậm hơn thể hiện đơn giá trung vị cao hơn (' + UNIT + ').'}>
      {locations.length > 0 && <ResponsiveContainer width="100%" height={250}><Treemap data={locations} dataKey="value" stroke="#fff" content={<PriceTree />} isAnimationActive={false} /></ResponsiveContainer>}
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

function gridCells(rows) {
  const grid = 0.015
  const cells = new Map()
  for (const r of rows) {
    if (!Number.isFinite(r.latitude) || r.geocode_level === 'district') continue
    const y = Math.floor(r.latitude / grid)
    const x = Math.floor(r.longitude / grid)
    const k = y + ',' + x
    if (!cells.has(k)) cells.set(k, { k, bounds: [[y * grid, x * grid], [(y + 1) * grid, (x + 1) * grid]], prices: [] })
    cells.get(k).prices.push(r.unit_price)
  }
  return [...cells.values()].filter(cell => cell.prices.length >= 10).map(cell => ({ ...cell, median: median(cell.prices) }))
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

function RentMap({ city, rows, clusters, mode }) {
  const cells = useMemo(() => gridCells(rows), [rows])
  const points = useMemo(() => mode === 'clusters' ? spatialPoints(rows, clusters?.members) : [], [mode, rows, clusters])
  const fill = v => v >= 200 ? '#0d624a' : v >= 120 ? '#3c9272' : '#8ccbb0'
  return <>
    <MapContainer key={city.id} center={city.center} zoom={11} className="rs-map" scrollWheelZoom={false}>
      <TileLayer url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png" attribution="&copy; <a href='https://www.openstreetmap.org/copyright'>OpenStreetMap</a>" />
      <CircleMarker center={city.center} radius={6} pathOptions={{ color: BLUE, fillOpacity: 1 }}><Popup>{city.landmark} · mốc trung tâm</Popup></CircleMarker>
      {mode === 'heat' && cells.map(c => <Rectangle key={c.k} bounds={c.bounds} pathOptions={{ color: fill(c.median), fillOpacity: .62, weight: 1 }}>
        <Popup>{fmt(c.prices.length)} tin · Trung vị {fmt(c.median)} {UNIT}</Popup></Rectangle>)}
      {mode === 'clusters' && points.map(p => <CircleMarker key={p.k} center={[p.lat, p.lon]} radius={Math.min(10, 3 + Math.sqrt(p.count))} pathOptions={{ color: CLUSTER[p.n - 1], fillOpacity: .6, weight: 1 }}>
        <Popup>Cụm {p.n} · {p.district} · {fmt(p.count)} tin</Popup></CircleMarker>)}
    </MapContainer>
    {mode === 'heat' ? <p className="rs-note">{fmt(cells.length)} ô có ít nhất 10 tin ở cấp đường hoặc phường. Đơn giá trung vị theo 3 mức dưới 120, 120–199 và từ 200 {UNIT}.</p>
      : <p className="rs-note">Mỗi màu đánh dấu một cụm. Các vị trí được định vị ở cấp đường, phường hoặc quận.</p>}
  </>
}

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
    <Tooltip formatter={v => fmt(v)} /><Scatter name="Tin thuê" data={points} fill={GREEN} fillOpacity={.44} isAnimationActive={false} />
    <Scatter name="Xu hướng" data={trend} line={{ stroke: BLUE, strokeWidth: 2 }} shape={() => null} isAnimationActive={false} />
  </ScatterChart></ResponsiveContainer>
}

function GIS({ city, rows, results, campuses }) {
  const [mode, setMode] = useState('heat')
  const cluster = results?.clusters
  return <div className="rs-grid">
    <Panel title="Bản đồ không gian giá thuê" note={city.landmark + ' là điểm mốc trung tâm. Khoảng cách được tính theo đường chim bay.'} wide>
      <div className="rs-tabs" aria-label="Lớp bản đồ">
        <button type="button" aria-pressed={mode === 'heat'} onClick={() => setMode('heat')}>Đơn giá trung vị</button>
        {cluster && <button type="button" aria-pressed={mode === 'clusters'} onClick={() => setMode('clusters')}>Cụm không gian</button>}
      </div>
      <RentMap city={city} rows={rows} clusters={cluster} mode={mode} />
    </Panel>
    {['university_km', 'center_km'].map(feature => <Panel key={feature} title={label(feature)} note={'Trục ngang là km, trục dọc là ' + UNIT + '. Đường xanh là xu hướng trong mẫu hiển thị.'}>
      <Relation rows={rows} feature={feature} />
    </Panel>)}
    <Panel title="Độ chi tiết khi định vị" note="Vị trí là điểm đại diện của đường, phường hoặc quận được đối chiếu. Mỗi mức có độ chính xác khác nhau.">
      <Table headers={['Cấp định vị', 'Số tin đang xét', 'Tỷ lệ']} rows={groupBy(rows, 'geocode_level').map(([id, items]) => [
        LOCATION[id], fmt(items.length), fmt(100 * items.length / rows.length) + '%',
      ])} />
      <details><summary>Danh sách {fmt(campuses.length)} cơ sở đại học từ OSM</summary><ul>{campuses.map(name => <li key={name}>{name}</li>)}</ul></details>
    </Panel>
    {cluster && <Panel title="Phân cụm K-means" note={'Chuẩn hóa tọa độ và log đơn giá. Thành phố này chọn k = ' + cluster.k + ' theo silhouette ' + fmt(cluster.silhouette) + '.'}>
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

function Models({ city, districts, results, kinds, defaultDistrict }) {
  const [chart, setChart] = useState('actual')
  const display = chart === 'actual' ? 'actual' : 'residual'
  const stacking = results?.all_metrics.find(row => row.model === 'Stacking')
  return <div className="rs-grid">
    <Predictor city={city} districts={districts} kinds={kinds} defaultDistrict={defaultDistrict} />
    {results && <>
      <Panel title="Mô hình nào dự đoán sát giá hơn?" note={'Bảng dùng các tin kiểm thử tại ' + city.label + ' — những tin mô hình chưa thấy trong lúc học.'}>
        <Table headers={['Mô hình', 'MAE · sai số TB', 'RMSE · nhạy với sai số lớn', 'R² · mức giải thích']} rows={results.metrics.map(r => [MODEL_NAMES[r.model] || r.model, fmt(r.mae), fmt(r.rmse), fmt(r.r2)])} />
        <p className="rs-note">MAE và RMSE có đơn vị {UNIT}; hai số này càng thấp càng tốt. R² gần 1 là giải thích biến động tốt; R² gần 0 tương đương đoán theo trung bình, còn số âm kém hơn mốc đó.</p>
        <p className="rs-note">Trên toàn bộ 1.000 tin kiểm thử, mô hình kết hợp có MAE {fmt(stacking?.mae)} {UNIT}. Với phòng 35 m², mức lệch tuyệt đối trung bình tương đương khoảng {fmt((stacking?.mae || 0) * 35)} nghìn đồng/tháng.</p>
      </Panel>
      <Panel title="So sánh dự báo với giá trong tin" note={'Đơn vị ' + UNIT + '. Điểm càng gần đường chéo thì dự báo càng sát giá được ghi trong tin.'}>
        <div className="rs-tabs">
          <button type="button" aria-pressed={chart === 'actual'} onClick={() => setChart('actual')}>Giá dự báo và giá trong tin</button>
          <button type="button" aria-pressed={chart === 'residual'} onClick={() => setChart('residual')}>Sai số dự báo</button>
        </div>
        <ResponsiveContainer width="100%" height={240}><ScatterChart>
          <CartesianGrid stroke="#e4ece8" />
          <XAxis type="number" dataKey={chart === 'actual' ? 'actual' : 'prediction'} name={chart === 'actual' ? 'Quan sát' : 'Dự báo'} />
          <YAxis type="number" dataKey={chart === 'actual' ? 'prediction' : display} name={chart === 'actual' ? 'Dự báo' : 'Phần dư'} />
          <Tooltip formatter={v => fmt(v)} />
          {chart === 'residual' && <ReferenceLine y={0} stroke={BLUE} />}
          <Scatter name="Mô hình kết hợp" data={results.predictions} fill={GREEN} fillOpacity={.48} isAnimationActive={false} />
        </ScatterChart></ResponsiveContainer>
      </Panel>
      <Panel title="Hồi quy tuyến tính (OLS): kiểm tra mối liên hệ" note={'Phân tích này giúp diễn giải xu hướng khi giữ các yếu tố khác cố định; không phải mô hình dự đoán chính. R² hiệu chỉnh = ' + fmt(results.ols.adjusted_r2) + '. Kiểm định Breusch–Pagan về độ phân tán sai số có p = ' + pValue(results.ols.breusch_pagan_p) + '; sai số chuẩn dùng ' + results.ols.se + '.'} wide>
        <Table headers={['Yếu tố', 'Hệ số ước tính', 'Khoảng tin cậy 95%', 'Thay đổi mỗi km (%)', 'VIF · trùng lặp thông tin']} rows={results.ols.coefficients.map(r => [
          label(r.term), fmt(r.estimate), fmt(r.low) + ' đến ' + fmt(r.high), fmt(r.percent_per_km), fmt(results.ols.vif.find(v => v.term === r.term)?.vif),
        ])} />
        <p className="rs-note">Hệ số dương cho thấy yếu tố đi cùng đơn giá cao hơn trong mô hình; hệ số âm đi cùng đơn giá thấp hơn. Khoảng tin cậy rộng hoặc chứa 0 thì cần thận trọng khi kết luận.</p>
      </Panel>
      <Panel title="Yếu tố nào ảnh hưởng đến độ chính xác?" note="Hệ thống xáo trộn từng yếu tố trên tập kiểm thử. MAE tăng nghĩa là dự báo sai hơn khi mất thông tin đó.">
        <Table headers={['Yếu tố', 'Mức thay đổi sai số MAE']} rows={results.importance.slice(0, 6).map(r => [label(r.feature), fmt(r.delta_mae)])} />
        <p className="rs-note">Thử nghiệm riêng với tiện ích trên cây quyết định: MAE là {fmt(results.ablation.mae_without_amenities)} khi bỏ thông tin tiện ích và {fmt(results.ablation.mae_with_amenities)} khi có thông tin này.</p>
        <details><summary>Xem sai số theo quận, loại hình và cấp định vị</summary>
          {Object.entries(results.errors).map(([group, items]) => <Table key={group} headers={[{ district: 'Quận/huyện', kind: 'Loại hình', geocode_level: 'Cấp định vị' }[group], 'Số mẫu', 'MAE']}
            rows={items.map(r => [(kinds[r.group] || LOCATION[r.group] || r.group), fmt(r.n), fmt(r.mae)])} />)}
        </details>
      </Panel>
      <Panel title="Các tin có đặc điểm khác biệt" note={'Isolation Forest đánh dấu ' + fmt(results.anomalies.flagged) + ' trong ' + fmt(results.anomalies.n) + ' tin kiểm thử. Đây là gợi ý để xem lại, không khẳng định tin sai; điểm càng thấp thì tin càng khác số đông.'}>
        <Table headers={['Mã mẫu', 'Quận/huyện', 'Đơn giá', 'Điểm']} rows={results.anomalies.examples.map(r => [r.id, r.district, fmt(r.unit_price), fmt(r.score)])} />
      </Panel>
    </>}
  </div>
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
  const [cityId, setCityId] = useState('hcm')
  const [view, setView] = useState('market')
  const [district, setDistrict] = useState('')
  const [kind, setKind] = useState('')
  const [price, setPrice] = useState('')
  const [page, setPage] = useState(1)
  const [meta, setMeta] = useState(null)
  const [data, setData] = useState(null)
  const [results, setResults] = useState(null)
  const [error, setError] = useState('')
  const [resultError, setResultError] = useState('')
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
  const rows = useMemo(() => (data?.rows || []).filter(r => (!district || r.district === district) && (!kind || r.kind === kind) && (
    !price || (price === 'under3' && r.price_vnd < 3_000_000) || (price === 'from3to7' && r.price_vnd >= 3_000_000 && r.price_vnd <= 7_000_000)
    || (price === 'over7' && r.price_vnd > 7_000_000)
  )), [data, district, kind, price])
  const city = meta?.cities.find(item => item.id === cityId)
  function switchCity(id) {
    if (id === cityId) return
    setData(null); setResults(null); setDistrict(''); setPage(1); setError(''); setResultError(''); setCityId(id)
  }
  function retry() {
    cached.current.clear(); setError(''); setResultError(''); setRevision(current => current + 1)
  }
  function filter(set) {
    return event => { set(event.target.value); setPage(1) }
  }
  return <section className="rental-study" aria-labelledby="rs-heading">
    <header className="rs-heading">
      <h2 id="rs-heading">Phân tích giá thuê nhà</h2>
      {meta && <p>{fmt(meta.total)} tin cho thuê · Hà Nội, TP.HCM và Đà Nẵng · {meta.period.join('–')}</p>}
    </header>
    {error && <p role="alert">{error} <button type="button" onClick={retry}>Thử lại</button></p>}
    {meta && <>
      <nav className="rs-tabs rs-cities" aria-label="Thành phố">{meta.cities.map(c => <button key={c.id} type="button" aria-pressed={c.id === cityId} onClick={() => switchCity(c.id)}>{c.label} <small>{fmt(c.n)} tin</small></button>)}</nav>
      <nav className="rs-tabs" aria-label="Nội dung phân tích">{Object.entries(TABS).map(([tab, name]) => <button key={tab} type="button" aria-pressed={view === tab} onClick={() => setView(tab)}>{name}</button>)}</nav>
    </>}
    {!error && (!meta || !data) && <p role="status">Đang tải dữ liệu thuê…</p>}
    {meta && data && city && <>
      <div className="rs-filters">
        <label>Quận/huyện <select value={district} onChange={filter(setDistrict)}><option value="">Tất cả quận/huyện</option>{data.districts.map(d => <option key={d}>{d}</option>)}</select></label>
        <label>Loại hình <select value={kind} onChange={filter(setKind)}><option value="">Tất cả loại hình</option>{Object.entries(meta.kinds).map(([id, name]) => <option key={id} value={id}>{name}</option>)}</select></label>
        <label>Giá thuê tháng <select value={price} onChange={filter(setPrice)}><option value="">Tất cả khoảng giá</option><option value="under3">Dưới 3 triệu</option><option value="from3to7">3–7 triệu</option><option value="over7">Trên 7 triệu</option></select></label>
      </div>
      <dl className="rs-stats" aria-live="polite">
        <div><dt>Số tin đang xét</dt><dd>{fmt(rows.length)}</dd></div>
        <div><dt>Giá thuê trung vị</dt><dd>{fmt(median(rows.map(r => r.price_vnd)))} <small>đ/tháng</small></dd></div>
        <div><dt>Đơn giá trung vị</dt><dd>{fmt(median(rows.map(r => r.unit_price)))} <small>{UNIT}</small></dd></div>
      </dl>
      {resultError && <p role="status">{resultError} <button type="button" onClick={retry}>Thử lại</button></p>}
      {!rows.length && view !== 'models' && <p role="status">Không có tin phù hợp. Hãy đổi bộ lọc.</p>}
      {view === 'market' && <Market rows={rows} kinds={meta.kinds} results={results} />}
      {view === 'gis' && <GIS key={cityId} city={city} rows={rows} campuses={data.campuses} results={results} />}
      {view === 'models' && <Models key={cityId} city={city} districts={data.districts} kinds={meta.kinds} results={results} defaultDistrict={district} />}
      {view === 'listings' && <Listings rows={rows} kinds={meta.kinds} page={page} onPage={setPage} />}
    </>}
    {meta && <footer className="rs-note">Nguồn <a href={meta.source.source}>Vietnam House Rent Dataset</a> ({meta.source.source_license}). Ranh giới quận/huyện năm {meta.source.boundary_year} theo <a href={meta.source.boundaries}>geoBoundaries</a>. Đường và trường đại học theo <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>.</footer>}
  </section>
}
