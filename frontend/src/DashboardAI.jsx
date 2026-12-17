import RentalStudy from "./RentalStudy";
import "./HousingDashboard.css";

export default function DashboardAI() {
  return (
    <main className="housing-center" aria-labelledby="housing-center-title">
      <header className="housing-center-header">
        <div className="housing-center-toolbar">
          <div>
            <p className="housing-center-brand">Tronhanh123</p>
            <h1 id="housing-center-title">Phân tích dữ liệu 3 thành phố</h1>
          </div>
          <a href="/" className="housing-home-link">Về trang chủ</a>
        </div>
      </header>
      <RentalStudy />
    </main>
  );
}
