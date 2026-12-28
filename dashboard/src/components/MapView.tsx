"use client";

import L from "leaflet";
import "leaflet/dist/leaflet.css";
import { useEffect, useState, type ReactNode } from "react";
import {
  CircleMarker,
  MapContainer,
  Marker,
  Polyline,
  Rectangle,
  TileLayer,
  Tooltip,
  useMap,
  useMapEvents,
} from "react-leaflet";
import {
  ageSeconds,
  cameraStatus,
  formatAge,
  provenanceLabel,
  type CameraEntry,
  type Tone,
} from "@/lib/cameras";
import {
  cameraMode,
  CLUSTER_BELOW_ZOOM,
  clusterPoints,
  mappingText,
  parsePilotLayer,
  refreshText,
  worstTone,
  type CameraMode,
  type PilotLayer,
} from "@/lib/fleet";
import { locate, prettyId } from "@/lib/locations";
import type { Light } from "@/lib/registry";
import type { Preclear } from "@/lib/greenwave";
import type { SimState } from "@/lib/simMetrics";
import type { TwinMap } from "@/lib/twinMap";
import type { Emergency, IntersectionView, Signal } from "@/lib/types";
import { type MapLayer, TwinLayer } from "./TwinLayer";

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
/**
 * Stream cameras: a filled glyph. Snapshot cameras (refreshed every few minutes): an outlined
 * glyph. Not mapped to a light: a dashed outline and a hollow position dot. Colour = health.
 */
function cameraIcon(tone: Tone, selected: boolean, mode: CameraMode, mapped: boolean): L.DivIcon {
  const key = `${tone}-${selected}-${mode}-${mapped}`;
  let icon = cameraIcons.get(key);
  if (!icon) {
    const c = CAMERA_COLOURS[tone];
    const snapshot = mode === "snapshot";
    const body = snapshot ? "#ffffff" : c;
    const edge = snapshot ? c : "#ffffff";
    const width = snapshot ? 2.5 : 1.5;
    const dash = mapped ? "" : ' stroke-dasharray="3 2"';
    const dot = mapped ? "#1c2128" : "#ffffff";
    const ring = selected
      ? '<rect x="25" y="1" width="30" height="24" rx="5" fill="none" stroke="#2f6fdb" stroke-width="2.5"/>'
      : "";
    icon = L.divIcon({
      className: "cam-marker",
      html:
        '<svg width="56" height="48" viewBox="0 0 56 48" aria-hidden="true">' +
        '<line x1="4" y1="44" x2="30" y2="20" stroke="#1c2128" stroke-width="1.5"/>' +
        `<circle cx="4" cy="44" r="3" fill="${dot}" stroke="#1c2128" stroke-width="1.2"/>` +
        ring +
        `<g class="cam-glyph"><rect x="28" y="7" width="24" height="15" rx="3" fill="${body}" stroke="${edge}" stroke-width="${width}"${dash}/>` +
        `<rect x="32" y="3.5" width="7" height="4" rx="1" fill="${c}" stroke="#ffffff" stroke-width="1.2"/>` +
        `<circle cx="40" cy="14.5" r="4.2" fill="${snapshot ? c : "#ffffff"}"/><circle cx="40" cy="14.5" r="2" fill="${snapshot ? "#ffffff" : c}"/></g>` +
        "</svg>",
      iconSize: [56, 48],
      iconAnchor: [4, 44], // the true position: the dot at the end of the leader line
      tooltipAnchor: [36, -42], // above the glyph, clear of the intersection circle
    });
    cameraIcons.set(key, icon);
  }
  return icon;
}

/** Several cameras close together on screen: one badge with their number, coloured by the
 * worst health among them (a broken camera is never hidden by healthy ones). */
function clusterIcon(count: number, tone: Tone): L.DivIcon {
  const size = count < 10 ? 30 : count < 50 ? 36 : 42;
  return L.divIcon({
    className: "cam-cluster-icon",
    html: `<span class="cam-cluster cam-cluster-${tone}" style="width:${size}px;height:${size}px">${count}</span>`,
    iconSize: [size, size],
    iconAnchor: [size / 2, size / 2],
  });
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
  showCandidates = false,
  fitKey = 0,
  sim = null,
  twin = null,
  layer = "los",
  signals = {},
  preclears = [],
  selectedLink,
  onPickLink,
}: {
  views: IntersectionView[];
  lights: Light[];
  emergencies: Emergency[];
  onSelect: (id: string) => void;
  cameras?: CameraEntry[];
  now?: number;
  selectedCamera?: string | null;
  onSelectCamera?: (cameraId: string) => void;
  /** Show the pilot-candidates proposal (public/pilot_candidates.geojson). */
  showCandidates?: boolean;
  /** Change it to fit the map to every camera. */
  fitKey?: number;
  /** The running twin; without it the map falls back to the queues of the telemetry. */
  sim?: SimState | null;
  twin?: TwinMap | null;
  layer?: MapLayer;
  signals?: Record<string, Signal>;
  preclears?: Preclear[];
  selectedLink?: string;
  onPickLink?: (linkId: string) => void;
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
      {sim ? (
        <TwinLayer
          sim={sim}
          twin={twin}
          layer={layer}
          signals={signals}
          preclears={preclears}
          selectedLink={selectedLink}
          onPickLink={onPickLink}
          onSelect={onSelect}
        />
      ) : (
        <TelemetryLights
          views={views}
          lights={lights.filter((l) => !reporting.has(l.id))}
          onSelect={onSelect}
        />
      )}
      {showCandidates && <PilotCandidatesLayer />}
      <CameraLayer
        cameras={cameras}
        now={now}
        selectedCamera={selectedCamera}
        onSelect={onSelect}
        onSelectCamera={onSelectCamera}
      />
      <FitFleet cameras={cameras} trigger={fitKey} />
    </MapContainer>
  );
}

/** Fallback when the twin does not report: queues of the telemetry, as circles. */
function TelemetryLights({
  views,
  lights,
  onSelect,
}: {
  views: IntersectionView[];
  lights: Light[];
  onSelect: (id: string) => void;
}) {
  return (
    <>
      {/* Lights without edge data: small neutral dots. */}
      {lights.map((l) => (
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
    </>
  );
}

function CameraLayer({
  cameras,
  now,
  selectedCamera,
  onSelect,
  onSelectCamera,
}: {
  cameras: CameraEntry[];
  now: number;
  selectedCamera: string | null;
  onSelect: (id: string) => void;
  onSelectCamera?: (cameraId: string) => void;
}) {
  const map = useMap();
  // Re-rendered after every zoom or move: cheap for ~100 cameras, no memo needed.
  const [, redraw] = useState(0);
  const again = () => redraw((n) => n + 1);
  useMapEvents({ zoomend: again, moveend: again });
  const placed = cameras.filter((c) => c.view.location);
  const byId = new Map(placed.map((c) => [c.view.camera_id, c]));
  const zoom = map.getZoom();
  const clusters =
    zoom >= CLUSTER_BELOW_ZOOM
      ? placed.map((c) => ({ ids: [c.view.camera_id] }))
      : clusterPoints(
          placed.map((c) => {
            const p = map.project([c.view.location!.lat, c.view.location!.lon], zoom);
            return { id: c.view.camera_id, x: p.x, y: p.y };
          }),
          56,
        );

  return (
    <>
      {clusters.map((cl) => {
        const members = cl.ids.map((id) => byId.get(id)!).filter(Boolean);
        if (members.length === 1) {
          return (
            <CameraMarker
              key={`camera-${members[0].view.camera_id}`}
              entry={members[0]}
              now={now}
              selected={members[0].view.camera_id === selectedCamera}
              onSelect={onSelect}
              onSelectCamera={onSelectCamera}
            />
          );
        }
        const tones = members.map((m) => cameraStatus(m, now).tone);
        const tone = worstTone(tones);
        const lats = members.map((m) => m.view.location!.lat);
        const lons = members.map((m) => m.view.location!.lon);
        const centre: [number, number] = [
          lats.reduce((a, b) => a + b, 0) / lats.length,
          lons.reduce((a, b) => a + b, 0) / lons.length,
        ];
        const down = tones.filter((t) => t === "bad").length;
        const label = `${members.length} cameras${down ? `, ${down} down` : ""}`;
        return (
          <Marker
            key={`cluster-${cl.ids[0]}`}
            position={centre}
            icon={clusterIcon(members.length, tone)}
            title={label}
            alt={label}
            keyboard
            zIndexOffset={400}
            eventHandlers={{
              click: () =>
                map.fitBounds(
                  L.latLngBounds(members.map((m) => [m.view.location!.lat, m.view.location!.lon])),
                  { padding: [40, 40], maxZoom: CLUSTER_BELOW_ZOOM + 1 },
                ),
            }}
          >
            <Tooltip>
              <strong>{label}</strong>
              <br />
              {members
                .slice(0, 5)
                .map((m) => m.view.display_name)
                .join(", ")}
              {members.length > 5 ? ` and ${members.length - 5} more` : ""}
              <br />
              Click to zoom in
            </Tooltip>
          </Marker>
        );
      })}
    </>
  );
}

function CameraMarker({
  entry: c,
  now,
  selected,
  onSelect,
  onSelectCamera,
}: {
  entry: CameraEntry;
  now: number;
  selected: boolean;
  onSelect: (id: string) => void;
  onSelectCamera?: (cameraId: string) => void;
}) {
  const st = cameraStatus(c, now);
  const link = c.view.intersection;
  const name = c.view.display_name;
  const at: [number, number] = [c.view.location!.lat, c.view.location!.lon];
  return (
    <Marker
      position={at}
      icon={cameraIcon(st.tone, selected, cameraMode(c.view), link !== null)}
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
      <CameraTooltip at={at}>
        <strong>Camera: {name}</strong> ({provenanceLabel(c.view.provenance)})
        <br />
        {st.text} · last seen {formatAge(ageSeconds(c, now))}
        <br />
        {refreshText(c.view)}
        <br />
        {mappingText(c.view, prettyId)}
        <br />
        Observability only
      </CameraTooltip>
    </Marker>
  );
}

/** Fits the map to every camera with a position whenever `trigger` changes (not at start). */
function FitFleet({ cameras, trigger }: { cameras: CameraEntry[]; trigger: number }) {
  const map = useMap();
  useEffect(() => {
    if (!trigger) return;
    const points = cameras
      .filter((c) => c.view.location)
      .map((c) => [c.view.location!.lat, c.view.location!.lon] as [number, number]);
    if (points.length) map.fitBounds(L.latLngBounds(points), { padding: [24, 24] });
    // Only a new trigger fits the map, not every camera update.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [trigger, map]);
  return null;
}

// Pilot candidates: a PROPOSAL from edge/scripts/pilot_candidates.py, never live data.
const CANDIDATE_COLOURS = { contiguous: "#8250df", cluster: "#0a7c86" } as const;

function PilotCandidatesLayer() {
  const [layer, setLayer] = useState<PilotLayer | null>(null);
  useEffect(() => {
    let closed = false;
    fetch("/pilot_candidates.geojson")
      .then((r) => (r.ok ? r.json() : null))
      .then((doc) => {
        if (!closed) setLayer(parsePilotLayer(doc));
      })
      .catch(() => {});
    return () => {
      closed = true;
    };
  }, []);
  if (!layer) return null;
  return (
    <>
      {layer.areas.map((a) => (
        <Rectangle
          key={a.id}
          bounds={a.bounds}
          pathOptions={{
            color: CANDIDATE_COLOURS[a.list],
            weight: 2,
            dashArray: "6 6",
            fillOpacity: 0.05,
          }}
        >
          <Tooltip sticky>
            <strong>Proposed SUMO extension: {a.name}</strong>
            <br />
            {a.list === "contiguous" ? "Corridor extension" : "Separate cluster"} · mean score{" "}
            {a.meanScore.toFixed(1)}
            <br />
            {a.signals} signalised junctions, {a.roadKm.toFixed(1)} km of road
            <br />
            Proposal only (edge/reports/pilot_candidates)
          </Tooltip>
        </Rectangle>
      ))}
      {layer.candidates.map((c) => (
        <CircleMarker
          key={c.id}
          center={[c.lat, c.lon]}
          radius={7}
          pathOptions={{
            color: "#ffffff",
            weight: 2,
            fillColor: CANDIDATE_COLOURS[c.list],
            fillOpacity: 0.95,
          }}
        >
          <Tooltip>
            <strong>
              Pilot candidate #{c.rank}: {c.name}
            </strong>
            <br />
            Score {c.score.toFixed(1)} ·{" "}
            {c.list === "contiguous" ? "corridor extension" : "separate cluster"}
            <br />
            {c.reasons[0] ?? ""}
            {c.checkByEye.length > 0 && (
              <>
                <br />
                To verify by eye: {c.checkByEye[0]}
              </>
            )}
          </Tooltip>
        </CircleMarker>
      ))}
    </>
  );
}
