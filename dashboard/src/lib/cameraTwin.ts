/** Camera-calibrated scenarios (ai: corridor_ai.reporting.camera_twin), /data/camera_twin.json. */
export interface CountScore {
  hand: number;
  automatic: number;
  precision: number | null;
  recall: number | null;
  recall_ci95: [number, number] | null;
  count_error_pct: number | null;
}
export interface CameraTwinSession {
  scenario: string;
  start_local: string;
  seeds: number[];
  geh_share_below_5: number;
  geh_target_met: boolean;
  edges: Record<string, { counted_vph: number; twin_vph: number; without_camera_vph: number }>;
}
export interface CameraTwin {
  source: string;
  sessions: CameraTwinSession[];
  /** null: no hand count yet, so the accuracy is unknown */
  accuracy: {
    window_s: [number, number];
    all: CountScore;
    without_motorcycles: CountScore;
  } | null;
}

/** The session of the running scenario, else the newest one (shown as a recording either way). */
export function cameraSession(d: CameraTwin | null, scenario: string | undefined) {
  const all = d?.sessions ?? [];
  const newest = [...all].sort((a, b) => b.start_local.localeCompare(a.start_local))[0];
  return all.find((s) => s.scenario === scenario) ?? newest ?? null;
}

const pct = (v: number) => `${Math.round(v * 100)} %`;

export function accuracyText(a: CameraTwin["accuracy"]): string {
  if (!a || a.all.recall === null || a.all.precision === null)
    return "Not measured yet: the accuracy of these counts is unknown.";
  const { all, without_motorcycles: cars } = a;
  const ci = all.recall_ci95
    ? ` (95 % CI ${pct(all.recall_ci95[0])}–${pct(all.recall_ci95[1])})`
    : "";
  const error = all.automatic - all.hand;
  const total =
    error === 0
      ? "the same total"
      : `${Math.abs(Math.round(all.count_error_pct ?? 0))} % too ${error < 0 ? "few" : "many"}`;
  const others = cars.recall === null ? "" : ` Without motorcycles it finds ${pct(cars.recall)}.`;
  return `The camera finds ${pct(all.recall!)} of the vehicles${ci}; ${pct(all.precision!)} of its counts are real. In total ${all.automatic} counted against ${all.hand} by hand: ${total}.${others}`;
}
