/** Green-wave data of corridor_ai.reporting.demo_data (simulation). */
export interface GreenWave {
  meta: {
    fixture: string;
    controller: string;
    seed: number;
    route: string;
    route_length_m: number;
    source: string;
  };
  lights: { tls: string; edge: string; index: number; pos_m: number }[];
  runs: Record<
    "with" | "without",
    {
      trajectory: [number, number][];
      /** approach edge -> one letter per second; a light can be on the route twice */
      states: Record<string, string>;
      transit_s: number | null;
      safety_violations: number;
    }
  >;
}

export type Phase = "green" | "yellow" | "red";

/** SUMO state letters → one phase per second, merged into runs [from, to). */
export function stateRuns(states: string): { from: number; to: number; phase: Phase }[] {
  const out: { from: number; to: number; phase: Phase }[] = [];
  for (let i = 0; i < states.length; i++) {
    const c = states[i];
    const phase: Phase =
      c === "G" || c === "g" ? "green" : c === "y" || c === "Y" ? "yellow" : "red";
    const last = out[out.length - 1];
    if (last && last.phase === phase && last.to === i) last.to = i + 1;
    else out.push({ from: i, to: i + 1, phase });
  }
  return out;
}

/** Share of the vehicle's transit saved by the green wave (0.19 = 19 %). */
export function saving(gw: GreenWave): number | null {
  const a = gw.runs.without.transit_s;
  const b = gw.runs.with.transit_s;
  return a && b ? 1 - b / a : null;
}
