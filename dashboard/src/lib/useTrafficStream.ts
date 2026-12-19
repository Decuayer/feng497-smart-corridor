"use client";

import { useEffect, useRef, useState } from "react";
import type { AiRuntime } from "./aiControl";
import { apiFetch } from "./auth";
import { allLights, isPilot, loadRegistry, type Light } from "./registry";
import { mergeEvents } from "./signals";
import { addToTrail, type SimState, type TrailPoint } from "./simMetrics";
import { subscribeSocket } from "./socket";
import type {
  Approach,
  Briefing,
  Emergency,
  HistoryPoint,
  IntersectionView,
  LogEvent,
  Metrics,
  Reading,
  Signal,
  Status,
} from "./types";

const MAX_POINTS = 120; // 2 minutes at 1 sample/s
const STALE_MS = 10_000;

/** WebSocket message types for this hook (the camera types go to useCameraStream). */
export const TRAFFIC_TYPES: ReadonlySet<string> = new Set([
  "snapshot",
  "telemetry",
  "emergency",
  "status",
  "signal",
  "log",
  "briefing",
  "ai_runtime",
  "sim_metrics",
]);

type Arms = Record<Approach, Reading>;

/**
 * Listens to the shared backend WebSocket (lib/socket.ts), keeps the latest state in refs (cheap, no render per
 * message), and flushes it to React state once per second together with one history sample.
 */
export function useTrafficStream() {
  const [connected, setConnected] = useState(false);
  const [views, setViews] = useState<IntersectionView[]>([]);
  const [emergencies, setEmergencies] = useState<Emergency[]>([]);
  const [history, setHistory] = useState<HistoryPoint[]>([]);
  const [metrics, setMetrics] = useState<Metrics | null>(null);
  const [lights, setLights] = useState<Light[]>([]);
  const [signals, setSignals] = useState<Record<string, Signal>>({});
  const [events, setEvents] = useState<LogEvent[]>([]);
  const [briefing, setBriefing] = useState<Briefing | null>(null);
  const [runtime, setRuntime] = useState<AiRuntime | null>(null);

  const [sim, setSim] = useState<SimState | null>(null);
  const [trail, setTrail] = useState<TrailPoint[]>([]);

  const arms = useRef<Record<string, Arms>>({});
  const offline = useRef<Set<string>>(new Set());
  const lastSeen = useRef<Record<string, number>>({});
  const emerg = useRef<Record<string, Emergency>>({});
  const signalRef = useRef<Record<string, Signal>>({});
  const newEvents = useRef<LogEvent[]>([]);
  const msgCount = useRef(0);

  // ---- light registry (positions, names, classes), retried until it loads ----
  useEffect(() => {
    let retry: ReturnType<typeof setTimeout> | undefined;
    let closed = false;
    const load = async () => {
      const ok = await loadRegistry();
      if (closed) return;
      if (ok) setLights(allLights());
      else retry = setTimeout(load, 3000);
    };
    load();
    return () => {
      closed = true;
      if (retry) clearTimeout(retry);
    };
  }, []);

  // ---- shared WebSocket (lib/socket.ts: one ticket, one reconnect loop) ----
  useEffect(() => {
    let closed = false;

    const primeEmergencies = () =>
      apiFetch("/emergencies")
        .then((r) => (r.ok ? r.json() : []))
        .then((list: Emergency[]) => {
          emerg.current = Object.fromEntries(list.map((e) => [e.vehicle_id, e]));
        })
        .catch(() => {});

    const primeEvents = () =>
      apiFetch("/logs?limit=100")
        .then((r) => (r.ok ? r.json() : []))
        .then((list: LogEvent[]) => newEvents.current.push(...list))
        .catch(() => {});

    const primeBriefing = () =>
      apiFetch("/briefings?limit=1")
        .then((r) => (r.ok ? r.json() : []))
        .then((list: Briefing[]) => !closed && list[0] && setBriefing(list[0]))
        .catch(() => {});

    const onSim = (data: Omit<SimState, "at">, at: number) => {
      setSim({ ...data, at });
      setTrail((old) => addToTrail(old, data));
    };

    const primeSim = () =>
      apiFetch("/ai/metrics")
        .then((r) => (r.ok ? r.json() : null))
        .then((b: { latest: SimState | null; trail: TrailPoint[] } | null) => {
          if (closed || !b?.latest) return;
          // `received` is the backend's clock: an old report must not look live.
          setSim({ ...b.latest, at: 1000 * b.latest.received });
          setTrail(b.trail);
        })
        .catch(() => {});

    const leave = subscribeSocket({
      types: TRAFFIC_TYPES,
      onConnected: (up) => setConnected(up),
      onOpen: () => {
        primeEmergencies();
        primeEvents();
        primeBriefing();
        primeSim();
      },
      onMessage: (msg) => {
        const now = Date.now();
        if (msg.type === "snapshot") {
          for (const v of msg.data.intersections as IntersectionView[]) {
            arms.current[v.intersection_id] = v.approaches;
            lastSeen.current[v.intersection_id] = now;
            if (v.status === "offline") offline.current.add(v.intersection_id);
          }
          signalRef.current = Object.fromEntries(
            (msg.data.signals as Signal[]).map((s) => [s.intersection_id, s]),
          );
          if (msg.data.ai_runtime) setRuntime(msg.data.ai_runtime as AiRuntime);
        } else if (msg.type === "telemetry") {
          const r = msg.data as Reading;
          (arms.current[r.intersection_id] ??= {})[r.approach] = r;
          lastSeen.current[r.intersection_id] = now;
          offline.current.delete(r.intersection_id);
          msgCount.current += 1;
        } else if (msg.type === "emergency") {
          const e = msg.data as Emergency;
          if (e.active) emerg.current[e.vehicle_id] = e;
          else delete emerg.current[e.vehicle_id];
        } else if (msg.type === "status") {
          const id = msg.data.intersection_id as string;
          if (String(msg.data.status).toLowerCase() === "offline") offline.current.add(id);
          else offline.current.delete(id);
        } else if (msg.type === "signal") {
          const s = msg.data as Signal;
          signalRef.current = { ...signalRef.current, [s.intersection_id]: s };
        } else if (msg.type === "log") {
          newEvents.current.push(msg.data as LogEvent);
        } else if (msg.type === "ai_runtime") {
          setRuntime(msg.data as AiRuntime);
        } else if (msg.type === "sim_metrics") {
          onSim(msg.data as Omit<SimState, "at">, now);
        } else if (msg.type === "briefing") {
          setBriefing(msg.data as Briefing);
        }
      },
    });
    return () => {
      closed = true;
      leave();
    };
  }, []);

  // ---- 1 Hz flush: views + one history sample ------------------------------
  useEffect(() => {
    const tick = setInterval(() => {
      const now = Date.now();
      const next: IntersectionView[] = Object.keys(arms.current)
        .sort()
        .map((id) => {
          const a = arms.current[id];
          const status: Status = offline.current.has(id)
            ? "offline"
            : now - (lastSeen.current[id] ?? 0) > STALE_MS
              ? "stale"
              : "online";
          const total = Object.values(a).reduce((s, r) => s + r.queue_length_m, 0);
          return {
            intersection_id: id,
            status,
            approaches: a,
            total_queue_m: Math.round(total * 10) / 10,
          };
        });
      setViews(next);
      setEmergencies(Object.values(emerg.current));
      setSignals(signalRef.current);
      const incoming = newEvents.current;
      if (incoming.length) {
        newEvents.current = [];
        setEvents((old) => mergeEvents(old, incoming));
      }

      if (next.length > 0) {
        // KPIs are defined on the pilot intersections.
        const live = next.filter((v) => v.status === "online" && isPilot(v.intersection_id));
        const point: HistoryPoint = {
          t: now,
          label: new Date(now).toLocaleTimeString([], { hour12: false }),
          queues: Object.fromEntries(next.map((v) => [v.intersection_id, v.total_queue_m])),
          avgQueue: live.length ? live.reduce((s, v) => s + v.total_queue_m, 0) / live.length : 0,
          msgRate: msgCount.current,
        };
        msgCount.current = 0;
        setHistory((h) => [...h.slice(-(MAX_POINTS - 1)), point]);
      }
    }, 1000);
    return () => clearInterval(tick);
  }, []);

  // ---- server counters (ingested / rejected) -------------------------------
  useEffect(() => {
    const load = () =>
      apiFetch("/metrics")
        .then((r) => (r.ok ? r.json() : null))
        .then((m) => m && setMetrics(m))
        .catch(() => {});
    load();
    const id = setInterval(load, 3000);
    return () => clearInterval(id);
  }, []);

  return {
    connected,
    views,
    emergencies,
    history,
    metrics,
    lights,
    signals,
    events,
    briefing,
    runtime,
    sim,
    trail,
  };
}
