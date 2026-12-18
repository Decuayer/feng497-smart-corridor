"use client";

import { Card, Empty } from "@/components/Card";
import { DEMAND_LABEL, type AiRuntime } from "@/lib/aiControl";
import { flowBinText, flowRows, provenanceLabel } from "@/lib/cameras";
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
      <Card title="Camera lanes → simulation entries" sub="Numbers only: no image leaves the edge.">
        {withFlow.length === 0 && <Empty>No camera is sending counts right now.</Empty>}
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
