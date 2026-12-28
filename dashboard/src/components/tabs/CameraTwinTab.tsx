"use client";

import { useEffect, useState } from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { Card } from "@/components/Card";
import { DEMAND_LABEL, type AiRuntime } from "@/lib/aiControl";
import { flowBinText, flowRows, provenanceLabel } from "@/lib/cameras";
import {
  accuracyText,
  cameraSession,
  comparisonRows,
  comparisonText,
  minuteRows,
  type CameraTwin,
  type CameraTwinSession,
} from "@/lib/cameraTwin";
import { axisProps, gridProps, legendStyle, tooltipStyle } from "@/lib/chartStyle";
import type { CameraStream } from "@/lib/streams";

// From shared/contracts/registry/lane_map.json (DRAFT): camera lanes of the Tekel view and the
// streets of the simulation whose demand they may set (ADR 0008).
const LANE_TO_STREET: Record<string, string> = {
  north_east_1: "Talatpaşa Bulvarı, kerb lane",
  north_east_2: "Talatpaşa Bulvarı, second lane",
  north_east_2_1: "Ziya Gökalp Bulvarı link",
};

const COUNTED = "#f58518";
const TWIN = "#4c78a8";
const WITHOUT = "#9a9a9a";
// Not the colours above: there they mean "counted" and "simulation".
const STREET_COLORS = ["#54a24b", "#b279a2"];

/** Counted minutes of the recording, one line per street. */
function MinuteChart({
  s,
  value,
  unit,
}: {
  s: CameraTwinSession;
  value: "vehicles" | "queue_m";
  unit: string;
}) {
  const streets = Object.values(s.edges).map((e) => e.street);
  return (
    <ResponsiveContainer width="100%" height={220}>
      <LineChart data={minuteRows(s, value)} margin={{ top: 8, right: 16, bottom: 0, left: 0 }}>
        <CartesianGrid {...gridProps} />
        <XAxis dataKey="time" {...axisProps} />
        <YAxis {...axisProps} unit={unit} width={56} allowDecimals={false} />
        <Tooltip {...tooltipStyle} />
        <Legend {...legendStyle} />
        {streets.map((x, i) => (
          <Line
            key={x}
            name={x}
            dataKey={x}
            unit={unit}
            stroke={STREET_COLORS[i % STREET_COLORS.length]}
            strokeWidth={2}
            isAnimationActive={false}
          />
        ))}
      </LineChart>
    </ResponsiveContainer>
  );
}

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
  const [data, setData] = useState<CameraTwin | null>(null);
  useEffect(() => {
    fetch("/data/camera_twin.json")
      .then((x) => (x.ok ? x.json() : null))
      .then(setData)
      .catch(() => setData(null));
  }, []);
  const rec = cameraSession(data, runtime?.scenario);
  const when = rec ? rec.start_local.slice(0, 16).replace("T", " ") : "";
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
          <li>
            Counts → the streets below in the simulation; streets without a camera keep the IZUM
            profile
          </li>
          <li>Camera offline → the twin falls back to the IZUM profile and logs it</li>
        </ol>
      </Card>
      {rec && (
        <>
          <Card
            title="Real street against simulation"
            sub={`Recorded on ${when}, Tekel camera at Alsancak. The simulation (seeds ${rec.seeds.join(", ")}) used these counts as demand${rec.scenario === runtime?.scenario ? " and is running now" : "; it is not running now"}.`}
          >
            <ResponsiveContainer width="100%" height={240}>
              <BarChart
                data={comparisonRows(rec)}
                margin={{ top: 8, right: 16, bottom: 0, left: 0 }}
              >
                <CartesianGrid {...gridProps} vertical={false} />
                <XAxis dataKey="street" {...axisProps} />
                <YAxis {...axisProps} width={56} />
                <Tooltip {...tooltipStyle} cursor={{ fill: "var(--grid)" }} />
                <Legend {...legendStyle} />
                <Bar
                  name="Counted by the camera (RECORDED)"
                  dataKey="counted"
                  unit=" veh/h"
                  fill={COUNTED}
                  isAnimationActive={false}
                />
                <Bar
                  name="Simulation with the counts"
                  dataKey="twin"
                  unit=" veh/h"
                  fill={TWIN}
                  isAnimationActive={false}
                />
                <Bar
                  name="Simulation plan without the camera"
                  dataKey="without"
                  unit=" veh/h"
                  fill={WITHOUT}
                  isAnimationActive={false}
                />
              </BarChart>
            </ResponsiveContainer>
            <ul className="plain">
              {Object.entries(rec.edges).map(([e, v]) => (
                <li key={e}>{comparisonText(v)}</li>
              ))}
            </ul>
            <p className="sub">
              Quality test (GEH below 5 in 5-minute steps): passed in{" "}
              {Math.round(rec.geh_share_below_5 * 100)} % of the steps, target 85 %:{" "}
              {rec.geh_target_met ? "met" : "not met"}. Source: simulation/scenarios/izmir_twin_v2/
              {rec.scenario}/calibration.json.
            </p>
          </Card>
          {rec.minutes.length > 1 && (
            <Card
              title={`What the camera counted, minute by minute (RECORDED ${when})`}
              sub="Automatic counts, numbers only. Minutes that were not watched completely are left out."
            >
              <h4>Vehicles per minute</h4>
              <MinuteChart s={rec} value="vehicles" unit="" />
              <h4>Mean queue of the longest lane</h4>
              <MinuteChart s={rec} value="queue_m" unit=" m" />
            </Card>
          )}
        </>
      )}
      <Card
        title="How good is the automatic count?"
        sub="Compared with a hand count of the same saved pictures. Read every camera number on this page with this in mind."
      >
        <p>{accuracyText(data?.accuracy ?? null)}</p>
      </Card>
      {withFlow.length > 0 && (
        <Card
          title="Counts arriving now, lane by lane"
          sub="Numbers only: no image leaves the edge."
        >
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
                      <th scope="col">Street in the simulation</th>
                    </tr>
                  </thead>
                  <tbody>
                    {f?.rows.map((r) => (
                      <tr key={r.laneId}>
                        <td>{r.label}</td>
                        <td>{r.inbound}</td>
                        <td>{r.flowText}</td>
                        <td>{LANE_TO_STREET[r.label] ?? "not mapped"}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            );
          })}
        </Card>
      )}
    </>
  );
}
