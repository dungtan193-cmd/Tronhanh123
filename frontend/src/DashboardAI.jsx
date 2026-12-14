import { lazy, Suspense, useEffect, useState } from "react";
import RentalStudy from "./RentalStudy";
import "./HousingDashboard.css";

const HousingDashboard = lazy(() => import("./HousingDashboard"));

export default function DashboardAI() {
  const [hasSession, setHasSession] = useState(false);
  const [showDemo, setShowDemo] = useState(false);

  useEffect(() => {
    const request = new AbortController();
    fetch("http://localhost:8000/api/auth/me", {
      credentials: "include", cache: "no-store", signal: request.signal,
    })
      .then(response => {
        if (!request.signal.aborted) setHasSession(response.ok);
      })
      .catch(() => {});
    return () => request.abort();
  }, []);

  return (
    <main className="housing-center" aria-labelledby="housing-center-title">
      <header className="housing-center-header">
        <div className="housing-center-toolbar">
          <div>
            <p className="housing-center-brand">Tronhanh123</p>
            <h1 id="housing-center-title">Trung tâm phân tích</h1>
          </div>
          <a href="/" className="housing-home-link">Về trang chủ</a>
        </div>
      </header>
      {hasSession && (
        <nav className="rs-dashboard-switch" aria-label="Bộ dữ liệu phân tích">
          <button type="button" aria-pressed={!showDemo} onClick={() => setShowDemo(false)}>5.000 tin cho thuê</button>
          <button type="button" aria-pressed={showDemo} onClick={() => setShowDemo(true)}>Minh họa Hà Nội</button>
        </nav>
      )}
      {showDemo && hasSession ? (
        <Suspense fallback={<p className="housing-page" role="status">Đang mở bộ minh họa Hà Nội…</p>}>
          <HousingDashboard />
        </Suspense>
      ) : <RentalStudy />}
    </main>
  );
}
