import { readFileSync } from "node:fs";
import { describe, expect, it } from "vitest";
import {
  accuracyText,
  cameraSession,
  comparisonRows,
  comparisonText,
  minuteRows,
  type CameraTwin,
  type CountScore,
} from "../src/lib/cameraTwin";

const score = (o: Partial<CountScore> = {}): CountScore => ({
  hand: 50,
  automatic: 40,
  precision: 0.9,
  recall: 0.72,
  recall_ci95: [0.58, 0.83],
  count_error_pct: -20,
  ...o,
});

describe("camera twin data", () => {
  it("finds the calibration of the running scenario only", () => {
    const d = { sessions: [{ scenario: "camera_calibrated_x" }] } as unknown as CameraTwin;
    expect(cameraSession(d, "camera_calibrated_x")).toBe(d.sessions[0]);
    expect(cameraSession(d, "pm_peak_100")).toBe(d.sessions[0]); // the newest recording
    expect(cameraSession(null, "camera_calibrated_x")).toBeNull();
  });
  it("says so when the accuracy is unknown", () => {
    expect(accuracyText(null)).toMatch(/Not measured yet/);
  });
  it("names the share found, the share real and the direction of the error", () => {
    const a = {
      window_s: [360, 600] as [number, number],
      all: score(),
      without_motorcycles: score({ recall: 0.8 }),
    };
    const t = accuracyText(a);
    expect(t).toContain("finds 72 % of the vehicles (95 % CI 58 %–83 %)");
    expect(t).toContain("90 % of its counts are real");
    expect(t).toContain("20 % too few");
    expect(t).toContain("Without motorcycles it finds 80 %");
    expect(accuracyText({ ...a, all: score({ automatic: 55, count_error_pct: 10 }) })).toContain(
      "10 % too many",
    );
  });
  it("shows streets, not SUMO ids, for the published recording", () => {
    const d = JSON.parse(readFileSync("tests/fixtures/camera_twin.json", "utf-8")) as CameraTwin;
    const rec = cameraSession(d, undefined)!;
    for (const r of comparisonRows(rec)) expect(r.street).not.toMatch(/\d{6}/);
    const rows = minuteRows(rec, "vehicles");
    expect(rows.length).toBeGreaterThan(5);
    expect(rows[0]).toHaveProperty("Talatpaşa Bulvarı");
  });
  it("says how far the simulation is from the count", () => {
    const e = {
      street: "S",
      counted_vph: 400,
      counted_range_vph: [300, 500] as [number, number],
      twin_vph: 200,
      twin_range_vph: [100, 300] as [number, number],
      without_camera_vph: 900,
    };
    expect(comparisonText(e)).toContain("50 % below the count");
    expect(comparisonText({ ...e, twin_vph: 390 })).toContain("close to the count (-2 %)");
  });
});
