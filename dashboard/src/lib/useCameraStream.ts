"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { apiFetch } from "./auth";
import {
  applyCameraEvent,
  applyCameraList,
  appendObservation,
  CAMERA_HISTORY_POINTS,
  mergeHistory,
  sortedCameras,
  type CameraBatch,
  type CameraHistory,
  type CameraEntry,
  type CameraMessage,
  type CameraStore,
} from "./cameras";
import { subscribeSocket } from "./socket";
import type { CameraHistoryPoint, CameraView } from "./types";

export type CameraListStatus = "loading" | "ready" | "error";

/** WebSocket message types for this hook (the rest go to useTrafficStream). */
export const CAMERA_TYPES: ReadonlySet<string> = new Set([
  "snapshot",
  "camera",
  "camera_health",
  "camera_batch",
]);

/**
 * Live IZUM cameras (observability only). Same pattern as useTrafficStream, on the same shared
 * WebSocket (lib/socket.ts, one ticket and one reconnect loop): the latest state in a ref (no
 * render per message), flushed to React state once per second.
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

    const leave = subscribeSocket({
      types: CAMERA_TYPES,
      onConnected: (up, noTicket) => {
        setConnected(up);
        if (noTicket) failed.current = true;
      },
      onOpen: primeList,
      onMessage: (raw) => {
        const msg = raw as CameraMessage;
        const next = applyCameraEvent(store.current, msg, Date.now());
        if (msg.type === "snapshot" && next !== store.current) loaded.current = true;
        if (next !== store.current) {
          store.current = next;
          dirty.current = true;
        }
        const views =
          msg.type === "camera"
            ? [msg.data as CameraView]
            : msg.type === "camera_batch"
              ? ((msg.data as CameraBatch).cameras ?? [])
              : [];
        for (const view of views) {
          // Only cameras with lanes have a per-lane history.
          if (!view.observation?.lanes.length) continue;
          hist.current = appendObservation(hist.current, view);
          histDirty.current = true;
        }
      },
    });
    return () => {
      closed = true;
      leave();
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
