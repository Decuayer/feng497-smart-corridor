// What the running twin measures (`ai/metrics`, ADR 0011). SIMULATION, never field data.
import type { SimMetrics } from "./contracts";

export type SimState = SimMetrics & {
  sim_time_s: number;
  /** backend clock, seconds */
  received: number;
  /** when this browser got it (ms) */
  at: number;
};
export type Los = "A" | "B" | "C" | "D" | "E" | "F";
export type Tone = "ok" | "warn" | "bad" | "muted";

export interface TrailPoint {
  sim_time_s: number;
  vehicles: number;
  waiting_outside: number;
  production_veh_km_h: number;
  total_delay_veh_h: number;
  shadow_vehicles: number | null;
  shadow_delay_veh_h: number | null;
}

/** Older than this: the numbers are the last known ones, not live. */
export const SIM_STALE_MS = 10_000;
export const isLive = (s: SimState | null, now: number): s is SimState =>
  !!s && now - s.at < SIM_STALE_MS;

const MAX_TRAIL = 900; // as the backend keeps

/** One point per report; a clock that went back is a new run and starts a new trail. */
export function addToTrail(old: TrailPoint[], s: Omit<SimState, "at">): TrailPoint[] {
  const last = old[old.length - 1];
  if (last && s.sim_time_s === last.sim_time_s) return old;
  if (s.network.elapsed_s < 60) return old; // flow is a mean over the last minute
  const point: TrailPoint = {
    sim_time_s: s.sim_time_s,
    vehicles: s.network.vehicles,
    waiting_outside: s.network.waiting_outside,
    production_veh_km_h: s.network.production_veh_km_h,
    total_delay_veh_h: s.network.total_delay_veh_h,
    shadow_vehicles: s.shadow?.vehicles ?? null,
    shadow_delay_veh_h: s.shadow?.total_delay_veh_h ?? null,
  };
  return last && s.sim_time_s < last.sim_time_s ? [point] : [...old.slice(1 - MAX_TRAIL), point];
}

/** At most `n` points, always with the newest one (charts redraw every second). */
export function thin<T>(rows: T[], n: number): T[] {
  if (rows.length <= n) return rows;
  const step = (rows.length - 1) / (n - 1);
  return Array.from({ length: n }, (_, i) => rows[Math.round(i * step)]);
}

// ---- level of service (HCM 6, signalised intersections: control delay per vehicle) ----------
export const LOS_LIMITS: [Los, number][] = [
  ["A", 10],
  ["B", 20],
  ["C", 35],
  ["D", 55],
  ["E", 80],
  ["F", Infinity],
];
export const losOf = (delayS: number): Los => LOS_LIMITS.find(([, max]) => delayS <= max)![0];
export const LOS_TONE: Record<Los, Tone> = {
  A: "ok",
  B: "ok",
  C: "ok",
  D: "warn",
  E: "warn",
  F: "bad",
};
export const LOS_TEXT: Record<Los, string> = {
  A: "hardly any waiting",
  B: "short waits",
  C: "acceptable waits",
  D: "noticeable waits",
  E: "long waits, near capacity",
  F: "over capacity",
};

// ---- speeds of the arterial sections -----------------------------------------------------------
export interface SpeedClass {
  id: "free" | "slow" | "congested" | "jammed";
  label: string;
  colour: string;
  width: number;
}
/** Width as well as colour, so the map reads without colour vision. Drawn on light map tiles. */
export const SPEED_CLASSES: SpeedClass[] = [
  { id: "free", label: "over 75 % of the limit", colour: "#7d8794", width: 2 },
  { id: "slow", label: "50–75 %", colour: "#e07b52", width: 3 },
  { id: "congested", label: "25–50 %", colour: "#c23b22", width: 5 },
  { id: "jammed", label: "under 25 %", colour: "#7a0f1c", width: 7 },
];
export const speedClass = (pct: number): SpeedClass =>
  SPEED_CLASSES[pct >= 75 ? 0 : pct >= 50 ? 1 : pct >= 25 ? 2 : 3];

// ---- shadow baseline: "saved so far" -----------------------------------------------------------
export interface Saving {
  id: "delay" | "co2" | "throughput" | "vehicles";
  label: string;
  unit: string;
  now: number;
  baseline: number;
  /** improvement: positive = better than today's plans */
  better: number;
  pct: number | null;
}

/** The running strategy next to B0 on the same demand and seed; null when the shadow is off. */
export function savings(s: SimState | null): Saving[] | null {
  if (!s?.shadow) return null;
  const n = s.network;
  const b = s.shadow;
  const row = (
    id: Saving["id"],
    label: string,
    unit: string,
    now: number,
    baseline: number,
    sign: 1 | -1,
  ): Saving => {
    const better = sign * (now - baseline) || 0;
    return {
      id,
      label,
      unit,
      now,
      baseline,
      better,
      pct: baseline ? (100 * better) / baseline : null,
    };
  };
  return [
    row("delay", "Total delay so far", "veh-h", n.total_delay_veh_h, b.total_delay_veh_h, -1),
    row("co2", "CO₂ so far", "kg", n.co2_kg, b.co2_kg, -1),
    row(
      "throughput",
      "Finished trips, last 5 min",
      "veh/h",
      n.throughput_veh_h,
      b.throughput_veh_h,
      1,
    ),
    row("vehicles", "Vehicles in the network now", "veh", n.vehicles, b.vehicles, -1),
  ];
}

/** "12.3 veh-h less (8 %)": direction in words, never by sign or colour alone. */
export function savingText(x: Saving): string {
  const change = x.now - x.baseline;
  const size = Math.abs(change);
  if (size < 0.05) return "no difference yet";
  const pct = x.baseline ? ` (${Math.abs((100 * change) / x.baseline).toFixed(0)} %)` : "";
  return `${fmt(size)} ${x.unit} ${change < 0 ? "less" : "more"}${pct}, ${x.better > 0 ? "better" : "worse"}`;
}

export const CAUSE_TEXT: Record<SimMetrics["bottlenecks"][number]["cause"], string> = {
  spillback: "Spillback: green, but the street behind the light is full",
  starvation: "Starvation: no green for this movement for over 120 s",
  oversaturated: "Oversaturated: the queue has not cleared for 2 min",
};

export const ALERT_TEXT: Record<SimMetrics["alerts"][number]["kind"], string> = {
  spillback: "Spillback",
  gridlock_risk: "Gridlock risk",
  incident: "Incident",
  teleport: "Stuck vehicles",
};

/** Network state against the critical accumulation of the MFD, in words. */
export function networkState(
  vehicles: number,
  critical: number | null,
): { tone: Tone; text: string } {
  if (!critical) return { tone: "muted", text: "critical value unknown" };
  const share = vehicles / critical;
  if (share > 1) return { tone: "bad", text: "above the critical value: capacity is falling" };
  if (share > 0.85) return { tone: "warn", text: "close to the critical value" };
  return { tone: "ok", text: "below the critical value" };
}

export const fmt = (x: number): string =>
  x.toLocaleString("en-US", { maximumFractionDigits: Math.abs(x) < 100 ? 1 : 0 });
/** m:ss of simulated or travelled seconds. */
export const clock = (s: number): string =>
  `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, "0")}`;
