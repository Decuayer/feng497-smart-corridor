"use client";

import { useState } from "react";
import { Card, Empty } from "@/components/Card";
import { ReplayTab } from "@/components/tabs/ReplayTab";
import type { Area, AreaKpi } from "@/lib/registry";
import { strategyLabel } from "@/lib/replay";
import { signed } from "@/lib/resultsV2";

const SCENARIO: Record<string, string> = {
  am_peak_100: "Morning peak",
  pm_peak_100: "Evening peak",
  offpeak: "Off-peak",
};

/** "+3.1 % ± 4.0": grey words when the interval includes zero. */
function Change({ k }: { k: AreaKpi }) {
  if (k.change_pct === undefined || k.change_ci95_pct === undefined) return <>baseline</>;
  const clear = Math.abs(k.change_pct) > k.change_ci95_pct;
  return (
    <>
      {`${signed(k.change_pct)} % ± ${k.change_ci95_pct.toFixed(1)}`}
      {!clear && <span className="sub"> (no clear difference)</span>}
    </>
  );
}

/** A further pilot area: its lights, the strategy comparison and a recording. Nothing here is live. */
export function AreaPanel({ area }: { area: Area }) {
  const scenarios = Object.keys(area.results?.scenarios ?? {});
  const [scenario, setScenario] = useState(scenarios[0] ?? "");
  const r = area.results?.scenarios[scenario];
  return (
    <section className="panel" aria-label={area.name}>
      <div className="banner" role="note">
        {area.demand === "assumed"
          ? "Recorded simulation, not live. No traffic count exists in this area: its traffic is assumed, so the numbers show how the strategies behave here, not how much time İzmir would save. The fixed plans were computed for exactly this traffic, which favours them."
          : "Recorded simulation, not live. One street of this area is counted, all other traffic is assumed, so the numbers show how the strategies behave here, not how much time İzmir would save. The fixed plans were computed for exactly this traffic, which favours them."}
      </div>
      <Card
        title="Strategies in this area"
        sub={
          r
            ? `Mean ± 95 % CI over ${r.seeds.length} simulated days. Source: ${area.results?.source}.`
            : undefined
        }
        right={
          scenarios.length > 1 ? (
            <select
              aria-label="Scenario"
              value={scenario}
              onChange={(e) => setScenario(e.target.value)}
            >
              {scenarios.map((s) => (
                <option key={s} value={s}>
                  {SCENARIO[s] ?? s}
                </option>
              ))}
            </select>
          ) : undefined
        }
      >
        {r ? (
          <div className="cam-table">
            <table className="table">
              <thead>
                <tr>
                  <th scope="col">Strategy</th>
                  <th scope="col">Total delay (veh-h)</th>
                  <th scope="col">Change against the fixed plans</th>
                  <th scope="col">Slowest side streets (s)</th>
                  <th scope="col">Wait at the pilot lights (s)</th>
                  <th scope="col">Speed (km/h)</th>
                </tr>
              </thead>
              <tbody>
                {Object.entries(r.strategies).map(([name, s]) => (
                  <tr key={name}>
                    <th scope="row">{strategyLabel(name)}</th>
                    <td>{`${s.total_delay_veh_h.mean.toFixed(0)} ± ${s.total_delay_veh_h.ci95.toFixed(0)}`}</td>
                    <td>
                      <Change k={s.total_delay_veh_h} />
                    </td>
                    <td>{s.side_street_delay_p95_s?.mean.toFixed(0) ?? "–"}</td>
                    <td>{s.pilot_delay_s.mean.toFixed(0)}</td>
                    <td>{s.network_speed_kmh.mean.toFixed(1)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <Empty>No results for this area yet.</Empty>
        )}
      </Card>
      <ReplayTab area={area.twin} />
      <Card title="Pilot lights of this area" sub="Simulation only: no message can address them.">
        <ul>
          {area.intersections.map((i) => (
            <li key={i.id}>{i.display_name}</li>
          ))}
        </ul>
      </Card>
    </section>
  );
}
