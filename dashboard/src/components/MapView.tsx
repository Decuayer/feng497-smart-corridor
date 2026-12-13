"use client";

import "leaflet/dist/leaflet.css";
import { CircleMarker, MapContainer, Polyline, TileLayer, Tooltip } from "react-leaflet";
import { locate, prettyId } from "@/lib/locations";
import type { Light } from "@/lib/registry";
import type { Emergency, IntersectionView } from "@/lib/types";

// Queue thresholds are for the *sum of all arms* in metres.
function colour(v: IntersectionView) {
  if (v.status !== "online") return "#8a8f98";
  if (v.total_queue_m < 100) return "#2da44e";
  if (v.total_queue_m < 200) return "#e0a100";
  return "#d1242f";
}

export default function MapView({
  views,
  lights,
  emergencies,
  onSelect,
}: {
  views: IntersectionView[];
  lights: Light[];
  emergencies: Emergency[];
  onSelect: (id: string) => void;
}) {
  const reporting = new Set(views.map((v) => v.intersection_id));
  return (
    <MapContainer center={[38.4295, 27.14]} zoom={14} scrollWheelZoom={false} className="map">
      <TileLayer
        attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>'
        url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
      />
      {emergencies.map((e) =>
        e.next_intersections.length > 1 ? (
          <Polyline
            key={e.vehicle_id}
            positions={e.next_intersections.map(locate)}
            pathOptions={{ color: "#d1242f", weight: 6, opacity: 0.85, dashArray: "10 8" }}
          >
            <Tooltip sticky>
              {e.vehicle_id}: green corridor via {e.next_intersections.length} intersections
            </Tooltip>
          </Polyline>
        ) : null,
      )}
      {/* Lights without edge data: small neutral dots. */}
      {lights
        .filter((l) => !reporting.has(l.id))
        .map((l) => (
          <CircleMarker
            key={l.id}
            center={locate(l.id)}
            radius={5}
            pathOptions={{ color: "#ffffff", weight: 1, fillColor: "#57606a", fillOpacity: 0.9 }}
          >
            <Tooltip>
              <strong>{l.display_name}</strong>
              <br />
              {l.class === "pilot" ? "No data yet" : "Signal only, no edge data"}
            </Tooltip>
          </CircleMarker>
        ))}
      {views.map((v) => (
        <CircleMarker
          key={v.intersection_id}
          center={locate(v.intersection_id)}
          radius={10 + Math.min(14, v.total_queue_m / 20)}
          pathOptions={{ color: "#ffffff", weight: 2, fillColor: colour(v), fillOpacity: 0.9 }}
          eventHandlers={{ click: () => onSelect(v.intersection_id) }}
        >
          <Tooltip>
            <strong>{prettyId(v.intersection_id)}</strong>
            <br />
            Total queue {v.total_queue_m.toFixed(0)} m ({v.status})
          </Tooltip>
        </CircleMarker>
      ))}
    </MapContainer>
  );
}
