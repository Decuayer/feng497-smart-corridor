"use client";

import { useSyncExternalStore } from "react";

const listeners = new Set<() => void>();

/** A user preference in localStorage (language, theme), shared by every component. */
export function usePref<T extends string>(key: string, allowed: readonly T[], fallback: T) {
  const value = useSyncExternalStore(
    (cb) => {
      listeners.add(cb);
      return () => listeners.delete(cb);
    },
    () => {
      const v = localStorage.getItem(key) as T | null;
      return v && allowed.includes(v) ? v : fallback;
    },
    () => fallback,
  );
  const set = (v: T) => {
    localStorage.setItem(key, v);
    listeners.forEach((cb) => cb());
  };
  return [value, set] as const;
}
