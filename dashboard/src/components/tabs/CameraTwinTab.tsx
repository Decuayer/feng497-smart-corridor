"use client";

import { useEffect, useState } from "react";
import { Card, Empty } from "@/components/Card";
import { DEMAND_LABEL, type AiRuntime } from "@/lib/aiControl";
import { flowBinText, flowRows, provenanceLabel } from "@/lib/cameras";
import { cameraSession, type Results } from "@/lib/results";
import type { CameraStream } from "@/lib/streams";

// From shared/contracts/registry/lane_map.json (DRAFT v0.3.0): camera lanes of the Tekel view
// at alsancak_station and the SUMO edges whose demand they may set (ADR 0008).
const LANE_TO_EDGE: Record<string, string> = {
  north_east_1: "1304275014 (Talatpaşa Blv. inbound, lane 1)",
  north_east_2: "1304275014 (Talatpaşa Blv. inbound, lane 2)",
  north_east_2_1: "634192220 (Ziya Gökalp Blv. link)",
};

function badge(r: AiRuntime | null): { text: string; cls: string } {
  switch (r?.demand_source) {
    case "live_camera":
      return { text: "LIVE", cls: "badge badge-live" };
    case "recorded_camera":
      return { text: "RECORDED", cls: "badge badge-rec" };
    case "izum_profile":
      return { text: "IZUM PROFILE", cls: "badge" };
    default:
      return { text: "SYNTHETIC", cls: "badge badge-syn" };
  }
}

/** How camera counts reach the digital twin: demand only, never control (ADR 0006, 0008). */
export function CameraTwinTab({
  cams,
  runtime,
}: {
  cams: CameraStream;
  runtime: AiRuntime | null;
}) {
  const b = badge(runtime);
  const withFlow = cams.cameras.filter((c) => c.view.flow);
  const [results, setResults] = useState<Results | null>(null);
  useEffect(() => {
    fetch("/data/results_v1_0.json")
      .then((x) => (x.ok ? x.json() : null))
      .then(setResults)
      .catch(() => setResults(null));
  }, []);
  const rec = cameraSession(results, runtime?.scenario);
  return (
    <>
      <Card
        title="Demand source of the digital twin"
        sub="Camera counts may set how many vehicles enter the simulation (ADR 0008). They never choose a signal phase: the controllers only see the simulation."
      >
        <p className="big-line">
          <span className={b.cls}>{b.text}</span>{" "}
          {runtime
            ? `Demand: ${DEMAND_LABEL[runtime.demand_source] ?? runtime.demand_source} · scenario ${runtime.scenario}`
            : "AI simulation not reporting"}
        </p>
        <ol className="flow-steps">
          <li>
            Tekel camera (public IZUM stream) → edge: detection and tracking, count lines per lane
          </li>
          <li>5-min counts by class → backend (contract camera_observation.flow)</li>
          <li>Counts → SUMO entry edges below; unobserved entries keep the IZUM profile</li>
          <li>Camera offline → the twin falls back to the IZUM profile and logs it</li>
        </ol>
      </Card>
      {rec && (
        <Card
          title={`Recorded camera session ${rec.start_local.slice(0, 16).replace("T", " ")}`}
          sub={`Counts of a real Tekel session (numbers only) set ${Math.round(rec.share_of_entering_demand * 100)} % of the entering demand of this scenario. Calibration over seeds ${rec.seeds.join(", ")}: GEH < 5 in ${Math.round(rec.geh_share_below_5 * 100)} % of the 5-min bins.`}
        >
          <table className="table">
            <thead>
              <tr>
                <th scope="col">SUMO entry</th>
                <th scope="col">Counted</th>
                <th scope="col">Twin</th>
                <th scope="col">Bins with GEH &lt; 5</th>
              </tr>
            </thead>
            <tbody>
              {Object.entries(rec.edges).map(([e, v]) => (
                <tr key={e}>
                  <td>{e}</td>
                  <td>{v.measured_mean_vph.toFixed(0)} veh/h</td>
                  <td>{v.model_mean_vph.toFixed(0)} veh/h</td>
                  <td>
                    {v.geh_below_5} / {v.bins}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          <p className="sub">
            The camera can only add simulated vehicles: where the IZUM profile already carries more
            than was counted, the twin stays above the count. Source: results v1.0
            (simulation/scenarios/izmir_twin_v1/{rec.scenario}/calibration.json).
          </p>
        </Card>
      )}
      <Card title="Camera lanes → simulation entries" sub="Numbers only: no image leaves the edge.">
        {withFlow.length === 0 && (
          <Empty>
            No camera is sending counts right now
            {rec ? " (this scenario uses the recorded session above)" : ""}.
          </Empty>
        )}
        {withFlow.map((c) => {
          const f = flowRows(c.view);
          return (
            <div key={c.view.camera_id} className="cam-flow">
              <h4>
                {c.view.display_name}{" "}
                <span className="badge">{provenanceLabel(c.view.provenance)}</span>
              </h4>
              {f && <p className="sub">{flowBinText(f.bin)}</p>}
              <table className="table">
                <thead>
                  <tr>
                    <th scope="col">Lane</th>
                    <th scope="col">Vehicles in</th>
                    <th scope="col">Flow</th>
                    <th scope="col">SUMO entry</th>
                  </tr>
                </thead>
                <tbody>
                  {f?.rows.map((r) => (
                    <tr key={r.laneId}>
                      <td>{r.label}</td>
                      <td>{r.inbound}</td>
                      <td>{r.flowText}</td>
                      <td>{LANE_TO_EDGE[r.label] ?? "not mapped"}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          );
        })}
      </Card>
    </>
  );
}
