"use client";

import { useEffect, useState } from "react";
import { Card, Empty } from "@/components/Card";
import { type GreenWave, saving, stateRuns } from "@/lib/timespace";

const COLOUR = { green: "var(--ok)", yellow: "var(--warn)", red: "var(--bad)" } as const;

/** Time–space diagram: the ambulance's path along the corridor with and without the green wave. */
export function GreenWaveTab() {
  const [gw, setGw] = useState<GreenWave | null | undefined>(undefined);
  const [run, setRun] = useState<"with" | "without">("with");
  useEffect(() => {
    fetch("/data/greenwave.json")
      .then((r) => (r.ok ? r.json() : null))
      .then(setGw)
      .catch(() => setGw(null));
  }, []);
  if (gw === undefined) return <Empty>Loading…</Empty>;
  if (gw === null)
    return (
      <Empty>
        No green-wave data yet. Generate it with <code>make presentation</code> (or{" "}
        <code>python -m corridor_ai.reporting.demo_data greenwave</code>).
      </Empty>
    );

  const W = 900;
  const H = 420;
  const pad = { l: 64, r: 16, t: 12, b: 40 };
  const both = [gw.runs.with, gw.runs.without];
  const tMax = Math.max(...both.map((r) => r.trajectory.at(-1)?.[0] ?? 0), 60);
  const L = gw.meta.route_length_m;
  const x = (t: number) => pad.l + (t / tMax) * (W - pad.l - pad.r);
  const y = (d: number) => H - pad.b - (d / L) * (H - pad.t - pad.b);
  const r = gw.runs[run];
  const path = (traj: [number, number][]) =>
    traj.map(([t, d], i) => `${i ? "L" : "M"}${x(t).toFixed(1)},${y(d).toFixed(1)}`).join(" ");
  const save = saving(gw);

  return (
    <Card
      title="Green wave: time–space diagram"
      sub={`One ambulance on the ${gw.meta.route} route (${(L / 1000).toFixed(1)} km), base controller ${gw.meta.controller}, seed ${gw.meta.seed}. Bands: the signal the ambulance faces at each light (green / yellow / red). Source: ${gw.meta.source}.`}
    >
      <div className="map-tools" role="group" aria-label="Run">
        {(["with", "without"] as const).map((k) => (
          <button
            key={k}
            className={run === k ? "btn btn-on" : "btn btn-ghost"}
            aria-pressed={run === k}
            onClick={() => setRun(k)}
          >
            {k === "with" ? "With green wave" : "Without"} ({gw.runs[k].transit_s ?? "—"} s)
          </button>
        ))}
        {save !== null && (
          <strong>
            Transit {Math.round(save * 100)} % shorter with the green wave (this one run; the
            Results tab has the figures over many seeds)
          </strong>
        )}
      </div>
      <svg
        viewBox={`0 0 ${W} ${H}`}
        className="timespace"
        role="img"
        aria-label="Distance of the ambulance along the route over time, with signal states"
      >
        {gw.lights.map((li) => (
          <g key={li.tls + li.edge}>
            {stateRuns(r.states[li.edge] ?? "")
              .filter((s) => s.from < tMax)
              .map((s) => (
                <rect
                  key={s.from}
                  x={x(s.from)}
                  y={y(li.pos_m) - 3}
                  width={Math.max(0.5, x(Math.min(s.to, tMax)) - x(s.from))}
                  height={6}
                  fill={COLOUR[s.phase]}
                  opacity={0.75}
                />
              ))}
          </g>
        ))}
        <path
          d={path(gw.runs.without.trajectory)}
          fill="none"
          stroke="var(--muted)"
          strokeWidth={2}
          strokeDasharray="6 4"
        />
        <path
          d={path(gw.runs.with.trajectory)}
          fill="none"
          stroke="var(--accent)"
          strokeWidth={3}
        />
        <line x1={pad.l} x2={pad.l} y1={pad.t} y2={H - pad.b} stroke="var(--border)" />
        <line x1={pad.l} x2={W - pad.r} y1={H - pad.b} y2={H - pad.b} stroke="var(--border)" />
        {[0, 0.25, 0.5, 0.75, 1].map((f) => (
          <text
            key={f}
            x={pad.l - 6}
            y={y(f * L) + 4}
            textAnchor="end"
            fontSize={11}
            fill="var(--muted)"
          >
            {((f * L) / 1000).toFixed(1)} km
          </text>
        ))}
        {[0, 0.25, 0.5, 0.75, 1].map((f) => (
          <text
            key={f}
            x={x(f * tMax)}
            y={H - pad.b + 16}
            textAnchor="middle"
            fontSize={11}
            fill="var(--muted)"
          >
            {Math.round(f * tMax)} s
          </text>
        ))}
      </svg>
      <p className="sub">
        Solid blue: with the green wave; dashed grey: the same vehicle and traffic without it. Each
        horizontal band is one of the {gw.lights.length} lights on the route. Safety violations:{" "}
        {gw.runs.with.safety_violations} with, {gw.runs.without.safety_violations} without.
      </p>
    </Card>
  );
}
