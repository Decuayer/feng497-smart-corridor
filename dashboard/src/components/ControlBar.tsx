"use client";

import { useEffect, useState } from "react";
import {
  CONTROLLERS,
  type AiRuntime,
  type ControlCommand,
  loadCameraScenarios,
  runtimeLine,
  SCENARIOS,
  sendControl,
} from "@/lib/aiControl";
import { useSession } from "@/lib/auth";
import { activePreclears } from "@/lib/greenwave";
import { prettyId } from "@/lib/locations";
import type { Emergency, LogEvent } from "@/lib/types";

const SPEEDS = [1, 2, 4, 8];

/**
 * Runtime control of the AI SIMULATION (ADR 0009): controller, scenario, speed, an emergency
 * vehicle, reset. Operators and admins only; the backend audits every command. A controller
 * switch takes effect at the next phase boundary; every signal still passes the safety layer.
 */
export function ControlBar({
  runtime,
  events,
  emergencies,
}: {
  runtime: AiRuntime | null;
  events: LogEvent[];
  emergencies: Emergency[];
}) {
  const [busy, setBusy] = useState(false);
  const [note, setNote] = useState<{ ok: boolean; text: string } | null>(null);
  const [now, setNow] = useState(() => Date.now());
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
          <legend>Controller</legend>
          <div className="seg" role="group" aria-label="Controller">
            {CONTROLLERS.map((c) => (
              <button
                key={c.id}
                className={runtime?.controller === c.id ? "btn btn-on" : "btn btn-ghost"}
                aria-pressed={runtime?.controller === c.id}
                title={c.note}
                onClick={() =>
                  send({ command: "set_controller", controller: c.id }, `Controller ${c.label}`)
                }
              >
                {c.label}
              </button>
            ))}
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
        </fieldset>
        <fieldset disabled={off}>
          <legend>Emergency (simulation)</legend>
          <div className="seg">
            <button
              className="btn btn-alert"
              onClick={() =>
                send({ command: "dispatch_emergency", vehicle_type: "ambulance" }, "Ambulance")
              }
            >
              Send ambulance
            </button>
            <button
              className="btn btn-alert"
              onClick={() =>
                send({ command: "dispatch_emergency", vehicle_type: "fire_truck" }, "Fire truck")
              }
            >
              Send fire truck
            </button>
            <button
              className="btn btn-ghost"
              onClick={() => {
                if (window.confirm("Restart the simulation from the start?"))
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
        Simulation only: these controls change the SUMO digital twin, never a real traffic light.
        Dispatched vehicles are labelled “operator-dispatched (simulation)” and still need their
        signed V2I request for the green wave.
      </p>
    </section>
  );
}
