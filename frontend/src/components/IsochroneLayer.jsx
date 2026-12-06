import { GeoJSON } from "react-leaflet";

export default function IsochroneLayer({
  data,
  minutes
}) {
  if (!data || !minutes) return null;

  const feature = data.features?.find(
    (item) =>
      item.properties.minutes === Number(minutes)
  );

  if (!feature) return null;

  return (
    <GeoJSON
      key={`${minutes}-${JSON.stringify(data.origin)}`}
      data={feature}
      style={{
        color: feature.properties.color,
        weight: 2,
        opacity: 0.9,
        fillColor: feature.properties.color,
        fillOpacity: 0.25
      }}
      interactive={false}
    />
  );
}
