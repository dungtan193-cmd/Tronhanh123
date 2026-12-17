import {useEffect,useState} from 'react';
import CanhBaoGiaAI, { Waterfall } from './CanhBaoGiaAI';
const API='http://localhost:8000/api/housing-ai-v2';
const get=async p=>{const r=await fetch(API+p,{credentials:'include'});if(!r.ok)throw Error(`API ${r.status}`);return r.json()};
const fmt=v=>v==null?'—':typeof v==='number'?v.toLocaleString('vi-VN',{maximumFractionDigits:4}):String(v);
const money=v=>Number(v).toLocaleString('vi-VN',{maximumFractionDigits:0})+' đ';

const featureLabels = {
    area: 'Diện tích',
    floors: 'Số tầng',
    bedrooms: 'Số phòng ngủ',
    length: 'Chiều dài',
    width: 'Chiều rộng',
    latitude: 'Vĩ độ',
    longitude: 'Kinh độ',
    center_distance_m: 'Khoảng cách đến trung tâm',
    nearest_university_m: 'Cách trường đại học gần nhất',
    nearest_hospital_m: 'Cách bệnh viện gần nhất',
    nearest_metro_m: 'Cách ga metro gần nhất',
    nearest_flood_m: 'Cách điểm ngập gần nhất',
    universities_1km: 'Đại học trong 1 km',
    schools_1km: 'Trường học trong 1 km',
    hospitals_1km: 'Bệnh viện trong 1 km',
    bus_stops_1km: 'Điểm dừng xe buýt trong 1 km',
    parks_1km: 'Công viên trong 1 km',
    metro_stations_1km: 'Ga metro trong 1 km',
    flood_points_1km: 'Điểm ngập trong 1 km',
    total_pois_1km: 'Tổng số tiện ích trong 1 km',
    district: 'Quận/huyện',
    ward: 'Phường/xã',
    house_type: 'Loại hình nhà ở',
    legal_status: 'Tình trạng pháp lý'
};

function Table({rows,cols}) {
    const headers = {
        model:'M\u00f4 h\u00ecnh',
        evaluation:'Ph\u01b0\u01a1ng ph\u00e1p \u0111\u00e1nh gi\u00e1',
        R2:'R\u00b2',
        price:'Gi\u00e1 (VN\u0110)',
        fold:'L\u01b0\u1ee3t ki\u1ec3m \u0111\u1ecbnh',
        weight:'Tr\u1ecdng s\u1ed1',
        feature:'Y\u1ebfu t\u1ed1',
        feature_value:'Gi\u00e1 tr\u1ecb',
        shap_vnd:'\u0110\u00f3ng g\u00f3p (VN\u0110)',
        contribution_percent:'\u0110\u00f3ng g\u00f3p (%)',
        room_id:'M\u00e3 nh\u00e0',
        district:'Qu\u1eadn/huy\u1ec7n',
        dataset_split:'T\u1eadp d\u1eef li\u1ec7u',
        anomaly_score:'\u0110i\u1ec3m b\u1ea5t th\u01b0\u1eddng'
    };

    const labels = {
        train:'Hu\u1ea5n luy\u1ec7n',
        test:'Ki\u1ec3m th\u1eed',
        HOLDOUT_TEST:'Ki\u1ec3m th\u1eed \u0111\u1ed9c l\u1eadp',
        CV_OOF:'Ki\u1ec3m \u0111\u1ecbnh ch\u00e9o',
        NESTED_CV_OOF:'Ki\u1ec3m \u0111\u1ecbnh ch\u00e9o l\u1ed3ng nhau',
        GROUP_CV_GIS:'Ki\u1ec3m \u0111\u1ecbnh theo nh\u00f3m t\u1ecda \u0111\u1ed9'
    };

    function cell(r,c) {
        const v = r[c];
        if(v == null) return '\u2014';
        if(['MAE','RMSE','price','shap_vnd'].includes(c))
            return money(v);
        if(c==='contribution_percent')
            return fmt(v)+'%';
        if(c==='feature')
            return featureLabels[v] || fmt(v);
        if(['dataset_split','evaluation'].includes(c))
            return labels[v] || fmt(v);
        if(c==='feature_value' && typeof v==='number') {
            if(r.feature==='area') return fmt(v)+' m\u00b2';
            if(r.feature.endsWith('_m') || ['length','width'].includes(r.feature))
                return fmt(v)+' m';
        }
        return fmt(v);
    }

    return <div style={{overflowX:'auto'}}>
        <table style={{width:'100%',borderCollapse:'collapse'}}>
            <thead>
                <tr>{cols.map(c=>
                    <th key={c} style={{padding:12,textAlign:'left',background:'#e2e8f0'}}>
                        {headers[c] || c}
                    </th>
                )}</tr>
            </thead>
            <tbody>
                {rows.map((r,i)=>
                    <tr key={i} style={{background:i%2?'#f8fafc':'white'}}>
                        {cols.map(c=>
                            <td key={c} style={{padding:12,borderBottom:'1px solid #e2e8f0'}}>
                                {cell(r,c)}
                            </td>
                        )}
                    </tr>
                )}
            </tbody>
        </table>
    </div>;
}

export default function HousingAI({initialRoomId,initialRoomLabel,initialTab='models'}={}){const [d,S]=useState(null),[err,E]=useState(''),[tab,T]=useState(initialTab),[rid,R]=useState(''),[name,N]=useState('stacking'),[local,L]=useState([]),[pred,P]=useState(null),[summary,Q]=useState([]),[page,setPage]=useState(0);useEffect(()=>{get(initialRoomId==null?'/dashboard':'/public-dashboard').then(x=>{S(x);const id=x.rooms.some(room=>String(room.room_id)===String(initialRoomId))?initialRoomId:x.rooms[0]?.room_id;R(String(id??''));T(initialTab)}).catch(e=>E(e.message))},[initialRoomId,initialTab]);useEffect(()=>{if(!rid||!['room','shap'].includes(tab))return;let active=true;E('');L([]);P(null);(tab==='room'?get(`/rooms/${rid}/predict`).then(p=>[p,[]]):get(`/shap/${name}/local/${rid}`).then(l=>[null,l])).then(([p,l])=>{if(active){P(p);L(l)}}).catch(e=>{if(active)E(e.message)});return()=>{active=false}},[rid,name,tab]);useEffect(()=>{if(tab!=='shap')return;let active=true;Q([]);get(`/shap/${name}/summary`).then(x=>{if(active)Q(x)}).catch(e=>{if(active)E(e.message)});return()=>{active=false}},[name,tab]);if(!d)return <p>{err||'Đang tải kết quả...' }</p>;const test=d.comparison.filter(r=>r.evaluation.startsWith('HOLDOUT')&&!['DNN','OLS'].includes(r.model));const tabs={models:'So sánh mô hình',folds:'Kiểm định 5-Fold',anomalies:'Tin đăng bất thường',shap:'Giải thích giá dự báo',room:'Định giá từng nhà'};return <section style={{background:'white',padding:20,borderRadius:12,color:'#172033'}}><h2>Định giá và kiểm tra tin đăng</h2><p>{d.summary.total_samples} mẫu · {d.summary.train_samples} huấn luyện / {d.summary.test_samples} kiểm thử · {d.summary.features} yếu tố · {d.summary.clean_train_samples} mẫu sau lọc</p><p>Giá thuê quy đổi từ giá bán; vị trí mô phỏng OSM. Không phải định giá thị trường đã xác minh.</p><div style={{display:'flex',gap:8,flexWrap:'wrap'}}>{Object.entries(tabs).map(([k,v])=><button key={k} onClick={()=>T(k)} style={{padding:10,background:tab===k?'#1d4ed8':'#e2e8f0',color:tab===k?'white':'#172033',border:0,borderRadius:6}}>{v}</button>)}</div>{err&&<p style={{color:'#b91c1c'}}>{err}</p>}{tab==='models'&&<><h3>Kiểm thử 200 mẫu</h3><Table rows={test} cols={['model','MAE','RMSE','R2']}/>{['MAE','RMSE','R2'].map(k=><div key={k}><h4>{k}</h4>{test.map(r=><div key={r.model} style={{display:'flex',alignItems:'center',gap:10,margin:5}}><span style={{width:90}}>{r.model}</span><div style={{width:`${Math.max(0,r[k])/Math.max(...test.map(x=>x[k]))*65}%`,height:16,background:'#2563eb'}}/><span>{k==='R2'?fmt(r[k]):money(r[k])}</span></div>)}</div>)}<h3>Kết quả kiểm định chéo</h3><Table rows={d.comparison.filter(r=>!r.evaluation.startsWith('HOLDOUT')&&!['DNN','OLS'].includes(r.model))} cols={['model','evaluation','MAE','RMSE','R2']}/><p>GWR/OLS dùng GroupKFold, các mô hình khác dùng KFold; không so sánh CV như cùng một phép thử.</p></>}{tab==='folds'&&<Table rows={d.folds.filter(r=>!['DNN','OLS'].includes(r.model))} cols={['fold','model','MAE','RMSE','R2']}/>}{tab==='weights'&&<><p>Ridge alpha: {d.summary.ridge_alpha}; intercept: {money(d.summary.ridge_intercept_vnd)}</p><Table rows={d.weights} cols={['model','weight']}/></>}{tab==='anomalies'&&<><h3>{d.summary.anomalies} mẫu bất thường</h3><Table rows={d.anomalies.filter(r=>r.is_anomaly===true).slice(page*15,page*15+15)} cols={['room_id','district','price','dataset_split','anomaly_score']}/>
        <div style={{display:'flex',justifyContent:'center',alignItems:'center',gap:15,padding:20}}>
        <button disabled={page===0} onClick={()=>setPage(p=>p-1)}>Trang trước</button>
        <span>Trang {page+1}/{Math.max(1,Math.ceil(d.summary.anomalies/15))}</span>
        <button disabled={(page+1)*15>=d.summary.anomalies} onClick={()=>setPage(p=>p+1)}>Trang sau</button>
        </div>
        <p>Cần xác minh các tin đăng được đánh dấu bất thường trước khi kết luận có lừa đảo.</p>
        </>}{['shap','room'].includes(tab)&&<><p><select value={rid} onChange={e=>R(e.target.value)}>{!d.rooms.some(r=>String(r.room_id)===String(rid))&&<option value={rid}>#{rid} — {initialRoomLabel||'Nhà đang xem'}</option>}{d.rooms.map(r=><option key={r.room_id} value={r.room_id}>#{r.room_id} — {r.district}</option>)}</select></p>{tab==='room'&&<CanhBaoGiaAI roomId={rid}/>}{tab==='room'&&pred&&<><p>Giá quy đổi: {money(pred.actual_price)}</p><Table rows={Object.entries(pred.predictions).filter(([model])=>model.toLowerCase()!=='dnn').map(([model,price])=>({model,price}))} cols={['model','price']}/></>}{tab==='shap'&&<><select value={name} onChange={e=>N(e.target.value)}>{['xgboost','lightgbm','catboost','stacking'].map(n=><option key={n}>{n}</option>)}</select><h3>Đóng góp từng đặc trưng của nhà #{rid}</h3><Table rows={[...local].sort((a,b)=>Math.abs(b.shap_vnd)-Math.abs(a.shap_vnd))} cols={['feature','feature_value','shap_vnd','contribution_percent']}/>{local.length>0&&<p>Giá nền: {money(local[0].base_value)} · Điều chỉnh: {money(local[0].clipping_adjustment)} · Dự đoán: {money(local[0].prediction)}</p>}<h3>Ảnh hưởng tổng hợp (200 mẫu kiểm thử)</h3><div style={{maxWidth:900,margin:'20px auto'}}>
    <Summary rows={summary}/>
    </div><h3>Giải thích giá căn nhà đang chọn</h3><div style={{maxWidth:850,margin:'20px auto'}}>
    <Waterfall rows={local}/>
    </div></>}</>}</section>}

function Summary({rows}) {
 const groups=Object.entries(rows.reduce((a,r)=>{(a[r.feature]??=[]).push(r.shap_vnd);return a},{})).sort((a,b)=>b[1].reduce((s,v)=>s+Math.abs(v),0)/b[1].length-a[1].reduce((s,v)=>s+Math.abs(v),0)/a[1].length);
 const max=Math.max(1,...rows.map(r=>Math.abs(r.shap_vnd)));
  return (
    <>
    <svg viewBox={`0 0 900 ${groups.length * 24 + 40}`} style={{width: '100%'}} role="img" aria-label="Ảnh hưởng của từng yếu tố đến giá thuê dự báo">
        <line x1="550" x2="550" y1="0" y2={groups.length * 24} stroke="#94a3b8" />
        {groups.map(([feature, values], index) => (
            <g key={feature}>
                <text x="5" y={index * 24 + 15} fontSize="13">{featureLabels[feature] || feature}</text>
                {values.map((value, pointIndex) => (
                    <circle
                        key={pointIndex}
                        cx={550 + value / max * 320}
                        cy={index * 24 + 12 + (pointIndex % 7 - 3) * 1.5}
                        r="2"
                        fill={value < 0 ? '#2563eb' : '#dc2626'}
                        opacity=".35"
                    >
                        <title>{money(value)}</title>
                    </circle>
                ))}
            </g>
        ))}
        <text x="550" y={groups.length * 24 + 22} textAnchor="middle" fontSize="12">
            Giảm giá dự báo ← 0 đ → Tăng giá dự báo
        </text>
    </svg>
    <div style={{display:'flex',flexWrap:'wrap',gap:'8px 18px',marginTop:8,fontSize:13,color:'#475569'}} aria-label="Chú giải biểu đồ SHAP">
        <span><i style={{display:'inline-block',width:11,height:11,marginRight:6,borderRadius:'50%',background:'#2563eb'}}/>Yếu tố làm giảm giá dự báo</span>
        <span><i style={{display:'inline-block',width:11,height:11,marginRight:6,borderRadius:'50%',background:'#dc2626'}}/>Yếu tố làm tăng giá dự báo</span>
        <span>Mỗi chấm là một tin kiểm thử</span>
    </div>
    </>
  );
}
