"use client";

import { approachName } from "@/lib/approaches";
import {
  ageSeconds,
  armOf,
  cameraStatus,
  classMix,
  formatAge,
  isStale,
  laneLabel,
  NOT_DETECTABLE_HINT,
  provenanceLabel,
  ESTIMATE,
  type CameraEntry,
} from "@/lib/cameras";
import { prettyId } from "@/lib/locations";
import type { CameraHistory } from "@/lib/cameras";
import type { CameraListStatus } from "@/lib/useCameraStream";
import { useEffect } from "react";
import { CameraQueueChart } from "./CameraQueueChart";
import { Empty } from "./Card";

export function ProvenanceBadge({ entry }: { entry: CameraEntry | undefined }) {
  const label = provenanceLabel(entry?.view.provenance);
  const kind = label === "LIVE · IZUM camera" ? "live" : label === "SYNTHETIC" ? "synth" : "none";
  return <span className={`prov prov-${kind}`}>{label}</span>;
}

/** The live IZUM camera card: numbers only, never pictures, video or stream links. */
export function LiveCameras({
  cameras,
  status,
  now,
  selected,
  onSelect,
  history,
  loadHistory,
}: {
  cameras: CameraEntry[];
  status: CameraListStatus;
  now: number;
  selected: string | null;
  onSelect: (cameraId: string) => void;
  history: CameraHistory;
  loadHistory: (cameraId: string, laneIds: string[]) => void;
}) {
  if (!cameras.length) {
    if (status === "loading") return <Empty>Loading cameras...</Empty>;
    if (status === "error") return <Empty>Camera list unavailable, retrying...</Empty>;
    return (
      <Empty>
        No cameras configured. They come from <code>shared/contracts/registry/cameras.json</code>.
      </Empty>
    );
  }
  const entry = cameras.find((c) => c.view.camera_id === selected) ?? cameras[0];
  return (
    <div>
      {cameras.length > 1 && (
        <div className="cam-picker" role="group" aria-label="Cameras">
          {cameras.map((c) => {
            const st = cameraStatus(c, now);
            return (
              <button
                key={c.view.camera_id}
                className={c === entry ? "btn btn-ghost active" : "btn btn-ghost"}
                aria-pressed={c === entry}
                onClick={() => onSelect(c.view.camera_id)}
              >
                <span className={`dot tone-dot-${st.tone}`} aria-hidden /> {c.view.display_name}{" "}
                <small>({st.state})</small>
              </button>
            );
          })}
        </div>
      )}
      <CameraDetailView
        entry={entry}
        now={now}
        history={history[entry.view.camera_id] ?? {}}
        loadHistory={loadHistory}
      />
    </div>
  );
}

function CameraDetailView({
  entry,
  now,
  history,
  loadHistory,
}: {
  entry: CameraEntry;
  now: number;
  history: CameraHistory[string];
  loadHistory: (cameraId: string, laneIds: string[]) => void;
}) {
  const v = entry.view;
  const st = cameraStatus(entry, now);
  const stale = v.observation !== null && isStale(entry, now);
  const laneKey = v.lanes.map((l) => l.lane_id).join(",");
  useEffect(() => {
    if (laneKey) loadHistory(v.camera_id, laneKey.split(","));
  }, [v.camera_id, laneKey, loadHistory]);
  const link = v.intersection;
  return (
    <div className={stale || st.tone === "bad" ? "cam cam-stale" : "cam"}>
      <div className="cam-head">
        <div>
          <strong>{v.display_name}</strong>
          {link ? (
            <span className="cam-link">
              {" "}
              → {prettyId(link.id)}{" "}
              <span
                className="badge badge-plain"
                title={`${link.distance_m.toFixed(0)} m from the light`}
              >
                {link.relation === "own" ? "own camera" : "proxy camera"}
              </span>
              {link.needs_manual_verification && (
                <span className="badge badge-warn">mapping not verified</span>
              )}
            </span>
          ) : (
            <span className="cam-link"> · not mapped to a light</span>
          )}
        </div>
        <ProvenanceBadge entry={entry} />
      </div>

      <p className="cam-status" role="status">
        <span className={`dot tone-dot-${st.tone}`} aria-hidden />
        <strong>{st.text}</strong>
        {v.fps !== null && <span className="cam-sep">{v.fps.toFixed(1)} fps</span>}
        {v.availability !== null && (
          <span className="cam-sep">availability {(v.availability * 100).toFixed(0)} %</span>
        )}
        <span className="cam-sep">last seen {formatAge(ageSeconds(entry, now))}</span>
      </p>

      {v.observation ? (
        <>
          <div className="cam-table">
            <table className="table stack-table">
              <caption className="sr-only">Lanes of {v.display_name}</caption>
              <thead>
                <tr>
                  <th scope="col">Lane (lane map id)</th>
                  <th scope="col">Approach</th>
                  <th scope="col" className="num">
                    Vehicles
                  </th>
                  <th scope="col" className="num">
                    Stopped
                  </th>
                  <th scope="col" className="num">
                    Queue
                  </th>
                </tr>
              </thead>
              <tbody>
                {v.observation.lanes.map((lane) => (
                  <tr key={lane.lane_id}>
                    <td className="stack-head">
                      <code>{laneLabel(lane)}</code>
                      {lane.description && <div className="cam-desc">{lane.description}</div>}
                    </td>
                    <td data-label="Approach">
                      <span>
                        {lane.approach === "TBD" ? "TBD" : approachName(armOf(lane.approach))}
                        {lane.direction !== "TBD" && <small> ({lane.direction})</small>}
                      </span>
                    </td>
                    <td className="num" data-label="Vehicles">
                      {lane.count}
                    </td>
                    <td className="num" data-label="Stopped">
                      {lane.stopped}
                    </td>
                    <td className="num" data-label="Queue">
                      <span>
                        <span className="nowrap">{lane.queue_m.toFixed(1)} m</span>
                        {(v.queue_is_estimate || lane.queue_method !== "homography") && (
                          <span className="cam-est"> {ESTIMATE}</span>
                        )}
                      </span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <div className="mini-title">Class mix (whole picture)</div>
          <ul className="cam-mix">
            {classMix(v.observation.counts_by_class).map((c) => (
              <li key={c.cls} className={c.detectable ? "" : "nd"}>
                {c.label}:{" "}
                {c.detectable ? (
                  <strong>{c.text}</strong>
                ) : (
                  <span title={NOT_DETECTABLE_HINT}>
                    {c.text}{" "}
                    <abbr title={NOT_DETECTABLE_HINT} aria-label={NOT_DETECTABLE_HINT}>
                      ⓘ
                    </abbr>
                  </span>
                )}
              </li>
            ))}
          </ul>

          <CameraQueueChart lanes={v.lanes} history={history} estimate={v.queue_is_estimate} />
        </>
      ) : (
        <Empty>No observation from this camera yet.</Empty>
      )}

      <p className="sub cam-foot">
        Observability only: never used for signal control.
        {v.queue_is_estimate && " ≈ estimate: stopped vehicles × 7.5 m, no homography yet."}
      </p>
    </div>
  );
}
