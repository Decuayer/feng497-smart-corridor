import { describe, expect, it } from "vitest";
import { isPreempted, mergeEvents, shownPhase, signalAlert, signalMode } from "../src/lib/signals";
import type { Emergency, LogEvent, Signal } from "../src/lib/types";

const signal = (s: Partial<Signal>): Signal => ({ intersection_id: "lozan", ...s });
const event = (event_id: string, second: number, severity = "info") =>
  ({ event_id, severity, ts: `2026-12-10T10:00:0${second}Z` }) as LogEvent;

describe("signals", () => {
  it("prefers the controller's report and raises its alerts", () => {
    const s = signal({ requested_phase: "P1", controller: { mode: "remote", phase_id: "P2" } });
    expect(shownPhase(s)).toBe("P2");
    expect(signalAlert(s)).toBeNull();
    expect(signalAlert(signal({ controller: { mode: "flashing_yellow" } }))).toBe(
      "Flashing yellow",
    );
  });

  it("names the controller that is really in charge", () => {
    const mode = (command_mode: string, issuer: string) =>
      signalMode(signal({ command_mode, issuer }));
    expect(mode("adaptive", "marl_ppo")).toBe("AI (MARL)");
    expect(mode("adaptive", "webster")).toBe("Webster");
    expect(mode("fallback_webster", "webster")).toBe("Webster fallback");
    expect(signalMode(signal({}))).toBe("-");
  });

  it("links a green to the vehicle it is held for", () => {
    const s = signal({ command_mode: "preemption", correlation_id: "r1" });
    expect(isPreempted(s, { request_id: "r1" } as Emergency)).toBe(true);
    expect(isPreempted(s, { request_id: "r2" } as Emergency)).toBe(false);
    expect(isPreempted(undefined, { request_id: "r1" } as Emergency)).toBe(false);
  });

  it("merges events newest first, once, without debug", () => {
    const out = mergeEvents(
      [event("a", 1)],
      [event("a", 1), event("b", 2), event("c", 3, "debug")],
    );
    expect(out.map((e) => e.event_id)).toEqual(["b", "a"]);
  });
});
