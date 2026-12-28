// Street sections of izmir_twin_v2 (public/twin_v2.json, made by ai/scripts/export_twin_map.py).
import { nameLights } from "./locations";

export interface TwinLink {
  id: string;
  name: string;
  /** lat, lon, lat, lon, ... */
  line: number[];
  /** lanes an incident can block (open to cars); empty = too short */
  lanes: number[];
  m: number;
}
export interface TwinMap {
  attribution: string;
  routes: Record<string, { label: string; line: number[] }>;
  /** names of the lights without a registry id */
  lights: Record<string, string>;
  /** in the order of the `link_speeds` indices of sim_metrics */
  links: TwinLink[];
}

let cache: Promise<TwinMap | null> | null = null;
export function loadTwinMap(): Promise<TwinMap | null> {
  cache ??= fetch("/twin_v2.json")
    .then((r) => (r.ok ? (r.json() as Promise<TwinMap>) : null))
    .catch(() => null)
    .then((m) => {
      if (m) nameLights(m.lights);
      else cache = null; // try again next time
      return m;
    });
  return cache;
}

export function pairs(line: number[]): [number, number][] {
  const out: [number, number][] = [];
  for (let i = 0; i + 1 < line.length; i += 2) out.push([line[i], line[i + 1]]);
  return out;
}

/** Sections where an incident can be injected, by street name. */
export function incidentStreets(map: TwinMap | null): [string, TwinLink[]][] {
  const by = new Map<string, TwinLink[]>();
  for (const l of map?.links ?? []) {
    if (!l.lanes.length || !l.name) continue;
    by.set(l.name, [...(by.get(l.name) ?? []), l]);
  }
  return [...by].sort((a, b) => a[0].localeCompare(b[0], "tr"));
}

export const laneName = (lane: number, lanes: number[]): string =>
  lane === Math.min(...lanes) ? "kerb lane" : `lane ${lane + 1} from the kerb`;
