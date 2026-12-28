// Live IZUM cameras: pure helpers for the dashboard (tested in tests/cameras.test.ts).
// OBSERVABILITY ONLY: nothing here feeds signal control, and camera numbers are never mixed with
// simulated ones. Only numbers are shown: no pictures, no video, no stream links.
import { sortApproaches } from "./approaches";
import type { CameraClassCounts, CameraFlow } from "./contracts";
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
  if (p.synthetic) return "SYNTHETIC";
  if (p.source === "live_izum") return "LIVE · IZUM camera";
  return p.source === "recorded_izum" ? "RECORDED · IZUM camera" : "SYNTHETIC";
}

/** Shown first: a live camera, else a recorded one, else the first of the list. */
export function defaultCamera(cameras: CameraEntry[]): CameraEntry | undefined {
  const of = (label: ProvenanceLabel) =>
    cameras.find((c) => provenanceLabel(c.view.provenance) === label);
  return of("LIVE · IZUM camera") ?? of("RECORDED · IZUM camera") ?? cameras[0];
}

/** "2026-12-18 12:03:20" (Izmir time) of a replayed picture; null for anything else. */
export function recordedText(at: string | null | undefined): string | null {
  if (!at) return null;
  return new Date(at).toLocaleString("sv-SE", { timeZone: "Europe/Istanbul" });
}

/** How many cameras send generated numbers, in words; null when none does. */
export function syntheticText(cameras: CameraEntry[]): string | null {
  const n = cameras.filter((c) => provenanceLabel(c.view.provenance) === "SYNTHETIC").length;
  if (n === 0) return null;
  const who = n === cameras.length ? "All" : `${n} of ${cameras.length}`;
  return `${who} cameras below are SYNTHETIC: a generator makes their numbers, no street is measured.`;
}

// ---- health, stale and age -----------------------------------------------------------------
export interface CameraEntry {
  view: CameraView;
  /** Browser clock when the last `camera` event or list for this camera arrived. */
  receivedAt: number;
}

export type CameraStore = Record<string, CameraEntry>;

/** How long without news before this camera counts as stale here: the backend's per-camera
 * limit (snapshot cameras of the fleet refresh every few minutes), at least CAMERA_STALE_MS. */
export function staleAfterMs(view: CameraView): number {
  return Math.max(CAMERA_STALE_MS, (view.stale_after_s ?? 0) * 1000);
}

/** Stale when the backend says so, or when nothing has arrived here for the camera's stale
 * limit (for example while the WebSocket is down). */
export function isStale(entry: CameraEntry, now: number, staleMs?: number): boolean {
  return entry.view.stale || now - entry.receivedAt > (staleMs ?? staleAfterMs(entry.view));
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
/** The municipality served no picture when the camera was last checked. */
export function offlineAtSource(v: CameraView): boolean {
  return v.review?.verdict === "offline_at_source";
}

export function cameraStatus(
  entry: CameraEntry,
  now: number,
): { state: CameraViewState | "NO DATA"; tone: Tone; text: string } {
  const v = entry.view;
  if (v.state === null || v.observation === null) {
    if (offlineAtSource(v)) {
      return { state: "NO DATA", tone: "bad", text: "Offline at the source" };
    }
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
  | { type: "camera_batch"; data: CameraBatch }
  | { type: string; data: unknown };

/** The backend's once-per-second `camera_batch` (several cameras changed in one tick). */
export interface CameraBatch {
  cameras: CameraView[];
  health: CameraHealthEvent[];
}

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
    return applyHealth(store, msg.data as CameraHealthEvent);
  }
  if (msg.type === "camera_batch") {
    const batch = msg.data as Partial<CameraBatch>;
    let next = store;
    if (Array.isArray(batch.cameras) && batch.cameras.length) {
      next = { ...next };
      for (const view of batch.cameras) next[view.camera_id] = { view, receivedAt: now };
    }
    for (const h of Array.isArray(batch.health) ? batch.health : []) next = applyHealth(next, h);
    return next;
  }
  return store;
}

function applyHealth(store: CameraStore, h: CameraHealthEvent): CameraStore {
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

/** Shown for stopped / queue values that could not be estimated (never as 0). */
export const NOT_ESTIMATED = "n/a";
export const NOT_ESTIMATED_HINT =
  "Could not be estimated: one picture only (snapshot visit) or the previous one is too old. This does not mean zero.";

export function queueText(queueM: number | null, estimate: boolean): string {
  if (queueM === null) return NOT_ESTIMATED;
  const m = `${queueM.toFixed(1)} m`;
  return estimate ? `${m} ${ESTIMATE}` : m;
}

export function countText(value: number | null | undefined): string {
  return value === null || value === undefined ? NOT_ESTIMATED : String(value);
}

// ---- live camera vs simulation: two sources side by side, never merged ---------------------
export interface LiveVsSimRow {
  /** Approach label as in the simulation view (NE2), or "unmapped". */
  arm: string;
  laneMapIds: string[];
  /** Camera only. Queue = longest lane queue of the approach, as the backend does for SUMO. */
  /** queue_m / stopped are null when no lane of the approach could estimate them. */
  live: {
    queue_m: number | null;
    stopped: number | null;
    vehicles: number;
    estimate: boolean;
  } | null;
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
        queue_m: maxOrNull(group.map((l) => l.queue_m)),
        stopped: sumOrNull(group.map((l) => l.stopped)),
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

/** The largest known value; null when none is known (null never counts as 0). */
export function maxOrNull(values: (number | null)[]): number | null {
  const known = values.filter((v): v is number => v !== null);
  return known.length ? Math.max(...known) : null;
}

/** The sum of the known values; null when none is known. */
export function sumOrNull(values: (number | null)[]): number | null {
  const known = values.filter((v): v is number => v !== null);
  return known.length ? known.reduce((a, b) => a + b, 0) : null;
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

// ---- flow counts: vehicles that passed each lane's count line -----------------------------
export interface FlowRow {
  laneId: string;
  label: string;
  inbound: number;
  flowText: string;
  classes: string;
  outbound: number;
}

/** Rows of the latest count bin (5-min preferred); null without tracking. Flow is "—" when
 * the bin was observed for less than half its length (the backend sends null). */
export function flowRows(view: CameraView): { bin: CameraFlow; rows: FlowRow[] } | null {
  const bin = view.flow?.last_5min ?? view.flow?.last_1min ?? null;
  if (!bin) return null;
  const known = new Map(view.lanes.map((l) => [l.lane_id, l]));
  const rows = bin.lanes.map((l) => {
    const info = known.get(l.lane_id);
    const classes = Object.entries(l.inbound_by_class)
      .filter(([, n]) => (n ?? 0) > 0)
      .map(([c, n]) => `${CLASS_LABELS[c as keyof CameraClassCounts] ?? c} ${n}`)
      .join(", ");
    return {
      laneId: l.lane_id,
      label: info?.lane_map_id ?? l.lane_id,
      inbound: l.inbound,
      flowText: l.flow_veh_h === null ? "—" : `${Math.round(l.flow_veh_h)} veh/h`,
      classes: classes || "—",
      outbound: l.outbound,
    };
  });
  return { bin, rows };
}

/** "5-min bin from 12:30, 96 % observed, 1 gap" */
export function flowBinText(bin: CameraFlow): string {
  const len = bin.window_s === 300 ? "5-min" : "1-min";
  const gaps = bin.gaps === 1 ? "1 gap" : `${bin.gaps} gaps`;
  return `${len} bin from ${formatClock(bin.bin_start)}, ${Math.round(bin.coverage * 100)} % observed, ${gaps}`;
}
