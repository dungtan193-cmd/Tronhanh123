import L from "leaflet";
import "leaflet/dist/leaflet.css";
import React, { useEffect, useState } from "react";

const API = "http://localhost:8000/api/housing-analytics";

const CHARTS = [
  ["boxplot.png", "Boxplot"],
  ["violin.png", "Violin Plot"],
  ["treemap.png", "Treemap"],
  ["spatial_heatmap.png", "Spatial Heatmap"],
  ["correlation_heatmap.png", "Tương quan cơ bản"],
  ["gis_correlation_heatmap.png", "Tương quan GIS"]
];

const cell = {
  padding: "12px 10px",
  borderBottom: "1px solid #e2e8f0",
  textAlign: "left"
};

const card = {
  padding: 20,
  background: "#fff",
  borderRadius: 12,
  border: "1px solid #e2e8f0",
  marginBottom: 20
};


const names = {
  price:"Gi\u00e1 thu\u00ea",
  area:"Di\u1ec7n t\u00edch",
  floors:"S\u1ed1 t\u1ea7ng",
  bedrooms:"Ph\u00f2ng ng\u1ee7",
  length:"Chi\u1ec1u d\u00e0i",
  width:"Chi\u1ec1u r\u1ed9ng",
  center_distance_m:"Kho\u1ea3ng c\u00e1ch trung t\u00e2m",
  nearest_university_m:"Kho\u1ea3ng c\u00e1ch \u0111\u1ea1i h\u1ecdc",
  nearest_hospital_m:"Kho\u1ea3ng c\u00e1ch b\u1ec7nh vi\u1ec7n",
  nearest_metro_m:"Kho\u1ea3ng c\u00e1ch metro",
  nearest_flood_m:"Kho\u1ea3ng c\u00e1ch \u0111i\u1ec3m ng\u1eadp",
  universities_1km:"\u0110\u1ea1i h\u1ecdc",
  schools_1km:"Tr\u01b0\u1eddng h\u1ecdc",
  hospitals_1km:"B\u1ec7nh vi\u1ec7n",
  bus_stops_1km:"\u0110i\u1ec3m xe bu\u00fdt",
  parks_1km:"C\u00f4ng vi\u00ean",
  metro_stations_1km:"Ga metro",
  flood_points_1km:"\u0110i\u1ec3m ng\u1eadp",
  total_pois_1km:"T\u1ed5ng ti\u1ec7n \u00edch"
};

const vn = v => Number(v).toLocaleString("vi-VN",{
  maximumFractionDigits:2
});

function quantile(a,p){
  const i=(a.length-1)*p;
  const j=Math.floor(i);
  return a[j]+(a[Math.min(j+1,a.length-1)]-a[j])*(i-j);
}

function SpatialMap({rooms}){
  const ref=React.useRef(null);

  useEffect(()=>{
    if(!ref.current)return;

    const points=rooms.filter(r=>
      Number.isFinite(r.latitude)&&
      Number.isFinite(r.longitude)&&
      Number.isFinite(r.price)
    );

    const map=L.map(ref.current).setView([21.0287,105.8523],11);

    L.tileLayer(
      "https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png",
      {attribution:"&copy; OpenStreetMap contributors"}
    ).addTo(map);

    const bins=new Map();

    points.forEach(r=>{
      const lat=Math.round(r.latitude*100)/100;
      const lng=Math.round(r.longitude*100)/100;
      const key=lat+","+lng;
      const b=bins.get(key)||{lat,lng,n:0,sum:0};
      b.n++;
      b.sum+=r.price;
      bins.set(key,b);
    });

    const max=Math.max(1,...Array.from(bins.values()).map(b=>b.sum/b.n));

    bins.forEach(b=>{
      const avg=b.sum/b.n;
      const color=`hsl(${240-240*avg/max},85%,48%)`;

      L.rectangle(
        [[b.lat-.005,b.lng-.005],[b.lat+.005,b.lng+.005]],
        {color,weight:1,fillColor:color,fillOpacity:.65}
      ).bindTooltip(
        `Số nhà: ${b.n} | Giá trung bình: ${vn(avg)} VNĐ/tháng`
      ).addTo(map);
    });

    if(points.length){
      map.fitBounds(points.map(r=>[r.latitude,r.longitude]));
    }

    return ()=>map.remove();
  },[rooms]);

  return <div>
    <p>Bản đồ nhiệt: giá thuê trung bình theo ô lưới.</p>
    <div ref={ref} style={{height:520,borderRadius:10}}/>
    <p>Xanh: giá thấp - đỏ: giá cao.</p>
  </div>;
}

function InteractiveChart({data,chart}){
  const [tip,setTip]=useState("");
  const rooms=data.rooms.filter(r=>
    Number.isFinite(r.price)&&r.price>0
  );

  const grouped={};

  rooms.forEach(r=>{
    const key=r.district||"Unknown";
    (grouped[key]??=[]).push(r.price/1000000);
  });

  const groups=Object.entries(grouped)
    .map(([name,a])=>[name,a.sort((x,y)=>x-y)])
    .sort((a,b)=>quantile(a[1],.5)-quantile(b[1],.5));

  const max=Math.max(1,...rooms.map(r=>r.price/1000000));
  const X=v=>180+v/max*650;
  const height=groups.length*32+70;

  if(chart==="spatial_heatmap.png")
    return <SpatialMap rooms={rooms}/>;

  if(chart.includes("correlation")){
    const m=chart==="gis_correlation_heatmap.png"
      ?data.gis_correlation:data.basic_correlation;

    return <div style={{overflowX:"auto"}}>
      <table style={{borderCollapse:"collapse",fontSize:12}}>
        <thead><tr><th></th>{m.columns.map(c=>
          <th key={c} style={{padding:8,writingMode:"vertical-rl"}}>
            {names[c]||c}
          </th>
        )}</tr></thead>
        <tbody>{m.values.map((row,i)=>
          <tr key={i}>
            <th style={{textAlign:"left",padding:8}}>
              {names[m.columns[i]]||m.columns[i]}
            </th>
            {row.map((v,j)=>
              <td key={j}
                title={`${names[m.columns[i]]} / ${names[m.columns[j]]}: ${v==null?"N/A":vn(v)}`}
                style={{
                  padding:10,textAlign:"center",
                  background:v==null?"#e2e8f0":
                    v>=0?`rgba(220,38,38,${Math.abs(v)*.8})`:
                    `rgba(37,99,235,${Math.abs(v)*.8})`
                }}>
                {v==null?"N/A":v.toFixed(2)}
              </td>
            )}
          </tr>
        )}</tbody>
      </table>
      <p>Pearson: -1 &rarr; 0 &rarr; +1</p>
    </div>;
  }

  if(chart==="treemap.png"){
    let y=0;

    return <svg viewBox="0 0 900 600"
      style={{width:"100%",maxWidth:1000,display:"block",margin:"auto"}}>
      {[...groups].sort((a,b)=>b[1].length-a[1].length)
        .map(([name,a],i)=>{
          const h=a.length/rooms.length*600;
          const top=y;
          y+=h;

          return <g key={name}>
            <rect x={0} y={top} width={900} height={h}
              fill={`hsl(${i*47%360},55%,65%)`}
              stroke="white">
              <title>{name}: {a.length} ({vn(a.length/rooms.length*100)}%)</title>
            </rect>
            {h>15&&<text x={12} y={top+h/2+4} fontSize={12}>
              {name}: {a.length} ({vn(a.length/rooms.length*100)}%)
            </text>}
          </g>;
      })}
    </svg>;
  }

  return <div style={{maxWidth:1100,margin:"auto"}}>
    <p style={{minHeight:24,color:"#1d4ed8"}}>
      {tip||"Rê chuột vào biểu đồ để xem chi tiết"}
    </p>

    <svg viewBox={`0 0 900 ${height}`} style={{width:"100%"}}>
      {Array.from({length:6},(_,i)=>{
        const v=max*i/5;
        return <g key={i}>
          <line x1={X(v)} x2={X(v)} y1={10} y2={height-40}
            stroke="#e2e8f0"/>
          <text x={X(v)} y={height-20} textAnchor="middle" fontSize={11}>
            {vn(v)}
          </text>
        </g>;
      })}

      {groups.map(([name,a],i)=>{
        const y=20+i*32;
        const q1=quantile(a,.25);
        const med=quantile(a,.5);
        const q3=quantile(a,.75);
        const iqr=q3-q1;
        const low=a.find(v=>v>=q1-1.5*iqr);
        const high=[...a].reverse().find(v=>v<=q3+1.5*iqr);

        const info=`${name} | n=${a.length} | Q1=${vn(q1)} | Median=${vn(med)} | Q3=${vn(q3)} | IQR=${vn(iqr)}`;

        const density=Array.from({length:81},(_,j)=>{
          const v=max*j/80;
          const bw=Math.max(.3,(a[a.length-1]-a[0])/Math.sqrt(a.length));
          return [v,a.reduce((s,z)=>s+Math.exp(-.5*((v-z)/bw)**2),0)];
        });

        const peak=Math.max(...density.map(d=>d[1]),1e-9);
        const upper=density.map(([v,d])=>`${X(v)},${y-12*d/peak}`);
        const lower=[...density].reverse().map(([v,d])=>`${X(v)},${y+12*d/peak}`);

        return <g key={name} onMouseEnter={()=>setTip(info)}
          onMouseLeave={()=>setTip("")}>
          <title>{info}</title>
          <text x={165} y={y+4} textAnchor="end" fontSize={12}>
            {name}
          </text>

          {chart==="violin.png"?
            <polygon points={[...upper,...lower].join(" ")}
              fill="#93c5fd" stroke="#2563eb"/>
            :<>
              <line x1={X(low)} x2={X(high)} y1={y} y2={y} stroke="#475569"/>
              <line x1={X(low)} x2={X(low)} y1={y-6} y2={y+6} stroke="#475569"/>
              <line x1={X(high)} x2={X(high)} y1={y-6} y2={y+6} stroke="#475569"/>
              <rect x={X(q1)} y={y-9}
                width={Math.max(1,X(q3)-X(q1))} height={18}
                fill="#93c5fd" stroke="#2563eb"/>
              {a.filter(v=>v<low||v>high).map((v,j)=>
                <circle key={j} cx={X(v)} cy={y} r={2.5}
                  fill="white" stroke="#64748b">
                  <title>{vn(v)} triệu VNĐ</title>
                </circle>
              )}
            </>
          }

          <line x1={X(med)} x2={X(med)} y1={y-10} y2={y+10}
            stroke="#172033" strokeWidth={2}/>
        </g>;
      })}

      <text x={500} y={height-3} textAnchor="middle" fontSize={12}>
        Giá thuê (triệu VNĐ/tháng)
      </text>
    </svg>
  </div>;
}

export default function HousingAnalytics() {

  const [data, setData] = useState(null);
  const [error, setError] = useState("");
  const [chart, setChart] = useState("boxplot.png");
  const [interactive, setInteractive] = useState(null);

  useEffect(() => {

    const controller = new AbortController();

    fetch(`${API}/summary`, {
      credentials: "include",
      signal: controller.signal
    })
      .then(r => {
        if (!r.ok) {
          throw new Error("Không tải được kết quả phân tích");
        }
        return r.json();
      })
      .then(setData)
      .catch(err => {
        if (err.name !== "AbortError") {
          setError(err.message);
        }
      });

    return () => controller.abort();

  }, []);

  
    useEffect(()=>{
      fetch(`${API}/interactive`,{credentials:"include"})
        .then(r=>{
          if(!r.ok)throw new Error("API interactive: "+r.status);
          return r.json();
        })
        .then(setInteractive)
        .catch(e=>setError(e.message));
    },[]);

    if (error) return <p>{error}</p>;
    

  if (!data) return <p>Đang tải kết quả phân tích...</p>;

  

  return (
    <div>

      <div style={card}>

        <h2>Phân tích dữ liệu nâng cao</h2>

        <p>
          Tổng số mẫu: <b>{data.total_samples}</b>
          {" | "}
          Mẫu GIS: <b>{data.spatial_samples}</b>
          {" | "}
          Vị trí phân biệt:
          {" "}
          <b>{data.unique_spatial_locations}</b>
        </p>

        <div style={{
          display: "flex",
          gap: 8,
          flexWrap: "wrap",
          marginBottom: 20
        }}>

          {CHARTS.map(([filename, label]) => (
            <button
              key={filename}
              onClick={() => setChart(filename)}
              style={{
                padding: "10px 15px",
                borderRadius: 8,
                border: "1px solid #cbd5e1",
                background: chart === filename
                  ? "#2563eb" : "#fff",
                color: chart === filename
                  ? "#fff" : "#172033",
                cursor: "pointer"
              }}
            >
              {label}
            </button>
          ))}

        </div>

        {interactive
      ? <><InteractiveChart data={interactive} chart={chart}/><ChartNotes chart={chart}/></>
      : <p>Đang tải dữ liệu biểu đồ...</p>}

      </div>

      <div style={card}>

        <h2>Kiểm định giả thuyết</h2>

        <p>
          Kiểm định tương quan Spearman,
          mức ý nghĩa 5%, hiệu chỉnh Holm.
        </p>

        <p>
          H0: Không có tương quan đơn điệu
          giữa đặc trưng vị trí và giá thuê/m².
        </p>

        <p>
          H1: Có tương quan đơn điệu
          giữa hai biến.
        </p>

        <div style={{ overflowX: "auto" }}>

          <table style={{
            width: "100%",
            borderCollapse: "collapse"
          }}>

            <thead>
              <tr style={{ background: "#f1f5f9" }}>
                {[
                  "Mã",
                  "Đặc trưng",
                  "Số vị trí",
                  "Spearman",
                  "p-value",
                  "p-value Holm",
                  "Kết luận"
                ].map(t => (
                  <th key={t} style={cell}>{t}</th>
                ))}
              </tr>
            </thead>

            <tbody>

              {data.hypothesis_tests.map(row => (

                <tr key={row.hypothesis}>

                  <td style={cell}>{row.hypothesis}</td>

                  <td style={cell}>{row.label}</td>

                  <td style={cell}>{row.sample_size}</td>

                  <td style={cell}>
                    {row.spearman_rho.toFixed(4)}
                  </td>

                  <td style={cell}>
                    {row.p_value.toExponential(4)}
                  </td>

                  <td style={cell}>
                    {row.p_adjusted.toExponential(4)}
                  </td>

                  <td style={{
                    ...cell,
                    color: row.reject_h0
                      ? "#15803d" : "#64748b",
                    fontWeight: 600
                  }}>
                    {row.conclusion}
                  </td>

                </tr>

              ))}

            </tbody>

          </table>

        </div>

        <h3>Nhận xét</h3>

        {data.hypothesis_tests.map(row => (

          <p key={row.hypothesis}>

            <b>{row.label}: </b>

            {row.reject_h0
              ? `Có tương quan ${
                  row.spearman_rho < 0
                    ? "nghịch" : "thuận"
                } có ý nghĩa thống kê.`
              : "Chưa đủ bằng chứng về tương quan có ý nghĩa thống kê."}

          </p>

        ))}

        <div style={{
          background: "#fff7ed",
          padding: 14,
          borderRadius: 8
        }}>
          Kết quả mang tính khám phá.
          Giá thuê được quy đổi từ giá bán.
          Tọa độ GIS là vị trí gần đúng.
          Tương quan không chứng minh quan hệ nhân quả.
        </div>

      </div>

      

    </div>
  );
}


function ChartNotes({chart}) {
  const notes = {
    "boxplot.png": {
      title: "Phân bố giá thuê theo quận/huyện",
      unit: "Triệu đồng/tháng",
      items: [
        ["#93c5fd", "Hộp: khoảng từ Q1 đến Q3, chứa 50% dữ liệu ở giữa."],
        ["#172033", "Đường đen: giá thuê trung vị (Median)."],
        ["#64748b", "Râu hộp: giá trị nhỏ nhất và lớn nhất trong giới hạn 1,5 × IQR."],
        ["#ffffff", "Chấm tròn: giá trị ngoại lệ."],
        ["#2563eb", "IQR = Q3 - Q1: khoảng tứ phân vị."]
      ]
    },
    "violin.png": {
      title: "Mật độ phân bố giá thuê theo khu vực",
      unit: "Triệu đồng/tháng",
      items: [
        ["#93c5fd", "Vùng càng rộng: mật độ dữ liệu được quan sát càng cao trong khu vực."],
        ["#172033", "Đường đen: giá thuê trung vị."],
        ["#2563eb", "Đường viền: mật độ được ước tính bằng phương pháp KDE."]
      ]
    },
    "treemap.png": {
      title: "Tỷ trọng số lượng nhà theo khu vực",
      unit: "Số căn nhà và tỷ lệ phần trăm",
      items: [
        ["#60a5fa", "Diện tích mỗi ô tỷ lệ với số lượng nhà."],
        ["#86efac", "Màu sắc dùng để phân biệt các khu vực, không biểu thị giá."],
        ["#fbbf24", "Rê chuột để xem tên khu vực, số lượng và tỷ trọng."]
      ]
    },
    "spatial_heatmap.png": {
      title: "Phân bố giá thuê theo không gian",
      unit: "VNĐ/tháng",
      items: [
        ["#2563eb", "Màu xanh: giá thuê trung bình thấp."],
        ["#22c55e", "Màu trung gian: mức giá trung bình tương đối."],
        ["#dc2626", "Màu đỏ: giá thuê trung bình cao."],
        ["#64748b", "Mỗi ô lưới tổng hợp các căn nhà trong khu vực tương ứng."]
      ]
    },
    "correlation_heatmap.png": {
      title: "Ma trận tương quan các đặc trưng cơ bản",
      unit: "Hệ số Pearson từ -1 đến +1",
      items: [
        ["#dc2626", "Màu đỏ: tương quan tuyến tính thuận."],
        ["#2563eb", "Màu xanh: tương quan tuyến tính nghịch."],
        ["#ffffff", "Màu gần trắng: tương quan tuyến tính yếu hoặc gần bằng 0."],
        ["#64748b", "Trị tuyệt đối càng gần 1 thì tương quan tuyến tính càng mạnh."]
      ]
    },
    "gis_correlation_heatmap.png": {
      title: "Ma trận tương quan các đặc trưng không gian GIS",
      unit: "Hệ số Pearson từ -1 đến +1",
      items: [
        ["#dc2626", "Màu đỏ: tương quan tuyến tính thuận."],
        ["#2563eb", "Màu xanh: tương quan tuyến tính nghịch."],
        ["#ffffff", "Màu gần trắng: tương quan tuyến tính yếu."],
        ["#64748b", "Khoảng cách tính bằng mét; tiện ích được đếm trong bán kính 1 km."],
        ["#64748b", "Tương quan không chứng minh quan hệ nhân quả."]
      ]
    }
  };

  const n = notes[chart];
  if (!n) return null;

  return (
    <div style={{
      padding:18,
      marginTop:20,
      background:"#f8fafc",
      border:"1px solid #e2e8f0",
      borderRadius:10,
      lineHeight:1.8
    }}>
      <h3>{n.title}</h3>
      <p><b>Đơn vị:</b> {n.unit}</p>
      <h4>Chú thích và cách đọc biểu đồ</h4>

      {n.items.map(([color,label],i)=>(
        <div key={i} style={{
          display:"flex",
          alignItems:"center",
          gap:10,
          margin:"6px 0"
        }}>
          <span style={{
            width:15,
            height:15,
            flexShrink:0,
            background:color,
            border:"1px solid #94a3b8",
            borderRadius:3
          }}/>
          <span>{label}</span>
        </div>
      ))}

      <p style={{color:"#64748b",marginTop:10}}>
        Rê chuột vào biểu đồ để xem thông tin chi tiết.
      </p>
    </div>
  );
}
