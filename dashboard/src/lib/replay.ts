// Recordings of corridor_ai.reporting.replay_v2 (simulation output): 1 Hz vehicle positions in
// gzipped one-minute chunks, loaded when the player needs them.
export const STOPPED_KMH = 5;
export const SLOW_KMH = 20;
const DM = 10; // positions are in decimetres

export interface Frame {
  n: number;
  id: Uint16Array;
  x: Uint16Array;
  y: Uint16Array;
  kmh: Uint8Array;
}
export type SeriesName =
  | "vehicles"
  | "waiting_outside"
  | "throughput_veh_h"
  | "total_delay_veh_h"
  | "co2_kg"
  | "mean_speed_kmh"
  | "production_veh_km_h"
  | "spillback_lights";
export interface ReplayRun {
  /** one value per `sample_s` seconds */
  series: Record<SeriesName, number[]>;
  /** one letter (A–F, "-") per light and sample */
  los: string[];
  safety_violations: number;
  ids: number;
}
export interface ReplayMeta {
  scenario: string;
  seed: number;
  window_s: number;
  chunk_s: number;
  sample_s: number;
  critical_vehicles: number | null; // null: never measured for this network
  source: string;
  size_m: [number, number];
  lights: [number, number][];
  /** [lanes, x, y, x, y, ...] in metres */
  roads: number[][];
  runs: Record<string, ReplayRun>;
}

export async function gunzip(bytes: Uint8Array<ArrayBuffer>): Promise<Uint8Array<ArrayBuffer>> {
  // A server may already have decoded it (Content-Encoding: gzip).
  if (bytes[0] !== 0x1f || bytes[1] !== 0x8b) return bytes;
  const stream = new Blob([bytes]).stream().pipeThrough(new DecompressionStream("gzip"));
  return new Uint8Array(await new Response(stream).arrayBuffer());
}

const BASE = "/data/replay";
/** Folder of an area's recordings; "" is the Alsancak–Konak network. */
const dir = (area: string) => (area ? `${area}/` : "");
async function get(path: string): Promise<Uint8Array<ArrayBuffer> | null> {
  const res = await fetch(`${BASE}/${path}`);
  return res.ok ? gunzip(new Uint8Array(await res.arrayBuffer())) : null;
}

/** Scenario -> recorded strategies; null when nothing was recorded. */
export async function loadIndex(area = ""): Promise<Record<string, string[]> | null> {
  const res = await fetch(`${BASE}/${dir(area)}index.json`);
  return res.ok ? ((await res.json()) as Record<string, string[]>) : null;
}
export async function loadMeta(scenario: string, area = ""): Promise<ReplayMeta | null> {
  const b = await get(`${dir(area)}${scenario}/meta.json.gz`);
  return b && (JSON.parse(new TextDecoder().decode(b)) as ReplayMeta);
}

/** Per second: uint16 n, n ids, n x, n y (uint16, little endian), n speeds (uint8). */
export function decodeChunk(raw: Uint8Array<ArrayBuffer>): Frame[] {
  const out: Frame[] = [];
  // slice() copies, so an odd offset is no problem for the 16-bit arrays
  const u16 = (at: number, n: number) => new Uint16Array(raw.buffer.slice(at, at + 2 * n));
  let p = raw.byteOffset;
  const end = raw.byteOffset + raw.byteLength;
  while (p + 2 <= end) {
    const n = u16(p, 1)[0];
    p += 2;
    const [id, x, y] = [u16(p, n), u16(p + 2 * n, n), u16(p + 4 * n, n)];
    const kmh = new Uint8Array(raw.buffer.slice(p + 6 * n, p + 7 * n));
    p += 7 * n;
    out.push({ n, id, x, y, kmh });
  }
  return out;
}

/** Loads the chunk at the playhead and the next one; older chunks are dropped. */
export class ChunkLoader {
  private chunks = new Map<number, Frame[] | "loading">();
  private next = new Int32Array(65536); // id -> row in the following second

  constructor(
    private meta: Pick<ReplayMeta, "scenario" | "chunk_s" | "window_s">,
    private strategy: string,
    private fetchChunk = (path: string) => get(path),
    private area = "",
  ) {}

  private need(k: number) {
    if (k * this.meta.chunk_s >= this.meta.window_s || this.chunks.has(k)) return;
    this.chunks.set(k, "loading");
    this.fetchChunk(
      `${dir(this.area)}${this.meta.scenario}/${encodeURIComponent(this.strategy)}/${k}.bin.gz`,
    )
      .then((b) => (b ? this.chunks.set(k, decodeChunk(b)) : this.chunks.delete(k)))
      .catch(() => this.chunks.delete(k));
  }

  frame(second: number): Frame | null {
    const c = this.chunks.get(Math.floor(second / this.meta.chunk_s));
    return Array.isArray(c) ? (c[second % this.meta.chunk_s] ?? null) : null;
  }

  /** Loads what is needed around t; false while the current second is not there yet. */
  prepare(t: number): boolean {
    const k = Math.floor(t / this.meta.chunk_s);
    this.need(k);
    this.need(k + 1);
    for (const old of this.chunks.keys()) if (old < k - 1 || old > k + 2) this.chunks.delete(old);
    return this.frame(Math.floor(t)) !== null;
  }

  /** Calls `draw` with metres for every vehicle, moved smoothly between two seconds. */
  each(t: number, draw: (x: number, y: number, kmh: number) => void) {
    const i = Math.floor(t);
    const a = this.frame(i);
    if (!a) return;
    const b = this.frame(i + 1);
    const w = t - i;
    if (b) for (let k = 0; k < b.n; k++) this.next[b.id[k]] = k + 1;
    for (let k = 0; k < a.n; k++) {
      const j = b ? this.next[a.id[k]] - 1 : -1;
      const x = j < 0 || !b ? a.x[k] : a.x[k] + (b.x[j] - a.x[k]) * w;
      const y = j < 0 || !b ? a.y[k] : a.y[k] + (b.y[j] - a.y[k]) * w;
      draw(x / DM, y / DM, a.kmh[k]);
    }
    if (b) for (let k = 0; k < b.n; k++) this.next[b.id[k]] = 0;
  }
}

/** The value shown at second t (samples are taken every `sample_s` s, the first after one). */
export function valueAt(values: number[], t: number, sampleS: number): number | null {
  if (!values.length) return null;
  return values[Math.max(0, Math.min(values.length - 1, Math.floor(t / sampleS) - 1))];
}

/** Scenario names in the further pilot areas, whose traffic is assumed. */
export const AREA_SCENARIO: Record<string, string> = {
  am_peak_100: "Morning peak",
  pm_peak_100: "Evening peak", // here with the right factor, unlike in Alsancak–Konak
  offpeak: "Off-peak",
};

export const STRATEGY_LABEL: Record<string, string> = {
  b0: "B0 Fixed-time (today)",
  b1: "B1 Optimised fixed plans",
  b2: "B2 Actuated",
  s1_cyclic: "S1 Max-pressure, fixed order",
  s1_acyclic: "S1 Max-pressure",
  s1_fair: "S1-fair",
  s3_select: "S3-select (learned choice of lights)",
  s2_dqn: "S2 DQN (AI)",
  s2_ippo: "S2 IPPO (AI)",
  s3: "S3 MARL v2 (AI)",
  s3_no_hold: "S3 without hold",
  s3_queue_reward: "S3 with queue reward",
  s3_no_spillback: "S3 without spillback penalty",
  s3_no_curriculum: "S3 without curriculum",
};
const MEASURE: Record<string, string> = {
  bus_bays: "bus bays",
  ban_left_cankaya: "no left turn at Çankaya",
  street_package: "both street works",
};
/** "s1_acyclic|bus_bays" -> "bus bays" */
export const measureLabel = (name: string): string => {
  const m = name.split("|")[1] ?? "";
  return MEASURE[m] ?? m.replace(/_/g, " ");
};
const SCOPE: Record<string, string> = {
  six: "six pilots only",
  corridor: "corridor lights only",
};
/** "s1_acyclic@six+guard|bus_bays" -> "S1 Max-pressure (six pilots only) + spillback guard + bus bays" */
export function strategyLabel(name: string): string {
  const [head, ...plus] = name.split("|")[0].split("+");
  const [base, scope] = head.split("@");
  const extra = plus.map((p) => ({ guard: "spillback guard", gate: "gating" })[p] ?? p);
  return [
    `${STRATEGY_LABEL[base] ?? base}${scope && SCOPE[scope] ? ` (${SCOPE[scope]})` : ""}`,
    ...extra,
    ...(name.includes("|") ? [measureLabel(name)] : []),
  ].join(" + ");
}
