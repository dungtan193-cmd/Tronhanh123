import L from 'leaflet'
import MarkerClusterGroup from 'react-leaflet-cluster'
import 'react-leaflet-cluster/dist/assets/MarkerCluster.css'

const dinhDangSoPhong = new Intl.NumberFormat('vi-VN')

function taoGhimCumPhong(cum) {
  const soPhong = cum.getChildCount()
  const kichThuoc = soPhong >= 100 ? 44 : 36

  return L.divIcon({
    className: 'tronhanh-map-cluster',
    html: `<span>${dinhDangSoPhong.format(soPhong)}<span class="tronhanh-map-cluster-label"> phòng</span></span>`,
    iconSize: [kichThuoc, kichThuoc],
  })
}

export default function CumGhimPhong({ children }) {
  return (
    <MarkerClusterGroup iconCreateFunction={taoGhimCumPhong} maxClusterRadius={44} showCoverageOnHover={false}>
      {children}
    </MarkerClusterGroup>
  )
}
