"use client";

import { Card } from "@/components/Card";
import { runtimeLine, type AiRuntime } from "@/lib/aiControl";

const STEPS = [
  {
    id: "sense",
    title: "Sense",
    body: "Simulated detectors on 6 pilot junctions; live IZUM cameras (observability only); signed V2I requests from emergency vehicles.",
  },
  {
    id: "twin",
    title: "Digital twin",
    body: "SUMO model of Alsancak – Konak from OpenStreetMap, IZUM-calibrated demand; camera counts may set its demand (ADR 0008).",
  },
  {
    id: "ai",
    title: "Decide",
    body: "DQN / IPPO agents choose the next phase every few seconds; the green wave pre-clears the lights ahead of an ambulance.",
  },
  {
    id: "safety",
    title: "Keep it safe",
    body: "Every command passes the phase machine and the backend gateway: green 10–60 s, yellow 3 s, all-red 1 s, never conflicting greens.",
  },
  {
    id: "act",
    title: "Act (simulated)",
    body: "Fake ESP32 controllers apply the phases in the testbench. Nothing ever commands a real traffic light.",
  },
];

/** The story of the system for a first-time viewer, with an animated data flow. */
export function OverviewTab({
  runtime,
  onOpen,
}: {
  runtime: AiRuntime | null;
  onOpen: (tab: string) => void;
}) {
  return (
    <>
      <Card title="What this demo shows" sub="FENG 497 capstone, Izmir University of Economics">
        <ol className="pipeline" aria-label="Data flow">
          {STEPS.map((s, i) => (
            <li key={s.id} className="pipe-step">
              <span className="pipe-num" aria-hidden>
                {i + 1}
              </span>
              <h3>{s.title}</h3>
              <p>{s.body}</p>
              {i < STEPS.length - 1 && <span className="pipe-flow" aria-hidden />}
            </li>
          ))}
        </ol>
        <p className="sub">Now running: {runtimeLine(runtime)}</p>
      </Card>

      <div className="grid g-3">
        <Card
          title="1. Watch it live"
          sub="Switch controller, scenario and speed; send an ambulance."
        >
          <button className="btn" onClick={() => onOpen("live")}>
            Open live control
          </button>
        </Card>
        <Card title="2. Compare" sub="Fixed-time and AI on the same traffic, side by side.">
          <button className="btn" onClick={() => onOpen("replay")}>
            Open before / after
          </button>
        </Card>
        <Card title="3. Check the numbers" sub="Scorecard against the proposal, with 95 % CIs.">
          <button className="btn" onClick={() => onOpen("results")}>
            Open results
          </button>
        </Card>
      </div>

      <Card title="What is real and what is simulated">
        <table className="table">
          <thead>
            <tr>
              <th scope="col">Part</th>
              <th scope="col">In this demo</th>
            </tr>
          </thead>
          <tbody>
            <tr>
              <td>Road network, signal positions</td>
              <td>real (OpenStreetMap), plans estimated (Webster)</td>
            </tr>
            <tr>
              <td>Traffic demand</td>
              <td>
                IZUM counts and profiles, scaled to what the twin carries; live or recorded Tekel
                camera counts when selected
              </td>
            </tr>
            <tr>
              <td>Cameras</td>
              <td>real public IZUM streams, numbers only, never used for signal control</td>
            </tr>
            <tr>
              <td>Traffic lights, ESP32, V2I radio</td>
              <td>simulated (testbench); hardware in progress: Tolga</td>
            </tr>
            <tr>
              <td>Results</td>
              <td>SUMO runs with fixed seeds; every chart names its source</td>
            </tr>
          </tbody>
        </table>
      </Card>
    </>
  );
}
