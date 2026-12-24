/** Results v3.0 (ai: corridor_ai.reporting.results_v3_0), served as /data/results_v3_0.json. */
import { changeText, type Comparison, type Headline, signed, verdictText } from "./resultsV2";

export interface ResultsV3 {
  meta: { title: string; source: string; seeds: number[]; runs: number; primary: string[] };
  metrics: Record<string, { label: string; unit: string }>;
  /** metric -> scenario -> strategy */
  means: Record<string, Record<string, Record<string, { mean: number; ci95: number }>>>;
  vs_b0: Record<string, Record<string, Record<string, Comparison>>>;
  emergency: {
    scenario: string;
    strategy: string;
    variant: string;
    base_s: number;
    time_s: number;
    change: Comparison;
    ceiling_pct: number;
    target_met: boolean;
    delay_all_traffic: { pct: number; pct_ci95: number };
  }[];
  safety_violations: number;
}

export const SCENARIO_V3: Record<string, string> = {
  am_peak_100: "Morning peak",
  pm_normal: "Evening peak",
  pm_peak_100: "Evening overload",
  pm_peak_110: "Evening overload +10 %",
  pm_incident: "Evening overload with an incident",
  offpeak: "Off-peak",
  am_peak_100_planfree: "Morning, demand not fitted to today's plans",
  pm_peak_100_planfree: "Evening overload, demand not fitted to today's plans",
};
export const WAVE_V3: Record<string, string> = {
  wave: "green wave of the demo",
  tuned: "tuned green wave",
  tuned_fast: "tuned green wave on the fastest route",
};
/** The strategy with the lowest delay in both peaks. */
export const BEST = "s3_select";
/** Metrics of the short table: the gain first, then its price. */
export const SHORT = ["delay", "side_street", "pilot_delay", "co2", "bus"];

const LESS_IS_BETTER = (metric: string) => !["throughput", "speed"].includes(metric);

export const verdictV3 = (metric: string, c: Comparison) =>
  verdictText(c, LESS_IS_BETTER(metric) ? "less" : "more");

/** Overview figures: gain and price of the best strategy in both peaks. */
export function headlinesV3(r: ResultsV3 | null): Headline[] {
  if (!r) return [];
  return ["delay", "side_street"].flatMap((k) =>
    r.meta.primary
      .filter((sc) => r.vs_b0[k]?.[sc]?.[BEST])
      .map((sc) => ({
        label: `${r.metrics[k].label} · ${SCENARIO_V3[sc]}`,
        value: changeText(r.vs_b0[k][sc][BEST]),
        note: verdictV3(k, r.vs_b0[k][sc][BEST]),
      })),
  );
}

/** "+41.0 % ± 5.2": what a green wave costs all other traffic. */
export const priceText = (p: { pct: number; pct_ci95: number }) =>
  `${signed(p.pct)} % ± ${p.pct_ci95.toFixed(1)}`;
