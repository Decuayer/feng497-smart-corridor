"use client";

import L from "leaflet";
import "leaflet/dist/leaflet.css";
import { CircleMarker, MapContainer, Marker, Polyline, TileLayer, Tooltip } from "react-leaflet";
import { cameraStatus, provenanceLabel, type CameraEntry, type Tone } from "@/lib/cameras";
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

// Live IZUM camera: a square camera glyph (not a circle), coloured by health. Shapes and the
// tooltip text carry the state too, not only the colour.
const cameraIcons = new Map<string, L.DivIcon>();
function cameraIcon(tone: Tone, selected: boolean): L.DivIcon {
  const key = `${tone}-${selected}`;
  let icon = cameraIcons.get(key);
  if (!icon) {
    icon = L.divIcon({
      className: "",
      html: `<span class="cam-pin cam-pin-${tone}${selected ? " cam-pin-sel" : ""}"><span class="cam-lens"></span></span>`,
      iconSize: [26, 20],
      iconAnchor: [13, 10],
    });
    cameraIcons.set(key, icon);
  }
  return icon;
}

export default function MapView({
  views,
  lights,
  emergencies,
  onSelect,
  cameras = [],
  now = 0,
  selectedCamera = null,
  onSelectCamera,
}: {
  views: IntersectionView[];
  lights: Light[];
  emergencies: Emergency[];
  onSelect: (id: string) => void;
  cameras?: CameraEntry[];
  now?: number;
  selectedCamera?: string | null;
  onSelectCamera?: (cameraId: string) => void;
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
      {cameras
        .filter((c) => c.view.location)
        .map((c) => {
          const st = cameraStatus(c, now);
          const link = c.view.intersection;
          const name = c.view.display_name;
          return (
            <Marker
              key={`camera-${c.view.camera_id}`}
              position={[c.view.location!.lat, c.view.location!.lon]}
              icon={cameraIcon(st.tone, c.view.camera_id === selectedCamera)}
              title={`Camera ${name}: ${st.state}`}
              alt={`Camera ${name}: ${st.state}`}
              keyboard
              zIndexOffset={500}
              eventHandlers={{
                click: () => {
                  onSelectCamera?.(c.view.camera_id);
                  if (link) onSelect(link.id);
                },
              }}
            >
              <Tooltip>
                <strong>Camera: {name}</strong> ({provenanceLabel(c.view.provenance)})
                <br />
                {st.text}
                <br />
                {link
                  ? `${link.relation === "own" ? "Own" : "Proxy"} camera of ${prettyId(link.id)}`
                  : "Not mapped to a light"}
                <br />
                Observability only
              </Tooltip>
            </Marker>
          );
        })}
    </MapContainer>
  );
}
