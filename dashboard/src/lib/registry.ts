// The lights of shared/contracts/intersections.yaml, served by the backend at /registry.
import { apiFetch } from "./auth";

export interface Phase {
  phase_id: string;
  default_green_s: number;
  lanes: string[];
}

export interface Light {
  id: string;
  display_name: string;
  class: "pilot" | "corridor" | "network";
  actuation: "hil" | "sim_only";
  location: { lat: number; lon: number };
  phases: Phase[];
}

/** A KPI of an area: mean over the seeds, 95 % CI and the paired change against today's plans. */
export interface AreaKpi {
  mean: number;
  ci95: number;
  change_pct?: number;
  change_ci95_pct?: number;
}
export interface AreaStrategy {
  total_delay_veh_h: AreaKpi;
  side_street_delay_p95_s: AreaKpi | null; // null: no side street vehicle was measured
  pilot_delay_s: AreaKpi;
  network_speed_kmh: AreaKpi;
  teleports: number;
  safety_violations: number;
}
/** A further pilot area: a simulation network of its own, shown as recorded results, never live. */
export interface Area {
  id: string;
  name: string;
  twin: string;
  demand: "counted" | "assumed";
  intersections: { id: string; display_name: string; location: { lat: number; lon: number } }[];
  results: {
    source: string;
    scenarios: Record<string, { seeds: number[]; strategies: Record<string, AreaStrategy> }>;
  } | null;
}

let areas: Area[] = [];
export const allAreas = (): Area[] => areas;
const lights = new Map<string, Light>();

export const getLight = (id: string): Light | undefined => lights.get(id);
export const allLights = (): Light[] => [...lights.values()];

/** KPIs count pilot intersections only. Until the registry is loaded every light counts. */
export const isPilot = (id: string): boolean =>
  lights.size === 0 || lights.get(id)?.class === "pilot";

export function setRegistry(list: Light[]) {
  lights.clear();
  for (const l of list) lights.set(l.id, l);
}

/** Returns false when the backend is not reachable yet. */
export async function loadRegistry(): Promise<boolean> {
  try {
    const res = await apiFetch("/registry");
    if (!res.ok) return false;
    const body = (await res.json()) as { intersections: Light[]; areas?: Area[] };
    setRegistry(body.intersections);
    areas = body.areas ?? [];
    return true;
  } catch {
    return false;
  }
}
