// HOUSING_AI_DASHBOARD_V1
import HousingAI from "./HousingAI";
import HousingAnalytics from "./HousingAnalytics";
// HOUSING_ANALYTICS_TAB_V1
import React, { useEffect, useState } from "react";

const API = "http://localhost:8000/api/housing";

const money = (value) =>
  Number(value || 0).toLocaleString("vi-VN", {maximumFractionDigits: 0}) + " đ";

const LABELS = {
  area: "Diện tích",
  floors: "Số tầng",
  bedrooms: "Số phòng ngủ",
  length: "Chiều dài",
  width: "Chiều rộng",
  district: "Quận/huyện",
  ward: "Phường/xã",
  house_type: "Loại hình nhà ở",
  legal_status: "Giấy tờ pháp lý",
  latitude: "Vĩ độ",
  longitude: "Kinh độ",
  center_distance_m: "Khoảng cách đến trung tâm",
  nearest_university_m: "Đại học gần nhất",
  nearest_hospital_m: "Bệnh viện gần nhất",
  nearest_metro_m: "Ga metro gần nhất",
  nearest_flood_m: "Điểm ngập gần nhất",
  universities_1km: "Đại học trong 1 km",
  schools_1km: "Trường học trong 1 km",
  hospitals_1km: "Bệnh viện trong 1 km",
  bus_stops_1km: "Trạm xe buýt trong 1 km",
  parks_1km: "Công viên trong 1 km",
  metro_stations_1km: "Ga metro trong 1 km",
  flood_points_1km: "Điểm ngập trong 1 km",
  total_pois_1km: "Tổng tiện ích trong 1 km",
  road_approximate: "Tọa độ cấp đường",
  district_approximate: "Tọa độ cấp quận/huyện",
  ward_approximate: "Tọa độ cấp phường/xã",
  unmatched: "Chưa xác định tọa độ"
};

const styles = {
  page: {
    padding: 24,
    background: "#f4f7fb",
    color: "#172033",
    minHeight: "100%"
  },
  grid: {
    display: "grid",
    gridTemplateColumns: "repeat(auto-fit,minmax(190px,1fr))",
    gap: 16,
    marginBottom: 24
  },
  card: {
    background: "#fff",
    border: "1px solid #e2e8f0",
    borderRadius: 12,
    padding: 18,
    boxShadow: "0 2px 8px #00000008"
  },
  heading: {
    fontSize: 20,
    marginBottom: 16
  },
  cell: {
    padding: "12px 10px",
    borderBottom: "1px solid #e2e8f0",
    textAlign: "left"
  }
};

function Stat({ label, value }) {
  return (
    <div style={styles.card}>
      <div style={{ color: "#64748b", fontSize: 14 }}>
        {label}
      </div>
      <div style={{
        fontSize: 25,
        fontWeight: 700,
        color: "#1d4ed8",
        marginTop: 10
      }}>
        {value}
      </div>
    </div>
  );
}

function Table({ headers, rows }) {
  return (
    <div style={{ overflowX: "auto" }}>
      <table style={{
        width: "100%",
        borderCollapse: "collapse",
        fontSize: 14
      }}>
        <thead>
          <tr style={{ background: "#edf2f7" }}>
            {headers.map((header, index) => (
              <th key={index} style={styles.cell}>
                {header}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((row, index) => (
            <tr key={index}>
              {row.map((value, j) => (
                <td key={j} style={styles.cell}>
                  {value}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export default function HousingDashboard() {
  const [data, setData] = useState(null);
  const [error, setError] = useState("");
  const [tab, setTab] = useState("overview");
  const [reload, setReload] = useState(0);

  useEffect(() => {
    const controller = new AbortController();

    async function load() {
      try {
        setError("");

        const responses = await Promise.all(
          ["summary", "districts", "geocode", "features"]
            .map(path =>
              fetch(`${API}/${path}`, {
                credentials: "include",
                signal: controller.signal
              })
            )
        );

        if (responses.some(r => !r.ok)) {
          throw new Error("Không thể tải dữ liệu");
        }

        const [summary, districts, geocode, features] =
          await Promise.all(
            responses.map(r => r.json())
          );

        setData({
          summary,
          districts: districts.districts,
          geocode: geocode.geocode,
          features: features.features
        });

      } catch (err) {
        if (err.name !== "AbortError") {
          setError(err.message);
        }
      }
    }

    load();

    return () => controller.abort();

  }, [reload]);

  if (error) {
    return (
      <div style={styles.page}>
        <p>{error}</p>
        <button onClick={() => setReload(v => v + 1)}>
          Thử lại
        </button>
      </div>
    );
  }

  if (!data) {
    return (
      <div style={styles.page}>
        Đang tải dữ liệu...
      </div>
    );
  }

  const s = data.summary;

  const tabs = [
    ["overview", "Tổng quan"],
    ["districts", "Phân bố khu vực"],
["advanced_ai", "Định giá thông minh"],
    ["analytics", "Phân tích thị trường"]
  ];

  return (
    <div style={styles.page}>

      <h2>Tổng quan dữ liệu nhà ở Hà Nội</h2>

      <p style={{ color: "#64748b" }}>
        Nguồn: VN Housing Dataset 2019–2020
      </p>

      <div style={{
        background: "#fff7ed",
        border: "1px solid #fed7aa",
        borderRadius: 8,
        padding: 14,
        marginBottom: 20
      }}>
        Tọa độ nhà được mô phỏng, không phải địa chỉ đã xác minh. Giá thuê được ước tính từ giá bán với tỷ suất
        cho thuê giả định 3%/năm. Đây không phải
        giá thuê thực tế đã quan sát.
      </div>

      <div style={styles.grid}>
        <Stat label="Số nhà trong bộ dữ liệu" value={s.total_rooms}/>


        <Stat label="Quận/huyện" value={s.district_count}/>
        <Stat label="Giá thuê trung bình"
              value={money(s.average_price)}/>
        <Stat label="Giá thuê trung vị"
              value={money(s.median_price)}/>
        <Stat label="Diện tích trung bình"
              value={`${s.average_area.toFixed(2)} m²`}/>
      </div>

      <div style={{
        display: "flex",
        flexWrap: "wrap",
        gap: 10,
        marginBottom: 20
      }}>
        {tabs.map(([id, label]) => (
          <button
            key={id}
            onClick={() => setTab(id)}
            style={{
              border: "1px solid #dbe3ef",
              borderRadius: 8,
              padding: "10px 16px",
              cursor: "pointer",
              background: tab === id ? "#1d4ed8" : "#fff",
              color: tab === id ? "#fff" : "#172033"
            }}
          >
            {label}
          </button>
        ))}
      </div>

      {tab === "overview" && (
        <div style={styles.card}>
          <h3 style={styles.heading}>
            Khoảng giá thuê ước tính
          </h3>
          <Table
            headers={["Chỉ tiêu", "Giá trị"]}
            rows={[
              ["Giá thấp nhất", money(s.min_price)],
              ["Giá cao nhất", money(s.max_price)],
              ["Giá trung vị", money(s.median_price)]
            ]}
          />
        </div>
      )}

      {tab === "districts" && (
        <div style={styles.card}>
          <h3 style={styles.heading}>
            Số nhà theo quận/huyện
          </h3>

          {data.districts.map(d => (
            <div key={d.district} style={{
              display: "grid",
              gridTemplateColumns: "120px 1fr 45px",
              alignItems: "center",
              gap: 10,
              marginBottom: 10
            }}>
              <span>{d.district}</span>
              <div style={{
                background: "#edf2f7",
                height: 19,
                display: "flex",
                borderRadius: 4,
                overflow: "hidden"
              }}>
                <div style={{
                  background: "#2563eb",
                  width: `${100 * d.total /
                    Math.max(...data.districts.map(x => x.total))}%`
                }}/>

              </div>
              <b>{d.total}</b>
            </div>
          ))}

          <p>
            Số nhà trong bộ dữ liệu theo khu vực
          </p>

          <Table
            headers={[
              "Khu vực", "Số nhà",
              "Giá trung bình", "Giá trung vị"
            ]}
            rows={data.districts.map(d => [
              d.district,
              d.total,
              money(d.average_price),
              money(d.median_price)
            ])}
          />
        </div>
      )}

      {tab === "gis" && (
        <div style={styles.card}>
          <h3 style={styles.heading}>
            Tiện ích và vị trí
          </h3>
          <p>{s.spatial_rooms} căn nhà có tọa độ mô phỏng. Khoảng cách và tiện ích trong bán kính 1 km được tính bằng PostGIS.</p>
          <p>Xem bản đồ và tiện ích của từng tin tại trang chi tiết.</p>
          <p>Vị trí mẫu chỉ dùng để minh họa, không phải địa chỉ đã xác minh.</p>
        </div>
      )}

      {tab === "analytics" && <HousingAnalytics/>}

{tab === "advanced_ai" && <HousingAI />}

{tab === "features" && (
        <div style={styles.card}>
          <h3 style={styles.heading}>
            Yếu tố đầu vào định giá
          </h3>

          <Table
            headers={[
              "Đặc trưng",
              "Nhóm",
              "Có dữ liệu",
              "Thiếu dữ liệu",
              "Độ bao phủ"
            ]}
            rows={data.features.map(f => [
              LABELS[f.name] || f.name,
              s.basic_features.includes(f.name)
                ? "Cơ bản" : "GIS",
              f.available,
              f.missing,
              `${(100 * f.available /
                s.total_rooms).toFixed(1)}%`
            ])}
          />

          <p>
            Không sử dụng giá bán, giá thuê trên m²
            hoặc mã định danh làm đặc trưng dự đoán.
          </p>
        </div>
      )}

    </div>
  );
}
