import type { ControllerState, OperatorBriefing, VehicleCounts } from "./contracts";

/** Compass side, plus a number for a second arm: N, NE, E2... See approaches.ts. */
export type Approach = string;

export interface Reading {
  ts: string;
  intersection_id: string;
  approach: Approach;
  queue_length_m: number;
  occupancy_pct: number;
  vehicle_counts: VehicleCounts;
  inference_ms: number | null;
}

export type Status = "online" | "stale" | "offline";

export interface IntersectionView {
  intersection_id: string;
  status: Status;
  approaches: Record<Approach, Reading>;
  total_queue_m: number;
}

export interface Emergency {
  ts: string;
  request_id: string;
  vehicle_id: string;
  kind: string;
  lat: number | null;
  lon: number | null;
  next_intersections: string[];
  active: boolean;
}

/** Last accepted command and last controller report of one light. */
export interface Signal {
  intersection_id: string;
  requested_phase?: string;
  command_mode?: string;
  issuer?: string;
  correlation_id?: string;
  controller?: Pick<ControllerState, "mode"> & Partial<ControllerState>;
}

export interface LogEvent {
  event_id: string;
  ts: string;
  component: string;
  severity: string;
  event_type: string;
  message: string;
  intersection_id?: string;
  correlation_id: string;
}

export type Briefing = OperatorBriefing & { briefing_id: string; ts: string };

export interface Metrics {
  uptime_s: number;
  messages_ingested: number;
  messages_rejected: number;
  intersections: number;
  online: number;
  stale: number;
  offline: number;
  avg_total_queue_m: number;
  active_emergencies: number;
}

/** One sample per second, kept in a rolling window for the time-series charts. */
export interface HistoryPoint {
  t: number;
  label: string;
  queues: Record<string, number>; // intersection_id -> total queue (m)
  avgQueue: number;
  avgLatency: number | null;
  maxLatency: number | null;
  msgRate: number;
}

export interface KpiItem {
  id: string;
  label: string;
  unit: string;
  baseline: number;
  target: number;
  measured: number | null;
}
