import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const tickets = vi.hoisted(() => ({ n: 0, fail: false }));
vi.mock("../src/lib/auth", () => ({
  apiFetch: vi.fn(async () => new Response("[]")),
  getWsUrl: vi.fn(async () => (tickets.fail ? null : `ws://test/ws?ticket=t${++tickets.n}`)),
}));

import { RECONNECT_MS, subscribeSocket, type SocketMessage } from "../src/lib/socket";
import { CAMERA_TYPES } from "../src/lib/useCameraStream";
import { TRAFFIC_TYPES } from "../src/lib/useTrafficStream";

class FakeWebSocket {
  static all: FakeWebSocket[] = [];
  onopen: (() => void) | null = null;
  onclose: (() => void) | null = null;
  onerror: (() => void) | null = null;
  onmessage: ((ev: { data: string }) => void) | null = null;
  closed = false;
  constructor(public url: string) {
    FakeWebSocket.all.push(this);
  }
  close() {
    if (this.closed) return;
    this.closed = true;
    this.onclose?.();
  }
  send(type: string, data: unknown = {}) {
    this.onmessage?.({ data: JSON.stringify({ type, data }) });
  }
}

const settle = () => vi.advanceTimersByTimeAsync(0);

/** What one hook sees: the types it gets, its (re)opens and its connection state. */
function hook(types: ReadonlySet<string>) {
  const got: string[] = [];
  const seen = { opens: 0, connected: false };
  const leave = subscribeSocket({
    types,
    onMessage: (m: SocketMessage) => got.push(m.type),
    onOpen: () => (seen.opens += 1),
    onConnected: (up) => (seen.connected = up),
  });
  return { got, seen, leave };
}

describe("shared WebSocket", () => {
  beforeEach(() => {
    vi.useFakeTimers();
    vi.stubGlobal("WebSocket", FakeWebSocket);
    FakeWebSocket.all = [];
    tickets.n = 0;
    tickets.fail = false;
  });
  afterEach(() => {
    vi.useRealTimers();
    vi.unstubAllGlobals();
  });

  it("opens one socket for both hooks and fans out by type, also after a reconnect", async () => {
    const traffic = hook(TRAFFIC_TYPES);
    const cams = hook(CAMERA_TYPES);
    await settle();
    expect(FakeWebSocket.all).toHaveLength(1);

    const first = FakeWebSocket.all[0];
    first.onopen?.();
    for (const t of ["snapshot", "telemetry", "camera", "camera_health", "signal"]) first.send(t);
    expect(traffic.got).toEqual(["snapshot", "telemetry", "signal"]);
    expect(cams.got).toEqual(["snapshot", "camera", "camera_health"]);
    expect([traffic.seen.connected, cams.seen.connected]).toEqual([true, true]);

    first.close(); // the server goes away
    expect([traffic.seen.connected, cams.seen.connected]).toEqual([false, false]);
    await vi.advanceTimersByTimeAsync(RECONNECT_MS);
    expect(FakeWebSocket.all).toHaveLength(2); // one reconnect loop, not one per hook
    const second = FakeWebSocket.all[1];
    expect(second.url).toContain("ticket=t2"); // a fresh one-time ticket
    second.onopen?.();
    second.send("telemetry");
    second.send("camera");
    expect(traffic.got.at(-1)).toBe("telemetry");
    expect(cams.got.at(-1)).toBe("camera");
    expect([traffic.seen.opens, cams.seen.opens]).toEqual([2, 2]); // both load their state again

    traffic.leave();
    expect(second.closed).toBe(false); // the camera hook still listens
    cams.leave();
    expect(second.closed).toBe(true);
    await vi.advanceTimersByTimeAsync(RECONNECT_MS * 3);
    expect(FakeWebSocket.all).toHaveLength(2); // no reconnect once nobody listens
  });

  it("gives a hook that joins late the open state and the last snapshot", async () => {
    const traffic = hook(TRAFFIC_TYPES);
    await settle();
    FakeWebSocket.all[0].onopen?.();
    FakeWebSocket.all[0].send("snapshot");
    const cams = hook(CAMERA_TYPES);
    expect(FakeWebSocket.all).toHaveLength(1);
    expect(cams.seen).toEqual({ opens: 1, connected: true });
    expect(cams.got).toEqual(["snapshot"]);
    traffic.leave();
    cams.leave();
  });

  it("retries without a ticket and tells the hooks why", async () => {
    tickets.fail = true;
    const noTicket: boolean[] = [];
    const leave = subscribeSocket({
      types: CAMERA_TYPES,
      onMessage: () => {},
      onConnected: (_up, why) => noTicket.push(why),
    });
    await settle();
    expect(FakeWebSocket.all).toHaveLength(0);
    expect(noTicket).toEqual([true]);
    tickets.fail = false;
    await vi.advanceTimersByTimeAsync(RECONNECT_MS);
    expect(FakeWebSocket.all).toHaveLength(1);
    leave();
  });
});
