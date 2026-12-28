"use client";

import { useEffect } from "react";
import { usePref } from "./prefs";

export type Lang = "en" | "tr";

const T = {
  en: {
    overview: "Overview",
    live: "Live control",
    analytics: "Congestion",
    system: "System performance",
    replay: "Before / after",
    greenwave: "Green wave",
    camera: "Camera → twin",
    results: "Results",
    title: "Izmir Smart Corridor",
    subtitle: "AI signal control and emergency green corridor, Alsancak – Konak (simulation)",
    theme: "Theme",
    language: "Türkçe",
  },
  tr: {
    overview: "Genel bakış",
    live: "Canlı kontrol",
    analytics: "Tıkanıklık",
    system: "Sistem performansı",
    replay: "Önce / sonra",
    greenwave: "Yeşil dalga",
    camera: "Kamera → ikiz",
    results: "Sonuçlar",
    title: "İzmir Akıllı Koridor",
    subtitle:
      "Yapay zekâ ile sinyal kontrolü ve acil durum yeşil koridoru, Alsancak – Konak (simülasyon)",
    theme: "Tema",
    language: "English",
  },
} as const;

export type Key = keyof (typeof T)["en"];

export function t(lang: Lang, key: Key): string {
  return T[lang][key];
}

/** Language choice, kept in localStorage. English by default. */
export function useLang(): readonly [Lang, (l: Lang) => void] {
  const [lang, setLang] = usePref<Lang>("lang", ["en", "tr"], "en");
  useEffect(() => {
    document.documentElement.lang = lang;
  }, [lang]);
  return [lang, setLang];
}
