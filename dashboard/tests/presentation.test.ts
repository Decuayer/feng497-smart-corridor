import { describe, expect, it } from "vitest";
import { cameraScenarios, errorText, runtimeLine, type AiRuntime } from "../src/lib/aiControl";
import { activePreclears } from "../src/lib/greenwave";
import { ChunkLoader, decodeChunk, strategyLabel, valueAt } from "../src/lib/replay";
import {
  cameraSession,
  defaultScenario,
  metricRows,
  scenarioLabel,
  type Results,
} from "../src/lib/results";
import { saving, stateRuns, type GreenWave } from "../src/lib/timespace";
import type { LogEvent } from "../src/lib/types";

describe("runtime control", () => {
  const rt = {
    controller: "dqn",
    controller_pending: "webster",
    scenario: "am_peak_100",
    demand_source: "izum_profile",
    speed: 2,
  } as AiRuntime;
  it("describes what runs, including a pending switch", () => {
    expect(runtimeLine(rt)).toBe(
      "DQN (AI) → webster at the next phase end · Morning peak, 100 % of the real demand · demand: IZUM profile · ×2",
    );
    expect(runtimeLine(null)).toBe("AI simulation not reporting");
  });
  it("turns API errors into plain words", () => {
    expect(errorText(403, {})).toContain("operator or admin");
    expect(errorText(429, {})).toContain("too many");
    expect(errorText(422, { detail: [{ msg: "speed too high" }] })).toBe("speed too high");
  });
});

describe("green wave ETA", () => {
  const ev = (type: string, ts: string, eta?: number) =>
    ({
      event_id: ts,
      ts,
      component: "ai",
      severity: "info",
      event_type: type,
      message: "Pre-clearing for ambulance demand1: ETA 30 s",
      intersection_id: "lozan",
      correlation_id: "r1",
      data: eta === undefined ? {} : { eta_s: eta },
    }) as LogEvent;
  it("counts down in simulated time and ends with the release", () => {
    const start = ev("preemption_started", "2026-12-18T10:00:00Z", 30);
    const now = Date.parse("2026-12-18T10:00:05Z");
    const [p] = activePreclears([start], now, 2); // 5 s wall at ×2 = 10 s simulated
    expect(p).toMatchObject({ intersectionId: "lozan", vehicle: "demand1", etaS: 20 });
    expect(activePreclears([start], now + 60_000, 1)[0].etaS).toBeNull(); // arriving
    expect(activePreclears([start, ev("preemption_ended", "2026-12-18T10:00:09Z")], now)).toEqual(
      [],
    );
  });
});

describe("replay", () => {
  /** The format of corridor_ai.reporting.replay_v2.encode. */
  const second = (rows: [number, number, number, number][]) => {
    const u16 = (xs: number[]) => xs.flatMap((x) => [x & 255, x >> 8]);
    const col = (k: number) => rows.map((r) => r[k]);
    return [...u16([rows.length]), ...[0, 1, 2].flatMap((k) => u16(col(k))), ...col(3)];
  };
  const raw = new Uint8Array([
    ...second([
      [1, 100, 0, 18],
      [300, 500, 7000, 0],
    ]),
    ...second([[1, 200, 0, 36]]),
    ...second([]),
  ]);
  it("decodes the seconds of a chunk", () => {
    const f = decodeChunk(raw);
    expect(f.map((x) => x.n)).toEqual([2, 1, 0]);
    expect([...f[0].id, ...f[0].y, ...f[0].kmh]).toEqual([1, 300, 0, 7000, 18, 0]);
  });
  it("moves a vehicle smoothly by its id and waits for missing chunks", async () => {
    const asked: string[] = [];
    const meta = { scenario: "pm", chunk_s: 3, window_s: 6 };
    const l = new ChunkLoader(meta, "b1+gate", async (p) => (asked.push(p), raw));
    expect(l.prepare(0.5)).toBe(false); // loading
    await new Promise((r) => setTimeout(r));
    expect(l.prepare(0.5)).toBe(true);
    expect(asked).toEqual(["pm/b1%2Bgate/0.bin.gz", "pm/b1%2Bgate/1.bin.gz"]);
    const seen: number[][] = [];
    l.each(0.5, (x, y, v) => seen.push([x, y, v]));
    expect(seen).toEqual([
      [15, 0, 18],
      [50, 700, 0], // gone in the next second: stays at its last position
    ]);
  });
  it("shows the sample before the playhead", () => {
    expect([0, 5, 9, 10, 99].map((t) => valueAt([1, 2, 3], t, 5))).toEqual([1, 1, 1, 2, 3]);
  });
  it("names strategies in words", () => {
    expect(strategyLabel("s1_acyclic@six+guard")).toBe(
      "S1 Max-pressure (six pilots only) + spillback guard",
    );
  });
});

describe("time-space diagram", () => {
  it("merges signal seconds into green / yellow / red bands", () => {
    expect(stateRuns("rrGGgyr")).toEqual([
      { from: 0, to: 2, phase: "red" },
      { from: 2, to: 5, phase: "green" },
      { from: 5, to: 6, phase: "yellow" },
      { from: 6, to: 7, phase: "red" },
    ]);
  });
  it("reports the transit saved", () => {
    const gw = {
      runs: { with: { transit_s: 400 }, without: { transit_s: 500 } },
    } as unknown as GreenWave;
    expect(saving(gw)).toBeCloseTo(0.2);
  });
});

describe("results", () => {
  it("keeps the controller order and skips missing ones", () => {
    const r = {
      controllers: ["fixed_time", "webster", "dqn"],
      scenarios: {
        am_peak: {
          fixed_time: { mean_waiting_time_s: { mean: 20, ci95: 2 } },
          dqn: { mean_waiting_time_s: { mean: 17, ci95: 1.5 } },
        },
      },
    } as unknown as Results;
    expect(metricRows(r, "am_peak", "mean_waiting_time_s")).toEqual([
      { controller: "fixed_time", mean: 20, ci: 2 },
      { controller: "dqn", mean: 17, ci: 1.5 },
    ]);
  });
});

describe("camera-calibrated scenarios", () => {
  it("lists only valid scenario names", () => {
    const json = {
      camera_calibrated: [
        { id: "camera_calibrated_20261218_morning", label: "Camera session 2026-12-18 09:00" },
        { id: "rm -rf", label: "bad" },
        { id: "camera_calibrated_x" },
      ],
    };
    expect(cameraScenarios(json)).toEqual([
      { id: "camera_calibrated_20261218_morning", label: "Camera session 2026-12-18 09:00" },
    ]);
    expect(cameraScenarios(null)).toEqual([]);
    expect(cameraScenarios({ camera_calibrated: "x" })).toEqual([]);
  });
});

describe("results scenarios", () => {
  it("names scenarios for people and opens on the scorecard's scenario", () => {
    expect(scenarioLabel("am_peak")).toBe("Morning peak (IZUM)");
    expect(scenarioLabel("camera_calibrated_20261218_midday")).toBe(
      "Camera session 2026-12-18 midday",
    );
    expect(scenarioLabel("other")).toBe("other");
    const r = { scenarios: { "base_1.0": {}, am_peak: {} } } as unknown as Results;
    expect(defaultScenario(r)).toBe("am_peak");
    expect(defaultScenario({ scenarios: { x: {} } } as unknown as Results)).toBe("x");
  });
});

describe("recorded camera session", () => {
  it("finds the calibration of the running scenario only", () => {
    const s = { scenario: "camera_calibrated_20261218_midday" };
    const r = { camera_sessions: [s] } as unknown as Results;
    expect(cameraSession(r, "camera_calibrated_20261218_midday")).toBe(s);
    expect(cameraSession(r, "base")).toBeNull();
    expect(cameraSession(null, "base")).toBeNull();
  });
});
