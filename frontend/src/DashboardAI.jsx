import React from "react";
import HousingDashboard from "./HousingDashboard";
export default function DashboardAI({onClose}) {
 return <div style={{position:"fixed",inset:0,zIndex:21000,overflowY:"auto",background:"#f4f7fb"}}>
 <div style={{position:"sticky",top:0,zIndex:1001,background:"white",padding:14,display:"flex",justifyContent:"space-between"}}><strong>Tronhanh123 — Trung tâm phân tích</strong><button onClick={onClose}>Đóng</button></div>
 <HousingDashboard />
 </div>;
}
