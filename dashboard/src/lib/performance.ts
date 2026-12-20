// GET /system/performance (ADR 0011): measured by the backend and the broker. null = not measured.
export interface Summary {
  n: number;
  median_ms: number;
  p95_ms: number;
}
export interface Performance {
  window_s: number;
  backend: {
    uptime_s: number;
    message_handling: Summary | null;
    ws_fanout: Summary | null;
    ws_clients: number;
    cpu_pct: number | null;
    memory_mb: number | null;
    messages_rejected: number;
    errors: number;
  };
  commands: { bridge_to_backend: Summary | null; backend_to_controller_ack: Summary | null };
  mqtt: { broker: Record<string, number> | null; topics_per_s: Record<string, number> };
}
export interface EdgeBenchmark {
  source: string;
  date: string;
  device: string;
  target_ms: number;
  runtimes: { runtime: string; p50_ms?: number; p95_ms?: number; pending?: string }[];
}

export const NOT_MEASURED = "not measured yet";
export const ms = (x: number | null | undefined): string =>
  x == null ? NOT_MEASURED : `${x < 10 ? x.toFixed(2) : x.toFixed(0)} ms`;
export const summaryText = (s: Summary | null): string =>
  s ? `${ms(s.median_ms)} median, ${ms(s.p95_ms)} p95 (${s.n} samples)` : NOT_MEASURED;

export function duration(s: number): string {
  const h = Math.floor(s / 3600);
  const m = Math.floor((s % 3600) / 60);
  return h ? `${h} h ${m} min` : m ? `${m} min ${Math.floor(s % 60)} s` : `${Math.floor(s)} s`;
}
