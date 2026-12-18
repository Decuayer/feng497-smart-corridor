import { apiFetch } from "./auth";
import type { DeviceStatus } from "./contracts";

/** What the ai-bridge reports in ai/status (DRAFT, ADR 0009). */
export type AiRuntime = NonNullable<DeviceStatus["runtime"]>;

export type Controller = "fixed_time" | "webster" | "dqn" | "ippo";
export const CONTROLLERS: { id: Controller; label: string; note: string }[] = [
  { id: "fixed_time", label: "Fixed-time", note: "today's plan, no adaptation" },
  { id: "webster", label: "Webster", note: "classic adaptive timing" },
  { id: "dqn", label: "DQN (AI)", note: "learned policy, main AI controller" },
  { id: "ippo", label: "IPPO (AI)", note: "learned policy, one agent per light" },
];
export const SCENARIOS: { id: string; label: string }[] = [
  { id: "base", label: "Evening base (IZUM profile)" },
  { id: "am_peak", label: "Morning peak (IZUM)" },
  { id: "pm_peak", label: "Evening peak (IZUM profile)" },
  { id: "incident", label: "Incident: lane blocked on Şair Eşref" },
  { id: "live_camera", label: "Live camera (Tekel)" },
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
  | { command: "set_controller"; controller: Controller }
  | { command: "set_scenario"; scenario: string }
  | { command: "set_speed"; speed: number }
  | { command: "dispatch_emergency"; vehicle_type: "ambulance" | "fire_truck"; route_id?: string }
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
  if (!r) return "AI simulation not reporting";
  const ctrl = CONTROLLERS.find((c) => c.id === r.controller)?.label ?? r.controller;
  const scen = SCENARIOS.find((s) => s.id === r.scenario)?.label ?? r.scenario;
  const pending = r.controller_pending ? ` → ${r.controller_pending} at the next phase end` : "";
  return `${ctrl}${pending} · ${scen} · demand: ${DEMAND_LABEL[r.demand_source] ?? r.demand_source} · ×${r.speed}`;
}
