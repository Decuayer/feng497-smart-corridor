import { readFileSync } from "node:fs";
import { describe, expect, it } from "vitest";
import {
  changeText,
  headlines,
  meaning,
  plainSummary,
  rangeText,
  type ResultsV2,
  tableRows,
  variantText,
  verdictText,
  versusToday,
} from "../src/lib/resultsV2";

const c = (pct: number, verdict: "better" | "worse" | "no clear difference" | "too few runs") => ({
  n: 12,
  diff: pct,
  ci95: 2,
  pct,
  pct_ci95: 2,
  p_holm: 0.01,
  verdict,
});
const cell = (mean: number, vs = {}) => ({ delay: { mean, ci95: 1, n: 12, vs } });
const r = {
  meta: { package: "s1" },
  metrics: { delay: { label: "Total delay", unit: "veh-h", better: "less", note: "" } },
  strategies: {
    pm: {
      b0: cell(100),
      s3: cell(110, { b0: c(10, "worse") }),
      s1: cell(73, { b0: c(-27, "better"), b1: c(-3, "no clear difference") }),
    },
  },
} as unknown as ResultsV2;

describe("results v2.0", () => {
  it("names the green-wave variants in words", () => {
    expect(variantText("wave")).toBe("green wave");
    expect(variantText("none_yield")).toBe("no green wave, drivers make way");
    expect(variantText("wave_yield")).toBe("green wave, drivers make way");
  });

  it("sorts by change and keeps the baseline last in both directions", () => {
    const ids = (desc: boolean) =>
      tableRows(r.strategies, "pm", "delay", "b0", "change", desc).map((x) => x.strategy);
    expect(ids(false)).toEqual(["s1", "s3", "b0"]);
    expect(ids(true)).toEqual(["s3", "s1", "b0"]);
    expect(tableRows(r.strategies, "nope", "delay", "b0", "mean")).toEqual([]);
  });

  it("writes changes with sign, unit and interval, and nothing for a missing value", () => {
    expect(changeText(c(-27, "better"))).toBe("−27.0 % ± 2.0");
    expect(changeText(c(10, "worse"))).toBe("+10.0 % ± 2.0");
    expect(changeText(undefined)).toBe("–");
    const zeroBase = { diff: 1.5, ci95: 0.3, pct: null, pct_ci95: null };
    expect(changeText(zeroBase, "veh")).toBe("+1.5 veh ± 0.3");
  });

  it("says better or worse only when the statistics do", () => {
    expect(meaning(r, "pm", "delay", "b0")).toContain("clearly better in the simulation");
    expect(meaning(r, "pm", "delay", "b1")).toContain("not proven"); // −3 ± 2, not significant
    expect(meaning(r, "pm", "delay", "b1")).not.toContain("clearly");
  });

  it("gives every verdict a symbol, so colour is never the only sign", () => {
    const all = (["better", "worse", "no clear difference", "too few runs"] as const).map((v) =>
      verdictText({ ...c(1, v), diff: 1, ci95: 2 }),
    );
    expect(new Set(all.map((t) => t[0])).size).toBe(4);
  });
});

describe("a change whose interval excludes zero but fails the corrected test", () => {
  const x = { ...c(70, "no clear difference"), diff: 233, ci95: 117 };
  it("is named with its direction instead of 'no clear difference'", () => {
    expect(verdictText(x)).toBe("▽ likely worse, not proven");
    expect(verdictText(x, "more")).toBe("△ likely better, not proven");
    expect(verdictText({ ...x, ci95: 300 })).toBe("= no clear difference");
  });
});

describe("overview headlines", () => {
  const full = {
    ...r,
    meta: { package: "s1", primary: "pm" },
    metrics: { ...r.metrics, side_street: { label: "Side streets", unit: "s", better: "less" } },
    strategies: {
      pm: {
        b0: cell(3600),
        s1: {
          ...cell(2600, { b0: c(-27, "better") }),
          side_street: { mean: 500, ci95: 9, n: 12, vs: { b0: c(33, "worse") } },
        },
      },
    },
  } as unknown as ResultsV2;

  it("shows no number before the evaluation exists", () => {
    expect(headlines(null)).toEqual({ problem: [], effect: [] });
    const other = { ...full, meta: { ...full.meta, package: "missing" } };
    expect(headlines(other)).toEqual({ problem: [], effect: [] });
  });

  it("shows the price next to the gain", () => {
    const h = headlines(full);
    expect(h.problem).toEqual([
      { label: "Total delay", value: "3600 veh-h", note: "today's plans (B0)" },
    ]);
    expect(h.effect.map((x) => x.note)).toEqual(["▲ clearly better", "▼ clearly worse"]);
  });
});

describe("recommendation", () => {
  it("rounds ranges to what the inputs carry and keeps a negative end visible", () => {
    expect(rangeText([1284, 2149])).toBe("1,300 to 2,100");
    expect(rangeText([-12_400_000, 96_000_000], 1e6)).toBe("−12 to 96");
  });

  it("reads street measures from their own table", () => {
    const m = { ...r, measures: { pm: { "s1|bays": cell(60, { b0: c(-40, "better") }) } } };
    expect(versusToday(m as ResultsV2, "s1|bays", "pm", "delay")?.pct).toBe(-40);
    expect(versusToday(m as ResultsV2, "s1", "pm", "delay")?.pct).toBe(-27);
    expect(versusToday(m as ResultsV2, "s1+gate", "pm", "delay")).toBeUndefined();
  });
});

describe("results in one minute", () => {
  const real = JSON.parse(
    readFileSync("../ai/reports/results_v2.0/results.json", "utf-8"),
  ) as ResultsV2;
  it("says the good and the bad with the numbers of the file", () => {
    const { good, bad } = plainSummary(real);
    const delay = real.strategies[real.meta.primary][real.meta.package].delay.vs.b0!;
    expect(good[0]).toContain(`${Math.abs(Math.round(delay.pct!))} % less time`);
    expect(good.some((x) => x.includes("ambulance"))).toBe(true);
    expect(bad.find((x) => x.includes("Side streets"))).toBe(
      "Side streets probably wait longer: +70 % for the slowest vehicles against today's plans, and clearly longer than with re-timed plans (+133 %).",
    );
    expect(bad[0]).toBe("Waiting time at the intersections: +19 %, the target was −35.3 %.");
    expect(bad.at(-1)).toContain("simulation");
  });
});
