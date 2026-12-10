"use client";

import { useEffect, useRef, useState } from "react";
import { apiFetch, getWsUrl } from "./auth";
import { allLights, isPilot, loadRegistry, type Light } from "./registry";
import { mergeEvents } from "./signals";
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

type Arms = Record<Approach, Reading>;

/**
 * Connects to the backend WebSocket, keeps the latest state in refs (cheap, no render per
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

  // ---- WebSocket with auto-reconnect ---------------------------------------
  useEffect(() => {
    let ws: WebSocket | null = null;
    let retry: ReturnType<typeof setTimeout> | undefined;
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
        .then((list: Briefing[]) => list[0] && setBriefing(list[0]))
        .catch(() => {});

    const connect = async () => {
      let url: string | null = null;
      try {
        url = await getWsUrl(); // fresh one-time ticket on every (re)connect
      } catch {
        url = null;
      }
      if (closed) return;
      if (!url) {
        setConnected(false);
        retry = setTimeout(connect, 2000);
        return;
      }
      ws = new WebSocket(url);
      ws.onopen = () => {
        setConnected(true);
        primeEmergencies();
        primeEvents();
        primeBriefing();
      };
      ws.onclose = () => {
        setConnected(false);
        if (!closed) retry = setTimeout(connect, 2000);
      };
      ws.onerror = () => ws?.close();
      ws.onmessage = (ev) => {
        const msg = JSON.parse(ev.data as string) as { type: string; data: any };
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
        } else if (msg.type === "briefing") {
          setBriefing(msg.data as Briefing);
        }
      };
    };

    connect();
    return () => {
      closed = true;
      if (retry) clearTimeout(retry);
      ws?.close();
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
        const lat = next
          .flatMap((v) => Object.values(v.approaches))
          .map((r) => r.inference_ms)
          .filter((x): x is number => typeof x === "number");
        // KPIs are defined on the pilot intersections.
        const live = next.filter((v) => v.status === "online" && isPilot(v.intersection_id));
        const point: HistoryPoint = {
          t: now,
          label: new Date(now).toLocaleTimeString([], { hour12: false }),
          queues: Object.fromEntries(next.map((v) => [v.intersection_id, v.total_queue_m])),
          avgQueue: live.length ? live.reduce((s, v) => s + v.total_queue_m, 0) / live.length : 0,
          avgLatency: lat.length ? lat.reduce((s, x) => s + x, 0) / lat.length : null,
          maxLatency: lat.length ? Math.max(...lat) : null,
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

  return { connected, views, emergencies, history, metrics, lights, signals, events, briefing };
}
