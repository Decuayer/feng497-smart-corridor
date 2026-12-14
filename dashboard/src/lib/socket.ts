"use client";

import { getWsUrl } from "./auth";

/** A message from the backend WebSocket: `{ type, data }`. */
export interface SocketMessage {
  type: string;
  data: any;
}

export interface SocketListener {
  /** Message types this listener wants; the socket fans out only these. */
  types: ReadonlySet<string>;
  onMessage: (msg: SocketMessage) => void;
  /** Called after every (re)connect, e.g. to load the REST state again. */
  onOpen?: () => void;
  /** Connection state; `noTicket` is true when no WebSocket ticket could be had. */
  onConnected?: (connected: boolean, noTicket: boolean) => void;
}

export const RECONNECT_MS = 2000;

// One WebSocket for the whole page, shared by useTrafficStream and useCameraStream: one ticket
// and one reconnect loop. It opens with the first listener and closes after the last one leaves.
const listeners = new Set<SocketListener>();
let ws: WebSocket | null = null;
let open = false;
let retry: ReturnType<typeof setTimeout> | undefined;
let generation = 0; // bumped on stop: a connect still waiting for its ticket gives up
let lastSnapshot: SocketMessage | null = null; // for a listener that joins after the open

function emitConnected(connected: boolean, noTicket = false) {
  for (const l of listeners) l.onConnected?.(connected, noTicket);
}

function scheduleReconnect(gen: number) {
  if (gen !== generation || listeners.size === 0) return;
  retry = setTimeout(() => void connect(gen), RECONNECT_MS);
}

async function connect(gen: number) {
  let url: string | null = null;
  try {
    url = await getWsUrl(); // fresh one-time ticket on every (re)connect
  } catch {
    url = null;
  }
  if (gen !== generation) return;
  if (!url) {
    emitConnected(false, true);
    scheduleReconnect(gen);
    return;
  }
  const sock = new WebSocket(url);
  ws = sock;
  sock.onopen = () => {
    if (gen !== generation) return;
    open = true;
    emitConnected(true);
    for (const l of listeners) l.onOpen?.();
  };
  sock.onclose = () => {
    if (ws !== sock) return;
    ws = null;
    open = false;
    lastSnapshot = null;
    emitConnected(false);
    scheduleReconnect(gen);
  };
  sock.onerror = () => sock.close();
  sock.onmessage = (ev) => {
    let msg: SocketMessage;
    try {
      msg = JSON.parse(ev.data as string) as SocketMessage;
    } catch {
      return;
    }
    if (msg.type === "snapshot") lastSnapshot = msg;
    for (const l of listeners) if (l.types.has(msg.type)) l.onMessage(msg);
  };
}

function stop() {
  generation += 1;
  if (retry) clearTimeout(retry);
  retry = undefined;
  const sock = ws;
  ws = null;
  open = false;
  lastSnapshot = null;
  sock?.close();
}

/** Joins the shared WebSocket; returns the function that leaves it. */
export function subscribeSocket(listener: SocketListener): () => void {
  listeners.add(listener);
  if (listeners.size === 1) {
    void connect(generation);
  } else if (open) {
    listener.onConnected?.(true, false);
    listener.onOpen?.();
    if (lastSnapshot && listener.types.has("snapshot")) listener.onMessage(lastSnapshot);
  }
  return () => {
    if (!listeners.delete(listener)) return;
    if (listeners.size === 0) stop();
  };
}
