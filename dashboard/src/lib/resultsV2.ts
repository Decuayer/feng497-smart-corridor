/** Results v2.0 (ai: corridor_ai.reporting.results_v2_0), served as /data/results_v2_0.json. */
export type Verdict = "better" | "worse" | "no clear difference" | "too few runs";
export type Baseline = "b0" | "b1";

export interface Comparison {
  n: number;
  diff: number;
  ci95: number;
  /** null when the baseline is zero: then only `diff` exists */
  pct: number | null;
  pct_ci95: number | null;
  p_holm: number;
  verdict: Verdict;
}
export interface Cell {
  mean: number;
  ci95: number;
  n: number;
  vs: Partial<Record<Baseline, Comparison>>;
}
/** scenario -> strategy -> metric */
export type Table = Record<string, Record<string, Record<string, Cell>>>;
export interface MetricInfo {
  label: string;
  unit: string;
  better: "less" | "more";
  note: string;
}
export interface ScoreRowV2 {
  kpi: string;
  target: string;
  status: "met" | "partial" | "not_met" | "pending";
  measured_pct?: number;
  ci95_pct?: number;
  measured?: number;
  measured_text?: string;
  /** the same KPI with the street works added to the signals */
  with_measures?: {
    package: string;
    measured_pct: number;
    ci95_pct: number;
    status: ScoreRowV2["status"];
  }[];
  conditions?: string;
  owner?: string;
}
export interface ResultsV2 {
  meta: {
    title: string;
    source: string;
    seeds: number[];
    runs: number;
    package: string;
    primary: string;
    min_seeds: number;
  };
  metrics: Record<string, MetricInfo>;
  scenario_names: Record<string, string>;
  scorecard: ScoreRowV2[];
  strategies: Table;
  measures: Table;
  robustness: ({ case: string } & Record<"vs_b0" | "vs_b1" | "vs_normal", Comparison>)[];
  emergency: {
    scenario: string;
    strategy: string;
    variant: string;
    base_s: number;
    time_s: number;
    change: Comparison;
    ceiling_pct: number;
    share_of_ceiling_pct: number;
    target_met: boolean;
  }[];
  recommendation?: Recommendation;
}

type Range = [number, number];
export interface Recommendation {
  /** cost tier, complexity and risk are engineering judgement, not results */
  options: {
    strategy: string;
    addition: boolean;
    label: string;
    cost_tier: string;
    complexity: string;
    risk: string;
  }[];
  impact: {
    strategy: string;
    delay_veh_h_per_day: Range;
    delay_veh_h: Range;
    fuel_l: Range;
    co2_t: Range;
    time_tl: Range;
    fuel_tl: Range;
  }[];
}

/** "1,300 to 2,100" with two significant digits: the inputs do not carry more. */
export function rangeText([low, high]: Range, divisor = 1): string {
  const f = (x: number) =>
    Number((x / divisor).toPrecision(2))
      .toLocaleString("en-GB")
      .replace("-", "−");
  return `${f(low)} to ${f(high)}`;
}

/** Comparison with today's plans; street measures live in their own table. */
export function versusToday(
  r: ResultsV2,
  strategy: string,
  scenario: string,
  metric: string,
): Comparison | undefined {
  const t = strategy.includes("|") ? r.measures : r.strategies;
  return t[scenario]?.[strategy]?.[metric]?.vs.b0;
}

export const signed = (v: number, digits = 1) =>
  `${v > 0 ? "+" : v < 0 ? "−" : ""}${Math.abs(v).toFixed(digits)}`;

/** "wave_yield" -> "green wave, drivers make way" */
export const variantText = (v: string) =>
  v
    .replace(/^none_yield$/, "no green wave, drivers make way")
    .replace(/^wave/, "green wave")
    .replace(/_yield$/, ", drivers make way")
    .replace(/_/g, " ");

/** "−27.0 % ± 4.1", or the absolute difference when the baseline is zero */
export function changeText(
  c: Pick<Comparison, "pct" | "pct_ci95" | "diff" | "ci95"> | undefined,
  unit = "",
): string {
  if (!c) return "–";
  if (c.pct === null) return `${signed(c.diff)} ${unit} ± ${c.ci95.toFixed(1)}`.replace("  ", " ");
  return `${signed(c.pct)} % ± ${(c.pct_ci95 ?? 0).toFixed(1)}`;
}

const VERDICT: Record<Verdict, string> = {
  better: "▲ clearly better",
  worse: "▼ clearly worse",
  "no clear difference": "= no clear difference",
  "too few runs": "? too few runs",
};
export const verdictText = (v: Verdict) => VERDICT[v];

export interface TableRow {
  strategy: string;
  cell: Cell;
  vs: Comparison | undefined;
}
export type SortKey = "strategy" | "mean" | "change";

/** Rows of one metric and scenario. Rows without a comparison (the baseline itself) go last when
 * sorting by change. */
export function tableRows(
  t: Table,
  scenario: string,
  metric: string,
  base: Baseline,
  sort: SortKey,
  descending = false,
): TableRow[] {
  const rows = Object.entries(t[scenario] ?? {})
    .filter(([, m]) => m[metric])
    .map(([strategy, m]) => ({ strategy, cell: m[metric], vs: m[metric].vs[base] }));
  const dir = descending ? -1 : 1;
  return rows.sort((a, b) => {
    if (sort === "strategy") return dir * a.strategy.localeCompare(b.strategy);
    if (sort === "mean") return dir * (a.cell.mean - b.cell.mean);
    if (!a.vs || !b.vs) return Number(!a.vs) - Number(!b.vs);
    return dir * (a.vs.diff - b.vs.diff); // one baseline: same order as the percentages
  });
}

/** One sentence for people who do not read tables. */
export function meaning(r: ResultsV2, scenario: string, metric: string, base: Baseline): string {
  const c = r.strategies[scenario]?.[r.meta.package]?.[metric]?.vs[base];
  if (!c) return "";
  const what = r.metrics[metric].label.toLowerCase();
  const than = base === "b0" ? "today's plans (B0)" : "re-timed fixed plans (B1)";
  if (c.verdict === "too few runs") return `Too few runs to say anything about ${what}.`;
  if (c.verdict === "no clear difference")
    return `For ${what}, the runs show no clear difference between the recommended strategy and ${than}.`;
  return `The recommended strategy changes ${what} by ${changeText(c, r.metrics[metric].unit)} against ${than}: clearly ${c.verdict} in the simulation.`;
}

export interface Headline {
  label: string;
  value: string;
  note: string;
}

/** The figures of the overview, all from the results file: the problem (today's plans) and what the
 * recommended strategy changes. Empty until the registered evaluation exists. */
export function headlines(r: ResultsV2 | null): { problem: Headline[]; effect: Headline[] } {
  const scenario = r?.strategies[r.meta.primary];
  const today = scenario?.b0;
  const best = r ? scenario?.[r.meta.package] : undefined;
  if (!r || !today || !best) return { problem: [], effect: [] };
  const label = (k: string) => r.metrics[k]?.label ?? k;
  const problem = ["delay", "speed", "unserved"]
    .filter((k) => today[k])
    .map((k) => ({
      label: label(k),
      value: `${today[k].mean.toFixed(k === "speed" ? 1 : 0)} ${r.metrics[k].unit}`,
      note: "today's plans (B0)",
    }));
  // side streets are shown even when they get worse: the price belongs next to the gain
  const effect = ["delay", "throughput", "side_street"]
    .filter((k) => best[k]?.vs.b0)
    .map((k) => ({
      label: label(k),
      value: changeText(best[k].vs.b0, r.metrics[k].unit),
      note: verdictText(best[k].vs.b0!.verdict),
    }));
  return { problem, effect };
}
