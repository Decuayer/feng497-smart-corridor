"use client";

import { type ReactNode, useEffect, useState } from "react";
import { Card, Empty } from "@/components/Card";
import { SimBadge } from "@/components/NetworkTiles";
import { apiFetch } from "@/lib/auth";
import {
  duration,
  type EdgeBenchmark,
  ms,
  NOT_MEASURED,
  type Performance,
  summaryText,
} from "@/lib/performance";
import { fmt, isLive } from "@/lib/simMetrics";
import type { CameraStream, TrafficStream } from "@/lib/streams";

const POLL_MS = 2000;

/** Only measured values: timed in the bridge or backend, or counted by the broker. */
export function SystemTab({ traffic, cams }: { traffic: TrafficStream; cams: CameraStream }) {
  const { sim, runtime, connected } = traffic;
  const [perf, setPerf] = useState<Performance | null>(null);
  const [bench, setBench] = useState<EdgeBenchmark | null>(null);
  useEffect(() => {
    let live = true;
    const load = () =>
      apiFetch("/system/performance")
        .then((r) => (r.ok ? r.json() : null))
        .then((p) => live && setPerf(p))
        .catch(() => live && setPerf(null));
    load();
    const id = setInterval(load, POLL_MS);
    return () => {
      live = false;
      clearInterval(id);
    };
  }, []);
  useEffect(() => {
    fetch("/edge_benchmark.json")
      .then((r) => (r.ok ? r.json() : null))
      .then(setBench)
      .catch(() => setBench(null));
  }, []);

  const p = isLive(sim, cams.now) ? sim.performance : null;
  const broker = perf?.mqtt.broker;
  const perSec = (k: string) =>
    broker?.[k] === undefined ? NOT_MEASURED : `${fmt(broker[k] / 60)} per s (1-min mean)`;
  const realCameras = cams.cameras.filter(
    (c) =>
      c.view.provenance?.source === "live_izum" &&
      !c.view.stale &&
      c.view.observation?.timing.inference_ms != null,
  );

  return (
    <>
      <div className="grid g-2 g-top">
        <Card
          title="Simulation and control"
          sub="Timed inside the AI bridge, mean of the last 10 s."
          right={<SimBadge sim={sim} now={cams.now} />}
        >
          <Rows
            rows={[
              ["SUMO step time", ms(p?.sim_step_ms), "wall time to simulate one second"],
              [
                "Real-time factor",
                p ? `×${p.real_time_factor.toFixed(1)}` : NOT_MEASURED,
                `simulated seconds per real second${runtime ? `; requested ×${runtime.speed}` : ""}`,
              ],
              [
                "Controller decision",
                ms(p?.decision_ms),
                p ? `one decision for all ${p.decision_lights} lights` : "all lights together",
              ],
              [
                "Decision per light",
                p?.decision_lights ? ms(p.decision_ms / p.decision_lights) : NOT_MEASURED,
                "the value above divided by the lights",
              ],
              ["Live metrics", ms(p?.metrics_ms), "cost of computing this dashboard's numbers"],
              [
                "Shadow baseline",
                p && sim?.shadow ? ms(sim.shadow.sim_step_ms) : "off",
                "extra wall time per simulated second while it runs",
              ],
            ]}
          />
        </Card>
        <Card
          title="Command path"
          sub="From the AI to the controller and back, last 60 s. The controller is the simulated ESP32 of the testbench."
        >
          {perf ? (
            <Rows
              rows={[
                [
                  "AI bridge → backend",
                  summaryText(perf.commands.bridge_to_backend),
                  "two clocks: valid when both run on one machine, as in the demo",
                ],
                [
                  "Backend → controller → backend",
                  summaryText(perf.commands.backend_to_controller_ack),
                  "until the controller reports the command; includes its reporting interval",
                ],
              ]}
            />
          ) : (
            <Empty>The backend does not answer.</Empty>
          )}
          <p className="sub">
            The fail-safe time of the real relay board is not shown here: pending, Tolga (hardware).
          </p>
        </Card>
        <Card title="Backend and WebSocket" sub="Measured in the backend process, last 60 s.">
          {perf ? (
            <Rows
              rows={[
                ["Uptime", duration(perf.backend.uptime_s), "since the backend started"],
                [
                  "Processing one message",
                  summaryText(perf.backend.message_handling),
                  "parse, check, store and send on",
                ],
                [
                  "WebSocket fan-out",
                  summaryText(perf.backend.ws_fanout),
                  `one event to all ${perf.backend.ws_clients} connected clients`,
                ],
                [
                  "Rejected messages",
                  String(perf.backend.messages_rejected),
                  "failed the contract or safety checks, since the start",
                ],
                ["Errors", String(perf.backend.errors), "unexpected errors, since the start"],
              ]}
            />
          ) : (
            <Empty>The backend does not answer.</Empty>
          )}
        </Card>
        <Card
          title="MQTT broker"
          sub="The broker's own $SYS counters, and topics seen by the backend."
        >
          <Rows
            rows={[
              ["Messages received", perSec("received_per_min"), "by the broker"],
              ["Messages sent", perSec("sent_per_min"), "to all subscribers"],
              [
                "Dropped messages",
                broker?.dropped_total === undefined ? NOT_MEASURED : fmt(broker.dropped_total),
                "since the broker started",
              ],
              [
                "Connected clients",
                broker?.clients === undefined ? NOT_MEASURED : fmt(broker.clients),
                "services and devices",
              ],
            ]}
          />
          {perf && Object.keys(perf.mqtt.topics_per_s).length > 0 && (
            <>
              <div className="mini-title">Messages per second by topic type</div>
              <Rows
                rows={Object.entries(perf.mqtt.topics_per_s)
                  .sort((a, b) => b[1] - a[1])
                  .map(([k, v]) => [<code key={k}>{k}</code>, `${v.toFixed(1)} per s`, ""])}
              />
            </>
          )}
        </Card>
        <Card
          title="CPU and memory"
          sub="Each service measures itself. 100 % = one processor core."
        >
          <div className="cam-table">
            <table className="table">
              <thead>
                <tr>
                  <th scope="col">Service</th>
                  <th scope="col" className="num">
                    CPU
                  </th>
                  <th scope="col" className="num">
                    Memory
                  </th>
                </tr>
              </thead>
              <tbody>
                <Use name="AI bridge with SUMO" cpu={p?.cpu_pct} mb={p?.memory_mb} />
                <Use name="Backend" cpu={perf?.backend.cpu_pct} mb={perf?.backend.memory_mb} />
                <Use
                  name="MQTT broker"
                  mb={broker?.heap_bytes === undefined ? null : broker.heap_bytes / 1e6}
                />
              </tbody>
            </table>
          </div>
          <p className="sub">
            Memory is the current use on Linux and the peak on macOS; the broker reports its heap
            and no CPU. The shadow baseline is a process of its own and not in these numbers.
          </p>
        </Card>
        <Card
          title="Edge inference (camera analysis)"
          sub="Never the simulated detectors: those have no camera and no inference."
        >
          {realCameras.length > 0 ? (
            <>
              <p>
                <span className="badge badge-live">IZUM camera (live)</span>
              </p>
              <Rows
                rows={realCameras.map((c) => [
                  c.view.display_name,
                  ms(c.view.observation?.timing.inference_ms),
                  "latest picture, measured on the edge computer",
                ])}
              />
            </>
          ) : (
            <p>
              <span className="badge badge-rec">benchmark</span> No real camera is being analysed
              now.
            </p>
          )}
          {bench && (
            <>
              <div className="mini-title">
                Benchmark of {bench.date}, {bench.device}
              </div>
              <Rows
                rows={bench.runtimes.map((r) => [
                  r.runtime.replaceAll("_", " "),
                  r.p95_ms === undefined
                    ? `pending: ${r.pending}`
                    : `${ms(r.p50_ms)} median, ${ms(r.p95_ms)} p95`,
                  r.p95_ms === undefined ? "" : "one picture, all steps",
                ])}
              />
              <p className="sub">
                Target: under {bench.target_ms} ms per picture. Met on the development computer; the
                edge device (Jetson) is not measured yet. Source: {bench.source}.
              </p>
            </>
          )}
        </Card>
      </div>
      <p className="sub">
        {connected ? "" : "The WebSocket is disconnected: live values stop. "}
        How to read this: median is the typical value, p95 is exceeded by one measurement in twenty.
        “{NOT_MEASURED}” is shown instead of any estimate.
      </p>
    </>
  );
}

function Use({ name, cpu, mb }: { name: string; cpu?: number | null; mb?: number | null }) {
  return (
    <tr>
      <th scope="row">{name}</th>
      <td className="num">{cpu == null ? NOT_MEASURED : `${cpu.toFixed(0)} %`}</td>
      <td className="num">{mb == null ? NOT_MEASURED : `${fmt(mb)} MB`}</td>
    </tr>
  );
}

function Rows({ rows }: { rows: [ReactNode, string, string][] }) {
  return (
    <div className="cam-table">
      <table className="table">
        <thead className="sr-only">
          <tr>
            <th scope="col">Measure</th>
            <th scope="col">Value</th>
          </tr>
        </thead>
        <tbody>
          {rows.map(([label, value, note], i) => (
            <tr key={i}>
              <th scope="row">
                {label}
                {note && <div className="sub">{note}</div>}
              </th>
              <td className="num">{value}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
