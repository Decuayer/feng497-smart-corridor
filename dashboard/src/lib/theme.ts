"use client";

import { useEffect } from "react";
import { usePref } from "./prefs";

export type Theme = "system" | "light" | "dark";

/** Light / dark / system, kept in localStorage; applied as <html data-theme>. */
export function useTheme(): readonly [Theme, (t: Theme) => void] {
  const [theme, setTheme] = usePref<Theme>("theme", ["system", "light", "dark"], "system");
  useEffect(() => {
    const root = document.documentElement;
    if (theme === "system") delete root.dataset.theme;
    else root.dataset.theme = theme;
  }, [theme]);
  return [theme, setTheme];
}

export function nextTheme(t: Theme): Theme {
  return t === "system" ? "light" : t === "light" ? "dark" : "system";
}
