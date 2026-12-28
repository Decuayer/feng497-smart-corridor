import type {
  CameraClassCounts,
  CameraDetection,
  CameraFlow,
  CameraIntersectionLink,
  CameraLane,
  CameraModel,
  CameraState,
  CameraTiming,
  ControllerState,
  OperatorBriefing,
  VehicleCounts,
} from "./contracts";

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
  sim_time_s?: number;
  data?: Record<string, unknown>;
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
  msgRate: number;
}

// ---- live IZUM cameras: observability only, never used for signal control ------------------
// The backend's camera view (backend/app/models.py), built from the generated contract types.

/** The edge's states, plus STALE: the backend has had no observation for CAMERA_STALE_AFTER_S. */
export type CameraViewState = CameraState | "STALE";

export interface CameraProvenance {
  source: "live_izum" | "recorded_izum" | "synthetic";
  synthetic: boolean;
  label: "LIVE · IZUM camera" | "RECORDED · IZUM camera" | "SYNTHETIC";
}

/** A lane of the camera's ROI, from shared/contracts/registry/cameras.json. */
export interface CameraLaneInfo {
  index: number;
  lane_id: string;
  lane_map_id: string | null;
  approach: string;
  direction: CameraLane["direction"];
  description: string;
}

export type CameraLaneReading = CameraLaneInfo &
  Pick<CameraLane, "count" | "stopped" | "queue_m" | "queue_method" | "by_class">;

export interface CameraObservationView {
  ts: string;
  frame_captured_at: string;
  /** Only for a replayed recording: when the picture was really taken. */
  recorded_at?: string | null;
  frame_age_ms: number;
  /** null = the model cannot detect the class: "not detectable", never 0. */
  counts_by_class: CameraClassCounts;
  /** Whole picture; null or missing = could not be estimated (one picture), never 0. */
  stopped?: number | null;
  lanes: CameraLaneReading[];
  model: CameraModel;
  timing: CameraTiming;
}

/** How the edge samples the camera (camera fleet, ADR 0007). */
export interface CameraSampling {
  mode: "stream" | "snapshot";
  expected_interval_s: number;
}

export interface CameraReview {
  verdict: "counted" | "usable" | "unsuitable" | "offline_at_source";
  checked_at: string;
  note: string;
}

/** GET /cameras, snapshot.cameras and the `camera` WebSocket event. */
export interface CameraView {
  camera_id: string;
  display_name: string;
  registered: boolean;
  location: { lat: number; lon: number } | null;
  intersection: CameraIntersectionLink | null;
  view_verified: boolean;
  queue_is_estimate: boolean;
  lanes: CameraLaneInfo[];
  /** Camera fleet fields; optional so an older backend still works. */
  has_roi?: boolean;
  /** null = a stream at about 2 Hz. */
  sampling?: CameraSampling | null;
  priority_tier?: 1 | 2 | 3 | null;
  /** What was concluded from the camera's picture; null = never reviewed. */
  review?: CameraReview | null;
  /** The backend flags the camera STALE after this long without an observation. */
  stale_after_s?: number;
  provenance: CameraProvenance | null;
  state: CameraViewState | null;
  reported_state: CameraViewState | null;
  fps: number | null;
  availability: number | null;
  stale: boolean;
  last_seen: string | null;
  age_s: number | null;
  observation: CameraObservationView | null;
  /** Latest count bins (vehicles that passed); absent/null without tracking. */
  flow?: CameraFlowLatest | null;
}

export interface CameraFlowLatest {
  last_1min: CameraFlow | null;
  last_5min: CameraFlow | null;
}

/** GET /cameras/{id}: also the boxes of the latest picture (numbers only). */
export interface CameraDetail extends CameraView {
  detections: CameraDetection[];
}

/** The `camera_health` WebSocket event. */
export interface CameraHealthEvent {
  camera_id: string;
  state: CameraViewState | null;
  previous: CameraViewState | null;
  reason: string | null;
  stale: boolean;
  availability: number | null;
  last_seen: string | null;
  provenance: CameraProvenance | null;
}

/** GET /cameras/{id}/history: one lane, 1 Hz. */
export interface CameraHistoryPoint {
  ts: string;
  count: number;
  /** null = could not be estimated, never 0. */
  stopped: number | null;
  queue_m: number | null;
}
