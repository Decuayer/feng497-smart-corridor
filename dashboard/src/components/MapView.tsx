"use client";

import L from "leaflet";
import "leaflet/dist/leaflet.css";
import { useEffect, useState, type ReactNode } from "react";
import {
  CircleMarker,
  MapContainer,
  Marker,
  Polyline,
  TileLayer,
  Tooltip,
  useMap,
  useMapEvents,
} from "react-leaflet";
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

// Live IZUM camera: an SVG camera glyph (same rendering at every size), coloured by health and
// drawn up and to the right of its true position, which a dot and a thin leader line mark. So it
// never hides the light's circle next to it (tekel-meydani is 12 m from Alsancak Station). The
// tooltip text carries the state too, not only the colour.
const CAMERA_COLOURS: Record<Tone, string> = {
  ok: "#1a7f37",
  warn: "#9a6700",
  bad: "#cf222e",
  muted: "#57606a",
};
const cameraIcons = new Map<string, L.DivIcon>();
function cameraIcon(tone: Tone, selected: boolean): L.DivIcon {
  const key = `${tone}-${selected}`;
  let icon = cameraIcons.get(key);
  if (!icon) {
    const c = CAMERA_COLOURS[tone];
    const ring = selected
      ? '<rect x="25" y="1" width="30" height="24" rx="5" fill="none" stroke="#2f6fdb" stroke-width="2.5"/>'
      : "";
    icon = L.divIcon({
      className: "cam-marker",
      html:
        '<svg width="56" height="48" viewBox="0 0 56 48" aria-hidden="true">' +
        '<line x1="4" y1="44" x2="30" y2="20" stroke="#1c2128" stroke-width="1.5"/>' +
        '<circle cx="4" cy="44" r="3" fill="#1c2128" stroke="#ffffff" stroke-width="1"/>' +
        ring +
        `<g class="cam-glyph"><rect x="28" y="7" width="24" height="15" rx="3" fill="${c}" stroke="#ffffff" stroke-width="1.5"/>` +
        `<rect x="32" y="3.5" width="7" height="4" rx="1" fill="${c}" stroke="#ffffff" stroke-width="1.2"/>` +
        `<circle cx="40" cy="14.5" r="4.2" fill="#ffffff"/><circle cx="40" cy="14.5" r="2" fill="${c}"/></g>` +
        "</svg>",
      iconSize: [56, 48],
      iconAnchor: [4, 44], // the true position: the dot at the end of the leader line
      tooltipAnchor: [36, -42], // above the glyph, clear of the intersection circle
    });
    cameraIcons.set(key, icon);
  }
  return icon;
}

const TIP_W = 230; // .cam-tip width + padding
const TIP_H = 120; // five lines

/**
 * The camera tooltip opens above the icon, clear of the intersection circle at the leader
 * line's end; where the map has no room above (icon near its top edge) it opens to the right,
 * else to the left. Offsets are from the icon's tooltipAnchor (the top centre of the glyph).
 */
function CameraTooltip({ at, children }: { at: [number, number]; children: ReactNode }) {
  const map = useMap();
  const [, redraw] = useState(0);
  const again = () => redraw((n) => n + 1);
  useMapEvents({ moveend: again, zoomend: again, resize: again });
  useEffect(() => {
    map.whenReady(() => redraw((n) => n + 1));
  }, [map]);
  const p = map.latLngToContainerPoint(at);
  const size = map.getSize();
  const glyph = { x: p.x + 36, top: p.y - 42 };
  const dir =
    glyph.top > TIP_H && glyph.x > TIP_W / 2 && glyph.x < size.x - TIP_W / 2
      ? "top"
      : p.x + 48 + TIP_W < size.x
        ? "right"
        : "left";
  // left: as high as the map allows, so it covers the circle as little as possible
  const leftY = Math.max(p.y - 76, TIP_H / 2 + 4) - glyph.top;
  const offset: [number, number] =
    dir === "top" ? [0, 0] : dir === "right" ? [12, 12] : [-12, leftY];
  return (
    <Tooltip key={dir} direction={dir} offset={offset} className="cam-tip">
      {children}
    </Tooltip>
  );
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
              <CameraTooltip at={[c.view.location!.lat, c.view.location!.lon]}>
                <strong>Camera: {name}</strong> ({provenanceLabel(c.view.provenance)})
                <br />
                {st.text}
                <br />
                {link
                  ? `${link.relation === "own" ? "Own" : "Proxy"} camera of ${prettyId(link.id)}`
                  : "Not mapped to a light"}
                <br />
                Observability only
              </CameraTooltip>
            </Marker>
          );
        })}
    </MapContainer>
  );
}
