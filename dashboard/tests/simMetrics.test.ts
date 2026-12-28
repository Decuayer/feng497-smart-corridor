import { readFileSync } from "node:fs";
import { join } from "node:path";
import { nameLights, prettyId } from "../src/lib/locations";
import { describe, expect, it } from "vitest";
import { CONTROLLERS, DEMAND, runtimeLine, SCENARIOS, type AiRuntime } from "../src/lib/aiControl";
import { duration, ms, NOT_MEASURED, summaryText } from "../src/lib/performance";
import {
  addToTrail,
  clock,
  isLive,
  losOf,
  networkState,
  savings,
  savingText,
  type SimState,
  speedClass,
  thin,
  type TrailPoint,
} from "../src/lib/simMetrics";
import { incidentStreets, laneName, pairs, type TwinMap } from "../src/lib/twinMap";

const ROOT = join(__dirname, "../..");
const read = (p: string) => readFileSync(join(ROOT, p), "utf8");
const schema = JSON.parse(read("shared/contracts/schemas/v0.2/ai_control.schema.json"));
const example = JSON.parse(read("shared/contracts/schemas/v0.2/examples/sim_metrics.example.json"));
const sim = (over: object = {}, net: object = {}): SimState => ({
  ...example.payload,
  ...over,
  network: { ...example.payload.network, ...net },
  sim_time_s: 2400,
  received: 0,
  at: 1_000_000,
});

describe("live metrics of the twin", () => {
  it("marks old reports as not live", () => {
    expect(isLive(sim(), 1_005_000)).toBe(true);
    expect(isLive(sim(), 1_011_000)).toBe(false);
    expect(isLive(null, 0)).toBe(false);
  });
  it("keeps one trail per run and no duplicates", () => {
    let t: TrailPoint[] = [];
    const at = (s: number) => ({ ...sim(), sim_time_s: s });
    t = addToTrail(t, at(10));
    t = addToTrail(t, at(10));
    t = addToTrail(t, at(15));
    expect(t.map((p) => p.sim_time_s)).toEqual([10, 15]);
    expect(addToTrail(t, at(5)).map((p) => p.sim_time_s)).toEqual([5]); // restarted
    for (let s = 20; s < 1200; s++) t = addToTrail(t, at(s));
    expect(t).toHaveLength(900);
    expect(t.at(-1)!.sim_time_s).toBe(1199);
  });
  it("thins long series but keeps both ends", () => {
    const rows = Array.from({ length: 1000 }, (_, i) => i);
    const out = thin(rows, 100);
    expect(out).toHaveLength(100);
    expect([out[0], out.at(-1)]).toEqual([0, 999]);
    expect(thin([1, 2], 100)).toEqual([1, 2]);
  });
  it("grades control delay after HCM 6", () => {
    expect([10, 10.1, 20, 35, 55, 80, 80.1].map(losOf)).toEqual([
      "A",
      "B",
      "B",
      "C",
      "D",
      "E",
      "F",
    ]);
  });
  it("puts a speed into one of four classes", () => {
    expect([120, 75, 74, 50, 25, 24, 0].map((p) => speedClass(p).id)).toEqual([
      "free",
      "free",
      "slow",
      "slow",
      "congested",
      "jammed",
      "jammed",
    ]);
  });
  it("names the network state in words", () => {
    expect(networkState(2200, 2150).tone).toBe("bad");
    expect(networkState(2000, 2150).tone).toBe("warn");
    expect(networkState(900, 2150).tone).toBe("ok");
    expect(networkState(900, null).text).toContain("unknown");
  });
});

describe("saved so far (shadow baseline)", () => {
  const base = { ...example.payload.shadow, total_delay_veh_h: 200, co2_kg: 1000 };
  it("is empty without a shadow run", () => expect(savings(sim({ shadow: null }))).toBeNull());
  it("says in words whether the running strategy is better", () => {
    const rows = savings(
      sim(
        { shadow: { ...base, throughput_veh_h: 10_000 } },
        { total_delay_veh_h: 150, co2_kg: 1100, throughput_veh_h: 11_000 },
      ),
    )!;
    const text = Object.fromEntries(rows.map((r) => [r.id, savingText(r)]));
    expect(text.delay).toBe("50 veh-h less (25 %), better");
    expect(text.co2).toBe("100 kg more (10 %), worse"); // a loss is shown as a loss
    expect(text.throughput).toBe("1,000 veh/h more (10 %), better");
  });
  it("does not claim a difference when there is none", () => {
    const rows = savings(sim({ shadow: base }, { total_delay_veh_h: 200 }))!;
    expect(savingText(rows[0])).toBe("no difference yet");
  });
});

describe("controls match the contract", () => {
  const props = schema.properties;
  it("offers every controller and only valid scenarios", () => {
    expect(CONTROLLERS.map((c) => c.id).sort()).toEqual([...props.controller.enum].sort());
    const ok = new RegExp(props.scenario.pattern);
    for (const s of SCENARIOS) expect(s.id).toMatch(ok);
    expect([DEMAND.min, DEMAND.max]).toEqual([props.demand_pct.minimum, props.demand_pct.maximum]);
  });
  it("shows guard, gating and changed demand in the status line", () => {
    const rt = {
      controller: "max_pressure",
      scenario: "pm_peak_100",
      demand_source: "izum_profile",
      speed: 4,
      guard: true,
      gate: true,
      demand_pct: 110,
    } as AiRuntime;
    expect(runtimeLine(rt)).toBe(
      "Max-pressure + spillback guard + gating · Evening overload, 100 % demand (estimated) · demand: IZUM profile at 110 % · ×4",
    );
  });
});

describe("street map of the twin", () => {
  const map = JSON.parse(read("dashboard/public/twin_v2.json")) as TwinMap;
  it("lies in the centre of Izmir and names its source", () => {
    expect(map.attribution).toContain("OpenStreetMap");
    for (const l of map.links)
      for (const [lat, lon] of pairs(l.line)) {
        expect(lat).toBeGreaterThan(38.3);
        expect(lat).toBeLessThan(38.6);
        expect(lon).toBeGreaterThan(27.0);
        expect(lon).toBeLessThan(27.3);
      }
  });
  it("names the lights that have no registry id by their streets", () => {
    nameLights(map.lights);
    expect(Object.keys(map.lights).length).toBeGreaterThan(5);
    for (const id of Object.keys(map.lights)) expect(prettyId(id)).not.toMatch(/cluster|joined/i);
  });
  it("offers only named sections an incident can block, with contract-valid ids", () => {
    const id = new RegExp(schema.properties.link_id.pattern);
    const streets = incidentStreets(map);
    expect(streets.length).toBeGreaterThan(20);
    for (const [name, rows] of streets)
      for (const l of rows) {
        expect(name).not.toBe("");
        expect(l.lanes.length).toBeGreaterThan(0);
        expect(l.id).toMatch(id);
      }
    expect(laneName(0, [0, 1])).toBe("kerb lane");
  });
});

describe("system performance", () => {
  it("never shows a number that was not measured", () => {
    expect(ms(null)).toBe(NOT_MEASURED);
    expect(summaryText(null)).toBe(NOT_MEASURED);
    expect(summaryText({ n: 5, median_ms: 1.234, p95_ms: 12 })).toBe(
      "1.23 ms median, 12 ms p95 (5 samples)",
    );
  });
  it("formats times", () => {
    expect(duration(3700)).toBe("1 h 1 min");
    expect(clock(125)).toBe("2:05");
  });
  it("shows the edge benchmark exactly as edge/ measured it", () => {
    const source = JSON.parse(read("edge/reports/detection/benchmark.json"));
    const shown = JSON.parse(read("dashboard/public/edge_benchmark.json"));
    expect(shown.target_ms).toBe(source.target_ms);
    expect(shown.runtimes.map((r: { runtime: string }) => r.runtime)).toEqual(
      Object.keys(source.runtimes),
    );
    for (const r of shown.runtimes) {
      const s = source.runtimes[r.runtime];
      if (s.total_ms) expect(r.p95_ms).toBeCloseTo(s.total_ms.p95, 1);
      else expect(r.p95_ms).toBeUndefined();
    }
  });
});

describe("no simulated sensor value is shown as a measurement", () => {
  it("uses inference_ms of real cameras only", () => {
    const tab = read("dashboard/src/components/tabs/SystemTab.tsx");
    expect(tab).toContain('provenance?.source === "live_izum"');
    expect(read("dashboard/src/lib/useTrafficStream.ts")).not.toContain("inference_ms");
  });
});
