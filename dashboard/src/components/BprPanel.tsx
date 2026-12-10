"use client";

import { useMemo, useState } from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Line,
  LineChart,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { apiFetch, hasRole } from "@/lib/auth";
import { axisProps, gridProps, tooltipStyle } from "@/lib/chartStyle";

interface RouteResult {
  ranked: { route_id: string; travel_time_s: number; max_vc_ratio: number }[];
  balanced_split_vph?: Record<string, number>;
}

// Demo routes: the main road vs a detour. Link ids match default_links() in backend/app/state.py.
const ROUTES = [
  { id: "main", link_ids: ["alsancak_konak_main"] },
  { id: "alt", link_ids: ["alsancak_alt_a", "alt_a_to_konak"] },
];

/** BPR formula explorer: t = t0 * (1 + alpha * (v/c)^beta). Sliders change the curve. */
export function BprCurve() {
  const [alpha, setAlpha] = useState(0.15);
  const [beta, setBeta] = useState(4);
  const curve = useMemo(
    () =>
      Array.from({ length: 17 }, (_, i) => {
        const x = i / 10;
        return { vc: x.toFixed(1), factor: +(1 + alpha * Math.pow(x, beta)).toFixed(3) };
      }),
    [alpha, beta],
  );
  return (
    <>
      <ResponsiveContainer width="100%" height={230}>
        <LineChart data={curve} margin={{ top: 8, right: 12, bottom: 0, left: -8 }}>
          <CartesianGrid {...gridProps} />
          <XAxis dataKey="vc" {...axisProps} />
          <YAxis {...axisProps} unit="x" />
          <Tooltip {...tooltipStyle} />
          <ReferenceLine
            x="1.0"
            stroke="#d1242f"
            strokeDasharray="5 4"
            label={{ value: "capacity", fill: "#d1242f", fontSize: 11, position: "insideTopLeft" }}
          />
          <Line
            name="t / t0"
            dataKey="factor"
            stroke="#4c78a8"
            strokeWidth={2.5}
            dot={false}
            isAnimationActive={false}
          />
        </LineChart>
      </ResponsiveContainer>
      <div className="controls">
        <label>
          alpha {alpha.toFixed(2)}
          <input
            type="range"
            min={0.05}
            max={1}
            step={0.05}
            value={alpha}
            onChange={(e) => setAlpha(+e.target.value)}
          />
        </label>
        <label>
          beta {beta}
          <input
            type="range"
            min={1}
            max={8}
            step={1}
            value={beta}
            onChange={(e) => setBeta(+e.target.value)}
          />
        </label>
      </div>
      <p className="sub">
        Illustration only. The backend uses the values in <code>backend/app/bpr.py</code>; ask IE1
        for the final alpha and beta.
      </p>
    </>
  );
}

/** Calls POST /route/recommend and shows the ranked routes plus the balanced demand split. */
export function RouteBalance() {
  const [demand, setDemand] = useState(1000);
  const [res, setRes] = useState<RouteResult | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const run = async () => {
    setBusy(true);
    setErr(null);
    try {
      const r = await apiFetch("/route/recommend", {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({ routes: ROUTES, demand_vph: demand }),
      });
      if (!r.ok) throw new Error(`${r.status} ${await r.text()}`);
      setRes(await r.json());
    } catch (e) {
      setErr(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  };

  const split = res?.balanced_split_vph
    ? Object.entries(res.balanced_split_vph).map(([route, vph]) => ({ route, vph }))
    : [];

  return (
    <>
      <div className="controls">
        <label>
          Demand {demand} veh/h
          <input
            type="range"
            min={200}
            max={4000}
            step={100}
            value={demand}
            onChange={(e) => setDemand(+e.target.value)}
          />
        </label>
        <button
          className="btn"
          onClick={run}
          disabled={busy || !hasRole("operator")}
          title={hasRole("operator") ? undefined : "Needs the operator role"}
        >
          {busy ? "Calculating..." : "Balance demand"}
        </button>
      </div>
      {err && <div className="error">Backend error: {err}</div>}
      {!res && !err && (
        <p className="sub">
          Compares the main road with a detour using current link loads, then splits the demand so
          neither road is flooded.
        </p>
      )}
      {res && (
        <>
          <table className="table">
            <thead>
              <tr>
                <th>Route</th>
                <th>Travel time</th>
                <th>Max v/c</th>
                <th>Assigned</th>
              </tr>
            </thead>
            <tbody>
              {res.ranked.map((r, i) => (
                <tr key={r.route_id}>
                  <td>
                    {r.route_id}
                    {i === 0 && <span className="badge badge-ok">fastest now</span>}
                  </td>
                  <td>{(r.travel_time_s / 60).toFixed(1)} min</td>
                  <td>{r.max_vc_ratio}</td>
                  <td>{res.balanced_split_vph?.[r.route_id] ?? "-"} veh/h</td>
                </tr>
              ))}
            </tbody>
          </table>
          {split.length > 0 && (
            <ResponsiveContainer width="100%" height={110}>
              <BarChart
                data={split}
                layout="vertical"
                margin={{ top: 0, right: 24, bottom: 0, left: 0 }}
              >
                <XAxis type="number" {...axisProps} />
                <YAxis type="category" dataKey="route" width={50} {...axisProps} />
                <Tooltip {...tooltipStyle} cursor={{ fill: "var(--grid)" }} />
                <Bar
                  dataKey="vph"
                  name="veh/h"
                  fill="#4c78a8"
                  radius={[0, 4, 4, 0]}
                  isAnimationActive={false}
                />
              </BarChart>
            </ResponsiveContainer>
          )}
        </>
      )}
    </>
  );
}
