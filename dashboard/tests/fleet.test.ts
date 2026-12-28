// Camera fleet helpers: batch events, null values, per-camera staleness, filters, sorting,
// paging, clustering and the pilot-candidates layer. 60+ cameras, all synthetic test data.
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, it } from "vitest";
import {
  applyCameraEvent,
  applyCameraList,
  CAMERA_STALE_MS,
  countText,
  isStale,
  maxOrNull,
  NOT_ESTIMATED,
  pairLiveVsSim,
  queueText,
  sumOrNull,
  syntheticText,
  type CameraEntry,
} from "../src/lib/cameras";
import {
  cameraMode,
  clusterPoints,
  filterFleet,
  healthGroup,
  NO_FILTER,
  paginate,
  parsePilotLayer,
  refreshText,
  reviewText,
  sortFleet,
  summarise,
  vehicleCount,
  worstTone,
} from "../src/lib/fleet";
import type { CameraView } from "../src/lib/types";

const T0 = 1_800_000_000_000;

function cam(i: number, over: Partial<CameraView> = {}): CameraView {
  const snapshot = i > 0;
  return {
    camera_id: `cam-${String(i).padStart(2, "0")}`,
    display_name: `Camera ${String(i).padStart(2, "0")}`,
    registered: true,
    location: { lat: 38.4 + i * 0.001, lon: 27.1 + i * 0.001 },
    intersection:
      i % 4 === 0
        ? { id: "lozan", relation: "proxy", distance_m: 200, needs_manual_verification: true }
        : null,
    view_verified: false,
    queue_is_estimate: true,
    lanes: [],
    has_roi: false,
    sampling: snapshot
      ? { mode: "snapshot", expected_interval_s: 600 }
      : { mode: "stream", expected_interval_s: 0.5 },
    priority_tier: ((i % 3) + 1) as 1 | 2 | 3,
    stale_after_s: snapshot ? 1500 : 10,
    provenance: { source: "synthetic", synthetic: true, label: "SYNTHETIC" },
    state: "ONLINE",
    reported_state: "ONLINE",
    fps: null,
    availability: (i % 10) / 10,
    stale: false,
    last_seen: "2027-01-15T08:00:00Z",
    age_s: i,
    observation: {
      ts: "2027-01-15T08:00:00Z",
      frame_captured_at: "2027-01-15T08:00:00Z",
      frame_age_ms: 40,
      counts_by_class: {
        car: i % 7,
        bus: 1,
        light_commercial: 0,
        motorcycle: 0,
        ambulance: null,
        fire_truck: null,
      },
      stopped: null,
      lanes: [],
      model: {
        name: "stub",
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

const FLEET = Array.from({ length: 65 }, (_, i) => cam(i));
const entries = (views = FLEET): CameraEntry[] => views.map((view) => ({ view, receivedAt: T0 }));

describe("camera_batch events", () => {
  it("update many cameras and their health in one step", () => {
    const store = applyCameraList(FLEET, T0);
    const changed = [cam(3, { age_s: 0.1 }), cam(5, { age_s: 0.2 })];
    const health = [
      {
        camera_id: "cam-07",
        state: "STALE" as const,
        previous: "ONLINE" as const,
        reason: null,
        stale: true,
        availability: 0.5,
        last_seen: null,
        provenance: null,
      },
      { ...FLEET[0], camera_id: "unknown-cam" } as never,
    ];
    const next = applyCameraEvent(
      store,
      { type: "camera_batch", data: { cameras: changed, health } },
      T0 + 1000,
    );
    expect(Object.keys(next)).toHaveLength(65);
    expect(next["cam-03"].view.age_s).toBe(0.1);
    expect(next["cam-03"].receivedAt).toBe(T0 + 1000);
    expect(next["cam-07"].view.state).toBe("STALE");
    expect(next["cam-07"].receivedAt).toBe(T0); // health alone is not new data
    expect(next["cam-08"]).toBe(store["cam-08"]); // untouched cameras keep their object
  });

  it("ignore malformed batches", () => {
    const store = applyCameraList(FLEET.slice(0, 3), T0);
    expect(applyCameraEvent(store, { type: "camera_batch", data: {} as never }, T0)).toBe(store);
  });
});

describe("snapshot cameras", () => {
  it("are stale only after their own limit, at least 10 s", () => {
    const [stream, snap] = entries([cam(0), cam(1)]);
    expect(isStale(stream, T0 + CAMERA_STALE_MS + 1)).toBe(true);
    expect(isStale(snap, T0 + 1000 * 1000)).toBe(false);
    expect(isStale(snap, T0 + 1500 * 1000 + 1)).toBe(true);
    const old: CameraEntry = { view: cam(1, { stale_after_s: undefined }), receivedAt: T0 };
    expect(isStale(old, T0 + CAMERA_STALE_MS + 1)).toBe(true); // an older backend
  });

  it("show their mode and refresh interval", () => {
    expect(cameraMode(cam(0))).toBe("stream");
    expect(cameraMode(cam(1, { sampling: null }))).toBe("stream");
    const from = (source: string, synthetic: boolean) =>
      refreshText(cam(0, { provenance: { source, synthetic } as CameraView["provenance"] }));
    expect(from("live_izum", false)).toBe("Live stream");
    expect(from("recorded_izum", false)).toBe("Replay of a recording");
    expect(from("synthetic", true)).toBe("Test stream");
    expect(refreshText(cam(1))).toBe("Snapshot · every ~10 min");
  });

  it("never turn an unknown stopped or queue into 0", () => {
    expect(countText(null)).toBe(NOT_ESTIMATED);
    expect(countText(undefined)).toBe(NOT_ESTIMATED);
    expect(countText(0)).toBe("0");
    expect(queueText(null, true)).toBe(NOT_ESTIMATED);
    expect(maxOrNull([null, null])).toBeNull();
    expect(maxOrNull([null, 7.5])).toBe(7.5);
    expect(sumOrNull([null, null])).toBeNull();
    expect(sumOrNull([null, 2, 3])).toBe(5);
  });

  it("pair with the simulation without inventing values", () => {
    const lane = {
      index: 1,
      lane_id: "north_east_2_1",
      lane_map_id: "north_east_2_1",
      approach: "north_east_2",
      direction: "TBD" as const,
      description: "",
      count: 4,
      stopped: null,
      queue_m: null,
      queue_method: "count_x_spacing" as const,
      by_class: {},
    };
    const base = cam(0);
    const view = cam(0, {
      lanes: [lane],
      observation: { ...base.observation!, lanes: [lane] },
    });
    const [row] = pairLiveVsSim(view, undefined);
    expect(row.live).toEqual({ queue_m: null, stopped: null, vehicles: 4, estimate: true });
  });

  it("count all visible vehicles, ignoring classes the model cannot see", () => {
    expect(vehicleCount(cam(3))).toBe(4);
    expect(vehicleCount(cam(3, { observation: null }))).toBeNull();
  });
});

describe("fleet table", () => {
  const now = T0 + 1000;

  it("filters by health, mode, mapping, ROI and text", () => {
    const list = entries();
    expect(filterFleet(list, NO_FILTER, now)).toHaveLength(65);
    expect(filterFleet(list, { ...NO_FILTER, mode: "stream" }, now)).toHaveLength(1);
    expect(filterFleet(list, { ...NO_FILTER, mode: "snapshot" }, now)).toHaveLength(64);
    const mapped = filterFleet(list, { ...NO_FILTER, mapped: "mapped" }, now);
    expect(mapped.every((e) => e.view.intersection)).toBe(true);
    expect(mapped).toHaveLength(17);
    expect(filterFleet(list, { ...NO_FILTER, roi: "yes" }, now)).toHaveLength(0);
    expect(filterFleet(list, { ...NO_FILTER, q: "AMERA 4" }, now)).toHaveLength(10);
    const down = entries([cam(2, { state: "OFFLINE" }), cam(3, { observation: null })]);
    expect(healthGroup(down[0], now)).toBe("down");
    expect(healthGroup(down[1], now)).toBe("nodata");
    expect(filterFleet(down, { ...NO_FILTER, health: "down" }, now)).toHaveLength(1);
  });

  it("sorts with unknown values last in both directions", () => {
    const list = entries([cam(1), cam(2, { availability: null }), cam(9), cam(5)]);
    const ids = (rows: CameraEntry[]) => rows.map((e) => e.view.camera_id);
    expect(ids(sortFleet(list, "availability", true, now))).toEqual([
      "cam-09",
      "cam-05",
      "cam-01",
      "cam-02",
    ]);
    expect(ids(sortFleet(list, "availability", false, now))).toEqual([
      "cam-01",
      "cam-05",
      "cam-09",
      "cam-02",
    ]);
    expect(ids(sortFleet(list, "last_seen", true, now))[0]).toBe("cam-01"); // most recent
    expect(ids(sortFleet(list, "name", false, now))).toEqual([
      "cam-01",
      "cam-02",
      "cam-05",
      "cam-09",
    ]);
    expect(ids(sortFleet(list, "vehicles", true, now))[0]).toBe("cam-05");
  });

  it("pages 65 cameras and clamps the page number", () => {
    expect(paginate(FLEET, 1, 15).rows).toHaveLength(15);
    expect(paginate(FLEET, 5, 15)).toMatchObject({ page: 5, pages: 5 });
    expect(paginate(FLEET, 5, 15).rows).toHaveLength(5);
    expect(paginate(FLEET, 99, 15).page).toBe(5);
    expect(paginate([], 1, 15)).toMatchObject({ page: 1, pages: 1, rows: [] });
  });

  it("summarises the fleet", () => {
    const s = summarise(entries(), T0 + 1000);
    expect(s).toMatchObject({ total: 65, stream: 1, snapshot: 64, mapped: 17, current: 65 });
  });
});

describe("map clustering", () => {
  it("groups points of one grid cell, deterministically", () => {
    const points = [
      { id: "b", x: 10, y: 10 },
      { id: "a", x: 20, y: 30 },
      { id: "c", x: 200, y: 10 },
    ];
    const clusters = clusterPoints(points, 56);
    expect(clusters).toEqual([
      { ids: ["a", "b"], x: 15, y: 20 },
      { ids: ["c"], x: 200, y: 10 },
    ]);
    expect(clusterPoints([...points].reverse(), 56)).toEqual(clusters);
  });

  it("keeps all 65 cameras, whatever the cell size", () => {
    const points = FLEET.map((v, i) => ({ id: v.camera_id, x: i * 7, y: (i * 13) % 90 }));
    for (const cell of [1, 30, 56, 500]) {
      const ids = clusterPoints(points, cell).flatMap((c) => c.ids);
      expect(ids.sort()).toEqual(FLEET.map((v) => v.camera_id).sort());
    }
  });

  it("shows the worst health of a group", () => {
    expect(worstTone(["ok", "muted", "ok"])).toBe("muted");
    expect(worstTone(["ok", "bad", "warn"])).toBe("bad");
    expect(worstTone([])).toBe("ok");
  });
});

describe("pilot candidates layer", () => {
  const doc = JSON.parse(
    readFileSync(join(__dirname, "../public/pilot_candidates.geojson"), "utf8"),
  ) as unknown;

  it("reads the committed proposal: both lists, areas, ODbL attribution", () => {
    const layer = parsePilotLayer(doc);
    expect(layer.attribution).toMatch(/OpenStreetMap contributors/);
    expect(layer.attribution).toMatch(/ODbL/);
    expect(layer.candidates.some((c) => c.list === "contiguous")).toBe(true);
    expect(layer.candidates.some((c) => c.list === "cluster")).toBe(true);
    expect(layer.candidates.length).toBeLessThanOrEqual(30);
    expect(layer.areas.length).toBeGreaterThan(0);
    for (const a of layer.areas) {
      expect(a.bounds[0][0]).toBeLessThan(a.bounds[1][0]);
      expect(a.bounds[0][1]).toBeLessThan(a.bounds[1][1]);
    }
    expect(JSON.stringify(doc)).not.toMatch(/https?:\/\/(?!www\.openstreetmap\.org)/);
  });

  it("skips malformed features", () => {
    const layer = parsePilotLayer({
      features: [
        { properties: { kind: "candidate" }, geometry: { type: "Point", coordinates: ["x"] } },
        { properties: { kind: "extension_area" }, geometry: { type: "Polygon", coordinates: [] } },
        null,
      ],
    });
    expect(layer).toEqual({ candidates: [], areas: [], attribution: "" });
    expect(parsePilotLayer(undefined).candidates).toEqual([]);
  });
});

describe("synthetic cameras are named", () => {
  const entry = (source: string, synthetic: boolean) =>
    ({ view: { provenance: { source, synthetic } }, receivedAt: 0 }) as unknown as CameraEntry;
  const live = entry("live_izum", false);
  const fake = entry("synthetic", true);

  it("says how many send generated numbers", () => {
    expect(syntheticText([live])).toBeNull();
    expect(syntheticText([fake, fake])).toMatch(/^All cameras below are SYNTHETIC/);
    expect(syntheticText([live, fake])).toMatch(/^1 of 2 cameras/);
  });

  it("does not trust a live source that is flagged synthetic", () => {
    expect(syntheticText([entry("live_izum", true)])).toMatch(/SYNTHETIC/);
  });
});

describe("camera review", () => {
  const review = {
    verdict: "offline_at_source",
    checked_at: "2026-12-24",
    note: "no picture",
  } as const;
  it("says that a camera without data is offline at the source, with the date", () => {
    const e = { view: cam(3, { state: null, observation: null, review }), receivedAt: T0 };
    expect(healthGroup(e as CameraEntry, T0)).toBe("down");
    expect(reviewText(e.view)).toEqual({
      verdict: "No picture from the municipality",
      date: "2026-12-24",
    });
  });
  it("does not hide data that arrives later", () => {
    const e = { view: cam(3, { review }), receivedAt: T0 };
    expect(healthGroup(e as CameraEntry, T0)).not.toBe("down");
    expect(reviewText(cam(4))).toBeNull();
  });
});
