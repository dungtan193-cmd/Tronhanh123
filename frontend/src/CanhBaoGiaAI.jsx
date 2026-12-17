import React, { useEffect, useState } from 'react';

const API = 'http://localhost:8000/api/housing-ai-v2';
const money = v => Number(v).toLocaleString('vi-VN',{maximumFractionDigits:0})+' đ';
const warnings = {
  UNUSUALLY_CHEAP: 'Giá thuê thấp bất thường. Hãy xác minh chủ trọ trước khi đặt cọc.',
  UNUSUALLY_EXPENSIVE: 'Giá thuê cao bất thường. Nên so sánh với các phòng khác.',
  ISOLATION_FOREST_ANOMALY: 'Tin đăng có dấu hiệu bất thường. Hãy kiểm tra kỹ thông tin.'
};

export default function CanhBaoGiaAI({ roomId }) {
  const [result, setResult] = useState(null);
  const [estimate, setEstimate] = useState(null);
  const [explain, setExplain] = useState(false);
  const [rows, setRows] = useState([]);
  const [error, setError] = useState('');
  const [status, setStatus] = useState('loading');

  useEffect(() => {
    if (!roomId) return;
    const controller = new AbortController();
    setResult(null);
    setExplain(false); setRows([]); setError('');
    setEstimate(null);
    setStatus('loading');
    async function load() {
      try {
        const response = await fetch(`${API}/rooms/${roomId}/anomaly`, {
          credentials: 'include',
          signal: controller.signal,
          cache: 'no-store'
        });
        if (!response.ok) throw new Error('API unavailable');
        const payload = await response.json();
        const data = payload.data ?? payload.anomaly ?? payload;
        if (payload.success === false || !data.warning_type) throw new Error('No analysis');
        if (!controller.signal.aborted) {
          setResult(data);
          setStatus('ready');
        }
      } catch (error) {
        if (!controller.signal.aborted) setStatus('unavailable');
      }
    }
    load();
    fetch(`${API}/rooms/${roomId}/predict`, {signal: controller.signal})
      .then(r => { if (!r.ok) throw Error('Unavailable'); return r.json(); })
      .then(r => { if (!controller.signal.aborted) setEstimate(r); })
      .catch(() => {});
    return () => controller.abort();
  }, [roomId]);

  useEffect(() => {
    if (!roomId || !explain) return;
    const controller = new AbortController();
    setRows([]); setError('');
    fetch(`${API}/shap/stacking/local/${roomId}`, {credentials:'include', signal:controller.signal})
      .then(r=>{if(!r.ok)throw Error(`API ${r.status}`);return r.json();})
      .then(r=>{if(!controller.signal.aborted)setRows(r);})
      .catch(e=>{if(!controller.signal.aborted)setError(e.message);});
    return ()=>controller.abort();
  }, [roomId, explain]);
  if (!roomId) return null;
  if (status !== 'ready') return <p>{status === 'loading' ? 'Đang kiểm tra giá thuê...' : 'Chưa có kết quả kiểm tra giá thuê.'}</p>;
  const warning = warnings[result.warning_type];

  const ratio = Number(result.district_price_ratio);
  return (
    <section style={{ padding: 16, margin: '16px 0', border: '1px solid #cbd5e1', borderRadius: 12, background: '#fff', color: '#172033' }}>
      <h3 style={{marginTop:0}}>Định giá tham khảo</h3><strong style={{color:warning?'#b45309':'#166534'}}>{warning || 'Chưa phát hiện dấu hiệu bất thường'}</strong>
      {estimate && <p>Giá thuê tham khảo: <strong>{Number(estimate.predictions.Stacking).toLocaleString('vi-VN', {maximumFractionDigits:0})} đ/tháng</strong></p>}
      {!estimate && <p>Chưa có kết quả định giá.</p>}
      {result.district_price_ratio != null && Number.isFinite(ratio) && ratio > 0 && ratio < 1 && (
        <p>Thấp hơn giá tham chiếu khu vực {((1 - ratio) * 100).toFixed(1)}%.</p>
      )}
      <button type="button" onClick={()=>setExplain(v=>!v)} style={{padding:'9px 14px',border:0,borderRadius:6,background:'#1d4ed8',color:'white',cursor:'pointer'}}>{explain?'Ẩn giải thích':'Vì sao có mức giá này?'}</button>
      {explain && <div style={{marginTop:12}}>{error ? <p>Chưa thể giải thích giá: {error}</p> : rows.length ? <><Waterfall rows={rows}/><div style={{overflowX:'auto'}}><table style={{width:'100%',textAlign:'left'}}><thead><tr><th>Yếu tố</th><th>Đóng góp (VNĐ)</th><th>Tỷ trọng (%)</th></tr></thead><tbody>{[...rows].sort((a,b)=>Math.abs(b.shap_vnd)-Math.abs(a.shap_vnd)).map(r=><tr key={r.feature}><td>{label(r.feature)}</td><td>{money(r.shap_vnd)}</td><td>{Number(r.contribution_percent).toFixed(2)}%</td></tr>)}</tbody></table></div></> : <p>Đang tính mức đóng góp...</p>}</div>}
      <p style={{ fontSize: 13, marginBottom: 0 }}>Giá tham khảo từ dữ liệu lịch sử quy đổi; vị trí mẫu được mô phỏng. Cảnh báo không phải kết luận lừa đảo.</p>
    </section>
  );
}

const label = f => ({area:'Diện tích',floors:'Số tầng',bedrooms:'Phòng ngủ',length:'Chiều dài',width:'Chiều rộng',latitude:'Vĩ độ',longitude:'Kinh độ',district:'Quận/huyện',ward:'Phường/xã',house_type:'Loại nhà',legal_status:'Pháp lý',center_distance_m:'Khoảng cách trung tâm',nearest_university_m:'Khoảng cách trường đại học',nearest_hospital_m:'Khoảng cách bệnh viện',nearest_metro_m:'Khoảng cách metro',nearest_flood_m:'Khoảng cách điểm ngập',universities_1km:'Đại học trong 1 km',schools_1km:'Trường học trong 1 km',hospitals_1km:'Bệnh viện trong 1 km',bus_stops_1km:'Điểm xe buýt trong 1 km',parks_1km:'Công viên trong 1 km',metro_stations_1km:'Ga metro trong 1 km',flood_points_1km:'Điểm ngập trong 1 km',total_pois_1km:'Tổng tiện ích trong 1 km'})[f] || f;
export function Waterfall({rows}) {
 if(!rows.length)return null;
 let current=rows[0].base_value;
 const steps=[...rows.map(r=>({name:r.feature,value:r.shap_vnd})),{name:'Điều chỉnh',value:rows[0].clipping_adjustment}].map(r=>{const start=current;current+=r.value;return {...r,start,end:current}});
 const min=Math.min(0,rows[0].base_value,...steps.map(r=>r.end)),max=Math.max(1,rows[0].base_value,...steps.map(r=>r.end));
 const x=v=>250+(v-min)/(max-min)*480;
 return <>
   <p>Giá nền: {money(rows[0].base_value)}</p>
   <svg viewBox={`0 0 950 ${steps.length*26}`} style={{width:'100%'}} role="img" aria-label="Waterfall giá dự báo">{steps.map((r,i)=><g key={r.name}><text x="5" y={i*26+17} fontSize="12">{label(r.name)}</text><rect x={Math.min(x(r.start),x(r.end))} y={i*26+3} width={Math.max(1,Math.abs(x(r.end)-x(r.start)))} height="19" fill={r.value<0?'#2563eb':'#dc2626'}><title>{money(r.value)}</title></rect><text x="745" y={i*26+17} fontSize="12">{money(r.value)}</text></g>)}</svg>
   <div style={{display:'flex',flexWrap:'wrap',gap:'8px 18px',margin:'8px 0',fontSize:13,color:'#475569'}} aria-label="Chú giải biểu đồ đóng góp giá">
     <span><i style={{display:'inline-block',width:11,height:11,marginRight:6,background:'#2563eb'}}/>Yếu tố làm giảm giá dự báo</span>
     <span><i style={{display:'inline-block',width:11,height:11,marginRight:6,background:'#dc2626'}}/>Yếu tố làm tăng giá dự báo</span>
   </div>
   <strong>Giá dự báo: {money(rows[0].prediction)}</strong>
 </>
}
