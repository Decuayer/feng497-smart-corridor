"use client";

import { useEffect, useState } from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ErrorBar,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { Card, Empty } from "@/components/Card";
import {
  CONTROLLER_COLOUR,
  defaultScenario,
  metricRows,
  type Results,
  scenarioLabel,
  STATUS_LABEL,
} from "@/lib/results";

const METRICS: { id: string; label: string; unit: string }[] = [
  { id: "mean_waiting_time_s", label: "Waiting time", unit: "s / vehicle" },
  { id: "mean_travel_time_s", label: "Travel time", unit: "s / vehicle" },
  { id: "mean_stops", label: "Stops", unit: "per vehicle" },
  { id: "co2_g_per_km", label: "CO₂", unit: "g / km" },
];
const NAMES: Record<string, string> = {
  fixed_time: "Fixed-time",
  webster: "Webster",
  dqn: "DQN",
  ippo: "IPPO",
};

/** Scorecard against the proposal and the controller comparison with 95 % CIs. */
export function ResultsTab() {
  const [r, setR] = useState<Results | null | undefined>(undefined);
  const [scenario, setScenario] = useState<string>("");
  useEffect(() => {
    fetch("/data/results_v1_0.json")
      .then((x) => (x.ok ? x.json() : null))
      .then((d: Results | null) => {
        setR(d);
        if (d) setScenario(defaultScenario(d));
      })
      .catch(() => setR(null));
  }, []);
  if (r === undefined) return <Empty>Loading…</Empty>;
  if (r === null)
    return (
      <Empty>
        No results file yet. Build it with <code>make presentation</code> (report builder of
        ai/reports/results_v1.0).
      </Empty>
    );

  return (
    <>
      <Card title="Scorecard: proposal targets" sub={`${r.meta.title}. ${r.meta.note}`}>
        <table className="table">
          <thead>
            <tr>
              <th scope="col">KPI</th>
              <th scope="col">Target</th>
              <th scope="col">Result</th>
              <th scope="col">Status</th>
            </tr>
          </thead>
          <tbody>
            {r.scorecard.map((s) => (
              <tr key={s.kpi}>
                <td>{s.kpi}</td>
                <td>{s.target}</td>
                <td>
                  {s.owner ? <em>in progress: {s.owner}</em> : s.result}
                  {s.note && <div className="sub">{s.note}</div>}
                </td>
                <td>
                  <span className={`status status-${s.status}`}>{STATUS_LABEL[s.status]}</span>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
        <p className="sub">
          Source: {r.meta.source}. Seeds {r.meta.seeds.join(", ")}; 1 h after the warm-up.
        </p>
      </Card>

      <Card
        title="Controllers compared (mean ± 95 % CI over the held-out seeds)"
        right={
          <select
            value={scenario}
            onChange={(e) => setScenario(e.target.value)}
            aria-label="Scenario"
          >
            {Object.keys(r.scenarios).map((s) => (
              <option key={s} value={s}>
                {scenarioLabel(s)}
              </option>
            ))}
          </select>
        }
      >
        <div className="grid g-2">
          {METRICS.map((m) => {
            const rows = metricRows(r, scenario, m.id).map((x) => ({
              ...x,
              name: NAMES[x.controller] ?? x.controller,
            }));
            return (
              <figure key={m.id} className="chart">
                <figcaption>
                  {m.label} ({m.unit})
                </figcaption>
                <ResponsiveContainer width="100%" height={220}>
                  <BarChart data={rows} margin={{ top: 8, right: 8, bottom: 0, left: 0 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke="var(--grid)" />
                    <XAxis dataKey="name" stroke="var(--muted)" fontSize={12} />
                    <YAxis stroke="var(--muted)" fontSize={12} />
                    <Tooltip formatter={(v: number) => v.toFixed(2)} />
                    <Bar dataKey="mean" isAnimationActive={false}>
                      {rows.map((x) => (
                        <Cell
                          key={x.controller}
                          fill={CONTROLLER_COLOUR[x.controller] ?? "var(--accent)"}
                        />
                      ))}
                      <ErrorBar dataKey="ci" width={6} stroke="var(--text)" />
                    </Bar>
                  </BarChart>
                </ResponsiveContainer>
              </figure>
            );
          })}
        </div>
        <p className="sub">
          Source: {r.meta.source}. Error bars: 95 % CI (t-distribution, n = {r.meta.seeds.length}).
        </p>
      </Card>

      {r.greenwave && (
        <Card title="Green-wave variants (EV transit time saved, held-out seeds)">
          <table className="table">
            <thead>
              <tr>
                <th scope="col">Variant</th>
                <th scope="col">Demand</th>
                <th scope="col">Median transit saved</th>
              </tr>
            </thead>
            <tbody>
              {r.greenwave.map((g) => (
                <tr key={`${g.variant}-${g.scale}`}>
                  <td>
                    {g.variant} <div className="sub">{g.description}</div>
                  </td>
                  <td>×{g.scale}</td>
                  <td>{g.improvement_pct.toFixed(1)} %</td>
                </tr>
              ))}
            </tbody>
          </table>
          <p className="sub">
            Proposal target: ≥ 50 %.
            {r.greenwave_ceiling &&
              ` Ceiling measured on a near-empty corridor with every light green: at most ${Object.entries(
                r.greenwave_ceiling.max_saving_pct,
              )
                .map(([s, v]) => `${v.toFixed(1)} % at ×${s}`)
                .join(", ")}, whatever the lights do.`}
          </p>
        </Card>
      )}
    </>
  );
}
