import L from 'leaflet'
import MarkerClusterGroup from 'react-leaflet-cluster'
import 'react-leaflet-cluster/dist/assets/MarkerCluster.css'


const dinhDangSoPhong = new Intl.NumberFormat('vi-VN')

//MARKER CLUSTERING – GOM CỤM GHIM
//Show code 2: Đếm số phòng
function taoGhimCumPhong(cum) {
  const soPhong = cum.getChildCount()
  const kichThuoc = soPhong >= 100 ? 44 : 36
// getChildCount(): Đếm số phòng thuộc cụm.
// kichThuoc: Cụm có từ 100 phòng trở lên sử dụng biểu tượng 44 pixel, ngược lại là 36 pixel.
  // Tạo icon HTML hiển thị tổng số phòng trong cụm.
  return L.divIcon({
    className: 'tronhanh-map-cluster',
    html: `<span>${dinhDangSoPhong.format(soPhong)}<span class="tronhanh-map-cluster-label"> phòng</span></span>`,
    iconSize: [kichThuoc, kichThuoc],
  })
}

//  {MARKER CLUSTERING – GOM CỤM GHIM
//Show code 1: Xử lý gom cụm
export default function CumGhimPhong({ children }) {
  // Marker clustering: cấu hình ngưỡng gom ghim và dùng hàm tạo biểu tượng phía trên.
  return (
    <MarkerClusterGroup iconCreateFunction={taoGhimCumPhong} maxClusterRadius={44} showCoverageOnHover={false}>
      {children}
    </MarkerClusterGroup>
  )
  // children: Danh sách Marker được truyền vào.
  // MarkerClusterGroup: Thực hiện gom cụm.
  // maxClusterRadius={44}: Bán kính gom cụm tối đa 44 pixel.
  // iconCreateFunction: Chỉ định hàm tạo biểu tượng cụm.
  // showCoverageOnHover: Tắt hiển thị vùng bao quanh khi rê chuột.
}
