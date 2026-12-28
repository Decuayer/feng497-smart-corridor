import { describe, expect, it } from "vitest";
import {
  ageSeconds,
  applyCameraEvent,
  applyCameraList,
  appendObservation,
  armOf,
  CAMERA_HISTORY_POINTS,
  CAMERA_STALE_MS,
  cameraStatus,
  classMix,
  formatClassCount,
  isCurrent,
  isStale,
  lastKnownText,
  formatDuration,
  flowBinText,
  flowRows,
  laneLabel,
  mergeHistory,
  NOT_DETECTABLE,
  pairLiveVsSim,
  provenanceLabel,
  recordedText,
  defaultCamera,
  queueText,
  type CameraEntry,
  type CameraStore,
  roundTicks,
} from "../src/lib/cameras";
import type {
  CameraProvenance,
  CameraHealthEvent,
  CameraLaneReading,
  CameraView,
  IntersectionView,
  Reading,
} from "../src/lib/types";

const T0 = 1_800_000_000_000;

function lane(id: string, approach: string, queue: number, extra = {}): CameraLaneReading {
  return {
    index: 1,
    lane_id: id,
    lane_map_id: id,
    approach,
    direction: "TBD",
    description: "",
    count: 3,
    stopped: Math.round(queue / 7.5),
    queue_m: queue,
    queue_method: "count_x_spacing",
    by_class: { car: 3 },
    ...extra,
  };
}

function camera(over: Partial<CameraView> = {}): CameraView {
  const lanes = [
    lane("north_east_1", "north_east", 15),
    lane("north_east_2", "north_east", 7.5),
    lane("north_east_2_1", "north_east_2", 22.5),
  ];
  return {
    camera_id: "tekel-meydani",
    display_name: "TEKEL MEYDANI",
    registered: true,
    location: { lat: 38.436, lon: 27.147 },
    intersection: {
      id: "alsancak_station",
      relation: "own",
      distance_m: 12,
      needs_manual_verification: false,
    },
    view_verified: true,
    queue_is_estimate: true,
    lanes: lanes.map(
      ({ count: _c, stopped: _s, queue_m: _q, queue_method: _m, by_class: _b, ...info }) => info,
    ),
    provenance: { source: "live_izum", synthetic: false, label: "LIVE · IZUM camera" },
    state: "ONLINE",
    reported_state: "ONLINE",
    fps: 1.7,
    availability: 0.93,
    stale: false,
    last_seen: "2027-01-15T08:00:00Z",
    age_s: 0.4,
    observation: {
      ts: "2027-01-15T08:00:00Z",
      frame_captured_at: "2027-01-15T08:00:00Z",
      frame_age_ms: 40,
      counts_by_class: {
        car: 9,
        bus: 0,
        light_commercial: 1,
        motorcycle: 0,
        ambulance: null,
        fire_truck: null,
      },
      lanes,
      model: {
        name: "yolov8n",
        weights_hash: null,
        supports: ["car", "bus", "light_commercial", "motorcycle"],
        device: "cpu",
        imgsz: 640,
        conf: 0.25,
      },
      timing: { inference_ms: 20 },
    },
    ...over,
  };
}

function simView(queues: Record<string, number>): IntersectionView {
  const approaches: Record<string, Reading> = {};
  for (const [arm, q] of Object.entries(queues)) {
    approaches[arm] = {
      ts: "",
      intersection_id: "alsancak_station",
      approach: arm,
      queue_length_m: q,
      occupancy_pct: 0,
      vehicle_counts: { car: 0, bus: 0, ambulance: 0, fire_truck: 0 } as never,
      inference_ms: null,
    };
  }
  return {
    intersection_id: "alsancak_station",
    status: "online",
    approaches,
    total_queue_m: 0,
  };
}

describe("null class counts", () => {
  it("shows null as not detectable, never as 0", () => {
    expect(formatClassCount(null)).toBe(NOT_DETECTABLE);
    expect(formatClassCount(undefined)).toBe(NOT_DETECTABLE);
    expect(formatClassCount(0)).toBe("0");
    const mix = classMix(camera().observation!.counts_by_class);
    const amb = mix.find((c) => c.cls === "ambulance")!;
    expect(amb).toMatchObject({ detectable: false, value: null, text: NOT_DETECTABLE });
    expect(mix.find((c) => c.cls === "bus")).toMatchObject({ detectable: true, text: "0" });
    expect(mix.map((c) => c.cls)).toHaveLength(6);
  });
});

describe("provenance", () => {
  it("labels live and synthetic data, and anything doubtful as synthetic", () => {
    expect(provenanceLabel(camera().provenance)).toBe("LIVE · IZUM camera");
    expect(provenanceLabel({ source: "synthetic", synthetic: true, label: "SYNTHETIC" })).toBe(
      "SYNTHETIC",
    );
    expect(
      provenanceLabel({ source: "live_izum", synthetic: true, label: "LIVE · IZUM camera" }),
    ).toBe("SYNTHETIC");
    expect(provenanceLabel(null)).toBe("NO DATA YET");
  });
});

describe("stale and status", () => {
  it("is stale when the backend says so or nothing arrived for a while", () => {
    const entry = { view: camera(), receivedAt: T0 };
    expect(isStale(entry, T0 + CAMERA_STALE_MS)).toBe(false);
    expect(isStale(entry, T0 + CAMERA_STALE_MS + 1)).toBe(true);
    expect(isStale({ view: camera({ stale: true }), receivedAt: T0 }, T0)).toBe(true);
  });

  it("gives a text status, not only a colour", () => {
    const entry = { view: camera(), receivedAt: T0 };
    expect(cameraStatus(entry, T0)).toMatchObject({ state: "ONLINE", tone: "ok" });
    const stale = cameraStatus(entry, T0 + 30_000);
    expect(stale.state).toBe("STALE");
    expect(stale.text).toBe("STALE · no new data");
    const off = cameraStatus({ view: camera({ state: "OFFLINE" }), receivedAt: T0 }, T0);
    expect(off).toMatchObject({ state: "OFFLINE", tone: "bad" });
    const none = { view: camera({ state: null, observation: null, age_s: null }), receivedAt: T0 };
    expect(cameraStatus(none, T0).text).toBe("No data yet");
  });

  it("ages from the backend's age plus local time", () => {
    expect(ageSeconds({ view: camera(), receivedAt: T0 }, T0 + 2000)).toBeCloseTo(2.4);
    expect(ageSeconds({ view: camera({ age_s: null }), receivedAt: T0 }, T0)).toBeNull();
  });
});

describe("reducer", () => {
  it("takes the snapshot, camera and health events", () => {
    let store: CameraStore = {};
    store = applyCameraEvent(store, { type: "snapshot", data: { cameras: [camera()] } }, T0);
    expect(Object.keys(store)).toEqual(["tekel-meydani"]);

    const newer = camera({ fps: 2.0 });
    store = applyCameraEvent(store, { type: "camera", data: newer }, T0 + 1000);
    expect(store["tekel-meydani"]).toEqual({ view: newer, receivedAt: T0 + 1000 });

    const health: CameraHealthEvent = {
      camera_id: "tekel-meydani",
      state: "STALE",
      previous: "ONLINE",
      reason: null,
      stale: true,
      availability: 0.5,
      last_seen: "2027-01-15T08:00:00Z",
      provenance: null,
    };
    store = applyCameraEvent(store, { type: "camera_health", data: health }, T0 + 2000);
    const v = store["tekel-meydani"].view;
    expect(v).toMatchObject({ state: "STALE", stale: true, availability: 0.5, fps: 2.0 });
    expect(v.provenance?.label).toBe("LIVE · IZUM camera"); // kept when the event has none
    expect(v.observation?.counts_by_class.ambulance).toBeNull();
    expect(store["tekel-meydani"].receivedAt).toBe(T0 + 1000); // health is not an observation
  });

  it("ignores unknown cameras in health events and other message types", () => {
    const store = applyCameraList([camera()], T0);
    const health = { camera_id: "nope", state: "OFFLINE", stale: true } as CameraHealthEvent;
    expect(applyCameraEvent(store, { type: "camera_health", data: health }, T0)).toBe(store);
    expect(applyCameraEvent(store, { type: "telemetry", data: {} }, T0)).toBe(store);
    expect(applyCameraEvent(store, { type: "snapshot", data: {} }, T0)).toBe(store);
  });

  it("lets a later full list replace cameras that are gone", () => {
    const other = camera({ camera_id: "other", display_name: "OTHER" });
    const store = applyCameraList([camera(), other], T0);
    expect(Object.keys(applyCameraList([other], T0 + 1))).toEqual(["other"]);
    expect(Object.keys(store)).toHaveLength(2);
  });
});

describe("lanes", () => {
  it("labels lanes and estimates", () => {
    expect(armOf("north_east_2")).toBe("NE2");
    expect(armOf("west")).toBe("W");
    expect(laneLabel({ lane_map_id: "north_east_2_1", lane_id: "x" })).toBe("north_east_2_1");
    expect(laneLabel({ lane_map_id: null, lane_id: "roi_3" })).toBe("roi_3 (not in lane map)");
    expect(queueText(22.5, true)).toBe("22.5 m ≈ estimate");
    expect(queueText(22.5, false)).toBe("22.5 m");
  });
});

describe("live vs simulation", () => {
  it("pairs camera lanes with the simulated approach by lane map id, never merging", () => {
    const rows = pairLiveVsSim(camera(), simView({ NE: 40, NE2: 12, SW: 99 }));
    expect(rows).toEqual([
      {
        arm: "NE",
        laneMapIds: ["north_east_1", "north_east_2"],
        live: { queue_m: 15, stopped: 3, vehicles: 6, estimate: true },
        sim: { queue_m: 40 },
      },
      {
        arm: "NE2",
        laneMapIds: ["north_east_2_1"],
        live: { queue_m: 22.5, stopped: 3, vehicles: 3, estimate: true },
        sim: { queue_m: 12 },
      },
    ]); // SW has no camera lane: not shown
  });

  it("keeps sides apart when one is missing", () => {
    const noSim = pairLiveVsSim(camera(), undefined);
    expect(noSim.every((r) => r.sim === null && r.live !== null)).toBe(true);
    const noObs = pairLiveVsSim(camera({ observation: null }), simView({ NE: 5 }));
    expect(noObs.map((r) => [r.arm, r.live, r.sim])).toEqual([
      ["NE", null, { queue_m: 5 }],
      ["NE2", null, null],
    ]);
  });

  it("puts lanes outside the lane map in their own row, without simulation", () => {
    const obs = camera().observation!;
    const odd = lane("roi_9", "TBD", 7.5, { lane_map_id: null });
    const rows = pairLiveVsSim(
      camera({ observation: { ...obs, lanes: [...obs.lanes, odd] } }),
      simView({ NE: 1, NE2: 1 }),
    );
    expect(rows.at(-1)).toMatchObject({ arm: "unmapped", laneMapIds: ["roi_9"], sim: null });
  });
});

describe("history", () => {
  it("keeps one point per second, newest wins, at most 10 minutes", () => {
    const p = (s: number, q: number) => ({
      ts: new Date(T0 + s * 1000).toISOString(),
      count: 1,
      stopped: 1,
      queue_m: q,
    });
    expect(mergeHistory([p(0, 1), p(1, 2)], [p(1, 3), p(2, 4)]).map((x) => x.queue_m)).toEqual([
      1, 3, 4,
    ]);
    const long = Array.from({ length: 700 }, (_, i) => p(i, i));
    const kept = mergeHistory(long, []);
    expect(kept).toHaveLength(CAMERA_HISTORY_POINTS);
    expect(kept[0].queue_m).toBe(100);
  });
});

describe("history from camera events", () => {
  it("appends each lane of an observation, per camera", () => {
    const h1 = appendObservation({}, camera());
    expect(Object.keys(h1["tekel-meydani"])).toEqual([
      "north_east_1",
      "north_east_2",
      "north_east_2_1",
    ]);
    expect(h1["tekel-meydani"].north_east_2_1).toEqual([
      { ts: "2027-01-15T08:00:00Z", count: 3, stopped: 3, queue_m: 22.5 },
    ]);
    expect(appendObservation(h1, camera({ observation: null }))).toBe(h1);
  });
});

describe("current or last known", () => {
  it("only ONLINE or DEGRADED and not stale counts as current", () => {
    const at = (over: Partial<CameraView>) => ({ view: camera(over), receivedAt: T0 });
    expect(isCurrent(at({}), T0)).toBe(true);
    expect(isCurrent(at({ state: "DEGRADED" }), T0)).toBe(true);
    for (const state of ["OFFLINE", "FROZEN", "BACKOFF", "STALE", "STARTING"] as const) {
      expect(isCurrent(at({ state }), T0)).toBe(false);
    }
    expect(isCurrent(at({}), T0 + CAMERA_STALE_MS + 1)).toBe(false); // nothing arrived here
    expect(isCurrent(at({ stale: true }), T0)).toBe(false);
    expect(isCurrent(at({ observation: null }), T0)).toBe(false);
  });

  it("labels old values with their time and age, and current ones not at all", () => {
    const entry = { view: camera({ state: "OFFLINE", age_s: 12 }), receivedAt: T0 };
    const text = lastKnownText(entry, T0 + 5000)!;
    expect(text).toMatch(/^Last known values at \d{2}:\d{2}:\d{2} · 17 s old$/);
    expect(lastKnownText({ view: camera(), receivedAt: T0 }, T0)).toBeNull();
    expect(lastKnownText({ view: camera({ observation: null }), receivedAt: T0 }, T0)).toBeNull();
    expect([formatDuration(17), formatDuration(125), formatDuration(7300)]).toEqual([
      "17 s",
      "2 min",
      "2 h",
    ]);
  });
});

describe("chart ticks", () => {
  it("are evenly spaced round numbers from 0", () => {
    expect(roundTicks(12)).toEqual([0, 10, 20, 30]);
    expect(roundTicks(30)).toEqual([0, 10, 20, 30]);
    expect(roundTicks(67.5)).toEqual([0, 20, 40, 60, 80]);
    expect(roundTicks(150)).toEqual([0, 50, 100, 150]);
    expect(roundTicks(Number.NaN)).toEqual([0, 10, 20, 30]);
    for (const max of [0, 7, 31, 99, 101, 333, 1234]) {
      const t = roundTicks(max);
      const steps = new Set(t.slice(1).map((v, i) => v - t[i]));
      expect(steps.size).toBe(1);
      expect(t[0]).toBe(0);
      expect(t.at(-1)!).toBeGreaterThanOrEqual(max);
      expect(t.length).toBeLessThanOrEqual(5);
    }
  });
});

describe("flow counts", () => {
  const bin = {
    method: "tracking_count_line" as const,
    window_s: 300 as const,
    bin_start: "2026-12-12T12:30:00Z",
    observed_s: 288,
    coverage: 0.96,
    gaps: 1,
    lanes: [
      {
        lane_id: "north_east_1",
        inbound: 31,
        outbound: 0,
        inbound_by_class: { car: 28, bus: 3 },
        flow_veh_h: 387.5,
      },
      {
        lane_id: "north_east_2_1",
        inbound: 2,
        outbound: 1,
        inbound_by_class: {},
        flow_veh_h: null,
      },
    ],
  };

  it("shows nothing for cameras without tracking", () => {
    expect(flowRows(camera())).toBeNull();
  });

  it("lists passed vehicles per lane, null flow as a dash", () => {
    const v = { ...camera(), flow: { last_1min: null, last_5min: bin } };
    const out = flowRows(v)!;
    expect(out.rows.map((r) => [r.label, r.inbound, r.flowText])).toEqual([
      ["north_east_1", 31, "388 veh/h"],
      ["north_east_2_1", 2, "—"],
    ]);
    expect(out.rows[0].classes).toContain("28");
    expect(out.rows[1].classes).toBe("—");
    expect(flowBinText(bin)).toMatch(/^5-min bin from .*96 % observed, 1 gap$/);
  });
});

describe("recorded cameras", () => {
  it("are neither live nor synthetic and carry the original time", () => {
    const p = { source: "recorded_izum", synthetic: false } as CameraProvenance;
    expect(provenanceLabel(p)).toBe("RECORDED · IZUM camera");
    expect(provenanceLabel({ ...p, synthetic: true })).toBe("SYNTHETIC");
    expect(recordedText("2026-12-18T09:03:20Z")).toBe("2026-12-18 12:03:20");
    expect(recordedText(null)).toBeNull();
  });
  it("come before synthetic ones and after live ones", () => {
    const e = (id: string, source: string) =>
      ({
        view: { camera_id: id, provenance: { source, synthetic: source === "synthetic" } },
      }) as unknown as CameraEntry;
    const [s, r, l] = [e("s", "synthetic"), e("r", "recorded_izum"), e("l", "live_izum")];
    expect(defaultCamera([s, r, l])).toBe(l);
    expect(defaultCamera([s, r])).toBe(r);
    expect(defaultCamera([s])).toBe(s);
    expect(defaultCamera([])).toBeUndefined();
  });
});
