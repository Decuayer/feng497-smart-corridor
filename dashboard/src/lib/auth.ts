"use client";

import { useSyncExternalStore } from "react";
import { API_BASE, API_URL, WS_URL } from "./config";

export const ROLES = ["viewer", "operator", "admin"] as const; // lowest to highest
export type Role = (typeof ROLES)[number];

export interface Session {
  token: string;
  username: string;
  role: Role;
  expiresAt: number; // ms since epoch
}

const KEY = "tcc.session";
const EXPIRED_MSG = "Your session expired. Please sign in again.";

let session: Session | null = null;
let loaded = false;
let notice: string | null = null; // shown on the login screen after an involuntary sign-out
let timer: ReturnType<typeof setTimeout> | undefined;
const listeners = new Set<() => void>();

const isSession = (s: unknown): s is Session => {
  const x = s as Session;
  return (
    !!x &&
    typeof x.token === "string" &&
    typeof x.username === "string" &&
    typeof x.expiresAt === "number" &&
    ROLES.includes(x.role)
  );
};

function load() {
  if (loaded || typeof window === "undefined") return;
  loaded = true;
  try {
    const raw = window.sessionStorage.getItem(KEY);
    if (!raw) return;
    const s: unknown = JSON.parse(raw);
    if (isSession(s) && s.expiresAt > Date.now()) {
      session = s;
      schedule();
    } else {
      window.sessionStorage.removeItem(KEY);
    }
  } catch {
    /* storage unavailable: start signed out */
  }
}

function schedule() {
  if (timer) clearTimeout(timer);
  if (session) {
    const ms = Math.min(Math.max(0, session.expiresAt - Date.now()), 2 ** 31 - 1);
    timer = setTimeout(() => setSession(null, EXPIRED_MSG), ms);
  }
}

function setSession(s: Session | null, why: string | null = null) {
  loaded = true;
  session = s;
  notice = s ? null : why;
  try {
    if (s) window.sessionStorage.setItem(KEY, JSON.stringify(s));
    else window.sessionStorage.removeItem(KEY);
  } catch {
    /* ignore */
  }
  schedule();
  listeners.forEach((f) => f());
}

export const getSession = (): Session | null => (load(), session);
export const getNotice = () => notice;
const subscribe = (fn: () => void) => {
  listeners.add(fn);
  return () => listeners.delete(fn);
};

/** undefined = not known yet (server render / first paint), null = signed out. */
export function useSession(): Session | null | undefined {
  return useSyncExternalStore(subscribe, getSession, () => undefined);
}

export async function login(username: string, password: string): Promise<void> {
  let res: Response;
  try {
    res = await fetch(`${API_BASE}/auth/login`, {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify({ username, password }),
    });
  } catch {
    throw new Error(`Cannot reach the backend at ${API_URL}.`);
  }
  if (res.status === 429) throw new Error("Too many failed attempts. Wait a minute and try again.");
  if (res.status === 401) throw new Error("Wrong username or password.");
  if (!res.ok) throw new Error(`Login failed (HTTP ${res.status}).`);
  const j = await res.json();
  setSession({
    token: j.access_token,
    username: j.username,
    role: j.role,
    expiresAt: Date.now() + j.expires_in * 1000,
  });
}

/** Signs out here at once and revokes the token on the server (best effort). */
export function logout(): void {
  const s = session;
  setSession(null);
  if (s)
    fetch(`${API_BASE}/auth/logout`, {
      method: "POST",
      headers: { Authorization: `Bearer ${s.token}` },
    }).catch(() => {});
}

/** True if the signed-in user has this role or a higher one. */
export function hasRole(minimum: Role): boolean {
  const s = getSession();
  return !!s && ROLES.indexOf(s.role) >= ROLES.indexOf(minimum);
}

/** fetch() against the backend with the login token attached. A 401 signs the user out. */
export async function apiFetch(path: string, init: RequestInit = {}): Promise<Response> {
  const s = getSession();
  const headers = new Headers(init.headers);
  if (s) headers.set("Authorization", `Bearer ${s.token}`);
  const res = await fetch(`${API_BASE}${path}`, { ...init, headers });
  if (res.status === 401 && s) setSession(null, EXPIRED_MSG);
  return res;
}

/** WebSocket URL carrying a fresh one-time ticket (the real token never goes in a URL). */
export async function getWsUrl(): Promise<string | null> {
  const res = await apiFetch("/auth/ws-ticket", { method: "POST" });
  if (!res.ok) return null;
  const { ticket } = (await res.json()) as { ticket: string };
  return `${WS_URL}?ticket=${encodeURIComponent(ticket)}`;
}
