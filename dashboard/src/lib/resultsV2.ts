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
/** The 95 % interval leaves out zero, but the corrected test (the registered rule) is not passed. */
export const isLikely = (c: Comparison) =>
  c.verdict === "no clear difference" && Math.abs(c.diff) > c.ci95;

/** The verdict in words. A likely change is named with its direction, never as "no difference". */
export function verdictText(c: Comparison, better: "less" | "more" = "less"): string {
  if (!isLikely(c)) return VERDICT[c.verdict];
  const good = c.diff < 0 === (better === "less");
  return `${good ? "△ likely better" : "▽ likely worse"}, not proven`;
}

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
  if (isLikely(c))
    return `The recommended strategy probably changes ${what} by ${changeText(c, r.metrics[metric].unit)} against ${than} (${verdictText(c, r.metrics[metric].better)}).`;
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
      note: verdictText(best[k].vs.b0!, r.metrics[k].better),
    }));
  return { problem, effect };
}

/** The answer in one minute: good news and bad news, every number from the results file. */
export function plainSummary(r: ResultsV2): { good: string[]; bad: string[] } {
  const p = r.meta.package;
  const cell = (metric: string) => r.strategies[r.meta.primary]?.[p]?.[metric];
  const vs = (metric: string) => cell(metric)?.vs.b0;
  const good: string[] = [];
  const bad: string[] = [];
  const add = (c: Comparison | undefined, text: (x: string) => string) => {
    if (!c || c.pct === null) return;
    const x = `${Math.abs(Math.round(c.pct))} %`;
    if (c.verdict === "better") good.push(text(x));
    else if (c.verdict === "worse") bad.push(text(x));
  };
  const word = (c: Comparison | undefined) => ((c?.pct ?? 0) < 0 ? "less" : "more");
  add(vs("delay"), (x) => `Drivers lose ${x} ${word(vs("delay"))} time in the evening overload.`);
  add(
    vs("throughput"),
    (x) => `${x} ${word(vs("throughput"))} vehicles finish their trip in the same time.`,
  );
  add(vs("co2"), (x) => `The network emits ${x} ${word(vs("co2"))} CO₂.`);
  const trip = r.emergency.find(
    (e) => e.scenario === r.meta.primary && e.strategy === "b0" && e.variant === "wave",
  );
  if (trip)
    good.push(
      `With a green wave an ambulance needs ${Math.round(trip.time_s)} s instead of ${Math.round(trip.base_s)} s${trip.target_met ? "" : " (the target, half the time, is missed)"}.`,
    );
  const side = vs("side_street");
  if (side && side.pct !== null && side.pct > 0) {
    const sure = side.verdict === "worse" ? "" : isLikely(side) ? " probably" : " may";
    const retimed = cell("side_street")?.vs.b1;
    bad.push(
      `Side streets${sure} wait longer: ${signed(side.pct, 0)} % for the slowest vehicles against today's plans` +
        (retimed?.verdict === "worse" && retimed.pct !== null
          ? `, and clearly longer than with re-timed plans (${signed(retimed.pct, 0)} %).`
          : "."),
    );
  }
  for (const k of r.scorecard)
    if (k.status === "not_met" && k.measured_pct !== undefined)
      bad.unshift(
        `${k.kpi}: ${signed(k.measured_pct, 0)} %, the target was ${k.target.replace(/^.*\((.*)\)$/, "$1")}.`,
      );
  const n = (status: ScoreRowV2["status"]) => r.scorecard.filter((s) => s.status === status).length;
  bad.push(
    `Of ${r.scorecard.length} proposal targets ${n("met")} fully met, ${n("partial")} partly, ${n("not_met")} missed, ${n("pending")} still open.`,
  );
  bad.push("All of this is a simulation, not a measurement in the street.");
  return { good, bad };
}
