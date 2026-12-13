"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { apiFetch, getWsUrl } from "./auth";
import {
  applyCameraEvent,
  applyCameraList,
  appendObservation,
  CAMERA_HISTORY_POINTS,
  mergeHistory,
  sortedCameras,
  type CameraHistory,
  type CameraEntry,
  type CameraMessage,
  type CameraStore,
} from "./cameras";
import type { CameraHistoryPoint, CameraView } from "./types";

export type CameraListStatus = "loading" | "ready" | "error";

const CAMERA_TYPES = new Set(["snapshot", "camera", "camera_health"]);

/**
 * Live IZUM cameras (observability only). Same pattern as useTrafficStream: its own WebSocket
 * with a fresh one-time ticket on every (re)connect and a retry after 2 s, the latest state in a
 * ref (no render per message), flushed to React state once per second.
 */
export function useCameraStream() {
  const [cameras, setCameras] = useState<CameraEntry[]>([]);
  const [status, setStatus] = useState<CameraListStatus>("loading");
  const [connected, setConnected] = useState(false);
  const [now, setNow] = useState(() => Date.now());
  const [history, setHistory] = useState<CameraHistory>({});

  const store = useRef<CameraStore>({});
  const loaded = useRef(false);
  const failed = useRef(false);
  const dirty = useRef(false);
  const hist = useRef<CameraHistory>({});
  const histDirty = useRef(false);

  useEffect(() => {
    let ws: WebSocket | null = null;
    let retry: ReturnType<typeof setTimeout> | undefined;
    let closed = false;

    const primeList = () =>
      apiFetch("/cameras")
        .then((r) => {
          if (!r.ok) throw new Error(String(r.status));
          return r.json();
        })
        .then((list: CameraView[]) => {
          if (closed) return;
          store.current = applyCameraList(list, Date.now());
          loaded.current = true;
          failed.current = false;
          dirty.current = true;
        })
        .catch(() => {
          failed.current = true;
        });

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
        failed.current = true;
        retry = setTimeout(connect, 2000);
        return;
      }
      ws = new WebSocket(url);
      ws.onopen = () => {
        setConnected(true);
        primeList();
      };
      ws.onclose = () => {
        setConnected(false);
        if (!closed) retry = setTimeout(connect, 2000);
      };
      ws.onerror = () => ws?.close();
      ws.onmessage = (ev) => {
        const msg = JSON.parse(ev.data as string) as CameraMessage;
        if (!CAMERA_TYPES.has(msg.type)) return; // intersection data: not ours
        const next = applyCameraEvent(store.current, msg, Date.now());
        if (msg.type === "snapshot" && next !== store.current) loaded.current = true;
        if (next !== store.current) {
          store.current = next;
          dirty.current = true;
        }
        if (msg.type === "camera") {
          hist.current = appendObservation(hist.current, msg.data as CameraView);
          histDirty.current = true;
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

  // ---- 1 Hz flush (also moves the clock for ages and stale flags) ----
  useEffect(() => {
    const tick = setInterval(() => {
      setNow(Date.now());
      setStatus(loaded.current ? "ready" : failed.current ? "error" : "loading");
      if (dirty.current) {
        dirty.current = false;
        setCameras(sortedCameras(store.current));
      }
      if (histDirty.current) {
        histDirty.current = false;
        setHistory(hist.current);
      }
    }, 1000);
    return () => clearInterval(tick);
  }, []);

  /** Loads the last 10 minutes of each lane once (GET /cameras/{id}/history); the `camera`
   * events extend it from then on. */
  const loadHistory = useCallback((cameraId: string, laneIds: string[]) => {
    for (const lane of laneIds) {
      const id = encodeURIComponent(cameraId);
      apiFetch(
        `/cameras/${id}/history?lane=${encodeURIComponent(lane)}&limit=${CAMERA_HISTORY_POINTS}`,
      )
        .then((r) => (r.ok ? r.json() : []))
        .then((rows: CameraHistoryPoint[]) => {
          const cam = hist.current[cameraId] ?? {};
          const lanes = { ...cam, [lane]: mergeHistory(rows, cam[lane] ?? []) };
          hist.current = { ...hist.current, [cameraId]: lanes };
          histDirty.current = true;
        })
        .catch(() => {});
    }
  }, []);

  return { cameras, status, connected, now, history, loadHistory };
}
