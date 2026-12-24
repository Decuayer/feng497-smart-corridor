"use client";

import { useState } from "react";
import { ApproachCharts } from "@/components/ApproachCharts";
import { BacklogChart } from "@/components/BacklogChart";
import { BprCurve, RouteBalance } from "@/components/BprPanel";
import { Card, Empty } from "@/components/Card";
import { LiveVsSimPanel } from "@/components/LiveVsSimPanel";
import { MfdChart } from "@/components/MfdChart";
import { NetworkTiles, SimBadge } from "@/components/NetworkTiles";
import { QueueTimeline } from "@/components/QueueTimeline";
import { useTwinMap } from "@/components/tabs/LiveTab";
import { TwinMapCard } from "@/components/TwinMapCard";
import { prettyId } from "@/lib/locations";
import {
  ALERT_TEXT,
  CAUSE_TEXT,
  clock,
  fmt,
  LOS_LIMITS,
  LOS_TEXT,
  LOS_TONE,
  type Los,
  networkState,
  type SimState,
} from "@/lib/simMetrics";
import type { CameraStream, TrafficStream } from "@/lib/streams";
import { translate } from "@/lib/tr/translate";

/** The camera junction of the study (Tekel), for the camera-vs-twin panel. */
const TEKEL_LIGHT = "alsancak_station";
const TEKEL_CAMERA = "tekel-meydani"; // the only camera with a verified lane map
const MIX_LABEL: Record<string, string> = {
  car: "Cars",
  motorcycle: "Motorcycles",
  light_commercial: "Light commercial",
  truck: "Trucks",
  bus: "Buses",
  emergency: "Emergency",
};

export function LosChip({ los }: { los: Los | null }) {
  return los ? (
    <span className={`los-chip los-${LOS_TONE[los]}`} title={LOS_TEXT[los]}>
      {los}
    </span>
  ) : (
    <span className="sub">no traffic</span>
  );
}

/** Congestion of the running twin; the only camera data is the labelled Tekel comparison. */
export function AnalyticsTab({ traffic, cams }: { traffic: TrafficStream; cams: CameraStream }) {
  const { sim, trail, views, history, lights, emergencies, signals } = traffic;
  const twin = useTwinMap();
  const [selected, setSelected] = useState<string | null>(null);
  const ids = views.map((v) => v.intersection_id);
  const light = selected ?? ids[0] ?? null;
  const view = views.find((v) => v.intersection_id === light);
  const tekel = cams.cameras.find((c) => c.view.camera_id === TEKEL_CAMERA);

  return (
    <>
      <NetworkTiles sim={sim} now={cams.now} emergencies={emergencies} />
      {sim && (
        <>
          <Card title="Alerts" right={<SimBadge sim={sim} now={cams.now} />}>
            <Alerts sim={sim} />
          </Card>

          <div className="grid g-2 g-top">
            <Card
              title="Is the network overloaded? (MFD)"
              sub="Macroscopic fundamental diagram: how much traffic the network moves for the number of vehicles in it. Simulation (live)."
            >
              <MfdChart trail={trail} critical={sim.network.critical_vehicles} />
              <p className="sub">
                How to read this: moving right, more vehicles should move more traffic. Right of the
                critical line the streets block each other and the curve falls. What this means now:{" "}
                <strong>
                  {networkState(sim.network.vehicles, sim.network.critical_vehicles).text}
                </strong>
                .
              </p>
            </Card>
            <Card
              title="Speed heat map"
              sub="Speed of every main street in % of its limit, now. Simulation (live)."
            >
              <TwinMapCard
                start="speed"
                views={views}
                lights={lights}
                emergencies={emergencies}
                onSelect={setSelected}
                sim={sim}
                twin={twin}
                signals={signals}
              />
              <p className="sub map-note">{twin?.attribution}</p>
            </Card>
          </div>

          <div className="grid g-2 g-top">
            <Card
              title="Worst bottlenecks now"
              sub="Approaches with the longest queues and the reason the simulation shows."
            >
              <Bottlenecks sim={sim} />
            </Card>
            <Card
              title="Travel times on the named routes"
              sub="From the speeds on their streets in the last minute. Simulation (live)."
            >
              <Routes sim={sim} />
            </Card>
          </div>

          <Card
            title="Level of service at the six pilots"
            sub="Average waiting per vehicle caused by the light (control delay), last 5 simulated min."
          >
            <LosTable sim={sim} />
          </Card>

          <div className="grid g-2 g-top">
            <Card
              title="Waiting to enter the model"
              sub="Vehicles whose first street is full. A growing line means demand is above capacity."
            >
              <BacklogChart trail={trail} />
            </Card>
            <Card title="Vehicle mix" sub="All vehicles in the simulation now.">
              <Mix sim={sim} />
            </Card>
          </div>
        </>
      )}

      <Card
        title="Total queue over time"
        sub="Simulated detectors, last 2 minutes, one line per intersection. The dashed line is the average of the pilots."
      >
        <QueueTimeline history={history} ids={ids} selected={light} />
      </Card>
      <div className="grid g-2 g-top">
        <Card
          title={light ? `Approaches: ${prettyId(light)}` : "Approaches"}
          sub="Simulated detector queues in metres."
          right={
            <select
              aria-label="Intersection"
              value={light ?? ""}
              onChange={(e) => setSelected(e.target.value)}
            >
              {ids.map((id) => (
                <option key={id} value={id}>
                  {prettyId(id)}
                </option>
              ))}
            </select>
          }
        >
          <ApproachCharts view={view} />
        </Card>
        <Card
          title="Tekel: IZUM camera next to the twin"
          sub="Camera counts (left; the column says whether they are real or synthetic) and simulated queues (right) on the same lanes. Two sources, never merged; the camera never controls a signal."
        >
          <LiveVsSimPanel
            intersectionId={TEKEL_LIGHT}
            camera={tekel}
            sim={views.find((v) => v.intersection_id === TEKEL_LIGHT)}
            now={cams.now}
          />
        </Card>
      </div>

      <details className="card methods">
        <summary>Methods: definitions, BPR formula and the routing service</summary>
        <dl className="glossary">
          <dt>Level of service (LOS)</dt>
          <dd>
            Grade after HCM 6 from the control delay per vehicle:{" "}
            {LOS_LIMITS.map(([l, max], i) =>
              translate(
                max === Infinity ? `${l} over ${LOS_LIMITS[i - 1][1]} s` : `${l} up to ${max} s`,
              ),
            ).join(", ")}
            .
          </dd>
          <dt>Total delay</dt>
          <dd>
            Time all vehicles lost against free driving, plus the time spent waiting to enter the
            model, in vehicle-hours.
          </dd>
          <dt>Spillback</dt>
          <dd>A light shows green and vehicles wait, but the street behind it is full.</dd>
          <dt>Critical accumulation</dt>
          <dd>
            Number of vehicles at which this twin moves the most traffic, from its measured MFD.
          </dd>
        </dl>
        <div className="grid g-2">
          <Card
            title="BPR delay curve (formula, not live data)"
            sub="Textbook relation between load and travel time, used by the routing service."
          >
            <BprCurve />
          </Card>
          <Card
            title="Route balancing (demo road network, not the twin)"
            sub="Calls the routing API on its small example network."
          >
            <RouteBalance />
          </Card>
        </div>
      </details>
    </>
  );
}

function Alerts({ sim }: { sim: SimState }) {
  if (!sim.alerts.length) return <p className="t-green">No alerts: no spillback, no incident.</p>;
  return (
    <ul className="alerts">
      {sim.alerts.map((a, i) => (
        <li key={`${a.kind}-${a.light_id ?? i}`}>
          <span
            className={`status ${a.kind === "spillback" ? "status-partial" : "status-not_met"}`}
          >
            {ALERT_TEXT[a.kind]}
          </span>{" "}
          {a.light_id && <strong>{prettyId(a.light_id)}: </strong>}
          {a.message}
        </li>
      ))}
    </ul>
  );
}

function Bottlenecks({ sim }: { sim: SimState }) {
  if (!sim.bottlenecks.length)
    return <Empty>No approach has a lasting queue of 5 vehicles or more.</Empty>;
  return (
    <div className="cam-table">
      <table className="table">
        <thead>
          <tr>
            <th scope="col">Approach</th>
            <th scope="col" className="num">
              Waiting (veh)
            </th>
            <th scope="col">Why</th>
          </tr>
        </thead>
        <tbody>
          {sim.bottlenecks.map((b) => (
            <tr key={`${b.light_id}-${b.street}-${b.queue_veh}`}>
              <th scope="row">
                {b.street} <div className="sub">at {prettyId(b.light_id)}</div>
              </th>
              <td className="num">{b.queue_veh}</td>
              <td>{CAUSE_TEXT[b.cause]}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <p className="sub">
        How to read this: spillback is solved behind the light (the next junction), oversaturation
        and starvation at the light itself.
      </p>
    </div>
  );
}

function Routes({ sim }: { sim: SimState }) {
  return (
    <div className="cam-table">
      <table className="table">
        <thead>
          <tr>
            <th scope="col">Route</th>
            <th scope="col" className="num">
              Now (min:s)
            </th>
            <th scope="col" className="num">
              Empty street (min:s)
            </th>
            <th scope="col" className="num">
              Ratio
            </th>
          </tr>
        </thead>
        <tbody>
          {sim.routes.map((r) => (
            <tr key={r.id}>
              <th scope="row">{r.label}</th>
              <td className="num">{r.travel_time_s === null ? "–" : clock(r.travel_time_s)}</td>
              <td className="num">{clock(r.free_flow_s)}</td>
              <td className="num">
                {r.travel_time_s === null
                  ? "–"
                  : `×${(r.travel_time_s / r.free_flow_s).toFixed(1)}`}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      <p className="sub">
        How to read this: ×3 means the trip takes three times as long as at the speed limit without
        any stop. Waiting at the lights is included through the low speeds.
      </p>
    </div>
  );
}

function LosTable({ sim }: { sim: SimState }) {
  const byLight = new Map<string, SimState["approaches"]>();
  for (const a of sim.approaches)
    byLight.set(a.intersection_id, [...(byLight.get(a.intersection_id) ?? []), a]);
  return (
    <div className="cam-table">
      <table className="table">
        <thead>
          <tr>
            <th scope="col">Intersection</th>
            <th scope="col">LOS</th>
            <th scope="col" className="num">
              Delay (s/veh)
            </th>
            <th scope="col">Approaches (LOS, delay, vehicles waiting)</th>
          </tr>
        </thead>
        <tbody>
          {[...byLight].map(([id, rows]) => {
            const l = sim.lights.find((x) => x.id === id);
            return (
              <tr key={id}>
                <th scope="row">{prettyId(id)}</th>
                <td>
                  <LosChip los={(l?.los ?? null) as Los | null} />
                </td>
                <td className="num">{l?.delay_s == null ? "–" : fmt(l.delay_s)}</td>
                <td>
                  <ul className="approach-list">
                    {rows.map((a) => (
                      <li key={a.link_id}>
                        <LosChip los={a.los as Los | null} /> {a.street}
                        {a.delay_s != null && `, ${fmt(a.delay_s)} s`}, {a.queue_veh} waiting
                      </li>
                    ))}
                  </ul>
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
      <p className="sub">
        How to read this: A to C is fine, D and E mean long waits, F means more traffic arrives than
        the light can serve.
      </p>
    </div>
  );
}

function Mix({ sim }: { sim: SimState }) {
  const rows = Object.entries(sim.vehicle_mix).sort((a, b) => b[1] - a[1]);
  const total = rows.reduce((s, [, n]) => s + n, 0) || 1;
  return (
    <>
      <table className="table">
        <thead>
          <tr>
            <th scope="col">Type</th>
            <th scope="col" className="num">
              Vehicles
            </th>
            <th scope="col">Share</th>
          </tr>
        </thead>
        <tbody>
          {rows.map(([k, n]) => (
            <tr key={k}>
              <th scope="row">{MIX_LABEL[k] ?? k}</th>
              <td className="num">{fmt(n)}</td>
              <td>
                <span className="share">
                  <span className="row-bar">
                    <span
                      style={{ width: `${(100 * n) / total}%`, background: "var(--series-1)" }}
                    />
                  </span>
                  {((100 * n) / total).toFixed(0)} %
                </span>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      <p className="sub">
        Source: the simulated demand (shares set in the scenario), not a camera count.
      </p>
    </>
  );
}
