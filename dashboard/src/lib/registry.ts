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
    const body = (await res.json()) as { intersections: Light[] };
    setRegistry(body.intersections);
    return true;
  } catch {
    return false;
  }
}
