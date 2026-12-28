import type { Emergency, LogEvent, Signal } from "./types";

const ISSUERS: Record<string, string> = {
  marl_ppo: "AI (MARL)",
  marl_dqn: "AI (MARL)",
  webster: "Webster",
  fixed_time: "Fixed time",
  optimised_fixed: "Optimised fixed",
  actuated: "Actuated",
  max_pressure: "Max-pressure",
  manual_operator: "Operator",
};

const MODES: Record<string, string> = {
  preemption: "Emergency green",
  recovery: "Recovering",
  fallback_webster: "Webster fallback",
  fixed_time: "Fixed time",
};

/** "adaptive" alone does not say whether the AI or Webster is in control, so name the issuer. */
export const signalMode = (s: Signal): string =>
  (s.command_mode && MODES[s.command_mode]) || (s.issuer && ISSUERS[s.issuer]) || "-";

/** The controller's own report wins over what was requested. */
export const shownPhase = (s: Signal): string => s.controller?.phase_id ?? s.requested_phase ?? "-";

/** A problem the operator must see, or null. */
export function signalAlert(s: Signal): string | null {
  const c = s.controller;
  if (!c) return null;
  if (c.interlock_tripped) return "Interlock tripped";
  if (c.mode === "flashing_yellow") return "Flashing yellow";
  if (c.mode === "lockout") return "Lockout";
  return null;
}

/** Is this light being held green for this vehicle? */
export const isPreempted = (s: Signal | undefined, e: Emergency): boolean =>
  s?.command_mode === "preemption" && s.correlation_id === e.request_id;

const MAX_EVENTS = 100;

/** Newest first, without duplicates; debug events would flood the list. */
export function mergeEvents(current: LogEvent[], incoming: LogEvent[]): LogEvent[] {
  const byId = new Map([...incoming, ...current].map((e) => [e.event_id, e]));
  return [...byId.values()]
    .filter((e) => e.severity !== "debug")
    .sort((a, b) => Date.parse(b.ts) - Date.parse(a.ts))
    .slice(0, MAX_EVENTS);
}
