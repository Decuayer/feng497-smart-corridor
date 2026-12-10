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

export const prettyId = (id: string) =>
  getLight(id)?.display_name ?? id.replace(/_/g, " ").replace(/\b\w/g, (c) => c.toUpperCase());
