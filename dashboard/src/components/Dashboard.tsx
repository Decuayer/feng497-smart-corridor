"use client";

import { useState } from "react";
import { AreaPanel } from "@/components/AreaPanel";
import { AnalyticsTab } from "@/components/tabs/AnalyticsTab";
import { CameraTwinTab } from "@/components/tabs/CameraTwinTab";
import { GreenWaveTab } from "@/components/tabs/GreenWaveTab";
import { LiveTab } from "@/components/tabs/LiveTab";
import { OverviewTab } from "@/components/tabs/OverviewTab";
import { ReplayTab } from "@/components/tabs/ReplayTab";
import { ResultsTab } from "@/components/tabs/ResultsTab";
import { SystemTab } from "@/components/tabs/SystemTab";
import { logout, useSession } from "@/lib/auth";
import { API_URL } from "@/lib/config";
import { type Key, t, useLang } from "@/lib/i18n";
import { allAreas } from "@/lib/registry";
import { nextTheme, useTheme } from "@/lib/theme";
import { useCameraStream } from "@/lib/useCameraStream";
import { useTrafficStream } from "@/lib/useTrafficStream";

const TABS: Key[] = [
  "overview",
  "live",
  "analytics",
  "replay",
  "results",
  "greenwave",
  "camera",
  "system",
];

/** The shell: header, tabs, one WebSocket subscription shared by every tab. */
export function Dashboard() {
  const session = useSession();
  const traffic = useTrafficStream();
  const cams = useCameraStream();
  const [tab, setTab] = useState<Key>("overview");
  const [areaId, setAreaId] = useState("");
  const area = allAreas().find((a) => a.id === areaId);
  const [lang, setLang] = useLang();
  const [theme, setTheme] = useTheme();

  const onKey = (e: React.KeyboardEvent, i: number) => {
    const n = e.key === "ArrowRight" ? 1 : e.key === "ArrowLeft" ? -1 : 0;
    if (!n) return;
    const next = TABS[(i + n + TABS.length) % TABS.length];
    setTab(next);
    document.getElementById(`tab-${next}`)?.focus();
  };

  return (
    <main className="page">
      <header className="top">
        <div>
          <h1>{t(lang, "title")}</h1>
          <p className="sub">{t(lang, "subtitle")}</p>
        </div>
        <div className="top-right">
          {allAreas().length > 0 && (
            <select
              aria-label="Pilot area"
              value={area ? areaId : ""}
              onChange={(e) => setAreaId(e.target.value)}
            >
              <option value="">Alsancak – Konak (live)</option>
              {allAreas().map((a) => (
                <option key={a.id} value={a.id}>
                  {a.name}
                </option>
              ))}
            </select>
          )}
          <button className="btn btn-ghost" onClick={() => setLang(lang === "en" ? "tr" : "en")}>
            {t(lang, "language")}
          </button>
          <button
            className="btn btn-ghost"
            onClick={() => setTheme(nextTheme(theme))}
            aria-label={`${t(lang, "theme")}: ${theme}`}
          >
            {t(lang, "theme")}: {theme}
          </button>
          {session && (
            <div className="user">
              <span>{session.username}</span>
              <span className="badge">{session.role}</span>
              <button className="btn btn-ghost" onClick={logout}>
                Sign out
              </button>
            </div>
          )}
          <div className={traffic.connected ? "pill pill-ok" : "pill pill-bad"}>
            <span className="dot" /> {traffic.connected ? "Connected" : "Disconnected"}
          </div>
        </div>
      </header>

      {!traffic.connected && (
        <div className="banner">
          No connection to the backend at <code>{API_URL}</code>. Start it (<code>make demo</code>)
          and this page will reconnect by itself. Recorded tabs still work.
        </div>
      )}

      {area ? (
        <AreaPanel key={`${area.id}-${lang}`} area={area} />
      ) : (
        <>
          <nav className="tabs" role="tablist" aria-label="Sections">
            {TABS.map((k, i) => (
              <button
                key={k}
                id={`tab-${k}`}
                role="tab"
                aria-selected={tab === k}
                aria-controls={`panel-${k}`}
                tabIndex={tab === k ? 0 : -1}
                className={tab === k ? "tab tab-on" : "tab"}
                onClick={() => setTab(k)}
                onKeyDown={(e) => onKey(e, i)}
              >
                {t(lang, k)}
              </button>
            ))}
          </nav>

          <section
            key={lang}
            id={`panel-${tab}`}
            role="tabpanel"
            aria-labelledby={`tab-${tab}`}
            className="panel"
          >
            {tab === "overview" && (
              <OverviewTab runtime={traffic.runtime} onOpen={(k) => setTab(k as Key)} />
            )}
            {tab === "live" && <LiveTab traffic={traffic} cams={cams} />}
            {tab === "analytics" && <AnalyticsTab traffic={traffic} cams={cams} />}
            {tab === "system" && <SystemTab traffic={traffic} cams={cams} />}
            {tab === "replay" && <ReplayTab />}
            {tab === "greenwave" && <GreenWaveTab />}
            {tab === "camera" && <CameraTwinTab cams={cams} runtime={traffic.runtime} />}
            {tab === "results" && <ResultsTab />}
          </section>
        </>
      )}
    </main>
  );
}
