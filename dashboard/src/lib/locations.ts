// Pilot intersection ids: keep in sync with shared/contracts/intersections.yaml.
// ASSUMPTION: approximate coordinates inside the pilot bbox (38.4150-38.4410, 27.1250-27.1550);
// replace with the real positions once the SUMO network is final (owner: simulation/).
export const LOCATIONS: Record<string, [number, number]> = {
  alsancak_station: [38.4352, 27.144],
  lozan: [38.4318, 27.1405],
  montro: [38.429, 27.138],
  basmane: [38.4255, 27.1355],
  cankaya: [38.422, 27.132],
  konak_pier: [38.419, 27.129],
};

export function locate(id: string): [number, number] {
  if (LOCATIONS[id]) return LOCATIONS[id];
  // Unknown intersection: place it near the centre, spread by a hash of its id.
  let h = 0;
  for (const c of id) h = (h * 31 + c.charCodeAt(0)) % 1000;
  return [38.43 + (h % 40) / 2000, 27.14 + (Math.floor(h / 40) % 25) / 1000];
}

export const prettyId = (id: string) =>
  id.replace(/_/g, " ").replace(/\b\w/g, (c) => c.toUpperCase());
