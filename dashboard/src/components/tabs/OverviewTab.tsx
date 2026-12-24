"use client";

import { BEST, headlinesV3, type ResultsV3 } from "@/lib/resultsV3";
import { useEffect, useState } from "react";
import { Card } from "@/components/Card";
import { Tile } from "@/components/Tile";
import { runtimeLine, type AiRuntime } from "@/lib/aiControl";
import { type Headline, headlines, type ResultsV2 } from "@/lib/resultsV2";
import { strategyLabel } from "@/lib/replay";

const STEPS = [
  {
    id: "problem",
    title: "Real congestion",
    body: "The twin asks for 100 % of the peak demand: the morning was counted by IZUM, the evening is estimated from it. Queues reach back over several junctions and some vehicles cannot even enter.",
  },
  {
    id: "diagnosis",
    title: "Diagnosis",
    body: "Full streets block the junctions behind them, so green time is lost. Signals can share out the road space better; they cannot add any.",
  },
  {
    id: "options",
    title: "Tested options",
    body: "Better fixed plans, actuated and max-pressure control, learned controllers, a spillback guard, gating and street measures, all on the same traffic.",
  },
  {
    id: "package",
    title: "Recommended package",
    body: "Re-time the fixed plans, decide on two street works, then test adaptive control in a supervised pilot. The learned choice of lights had the least delay; with max-pressure alone, side streets wait longer.",
  },
  {
    id: "field",
    title: "Field plan",
    body: "First only watching and recommending, then one or two junctions with A/B days and a hardware interlock. Nothing here commands a real traffic light.",
  },
];

function Figures({ title, items }: { title: string; items: Headline[] }) {
  return (
    <div>
      <h4>{title}</h4>
      <div className={items.length === 4 ? "grid g-4" : "grid g-3"}>
        {items.map((h) => (
          <Tile key={h.label} {...h} />
        ))}
      </div>
    </div>
  );
}

/** The story of the system for a first-time viewer. */
export function OverviewTab({
  runtime,
  onOpen,
}: {
  runtime: AiRuntime | null;
  onOpen: (tab: string) => void;
}) {
  const [r, setR] = useState<ResultsV2 | null>(null);
  useEffect(() => {
    fetch("/data/results_v2_0.json")
      .then((x) => (x.ok ? x.json() : null))
      .then(setR)
      .catch(() => setR(null));
  }, []);
  const [final, setFinal] = useState<ResultsV3 | null>(null);
  useEffect(() => {
    fetch("/data/results_v3_0.json")
      .then((x) => (x.ok ? x.json() : null))
      .then(setFinal)
      .catch(() => setFinal(null));
  }, []);
  const h = headlines(r);
  const best = headlinesV3(final);
  return (
    <>
      <Card title="What this demo shows" sub="FENG 497 capstone, Izmir University of Economics">
        <ol className="pipeline" aria-label="Story of the study">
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
        {r && h.effect.length > 0 ? (
          <>
            {final && best.length > 0 && (
              <>
                <Figures
                  title={`Lowest delay in the final results: ${strategyLabel(BEST)}`}
                  items={best}
                />
                <p className="sub">
                  Source: {final.meta.source}; {final.meta.seeds.length} seeds, results v3.0. The
                  figures below are from the earlier evaluation v2.0.
                </p>
              </>
            )}
            <Figures title="Evening overload with today's plans" items={h.problem} />
            <Figures
              title={`Evening overload with ${strategyLabel(r.meta.package)}`}
              items={h.effect}
            />
            <p className="sub">
              Source: {r.meta.source}; {r.meta.seeds.length} seeds. Simulation, not a measurement in
              the street.
            </p>
          </>
        ) : (
          <p className="sub">
            The headline numbers appear here when the results v2.0 have been built.
          </p>
        )}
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
        <Card title="2. Compare" sub="Two strategies on the same traffic, side by side.">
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
                morning peak: 100 % of the IZUM counts; evening peak: estimated from them with the
                daily profile; live or recorded Tekel camera counts when selected
              </td>
            </tr>
            <tr>
              <td>Cameras</td>
              <td>
                real public IZUM streams, a replayed recording or a synthetic test feed, labelled
                LIVE, RECORDED or SYNTHETIC on every camera; numbers only, never used for signal
                control
              </td>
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
