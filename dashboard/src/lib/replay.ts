/** The replay file of corridor_ai.reporting.demo_data (simulation output, 1 Hz). */
export interface ReplayRun {
  controller_used: string;
  /** per second: flat [id, x, y, stopped, ...], metres from the area's corner */
  frames: number[][];
  halted: number[];
  mean_speed_kmh: number[];
  safety_violations: number;
}
export interface Replay {
  meta: {
    fixture: string;
    seed: number;
    start_s: number;
    window_s: number;
    size_m: [number, number];
    controllers: string[];
    source: string;
  };
  roads: number[][];
  runs: Record<string, ReplayRun>;
}

/** Load and unzip /data/replay.json.gz in the browser. */
export async function loadReplay(url = "/data/replay.json.gz"): Promise<Replay | null> {
  const res = await fetch(url);
  if (!res.ok || !res.body) return null;
  const type = res.headers.get("content-type") ?? "";
  // A server may already have decoded it (Content-Encoding: gzip): then it is plain JSON.
  if (type.includes("json") && !url.endsWith(".gz")) return (await res.json()) as Replay;
  const bytes = new Uint8Array(await res.arrayBuffer());
  const text =
    bytes[0] === 0x1f && bytes[1] === 0x8b
      ? await new Response(
          new Blob([bytes]).stream().pipeThrough(new DecompressionStream("gzip")),
        ).text()
      : new TextDecoder().decode(bytes);
  return JSON.parse(text) as Replay;
}

function frame(run: ReplayRun, i: number): Map<number, [number, number, boolean]> {
  const f = run.frames[Math.max(0, Math.min(run.frames.length - 1, i))] ?? [];
  const m = new Map<number, [number, number, boolean]>();
  for (let k = 0; k + 3 < f.length; k += 4) m.set(f[k], [f[k + 1], f[k + 2], f[k + 3] === 1]);
  return m;
}

/**
 * Vehicles at time t (seconds into the window, fractional), moved linearly between the two
 * recorded seconds; a vehicle that appears or leaves is drawn at its recorded position.
 */
export function vehiclesAt(run: ReplayRun, t: number): [number, number, boolean][] {
  const i = Math.floor(Math.max(0, t));
  const a = frame(run, i);
  const b = frame(run, i + 1);
  const w = Math.max(0, Math.min(1, t - i));
  const out: [number, number, boolean][] = [];
  for (const [id, [x, y, s]] of a) {
    const n = b.get(id);
    out.push(n ? [x + (n[0] - x) * w, y + (n[1] - y) * w, s] : [x, y, s]);
  }
  return out;
}

/** Mean over the window, for the side-by-side numbers. */
export function mean(values: number[]): number {
  return values.length ? values.reduce((s, v) => s + v, 0) / values.length : 0;
}
