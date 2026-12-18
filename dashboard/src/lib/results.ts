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
  /** Empty-corridor bound: the most any signal strategy could save, per demand scale. */
  camera_sessions?: CameraSession[];
  greenwave_ceiling?: {
    empty_with_median_s: number;
    max_saving_pct: Record<string, number>;
  } | null;
}

/** Calibration of a camera-calibrated scenario (results v1.0, from calibration.json). */
export interface CameraSession {
  scenario: string;
  session: string;
  start_local: string;
  bins: number;
  filled_bins: number[];
  seeds: number[];
  geh_share_below_5: number;
  share_of_entering_demand: number;
  edges: Record<
    string,
    { measured_mean_vph: number; model_mean_vph: number; geh_below_5: number; bins: number }
  >;
}

export function cameraSession(r: Results | null, scenario: string | undefined) {
  return r?.camera_sessions?.find((c) => c.scenario === scenario) ?? null;
}

/** The scorecard's scenario is the morning peak; the chart opens there. */
export const SCORECARD_SCENARIO = "am_peak";

export const SCENARIO_LABEL: Record<string, string> = {
  "base_1.0": "Base demand ×1.0",
  "base_1.5": "Base demand ×1.5",
  am_peak: "Morning peak (IZUM)",
  pm_peak: "Evening peak (IZUM)",
  incident: "Incident (lane blocked)",
};

export function scenarioLabel(id: string): string {
  if (SCENARIO_LABEL[id]) return SCENARIO_LABEL[id];
  const m = /^camera_calibrated_(\d{4})(\d{2})(\d{2})_?(.*)$/.exec(id);
  return m ? `Camera session ${m[1]}-${m[2]}-${m[3]} ${m[4].replace(/_/g, " ")}`.trim() : id;
}

export function defaultScenario(r: Results): string {
  const ids = Object.keys(r.scenarios);
  return ids.includes(SCORECARD_SCENARIO) ? SCORECARD_SCENARIO : (ids[0] ?? "");
}

/** Bar colours per controller, the same as in the report figures. */
export const CONTROLLER_COLOUR: Record<string, string> = {
  fixed_time: "#8a94a6",
  webster: "#d29922",
  dqn: "#2f6fdb",
  ippo: "#3fb950",
};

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
