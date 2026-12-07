import { useEffect, useRef } from "react";
import HousingDashboard from "./HousingDashboard";
import "./HousingDashboard.css";

export default function DashboardAI({ onClose }) {
  const dialogRef = useRef(null);

  useEffect(() => {
    const dialog = dialogRef.current;
    dialog.showModal();
    return () => dialog.close();
  }, []);

  function closeDashboard() {
    dialogRef.current.close();
    onClose();
  }

  return (
    <dialog
      ref={dialogRef}
      className="housing-dialog"
      aria-labelledby="housing-dialog-title"
      onCancel={event => {
        event.preventDefault();
        closeDashboard();
      }}
    >
      <header className="housing-dialog-header">
        <div className="housing-dialog-toolbar">
          <div>
            <p className="housing-dialog-brand">Tronhanh123</p>
            <p id="housing-dialog-title">Trung tâm phân tích</p>
          </div>
          <button type="button" className="housing-close" onClick={closeDashboard}>
            Đóng <span aria-hidden="true">×</span>
          </button>
        </div>
      </header>
      <HousingDashboard />
    </dialog>
  );
}
