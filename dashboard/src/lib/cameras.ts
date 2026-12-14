// Live IZUM cameras: pure helpers for the dashboard (tested in tests/cameras.test.ts).
// OBSERVABILITY ONLY: nothing here feeds signal control, and camera numbers are never mixed with
// simulated ones. Only numbers are shown: no pictures, no video, no stream links.
import { sortApproaches } from "./approaches";
import type { CameraClassCounts } from "./contracts";
import type {
  CameraHealthEvent,
  CameraHistoryPoint,
  CameraLaneReading,
  CameraProvenance,
  CameraView,
  CameraViewState,
  IntersectionView,
} from "./types";

/** As the backend's CAMERA_STALE_AFTER_S default; also used when the WebSocket stops. */
export const CAMERA_STALE_MS = 10_000;

// ---- class counts: null is "not detectable", never 0 -------------------------------------
export const CLASS_LABELS: Record<keyof CameraClassCounts, string> = {
  car: "Car",
  bus: "Bus",
  light_commercial: "Light commercial",
  motorcycle: "Motorcycle",
  ambulance: "Ambulance",
  fire_truck: "Fire truck",
};

export const NOT_DETECTABLE = "n/a – not detectable";
export const NOT_DETECTABLE_HINT =
  "The camera's model cannot detect this class, so it is not counted. This does not mean zero.";

export function formatClassCount(value: number | null | undefined): string {
  return value === null || value === undefined ? NOT_DETECTABLE : String(value);
}

export function classMix(counts: CameraClassCounts) {
  return (Object.keys(CLASS_LABELS) as (keyof CameraClassCounts)[]).map((cls) => ({
    cls,
    label: CLASS_LABELS[cls],
    value: counts[cls],
    text: formatClassCount(counts[cls]),
    detectable: counts[cls] !== null && counts[cls] !== undefined,
  }));
}

// ---- provenance ----------------------------------------------------------------------------
export type ProvenanceLabel = CameraProvenance["label"] | "NO DATA YET";

/** Always shown next to camera numbers. Anything not proven live counts as synthetic. */
export function provenanceLabel(p: CameraProvenance | null | undefined): ProvenanceLabel {
  if (!p) return "NO DATA YET";
  return p.source === "live_izum" && !p.synthetic ? "LIVE · IZUM camera" : "SYNTHETIC";
}

// ---- health, stale and age -----------------------------------------------------------------
export interface CameraEntry {
  view: CameraView;
  /** Browser clock when the last `camera` event or list for this camera arrived. */
  receivedAt: number;
}

export type CameraStore = Record<string, CameraEntry>;

/** Stale when the backend says so, or when nothing has arrived here for CAMERA_STALE_MS
 * (for example while the WebSocket is down). */
export function isStale(entry: CameraEntry, now: number, staleMs = CAMERA_STALE_MS): boolean {
  return entry.view.stale || now - entry.receivedAt > staleMs;
}

/** Seconds since the last observation, as the backend measured it, plus local time since. */
export function ageSeconds(entry: CameraEntry, now: number): number | null {
  if (entry.view.age_s === null) return null;
  return entry.view.age_s + Math.max(0, now - entry.receivedAt) / 1000;
}

export function formatDuration(seconds: number): string {
  if (seconds < 60) return `${Math.round(seconds)} s`;
  if (seconds < 3600) return `${Math.round(seconds / 60)} min`;
  return `${Math.round(seconds / 3600)} h`;
}

export function formatAge(seconds: number | null): string {
  return seconds === null ? "never" : `${formatDuration(seconds)} ago`;
}

/** HH:MM:SS in the browser's time zone. */
export function formatClock(iso: string): string {
  return new Date(iso).toLocaleTimeString([], { hour12: false });
}

/** True only while the numbers are current: ONLINE or DEGRADED and not stale. Anything else
 * is shown as "last known values", never as current. */
export function isCurrent(entry: CameraEntry, now: number): boolean {
  const s = entry.view.state;
  return (
    entry.view.observation !== null && (s === "ONLINE" || s === "DEGRADED") && !isStale(entry, now)
  );
}

/** "Last known values at 08:00:00 · 17 s old", or null while the values are current. */
export function lastKnownText(entry: CameraEntry, now: number): string | null {
  const obs = entry.view.observation;
  if (!obs || isCurrent(entry, now)) return null;
  const age = ageSeconds(entry, now);
  const old = age === null ? "" : ` · ${formatDuration(age)} old`;
  return `Last known values at ${formatClock(obs.ts)}${old}`;
}

export type Tone = "ok" | "warn" | "bad" | "muted";

/** State shown to the operator, as text (colour is only a second cue). */
export function cameraStatus(
  entry: CameraEntry,
  now: number,
): { state: CameraViewState | "NO DATA"; tone: Tone; text: string } {
  const v = entry.view;
  if (v.state === null || v.observation === null) {
    return { state: "NO DATA", tone: "muted", text: "No data yet" };
  }
  const down = ["OFFLINE", "FROZEN", "BACKOFF"].includes(v.state);
  if (down) return { state: v.state, tone: "bad", text: v.state };
  if (isStale(entry, now)) return { state: "STALE", tone: "muted", text: "STALE · no new data" };
  if (v.state === "DEGRADED") return { state: v.state, tone: "warn", text: "DEGRADED" };
  if (v.state === "STARTING") return { state: v.state, tone: "muted", text: "STARTING" };
  return { state: v.state, tone: "ok", text: v.state };
}

// ---- reducer for snapshot / camera / camera_health -----------------------------------------
export type CameraMessage =
  | { type: "snapshot"; data: { cameras?: CameraView[] } }
  | { type: "camera"; data: CameraView }
  | { type: "camera_health"; data: CameraHealthEvent }
  | { type: string; data: unknown };

/** The camera list after one WebSocket message. Returns the same object when nothing changed. */
export function applyCameraEvent(store: CameraStore, msg: CameraMessage, now: number): CameraStore {
  if (msg.type === "snapshot") {
    const list = (msg.data as { cameras?: CameraView[] }).cameras;
    if (!Array.isArray(list)) return store;
    return applyCameraList(list, now);
  }
  if (msg.type === "camera") {
    const view = msg.data as CameraView;
    return { ...store, [view.camera_id]: { view, receivedAt: now } };
  }
  if (msg.type === "camera_health") {
    const h = msg.data as CameraHealthEvent;
    const old = store[h.camera_id];
    if (!old) return store; // the next `camera` event or list brings the whole camera
    const view: CameraView = {
      ...old.view,
      state: h.state,
      stale: h.stale,
      availability: h.availability,
      last_seen: h.last_seen,
      provenance: h.provenance ?? old.view.provenance,
    };
    return { ...store, [h.camera_id]: { ...old, view } };
  }
  return store;
}

/** GET /cameras or snapshot.cameras: the full list replaces what we had. */
export function applyCameraList(list: CameraView[], now: number): CameraStore {
  return Object.fromEntries(list.map((view) => [view.camera_id, { view, receivedAt: now }]));
}

export const sortedCameras = (store: CameraStore): CameraEntry[] =>
  Object.values(store).sort((a, b) => a.view.display_name.localeCompare(b.view.display_name));

// ---- lanes ---------------------------------------------------------------------------------
/** Short label of a contract approach, as the backend's arm_of: north_east_2 -> NE2. */
export function armOf(approach: string): string {
  const sides: Record<string, string> = { north: "N", east: "E", south: "S", west: "W" };
  return approach
    .split("_")
    .map((part) => sides[part] ?? part)
    .join("");
}

export function laneLabel(lane: { lane_map_id: string | null; lane_id: string }): string {
  return lane.lane_map_id ?? `${lane.lane_id} (not in lane map)`;
}

export const ESTIMATE = "≈ estimate";

export function queueText(queueM: number, estimate: boolean): string {
  const m = `${queueM.toFixed(1)} m`;
  return estimate ? `${m} ${ESTIMATE}` : m;
}

// ---- live camera vs simulation: two sources side by side, never merged ---------------------
export interface LiveVsSimRow {
  /** Approach label as in the simulation view (NE2), or "unmapped". */
  arm: string;
  laneMapIds: string[];
  /** Camera only. Queue = longest lane queue of the approach, as the backend does for SUMO. */
  live: { queue_m: number; stopped: number; vehicles: number; estimate: boolean } | null;
  /** Simulation only (SUMO / synthetic edge), for the same approach. */
  sim: { queue_m: number } | null;
}

/**
 * Pairs the camera's lanes with the simulated approach queues of its mapped intersection by
 * lane_map id (lane_map id -> its approach -> the simulation's arm). The two values stay in
 * separate fields: nothing is averaged or merged.
 */
export function pairLiveVsSim(
  camera: CameraView,
  sim: IntersectionView | undefined,
): LiveVsSimRow[] {
  const lanes: CameraLaneReading[] = camera.observation?.lanes ?? [];
  const groups = new Map<string, CameraLaneReading[]>();
  for (const lane of lanes) {
    const key = lane.lane_map_id && lane.approach !== "TBD" ? armOf(lane.approach) : "unmapped";
    groups.set(key, [...(groups.get(key) ?? []), lane]);
  }
  const rows: LiveVsSimRow[] = [...groups.entries()].map(([arm, group]) => {
    const simReading = arm === "unmapped" ? undefined : sim?.approaches[arm];
    return {
      arm,
      laneMapIds: group.map((l) => l.lane_map_id ?? l.lane_id),
      live: {
        queue_m: Math.max(...group.map((l) => l.queue_m)),
        stopped: group.reduce((s, l) => s + l.stopped, 0),
        vehicles: group.reduce((s, l) => s + l.count, 0),
        estimate: group.some((l) => l.queue_method !== "homography"),
      },
      sim: simReading ? { queue_m: simReading.queue_length_m } : null,
    };
  });
  // Mapped lanes of the registry that the latest observation did not report.
  for (const lane of camera.lanes) {
    if (!lane.lane_map_id || lane.approach === "TBD") continue;
    const arm = armOf(lane.approach);
    if (rows.some((r) => r.arm === arm)) continue;
    const simReading = sim?.approaches[arm];
    rows.push({
      arm,
      laneMapIds: [lane.lane_map_id],
      live: null,
      sim: simReading ? { queue_m: simReading.queue_length_m } : null,
    });
  }
  const order = sortApproaches(rows.map((r) => r.arm).filter((arm) => arm !== "unmapped"));
  const rank = (arm: string) => (arm === "unmapped" ? order.length : order.indexOf(arm));
  return rows.sort((a, b) => rank(a.arm) - rank(b.arm));
}

// ---- per-lane history ----------------------------------------------------------------------
export const CAMERA_HISTORY_POINTS = 600; // 10 minutes at 1 Hz, as the backend keeps

/** Oldest first, one point per second (the newer wins), at most CAMERA_HISTORY_POINTS. */
export function mergeHistory(
  a: CameraHistoryPoint[],
  b: CameraHistoryPoint[],
): CameraHistoryPoint[] {
  const bySecond = new Map<number, CameraHistoryPoint>();
  for (const p of [...a, ...b]) bySecond.set(Math.floor(Date.parse(p.ts) / 1000), p);
  return [...bySecond.entries()]
    .sort((x, y) => x[0] - y[0])
    .slice(-CAMERA_HISTORY_POINTS)
    .map(([, p]) => p);
}

/** camera id -> lane id -> 1 Hz points, oldest first. */
export type CameraHistory = Record<string, Record<string, CameraHistoryPoint[]>>;

/** Adds the lanes of one `camera` event to the history (a new object; at most 10 minutes). */
export function appendObservation(history: CameraHistory, view: CameraView): CameraHistory {
  const obs = view.observation;
  if (!obs) return history;
  const lanes = { ...(history[view.camera_id] ?? {}) };
  for (const lane of obs.lanes) {
    const point = { ts: obs.ts, count: lane.count, stopped: lane.stopped, queue_m: lane.queue_m };
    lanes[lane.lane_id] = mergeHistory(lanes[lane.lane_id] ?? [], [point]);
  }
  return { ...history, [view.camera_id]: lanes };
}

/**
 * Evenly spaced round y-axis ticks from 0, e.g. 0/10/20/30 m: the smallest 1-2-5 step that
 * covers `max` in at most `intervals` steps (and at least `floor`).
 */
export function roundTicks(max: number, floor = 30, intervals = 4): number[] {
  const top = Math.max(floor, Number.isFinite(max) ? max : 0);
  const raw = top / intervals;
  const mag = 10 ** Math.floor(Math.log10(raw));
  const step = [1, 2, 2.5, 5, 10].map((f) => f * mag).find((s) => s * intervals >= top) ?? 10 * mag;
  const n = Math.ceil(top / step - 1e-9);
  return Array.from({ length: n + 1 }, (_, i) => Math.round(i * step * 100) / 100);
}
