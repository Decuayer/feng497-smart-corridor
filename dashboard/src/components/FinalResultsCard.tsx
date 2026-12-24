import { useState } from "react";
import { Card } from "@/components/Card";
import { strategyLabel } from "@/lib/replay";
import { changeText } from "@/lib/resultsV2";
import { priceText, type ResultsV3, SCENARIO_V3, SHORT, verdictV3, WAVE_V3 } from "@/lib/resultsV3";

/** Results v3.0: the corrected demand, gain and price side by side. */
export function FinalResultsCard({ r }: { r: ResultsV3 }) {
  const [scenario, setScenario] = useState(r.meta.primary[0]);
  const strategies = Object.keys(r.means.delay[scenario]);
  const waves = r.emergency.filter((e) => e.strategy === "b0" && e.scenario !== "pm_peak_100");
  const source = `Source: ${r.meta.source}; ${r.meta.runs} runs, seeds ${r.meta.seeds[0]}–${r.meta.seeds.at(-1)}.`;
  return (
    <Card
      title="Final results v3.0"
      sub="Every strategy against today's plans, on the corrected demand. Simulation, not measured in the street."
    >
      <div className="map-tools">
        <select
          value={scenario}
          onChange={(e) => setScenario(e.target.value)}
          aria-label="Scenario"
        >
          {Object.keys(r.means.delay).map((s) => (
            <option key={s} value={s}>
              {SCENARIO_V3[s] ?? s}
            </option>
          ))}
        </select>
      </div>
      <table className="table">
        <thead>
          <tr>
            <th scope="col">Strategy</th>
            {SHORT.map((k) => (
              <th scope="col" key={k}>
                {r.metrics[k].label}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {strategies.map((s) => (
            <tr key={s}>
              <th scope="row">{strategyLabel(s)}</th>
              {SHORT.map((k) => {
                const c = r.vs_b0[k][scenario]?.[s];
                return (
                  <td key={k}>
                    {c ? (
                      <>
                        {changeText(c)} <div className="sub">{verdictV3(k, c)}</div>
                      </>
                    ) : (
                      `${r.means[k][scenario][s].mean.toFixed(1)} ${r.metrics[k].unit}`
                    )}
                  </td>
                );
              })}
            </tr>
          ))}
        </tbody>
      </table>
      <p className="sub">
        The learned choice of lights has the lowest delay in both peaks. It was not tested with
        failed detectors, and it is not part of the live simulation. Max-pressure makes the slowest
        side streets slower.
      </p>
      <h4>Ambulance on the corridor</h4>
      <table className="table">
        <thead>
          <tr>
            <th scope="col">Variant</th>
            <th scope="col">Trip without → with</th>
            <th scope="col">Change</th>
            <th scope="col">Target −50 %</th>
            <th scope="col">Delay of all other traffic</th>
          </tr>
        </thead>
        <tbody>
          {waves.map((e) => (
            <tr key={`${e.scenario}-${e.variant}`}>
              <th scope="row">
                {WAVE_V3[e.variant] ?? e.variant}
                <div className="sub">{SCENARIO_V3[e.scenario] ?? e.scenario}</div>
              </th>
              <td>
                {Math.round(e.base_s)} → {Math.round(e.time_s)} s
              </td>
              <td>{changeText(e.change)}</td>
              <td>{e.target_met ? "✓ met" : "✗ not met"}</td>
              <td>{priceText(e.delay_all_traffic)}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <p className="sub">{source}</p>
    </Card>
  );
}
