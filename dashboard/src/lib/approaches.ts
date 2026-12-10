// Approach labels from the backend: a compass side (N, NE, ...), plus a number for a second arm.
const SIDES = ["N", "NE", "E", "SE", "S", "SW", "W", "NW"];
const NAMES: Record<string, string> = {
  N: "North",
  NE: "North-east",
  E: "East",
  SE: "South-east",
  S: "South",
  SW: "South-west",
  W: "West",
  NW: "North-west",
};

const split = (a: string): [string, string] => {
  const m = /^([NESW]+)(\d*)$/.exec(a);
  return m ? [m[1], m[2]] : [a, ""];
};

export function approachName(a: string): string {
  const [side, n] = split(a);
  return (NAMES[side] ?? side) + (n ? ` ${n}` : "");
}

/** Clockwise from north; unknown labels last. */
export function sortApproaches(list: string[]): string[] {
  const rank = (a: string) => {
    const [side, n] = split(a);
    const i = SIDES.indexOf(side);
    return (i < 0 ? SIDES.length : i) * 10 + Number(n || 1);
  };
  return [...list].sort((a, b) => rank(a) - rank(b) || a.localeCompare(b));
}
