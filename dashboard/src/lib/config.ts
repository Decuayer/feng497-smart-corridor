export const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";
/** Versioned REST base. */
export const API_BASE = `${API_URL}/api/v1`;
export const WS_URL = API_BASE.replace(/^http/, "ws") + "/ws";

// Edge-latency targets from the proposal (section 7).
export const LATENCY_TARGET_MS = 85;
export const LATENCY_LIMIT_MS = 100;
