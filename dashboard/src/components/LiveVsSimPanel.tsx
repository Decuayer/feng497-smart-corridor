"use client";

import { approachName } from "@/lib/approaches";
import {
  ageSeconds,
  cameraStatus,
  countText,
  ESTIMATE,
  formatDuration,
  isCurrent,
  pairLiveVsSim,
  provenanceLabel,
  queueText,
  type CameraEntry,
} from "@/lib/cameras";
import { prettyId } from "@/lib/locations";
import type { IntersectionView } from "@/lib/types";
import { Empty } from "./Card";

const SIM_LABEL = "Simulation (SUMO / synthetic edge)";

/**
 * The camera's lanes next to the simulated approach queues of the same light, paired by lane map
 * id. Two sources in two columns: nothing is averaged, merged or fed back into control. While the
 * camera is not current, its values are marked as last known, never shown as comparable.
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
  const current = isCurrent(camera, now);
  const age = ageSeconds(camera, now);
  const ageText = age === null ? "age unknown" : `${formatDuration(age)} old`;
  const source =
    live === "SYNTHETIC" ? "SYNTHETIC camera" : live === "NO DATA YET" ? "Camera" : live;
  const liveHead = current ? source : `${source} · last known · ${ageText}`;
  const estimate = rows.some((r) => r.live?.estimate);
  const queueHead = `Longest lane queue${estimate ? ` (${ESTIMATE})` : ""}`;
  const countHead = "Total stopped / vehicles";
  const liveCell = current ? "num src-live" : "num src-live src-old";
  return (
    <div className="cam">
      <p className="sub">
        {camera.view.display_name} ({st.text}) and the simulation of{" "}
        {`${prettyId(intersectionId)}${sim ? "" : " (no simulated data yet)"}`}.
      </p>
      {!current && camera.view.observation && (
        <p className="cam-lastknown" role="status">
          The camera is {st.state}: its values are the last known ({ageText}) and are not comparable
          with the current simulation.
        </p>
      )}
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
                <th
                  scope="colgroup"
                  colSpan={2}
                  className={current ? "src src-live" : "src src-live src-old"}
                >
                  {liveHead}
                </th>
                <th scope="col" className="src src-sim">
                  {SIM_LABEL}
                </th>
              </tr>
              <tr>
                <th scope="col" className="num src-live">
                  {queueHead}
                </th>
                <th scope="col" className="num src-live">
                  {countHead}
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
                  <td className={liveCell} data-label={`${liveHead} · ${queueHead}`}>
                    <span>{r.live ? queueText(r.live.queue_m, false) : "no data"}</span>
                  </td>
                  <td className={liveCell} data-label={`${liveHead} · ${countHead}`}>
                    <span>
                      {r.live ? `${countText(r.live.stopped)} / ${r.live.vehicles}` : "-"}
                    </span>
                  </td>
                  <td className="num src-sim" data-label={`${SIM_LABEL} · approach queue`}>
                    <span>{r.sim ? `${r.sim.queue_m.toFixed(1)} m` : "no simulated data"}</span>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      <p className="sub cam-foot">
        Two different sources, shown side by side and never merged or averaged. Camera: queue =
        longest lane of the approach (as the simulation&apos;s approach queue); stopped and vehicles
        = sum over the approach&apos;s lanes.
        {estimate && ` ${ESTIMATE}: stopped vehicles × 7.5 m, no homography yet.`} The camera never
        feeds signal control.
      </p>
    </div>
  );
}
