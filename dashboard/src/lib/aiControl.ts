import { apiFetch } from "./auth";
import type { DeviceStatus } from "./contracts";

/** What the ai-bridge reports in ai/status (DRAFT, ADR 0009). */
export type AiRuntime = NonNullable<DeviceStatus["runtime"]>;

export type Controller = AiRuntime["controller"];
export const CONTROLLERS: { id: Controller; code: string; label: string; note: string }[] = [
  {
    id: "fixed_time",
    code: "B0",
    label: "Fixed-time",
    note: "today's plans (estimated), no adaptation",
  },
  {
    id: "optimised_fixed",
    code: "B1",
    label: "Optimised fixed",
    note: "new fixed plans for this demand, coordinated",
  },
  { id: "actuated", code: "B2", label: "Actuated", note: "green ends when the queue is served" },
  {
    id: "webster",
    code: "",
    label: "Webster",
    note: "plans recalculated online; also the local fallback",
  },
  {
    id: "max_pressure",
    code: "S1",
    label: "Max-pressure",
    note: "serves the movement with the most waiting traffic that still has room to leave",
  },
  { id: "dqn", code: "S2", label: "DQN (AI)", note: "learned policy, one shared network" },
  { id: "ippo", code: "S2", label: "IPPO (AI)", note: "learned policy, one agent per light" },
  {
    id: "marl_v2",
    code: "S3",
    label: "MARL v2 (AI)",
    note: "learned policy that also sees congestion downstream",
  },
];
/** Scenarios of izmir_twin_v2 (ADR 0010). */
export const SCENARIOS: { id: string; label: string }[] = [
  { id: "pm_peak_100", label: "Evening overload, 100 % demand (estimated)" },
  { id: "am_peak_100", label: "Morning peak, 100 % demand (counted)" },
  { id: "pm_peak_110", label: "Evening overload +10 %" },
  { id: "pm_peak_120", label: "Evening overload +20 %" },
  { id: "pm_incident", label: "Evening overload with an incident" },
  { id: "pm_emergency", label: "Evening overload with emergency vehicles" },
  { id: "event_kordon", label: "Event on the Kordon" },
  { id: "offpeak", label: "Off-peak" },
  { id: "live_camera", label: "Live camera (Tekel)" },
];
export const DEMAND = { min: 60, max: 130, step: 5 } as const;
/** Routes an emergency vehicle can take (`dispatch_emergency.route_id`). */
export const EV_ROUTES: { id: string; label: string }[] = [
  { id: "corridor", label: "Corridor of the study (3 km)" },
  { id: "konak_to_alsancak", label: "Konak → Alsancak" },
  { id: "alsancak_to_konak", label: "Alsancak → Konak" },
];
/** Camera-calibrated scenarios that simulation/ built (written by `scripts/demo.sh data`). */
export function cameraScenarios(json: unknown): { id: string; label: string }[] {
  const rows = (json as { camera_calibrated?: unknown })?.camera_calibrated;
  if (!Array.isArray(rows)) return [];
  return rows
    .filter(
      (r): r is { id: string; label: string } =>
        typeof r?.id === "string" &&
        /^camera_calibrated_[a-z0-9_]{1,48}$/.test(r.id) &&
        typeof r?.label === "string",
    )
    .map((r) => ({ id: r.id, label: r.label }));
}

export async function loadCameraScenarios(): Promise<{ id: string; label: string }[]> {
  try {
    const res = await fetch("/data/scenarios.json", { cache: "no-store" });
    return res.ok ? cameraScenarios(await res.json()) : [];
  } catch {
    return [];
  }
}

export const DEMAND_LABEL: Record<string, string> = {
  live_camera: "live camera (Tekel)",
  recorded_camera: "recorded camera (Tekel)",
  izum_profile: "IZUM profile",
  synthetic: "synthetic",
};

export type ControlCommand =
  | { command: "set_controller"; controller: Controller; guard: boolean; gate: boolean }
  | { command: "set_scenario"; scenario: string }
  | { command: "set_speed"; speed: number }
  | { command: "set_demand"; demand_pct: number }
  | { command: "inject_incident"; link_id: string; lane: number; duration_s: number }
  | { command: "clear_incident" }
  | { command: "set_shadow"; enabled: boolean }
  | { command: "dispatch_emergency"; vehicle_type: "ambulance" | "fire_truck"; route_id: string }
  | { command: "reset" };

export type SendResult = { ok: true; commandId: string } | { ok: false; error: string };

/** POST /ai/control. The bridge answers later in ai_runtime.last_command. */
export async function sendControl(cmd: ControlCommand): Promise<SendResult> {
  try {
    const res = await apiFetch("/ai/control", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(cmd),
    });
    const body = await res.json().catch(() => ({}));
    if (res.ok) return { ok: true, commandId: String(body.command_id ?? "") };
    return { ok: false, error: errorText(res.status, body) };
  } catch {
    return { ok: false, error: "backend not reachable" };
  }
}

export function errorText(status: number, body: { detail?: unknown }): string {
  if (status === 403) return "your role may not control the simulation (operator or admin)";
  if (status === 429) return "too many commands, wait a minute";
  if (status === 503) return "the broker is down, the AI cannot be reached";
  const d = body?.detail;
  if (typeof d === "string") return d;
  if (Array.isArray(d) && d.length) return String((d[0] as { msg?: string }).msg ?? "invalid");
  return `error ${status}`;
}

/** One line for the status strip, e.g. "DQN · Morning peak · IZUM profile · ×2". */
export function runtimeLine(r: AiRuntime | null): string {
  if (!r)
    return "AI simulation not reporting (after a start, its warm-up takes one to two minutes)";
  const ctrl = CONTROLLERS.find((c) => c.id === r.controller)?.label ?? r.controller;
  const scen = SCENARIOS.find((s) => s.id === r.scenario)?.label ?? r.scenario;
  const extra = `${r.guard ? " + spillback guard" : ""}${r.gate ? " + gating" : ""}`;
  const pct = r.demand_pct && r.demand_pct !== 100 ? ` at ${r.demand_pct} %` : "";
  const pending = r.controller_pending ? ` → ${r.controller_pending} at the next phase end` : "";
  return `${ctrl}${extra}${pending} · ${scen} · demand: ${DEMAND_LABEL[r.demand_source] ?? r.demand_source}${pct} · ×${r.speed}`;
}
