// Camera fleet (docs/decisions/0007-camera-fleet.md): pure helpers for the map, the cameras
// table and the pilot-candidates layer (tested in tests/fleet.test.ts). OBSERVABILITY ONLY.
import {
  ageSeconds,
  cameraStatus,
  formatDuration,
  offlineAtSource,
  type CameraEntry,
  type Tone,
} from "./cameras";
import type { CameraView } from "./types";

// ---- sampling ------------------------------------------------------------------------------
export type CameraMode = "stream" | "snapshot";

/** No sampling block = a stream at about 2 Hz (cameras from before the fleet). */
export function cameraMode(view: CameraView): CameraMode {
  return view.sampling?.mode ?? "stream";
}

/** "Live stream", "Replay of a recording", "Test stream" or "Snapshot · every ~13 min". */
export function refreshText(view: CameraView): string {
  const s = view.sampling;
  if (!s || s.mode === "stream") {
    if (view.provenance?.source === "recorded_izum") return "Replay of a recording";
    return view.provenance?.synthetic ? "Test stream" : "Live stream";
  }
  return `Snapshot · every ~${formatDuration(s.expected_interval_s)}`;
}

/** All vehicles of the whole picture (classes the model can see); null without data. */
export function vehicleCount(view: CameraView): number | null {
  const counts = view.observation?.counts_by_class;
  if (!counts) return null;
  return Object.values(counts).reduce<number>((sum, v) => sum + (v ?? 0), 0);
}

export function mappingText(view: CameraView, name: (id: string) => string): string {
  const link = view.intersection;
  if (!link) return "Not mapped to a light";
  const kind = link.relation === "own" ? "Own" : "Proxy";
  const check = link.needs_manual_verification ? " (not verified)" : "";
  return `${kind} camera of ${name(link.id)}${check}`;
}

export function hasRoi(view: CameraView): boolean {
  return view.has_roi ?? view.lanes.length > 0;
}

// ---- health groups, filters, sorting, paging -----------------------------------------------
export type HealthGroup = "current" | "degraded" | "stale" | "down" | "nodata";

export const HEALTH_GROUPS: { value: HealthGroup; label: string }[] = [
  { value: "current", label: "Online" },
  { value: "degraded", label: "Degraded" },
  { value: "stale", label: "Stale" },
  { value: "down", label: "Offline / frozen / backoff" },
  { value: "nodata", label: "No data yet" },
];

export function healthGroup(entry: CameraEntry, now: number): HealthGroup {
  const st = cameraStatus(entry, now);
  if (st.state === "NO DATA" && offlineAtSource(entry.view)) return "down";
  if (st.state === "NO DATA" || st.state === "STARTING") return "nodata";
  if (st.state === "STALE") return "stale";
  if (st.tone === "bad") return "down";
  if (st.tone === "warn") return "degraded";
  return "current";
}

export interface FleetFilter {
  health: HealthGroup | "all";
  mode: CameraMode | "all";
  mapped: "all" | "mapped" | "unmapped";
  roi: "all" | "yes" | "no";
  /** Part of the name or id, case-insensitive. */
  q: string;
}

export const NO_FILTER: FleetFilter = {
  health: "all",
  mode: "all",
  mapped: "all",
  roi: "all",
  q: "",
};

export function filterFleet(entries: CameraEntry[], f: FleetFilter, now: number): CameraEntry[] {
  const q = f.q.trim().toLocaleLowerCase("tr");
  return entries.filter((e) => {
    const v = e.view;
    if (f.health !== "all" && healthGroup(e, now) !== f.health) return false;
    if (f.mode !== "all" && cameraMode(v) !== f.mode) return false;
    if (f.mapped !== "all" && (v.intersection !== null) !== (f.mapped === "mapped")) return false;
    if (f.roi !== "all" && hasRoi(v) !== (f.roi === "yes")) return false;
    if (q) {
      const text = `${v.display_name} ${v.camera_id}`.toLocaleLowerCase("tr");
      if (!text.includes(q)) return false;
    }
    return true;
  });
}

const VERDICTS = {
  counted: "Counted with lanes",
  usable: "Shows a road, not counted yet",
  unsuitable: "Not suitable for counting",
  offline_at_source: "No picture from the municipality",
} as const;

/** "Counted with lanes, checked 2026-12-24", or null when nobody has looked at the picture. */
export function reviewText(v: CameraView): { verdict: string; date: string } | null {
  return v.review ? { verdict: VERDICTS[v.review.verdict], date: v.review.checked_at } : null;
}

export type SortKey = "name" | "vehicles" | "availability" | "last_seen" | "tier";
export const SORT_LABELS: Record<SortKey, string> = {
  name: "Name",
  vehicles: "Vehicles",
  availability: "Availability",
  last_seen: "Last seen",
  tier: "Priority",
};

/** The value to sort by; null (unknown) always sorts last, whatever the direction. */
function sortValue(entry: CameraEntry, key: SortKey, now: number): number | string | null {
  const v = entry.view;
  switch (key) {
    case "name":
      return v.display_name.toLocaleLowerCase("tr");
    case "vehicles":
      return vehicleCount(v);
    case "availability":
      return v.availability;
    case "last_seen": {
      const age = ageSeconds(entry, now);
      return age === null ? null : -age; // most recent first when descending
    }
    case "tier":
      return v.priority_tier ?? null;
  }
}

export function sortFleet(
  entries: CameraEntry[],
  key: SortKey,
  descending: boolean,
  now: number,
): CameraEntry[] {
  const rows = entries.map((e) => ({ e, value: sortValue(e, key, now) }));
  rows.sort((a, b) => {
    if (a.value === null || b.value === null) {
      if (a.value === b.value) return a.e.view.camera_id.localeCompare(b.e.view.camera_id);
      return a.value === null ? 1 : -1;
    }
    const cmp =
      typeof a.value === "string"
        ? a.value.localeCompare(String(b.value), "tr")
        : a.value - Number(b.value);
    return (
      (descending ? -cmp : cmp) || a.e.view.camera_id.localeCompare(b.e.view.camera_id) // stable
    );
  });
  return rows.map((r) => r.e);
}

export function paginate<T>(items: T[], page: number, size: number) {
  const pages = Math.max(1, Math.ceil(items.length / size));
  const current = Math.min(Math.max(1, page), pages);
  return { rows: items.slice((current - 1) * size, current * size), page: current, pages };
}

export interface FleetSummary {
  total: number;
  current: number;
  degraded: number;
  stale: number;
  down: number;
  nodata: number;
  snapshot: number;
  stream: number;
  mapped: number;
}

export function summarise(entries: CameraEntry[], now: number): FleetSummary {
  const out: FleetSummary = {
    total: entries.length,
    current: 0,
    degraded: 0,
    stale: 0,
    down: 0,
    nodata: 0,
    snapshot: 0,
    stream: 0,
    mapped: 0,
  };
  for (const e of entries) {
    out[healthGroup(e, now)] += 1;
    out[cameraMode(e.view)] += 1;
    if (e.view.intersection) out.mapped += 1;
  }
  return out;
}

// ---- map clustering ------------------------------------------------------------------------
export interface ScreenPoint {
  id: string;
  x: number;
  y: number;
}

export interface Cluster {
  ids: string[];
  x: number;
  y: number;
}

/**
 * Grid clustering in screen pixels (no extra map library): points in the same `cell` × `cell`
 * square become one cluster at their mean position. Deterministic: clusters sorted by their
 * first id, ids sorted.
 */
export function clusterPoints(points: ScreenPoint[], cell: number): Cluster[] {
  const cells = new Map<string, ScreenPoint[]>();
  for (const p of points) {
    const key = `${Math.floor(p.x / cell)}:${Math.floor(p.y / cell)}`;
    cells.set(key, [...(cells.get(key) ?? []), p]);
  }
  return [...cells.values()]
    .map((group) => ({
      ids: group.map((p) => p.id).sort(),
      x: group.reduce((s, p) => s + p.x, 0) / group.length,
      y: group.reduce((s, p) => s + p.y, 0) / group.length,
    }))
    .sort((a, b) => a.ids[0].localeCompare(b.ids[0]));
}

/** Below this zoom level the map clusters cameras. */
export const CLUSTER_BELOW_ZOOM = 15;

const TONE_RANK: Record<Tone, number> = { bad: 3, warn: 2, muted: 1, ok: 0 };

/** A cluster shows its worst member, so a broken camera is never hidden by healthy ones. */
export function worstTone(tones: Tone[]): Tone {
  return tones.reduce<Tone>((w, t) => (TONE_RANK[t] > TONE_RANK[w] ? t : w), "ok");
}

// ---- pilot candidates layer (edge/reports/pilot_candidates, a proposal) --------------------
export interface PilotCandidate {
  id: string;
  name: string;
  rank: number;
  score: number;
  list: "contiguous" | "cluster";
  lat: number;
  lon: number;
  cameras: { id: string; distance_m: number }[];
  reasons: string[];
  checkByEye: string[];
}

export interface ExtensionArea {
  id: string;
  name: string;
  list: "contiguous" | "cluster";
  meanScore: number;
  signals: number;
  roadKm: number;
  /** [[south, west], [north, east]] */
  bounds: [[number, number], [number, number]];
}

export interface PilotLayer {
  candidates: PilotCandidate[];
  areas: ExtensionArea[];
  attribution: string;
}

interface Feature {
  geometry?: { type?: string; coordinates?: unknown };
  properties?: Record<string, unknown>;
}

/** The dashboard's copy of candidates.geojson; anything malformed is skipped, not shown. */
export function parsePilotLayer(raw: unknown, top = 15): PilotLayer {
  const doc = (raw ?? {}) as { features?: Feature[]; attribution?: unknown };
  const features = Array.isArray(doc.features) ? doc.features : [];
  const candidates: PilotCandidate[] = [];
  const areas: ExtensionArea[] = [];
  for (const item of features) {
    const f: Feature = item ?? {};
    const p = f.properties ?? {};
    const coords = f.geometry?.coordinates;
    if (p.kind === "candidate" && f.geometry?.type === "Point" && Array.isArray(coords)) {
      const [lon, lat] = coords as number[];
      if (typeof lat !== "number" || typeof lon !== "number") continue;
      candidates.push({
        id: String(p.id),
        name: String(p.name ?? p.id),
        rank: Number(p.rank),
        score: Number(p.score),
        list: p.list === "contiguous" ? "contiguous" : "cluster",
        lat,
        lon,
        cameras: Array.isArray(p.cameras) ? (p.cameras as PilotCandidate["cameras"]) : [],
        reasons: Array.isArray(p.reasons) ? (p.reasons as string[]) : [],
        checkByEye: Array.isArray(p.check_by_eye) ? (p.check_by_eye as string[]) : [],
      });
    }
    if (p.kind === "extension_area" && f.geometry?.type === "Polygon" && Array.isArray(coords)) {
      const ring = (coords as number[][][])[0] ?? [];
      const lons = ring.map((c) => c[0]);
      const lats = ring.map((c) => c[1]);
      if (!ring.length) continue;
      areas.push({
        id: String(p.id),
        name: String(p.name ?? p.id),
        list: p.list === "contiguous" ? "contiguous" : "cluster",
        meanScore: Number(p.mean_score),
        signals: Number(p.signals_in_bbox),
        roadKm: Number(p.road_km),
        bounds: [
          [Math.min(...lats), Math.min(...lons)],
          [Math.max(...lats), Math.max(...lons)],
        ],
      });
    }
  }
  // The best of each list, so separate clusters do not crowd out the corridor extensions.
  const best = (list: PilotCandidate["list"]) =>
    candidates
      .filter((c) => c.list === list)
      .sort((a, b) => a.rank - b.rank)
      .slice(0, top);
  return {
    candidates: [...best("contiguous"), ...best("cluster")],
    areas,
    attribution: typeof doc.attribution === "string" ? doc.attribution : "",
  };
}
