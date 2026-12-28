import { getLight } from "./registry";

/** Position of a light: from the registry, or a stable spot near the centre if it is unknown. */
export function locate(id: string): [number, number] {
  const light = getLight(id);
  if (light) return [light.location.lat, light.location.lon];
  // Unknown intersection: place it near the centre, spread by a hash of its id.
  let h = 0;
  for (const c of id) h = (h * 31 + c.charCodeAt(0)) % 1000;
  return [38.43 + (h % 40) / 2000, 27.14 + (Math.floor(h / 40) % 25) / 1000];
}

/** Simulation lights without a registry id, named by their streets (twin_v2.json). */
const simNames = new Map<string, string>();
export function nameLights(names: Record<string, string>): void {
  for (const [id, name] of Object.entries(names)) simNames.set(id, name);
}

export const prettyId = (id: string) =>
  getLight(id)?.display_name ??
  simNames.get(id) ??
  id.replace(/_/g, " ").replace(/\b\w/g, (c) => c.toUpperCase());
