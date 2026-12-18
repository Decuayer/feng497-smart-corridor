/** Results file of the ai report builder (results v1.0), copied to /data/results_v1_0.json. */
export type Status = "met" | "partial" | "not_met" | "pending";

export interface ScoreRow {
  kpi: string;
  target: string;
  result: string;
  status: Status;
  note?: string;
  owner?: string; // teammate slot: "in progress: <owner>"
}
export interface Stat {
  mean: number;
  ci95: number;
}
export interface Results {
  meta: { title: string; source: string; seeds: number[]; horizon_s: number; note: string };
  scorecard: ScoreRow[];
  /** scenario -> controller -> metric -> mean ± CI */
  scenarios: Record<string, Record<string, Record<string, Stat>>>;
  controllers: string[];
  greenwave?: { variant: string; description: string; scale: number; improvement_pct: number }[];
}

export const STATUS_LABEL: Record<Status, string> = {
  met: "met",
  partial: "partial",
  not_met: "not met",
  pending: "pending",
};

/** Rows of one metric for a bar chart with error bars. */
export function metricRows(r: Results, scenario: string, metric: string) {
  const s = r.scenarios[scenario] ?? {};
  return r.controllers
    .filter((c) => s[c]?.[metric])
    .map((c) => ({ controller: c, mean: s[c][metric].mean, ci: s[c][metric].ci95 }));
}
