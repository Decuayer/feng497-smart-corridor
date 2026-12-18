import type { LogEvent } from "./types";

export interface Preclear {
  intersectionId: string;
  vehicle: string;
  /** seconds until the emergency vehicle reaches the light; null = arrived or unknown */
  etaS: number | null;
  startedAt: number; // ms, wall clock of the event
  requestId: string;
}

/**
 * Lights being pre-cleared right now, from the AI's log events: a `preemption_started` (with
 * data.eta_s, simulated seconds) not yet followed by `preemption_ended` for the same light and
 * request. The ETA counts down in wall time × simulation speed.
 */
export function activePreclears(events: LogEvent[], nowMs: number, speed = 1): Preclear[] {
  const open = new Map<string, Preclear>();
  const sorted = [...events].sort((a, b) => Date.parse(a.ts) - Date.parse(b.ts));
  for (const e of sorted) {
    if (!e.intersection_id) continue;
    const key = `${e.intersection_id}|${e.correlation_id}`;
    if (e.event_type === "preemption_started") {
      const eta = typeof e.data?.eta_s === "number" ? (e.data.eta_s as number) : null;
      const vehicle = /for \S+ (\S+?):/.exec(e.message)?.[1] ?? "emergency vehicle";
      open.set(key, {
        intersectionId: e.intersection_id,
        vehicle,
        etaS: eta,
        startedAt: Date.parse(e.ts),
        requestId: e.correlation_id,
      });
    } else if (e.event_type === "preemption_ended") {
      open.delete(key);
    }
  }
  return [...open.values()]
    .map((p) => {
      if (p.etaS === null) return p;
      const left = p.etaS - ((nowMs - p.startedAt) / 1000) * speed;
      return { ...p, etaS: left > 0 ? Math.round(left) : null };
    })
    .sort((a, b) => (a.etaS ?? 1e9) - (b.etaS ?? 1e9));
}
