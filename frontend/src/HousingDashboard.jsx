import { useEffect, useState } from "react";
import HousingAI from "./HousingAI";
import HousingAnalytics from "./HousingAnalytics";

const API = "http://localhost:8000/api/housing";

const integerFormat = new Intl.NumberFormat("vi-VN", {maximumFractionDigits: 0});
const areaFormat = new Intl.NumberFormat("vi-VN", {maximumFractionDigits: 2});
const percentFormat = new Intl.NumberFormat("vi-VN", {style: "percent", maximumFractionDigits: 2});

const money = (value) =>
  `${integerFormat.format(value || 0)} đ`;

const TABS = [
  ["overview", "Tổng quan"],
  ["districts", "Theo quận/huyện"],
  ["advanced_ai", "Định giá bằng AI"],
  ["analytics", "Phân tích thị trường"]
];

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

function HousingOverview({ summary }) {
  const exampleSalePrice = 1_000_000_000;
  const exampleMonthlyRent = exampleSalePrice * summary.rental_yield / 12;

  return (
    <div className="housing-overview">
      <section className="housing-median" aria-labelledby="housing-median-title">
        <h2 id="housing-median-title">Giá thuê trung vị</h2>
        <p className="housing-median-value">
          {integerFormat.format(summary.median_price)} <span>đ/tháng</span>
        </p>
        <p>Một nửa số nhà trong bộ dữ liệu có giá thuê ước tính bằng hoặc thấp hơn mức này.</p>
      </section>

      <section className="housing-panel" aria-labelledby="housing-dataset-title">
        <h2 id="housing-dataset-title">Quy mô bộ dữ liệu</h2>
        <dl className="housing-dataset-stats">
          <div>
            <dt>Số căn nhà</dt>
            <dd>{integerFormat.format(summary.total_rooms)}</dd>
          </div>
          <div>
            <dt>Số quận/huyện</dt>
            <dd>{integerFormat.format(summary.district_count)}</dd>
          </div>
          <div>
            <dt>Diện tích trung bình</dt>
            <dd>{areaFormat.format(summary.average_area)} <span>m²</span></dd>
          </div>
        </dl>
      </section>

      <section className="housing-panel" aria-labelledby="housing-range-title">
        <h2 id="housing-range-title">Khoảng giá thuê ước tính</h2>
        <p className="housing-panel-caption">Đơn vị đồng/tháng</p>
        <dl className="housing-price-list">
          <div>
            <dt>Thấp nhất</dt>
            <dd>{integerFormat.format(summary.min_price)}</dd>
          </div>
          <div>
            <dt>Trung bình</dt>
            <dd>{integerFormat.format(summary.average_price)}</dd>
          </div>
          <div>
            <dt>Cao nhất</dt>
            <dd>{integerFormat.format(summary.max_price)}</dd>
          </div>
        </dl>
      </section>

      <section className="housing-panel housing-method" aria-labelledby="housing-method-title">
        <h2 id="housing-method-title">Giá thuê được tính thế nào?</h2>
        <p>Giá thuê mỗi tháng được tính từ giá bán, với tỷ suất cho thuê giả định {percentFormat.format(summary.rental_yield)}/năm.</p>
        <p className="housing-method-example">
          Nhà giá bán 1 tỷ đồng có giá thuê ước tính <strong>{money(exampleMonthlyRent)}/tháng</strong>.
        </p>
        <p>Bộ dữ liệu dùng giá thuê quy đổi và tọa độ mô phỏng. Giá thuê thực tế và địa chỉ cần được xác minh riêng.</p>
      </section>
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
          throw new Error("Không tải được dữ liệu nhà ở. Hãy thử lại.");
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
      <div className="housing-page">
        <p role="alert">{error}</p>
        <button type="button" className="housing-retry" onClick={() => {
          setError("");
          setReload(v => v + 1);
        }}>
          Thử lại
        </button>
      </div>
    );
  }

  if (!data) {
    return (
      <div className="housing-page" role="status">
        Đang tải dữ liệu nhà ở…
      </div>
    );
  }

  const s = data.summary;

  return (
    <div className="housing-page">
      <header className="housing-page-heading">
        <h1>Dữ liệu nhà ở Hà Nội</h1>
        <p>Nguồn dữ liệu VN Housing Dataset (2019–2020)</p>
      </header>

      <nav className="housing-navigation" aria-label="Các mục phân tích nhà ở">
        {TABS.map(([id, label]) => (
          <button
            key={id}
            type="button"
            aria-pressed={tab === id}
            onClick={() => setTab(id)}
          >
            {label}
          </button>
        ))}
      </nav>

      {tab === "overview" && <HousingOverview summary={s} />}

      {tab !== "overview" && (
        <p className="housing-data-note">
          Giá thuê được quy đổi từ giá bán với tỷ suất giả định {percentFormat.format(s.rental_yield)}/năm. Tọa độ nhà được mô phỏng.
        </p>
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
