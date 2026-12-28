"use client";

import { approachName } from "@/lib/approaches";
import {
  ageSeconds,
  armOf,
  cameraStatus,
  classMix,
  countText,
  flowBinText,
  flowRows,
  formatAge,
  formatClock,
  isCurrent,
  laneLabel,
  lastKnownText,
  NOT_DETECTABLE_HINT,
  NOT_ESTIMATED_HINT,
  provenanceLabel,
  recordedText,
  queueText,
  ESTIMATE,
  type CameraEntry,
} from "@/lib/cameras";
import { hasRoi, refreshText } from "@/lib/fleet";
import { prettyId } from "@/lib/locations";
import type { CameraHistory } from "@/lib/cameras";
import type { CameraListStatus } from "@/lib/useCameraStream";
import { useEffect } from "react";
import { CameraQueueChart } from "./CameraQueueChart";
import { Empty } from "./Card";

export function ProvenanceBadge({ entry }: { entry: CameraEntry | undefined }) {
  const label = provenanceLabel(entry?.view.provenance);
  const kind = {
    "LIVE · IZUM camera": "live",
    "RECORDED · IZUM camera": "rec",
    SYNTHETIC: "synth",
    "NO DATA YET": "none",
  }[label];
  const at = recordedText(entry?.view.observation?.recorded_at);
  return (
    <span className={`prov prov-${kind}`}>
      {label}
      {at ? ` · ${at}` : ""}
    </span>
  );
}

/** Up to this many cameras the card has its own picker; a fleet is picked in the table. */
const PICKER_MAX = 6;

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
      {cameras.length > 1 && cameras.length <= PICKER_MAX && (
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
  const current = isCurrent(entry, now);
  const lastKnown = lastKnownText(entry, now);
  const laneKey = v.lanes.map((l) => l.lane_id).join(",");
  useEffect(() => {
    if (laneKey) loadHistory(v.camera_id, laneKey.split(","));
  }, [v.camera_id, laneKey, loadHistory]);
  const link = v.intersection;
  const roi = hasRoi(v);
  const queueHead = v.queue_is_estimate ? `Queue (${ESTIMATE})` : "Queue";
  return (
    <div className="cam">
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

      {/* Only current numbers are shown as current: fps and availability need a live camera. */}
      <p className="cam-status" role="status">
        <span className={`dot tone-dot-${st.tone}`} aria-hidden />
        <strong>{st.text}</strong>
        <span className="cam-sep">
          {current && v.fps !== null ? `${v.fps.toFixed(1)} fps` : "— fps"}
        </span>
        {current && v.availability !== null && (
          <span className="cam-sep">availability {(v.availability * 100).toFixed(0)} %</span>
        )}
        <span className="cam-sep">last seen {formatAge(ageSeconds(entry, now))}</span>
        <span className="cam-sep">{refreshText(v)}</span>
      </p>

      {v.observation ? (
        <div className={current ? "" : "cam-old"}>
          {lastKnown && (
            <p className="cam-lastknown">
              {lastKnown}. Not current: the camera is {st.state}.
            </p>
          )}
          {!roi && (
            <p className="cam-noroi">
              No lanes drawn for this camera yet (no ROI): whole-picture counts only.
              {" Stopped vehicles: "}
              <strong title={v.observation.stopped == null ? NOT_ESTIMATED_HINT : undefined}>
                {countText(v.observation.stopped)}
              </strong>
              .
            </p>
          )}
          {roi && (
            <div className="cam-table">
              <table className="table stack-table">
                <caption className="sr-only">
                  {lastKnown ? `${lastKnown}: ` : "Current values: "}lanes of {v.display_name}
                </caption>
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
                      {v.queue_is_estimate && <span className="nowrap"> ({ESTIMATE})</span>}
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
                        <span title={lane.stopped === null ? NOT_ESTIMATED_HINT : undefined}>
                          {countText(lane.stopped)}
                        </span>
                      </td>
                      <td className="num" data-label={queueHead}>
                        <span
                          className="nowrap"
                          title={lane.queue_m === null ? NOT_ESTIMATED_HINT : undefined}
                        >
                          {queueText(lane.queue_m, false)}
                          {/* Only a lane whose method differs from the header gets a mark. */}
                          {lane.queue_m !== null &&
                            !v.queue_is_estimate &&
                            lane.queue_method !== "homography" &&
                            " ≈"}
                        </span>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}

          <FlowTable view={v} />

          <div className="mini-title">
            Class mix (whole picture){lastKnown ? " · last known" : ""}
          </div>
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

          {roi && (
            <CameraQueueChart
              lanes={v.lanes}
              history={history}
              title={
                lastKnown
                  ? `Queue per lane, last known values up to ${formatClock(v.observation.ts)} (m)`
                  : "Queue per lane, last 10 minutes (m)"
              }
              muted={!current}
            />
          )}
        </div>
      ) : (
        <Empty>No observation from this camera yet.</Empty>
      )}

      <p className="sub cam-foot">
        Observability only: never used for signal control.
        {v.queue_is_estimate && ` ${ESTIMATE}: stopped vehicles × 7.5 m, no homography yet.`}
      </p>
    </div>
  );
}

/** Vehicles that passed each lane's count line in the latest completed bin (tracking cameras). */
function FlowTable({ view }: { view: Parameters<typeof flowRows>[0] }) {
  const flow = flowRows(view);
  if (!flow) return null;
  return (
    <div className="cam-table">
      <div className="mini-title">Vehicles that passed · {flowBinText(flow.bin)}</div>
      <table className="table stack-table">
        <caption className="sr-only">
          Flow counts of {view.display_name}: {flowBinText(flow.bin)}
        </caption>
        <thead>
          <tr>
            <th scope="col">Lane</th>
            <th scope="col" className="num">
              Passed
            </th>
            <th scope="col" className="num">
              Flow
            </th>
            <th scope="col">Classes</th>
          </tr>
        </thead>
        <tbody>
          {flow.rows.map((r) => (
            <tr key={r.laneId}>
              <td className="stack-head">
                <code>{r.label}</code>
                {r.outbound > 0 && (
                  <div className="cam-desc">{r.outbound} counted against the direction</div>
                )}
              </td>
              <td className="num" data-label="Passed">
                {r.inbound}
              </td>
              <td
                className="num"
                data-label="Flow"
                title={r.flowText === "—" ? "less than half of the bin observed" : undefined}
              >
                {r.flowText}
              </td>
              <td data-label="Classes">{r.classes}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
