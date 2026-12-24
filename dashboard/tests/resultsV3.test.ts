import { readFileSync } from "node:fs";
import { describe, expect, it } from "vitest";
import { headlinesV3, priceText, type ResultsV3, SCENARIO_V3, SHORT } from "../src/lib/resultsV3";

const real = JSON.parse(
  readFileSync("../ai/reports/results_v3.0/results.json", "utf-8"),
) as ResultsV3;

describe("results v3.0", () => {
  it("shows the gain and the side streets of both peaks with the numbers of the file", () => {
    const h = headlinesV3(real);
    expect(h.map((x) => x.label)).toHaveLength(4);
    const am = real.vs_b0.delay.am_peak_100.s3_select.pct!;
    expect(h[0].value).toContain(Math.abs(am).toFixed(1));
    expect(headlinesV3(null)).toEqual([]);
  });

  it("has every metric and a name for every scenario of the file", () => {
    for (const k of SHORT) expect(real.metrics[k]).toBeDefined();
    for (const s of Object.keys(real.means.delay)) expect(SCENARIO_V3[s]).toBeDefined();
  });

  it("shows the price of a wave with its sign", () => {
    expect(priceText({ pct: 41.04, pct_ci95: 5.2 })).toBe("+41.0 % ± 5.2");
  });
});
