"use client";

import { approachName } from "@/lib/approaches";
import {
  cameraStatus,
  ESTIMATE,
  pairLiveVsSim,
  provenanceLabel,
  type CameraEntry,
} from "@/lib/cameras";
import { prettyId } from "@/lib/locations";
import type { IntersectionView } from "@/lib/types";
import { Empty } from "./Card";

const SIM_LABEL = "Simulation (SUMO / synthetic edge)";

/**
 * The camera's lanes next to the simulated approach queues of the same light, paired by lane map
 * id. Two sources in two columns: nothing is averaged, merged or fed back into control.
 */
export function LiveVsSimPanel({
  intersectionId,
  camera,
  sim,
  now,
}: {
  intersectionId: string | null;
  camera: CameraEntry | undefined;
  sim: IntersectionView | undefined;
  now: number;
}) {
  if (!intersectionId) return <Empty>Select an intersection on the map or in the list.</Empty>;
  if (!camera) return <Empty>No camera at {prettyId(intersectionId)}.</Empty>;
  const rows = pairLiveVsSim(camera.view, sim);
  const live = provenanceLabel(camera.view.provenance);
  const st = cameraStatus(camera, now);
  const liveHead =
    live === "LIVE · IZUM camera" ? live : live === "SYNTHETIC" ? "SYNTHETIC camera" : "Camera";
  return (
    <div className={st.tone === "muted" || st.tone === "bad" ? "cam cam-stale" : "cam"}>
      <p className="sub">
        {camera.view.display_name} ({st.text}) and the simulation of {prettyId(intersectionId)}
        {sim ? "" : " (no simulated data yet)"}.
      </p>
      {rows.length === 0 ? (
        <Empty>The camera has no lanes mapped to this light.</Empty>
      ) : (
        <div className="cam-table">
          <table className="table lvs stack-table">
            <caption className="sr-only">
              Camera and simulation queues per approach of {prettyId(intersectionId)}
            </caption>
            <thead>
              <tr>
                <th scope="col" rowSpan={2}>
                  Approach (lane map ids)
                </th>
                <th scope="colgroup" colSpan={2} className="src src-live">
                  {liveHead}
                </th>
                <th scope="col" className="src src-sim">
                  {SIM_LABEL}
                </th>
              </tr>
              <tr>
                <th scope="col" className="num src-live">
                  Queue
                </th>
                <th scope="col" className="num src-live">
                  Stopped / vehicles
                </th>
                <th scope="col" className="num src-sim">
                  Approach queue
                </th>
              </tr>
            </thead>
            <tbody>
              {rows.map((r) => (
                <tr key={r.arm}>
                  <th scope="row" className="stack-head">
                    {r.arm === "unmapped" ? "Not in the lane map" : approachName(r.arm)}
                    <br />
                    <small>
                      <code>{r.laneMapIds.join(", ")}</code>
                    </small>
                  </th>
                  <td className="num src-live nowrap" data-label={`${liveHead} · queue`}>
                    <span>
                      {r.live
                        ? `${r.live.queue_m.toFixed(1)} m${r.live.estimate ? ` ${ESTIMATE}` : ""}`
                        : "no data"}
                    </span>
                  </td>
                  <td className="num src-live" data-label={`${liveHead} · stopped / vehicles`}>
                    <span>{r.live ? `${r.live.stopped} / ${r.live.vehicles}` : "-"}</span>
                  </td>
                  <td className="num src-sim nowrap" data-label={`${SIM_LABEL} · approach queue`}>
                    <span>{r.sim ? `${r.sim.queue_m.toFixed(1)} m` : "no simulated data"}</span>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      <p className="sub cam-foot">
        Two different sources, shown side by side and never merged or averaged. Camera queue per
        approach = its longest lane, as for the simulation. The camera never feeds signal control.
      </p>
    </div>
  );
}
