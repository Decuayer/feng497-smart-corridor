"use client";

import { useEffect, useState } from "react";
import {
  CONTROLLERS,
  type AiRuntime,
  type ControlCommand,
  DEMAND,
  EV_ROUTES,
  loadCameraScenarios,
  runtimeLine,
  SCENARIOS,
  sendControl,
} from "@/lib/aiControl";
import { useSession } from "@/lib/auth";
import { activePreclears } from "@/lib/greenwave";
import { prettyId } from "@/lib/locations";
import { clock, type SimState } from "@/lib/simMetrics";
import { incidentStreets, laneName, type TwinMap } from "@/lib/twinMap";
import type { Emergency, LogEvent } from "@/lib/types";
import { translate } from "@/lib/tr/translate";

const SPEEDS = [1, 2, 4, 8];
const DURATIONS = [300, 600, 900, 1800, 3600];

/**
 * Runtime control of the AI SIMULATION (ADR 0009, 0011): strategy, scenario, demand, incident,
 * speed, an emergency vehicle, the shadow baseline, reset. Operators and admins only; the backend
 * audits every command. Every signal still passes the safety layer.
 */
export function ControlBar({
  runtime,
  sim,
  events,
  emergencies,
  twin,
  link,
  onLink,
}: {
  runtime: AiRuntime | null;
  sim: SimState | null;
  events: LogEvent[];
  emergencies: Emergency[];
  twin: TwinMap | null;
  /** street section chosen for an incident (also by a click on the map) */
  link: string;
  onLink: (id: string) => void;
}) {
  const [busy, setBusy] = useState(false);
  const [note, setNote] = useState<{ ok: boolean; text: string } | null>(null);
  const [now, setNow] = useState(() => Date.now());
  const [draft, setDraft] = useState<number | null>(null); // demand while the slider moves
  const [lane, setLane] = useState<number | null>(null);
  const [duration, setDuration] = useState(900);
  const [route, setRoute] = useState(EV_ROUTES[0].id);
  const session = useSession();
  const mayControl = !!session && session.role !== "viewer";
  useEffect(() => {
    const id = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(id);
  }, []);
  const [sessions, setSessions] = useState<{ id: string; label: string }[]>([]);
  useEffect(() => {
    let live = true;
    loadCameraScenarios().then((s) => live && setSessions(s));
    return () => {
      live = false;
    };
  }, []);
  const scenarios = [...SCENARIOS, ...sessions];

  const send = async (cmd: ControlCommand, label: string) => {
    setBusy(true);
    const res = await sendControl(cmd);
    setBusy(false);
    setNote(res.ok ? { ok: true, text: `${label}: sent` } : { ok: false, text: res.error });
  };
  const last = runtime?.last_command;
  const preclears = activePreclears(events, now, runtime?.speed ?? 1);
  const off = busy || !mayControl || !runtime;

  const guard = runtime?.guard ?? false;
  const gate = runtime?.gate ?? false;
  const controller = runtime?.controller ?? "fixed_time";
  const demand = draft ?? runtime?.demand_pct ?? 100;
  const commitDemand = () => {
    if (draft === null) return;
    if (draft !== runtime?.demand_pct)
      void send({ command: "set_demand", demand_pct: draft }, `Demand ${draft} %`);
    setDraft(null);
  };

  const streets = incidentStreets(twin);
  const street = streets.find(([, rows]) => rows.some((l) => l.id === link));
  const section = street?.[1].find((l) => l.id === link);
  const blocked =
    section && (lane !== null && section.lanes.includes(lane) ? lane : section.lanes[0]);
  const incident = sim?.incident;

  return (
    <section className="card control-bar" aria-label="Simulation control">
      <div className="control-status" role="status" aria-live="polite">
        <span className={runtime ? "pill pill-ok" : "pill pill-bad"}>
          <span className="dot" /> {runtime ? "AI simulation" : "AI offline"}
        </span>
        <strong>{runtimeLine(runtime)}</strong>
        {runtime?.notice && <span className="notice">{runtime.notice}</span>}
        {last && (
          <span className={`ack ack-${last.result}`}>
            last command {last.command}: {last.result}
            {last.reason ? ` (${last.reason})` : ""}
          </span>
        )}
      </div>

      <div className="control-row">
        <fieldset disabled={off}>
          <legend>Strategy</legend>
          <div className="seg" role="group" aria-label="Controller">
            {CONTROLLERS.map((c) => (
              <button
                key={c.id}
                className={runtime?.controller === c.id ? "btn btn-on" : "btn btn-ghost"}
                aria-pressed={runtime?.controller === c.id}
                title={c.note}
                onClick={() =>
                  send(
                    { command: "set_controller", controller: c.id, guard, gate },
                    `Strategy ${c.label}`,
                  )
                }
              >
                {c.code && <small>{c.code} </small>}
                {c.label}
              </button>
            ))}
          </div>
          <div className="toggles">
            <label title="Holds back a green when the street behind the light is full">
              <input
                type="checkbox"
                checked={guard}
                onChange={(e) =>
                  send(
                    { command: "set_controller", controller, guard: e.target.checked, gate },
                    "Spillback guard",
                  )
                }
              />{" "}
              S4 spillback guard
            </label>
            <label title="Shortens the greens into the centre while it holds too many vehicles">
              <input
                type="checkbox"
                checked={gate}
                onChange={(e) =>
                  send(
                    { command: "set_controller", controller, guard, gate: e.target.checked },
                    "Perimeter gating",
                  )
                }
              />{" "}
              S5 perimeter gating
            </label>
            <label title="A second simulation with today's plans (B0), same demand and seed">
              <input
                type="checkbox"
                checked={runtime?.shadow ?? false}
                onChange={(e) =>
                  send({ command: "set_shadow", enabled: e.target.checked }, "Shadow baseline")
                }
              />{" "}
              Shadow baseline (compare with B0)
            </label>
          </div>
        </fieldset>
        <fieldset disabled={off}>
          <legend>Scenario</legend>
          <select
            aria-label="Scenario"
            value={runtime?.scenario ?? ""}
            onChange={(e) =>
              send({ command: "set_scenario", scenario: e.target.value }, "Scenario")
            }
          >
            {scenarios.map((s) => (
              <option key={s.id} value={s.id}>
                {s.label}
              </option>
            ))}
            {runtime && !scenarios.some((s) => s.id === runtime.scenario) && (
              <option value={runtime.scenario}>{runtime.scenario}</option>
            )}
          </select>
          <label className="slider">
            Demand: {demand} % of the scenario
            <input
              type="range"
              min={DEMAND.min}
              max={DEMAND.max}
              step={DEMAND.step}
              value={demand}
              aria-valuetext={`${demand} percent`}
              onChange={(e) => setDraft(Number(e.target.value))}
              onPointerUp={commitDemand}
              onKeyUp={commitDemand}
              onBlur={commitDemand}
            />
          </label>
        </fieldset>
        <fieldset disabled={off}>
          <legend>Speed</legend>
          <div className="seg" role="group" aria-label="Simulation speed">
            {SPEEDS.map((s) => (
              <button
                key={s}
                className={runtime?.speed === s ? "btn btn-on" : "btn btn-ghost"}
                aria-pressed={runtime?.speed === s}
                onClick={() => send({ command: "set_speed", speed: s }, `Speed ×${s}`)}
              >
                ×{s}
              </button>
            ))}
          </div>
          {sim && (
            <p className="sub">
              reached now: ×{sim.performance.real_time_factor.toFixed(1)} of real time
            </p>
          )}
        </fieldset>
        <fieldset disabled={off}>
          <legend>Incident (simulation)</legend>
          {incident ? (
            <div className="seg">
              <span>
                Lane {incident.lane + 1} of {incident.street} is blocked, clears in{" "}
                {clock(incident.remaining_s)} (simulated)
              </span>
              <button
                className="btn btn-ghost"
                onClick={() => send({ command: "clear_incident" }, "Clear incident")}
              >
                Clear now
              </button>
            </div>
          ) : (
            <div className="seg">
              <select
                aria-label="Street of the incident"
                value={street?.[0] ?? ""}
                onChange={(e) =>
                  onLink(streets.find(([n]) => n === e.target.value)?.[1][0].id ?? "")
                }
              >
                <option value="">Street (or click one on the map)</option>
                {streets.map(([name]) => (
                  <option key={name} value={name}>
                    {name}
                  </option>
                ))}
              </select>
              {street && section && (
                <>
                  <select
                    aria-label="Section of the street"
                    value={link}
                    onChange={(e) => onLink(e.target.value)}
                  >
                    {street[1].map((l, i) => (
                      <option key={l.id} value={l.id}>
                        section {i + 1} ({l.m} m, {l.lanes.length} lanes)
                      </option>
                    ))}
                  </select>
                  <select
                    aria-label="Lane"
                    value={blocked}
                    onChange={(e) => setLane(Number(e.target.value))}
                  >
                    {section.lanes.map((n) => (
                      <option key={n} value={n}>
                        {laneName(n, section.lanes)}
                      </option>
                    ))}
                  </select>
                </>
              )}
              <select
                aria-label="Duration of the incident"
                value={duration}
                onChange={(e) => setDuration(Number(e.target.value))}
              >
                {DURATIONS.map((d) => (
                  <option key={d} value={d}>
                    {d / 60} min
                  </option>
                ))}
              </select>
              <button
                className="btn btn-alert"
                disabled={off || blocked === undefined}
                onClick={() =>
                  send(
                    {
                      command: "inject_incident",
                      link_id: link,
                      lane: blocked!,
                      duration_s: duration,
                    },
                    "Incident",
                  )
                }
              >
                Block lane
              </button>
            </div>
          )}
        </fieldset>
        <fieldset disabled={off}>
          <legend>Emergency (simulation)</legend>
          <div className="seg">
            <select
              aria-label="Route of the emergency vehicle"
              value={route}
              onChange={(e) => setRoute(e.target.value)}
            >
              {EV_ROUTES.map((r) => (
                <option key={r.id} value={r.id}>
                  {r.label}
                </option>
              ))}
            </select>
            <button
              className="btn btn-alert"
              onClick={() =>
                send(
                  { command: "dispatch_emergency", vehicle_type: "ambulance", route_id: route },
                  "Ambulance",
                )
              }
            >
              Send ambulance
            </button>
            <button
              className="btn btn-alert"
              onClick={() =>
                send(
                  { command: "dispatch_emergency", vehicle_type: "fire_truck", route_id: route },
                  "Fire truck",
                )
              }
            >
              Send fire truck
            </button>
            <button
              className="btn btn-ghost"
              onClick={() => {
                if (window.confirm(translate("Restart the simulation from the start?")))
                  void send({ command: "reset" }, "Reset");
              }}
            >
              Reset
            </button>
          </div>
        </fieldset>
      </div>

      {!mayControl && (
        <p className="sub">Viewer account: the controls need an operator or admin login.</p>
      )}
      {note && (
        <p className={note.ok ? "sub" : "sub text-bad"} role={note.ok ? undefined : "alert"}>
          {note.text}
        </p>
      )}

      {(preclears.length > 0 || emergencies.length > 0) && (
        <div className="eta" aria-label="Green wave">
          <strong>Green wave:</strong>
          {preclears.length === 0 && <span> request verified, waiting for the first light</span>}
          <ol>
            {preclears.map((p) => (
              <li key={`${p.intersectionId}-${p.requestId}`}>
                {prettyId(p.intersectionId)}{" "}
                <span className="eta-time">{p.etaS === null ? "arriving" : `ETA ${p.etaS} s`}</span>
              </li>
            ))}
          </ol>
        </div>
      )}
      <p className="sub">
        Simulation only: these controls change the SUMO digital twin, never a real traffic light. A
        new demand applies to vehicles that enter from now on. Dispatched vehicles are labelled
        “operator-dispatched (simulation)” and still need their signed V2I request for the green
        wave.
      </p>
    </section>
  );
}
