export const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";
export const WS_URL = API_URL.replace(/^http/, "ws") + "/ws";

// Edge-latency targets from the proposal (section 7).
export const LATENCY_TARGET_MS = 85;
export const LATENCY_LIMIT_MS = 100;
