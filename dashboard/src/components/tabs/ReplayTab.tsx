"use client";

import { useEffect, useRef, useState } from "react";
import { Card, Empty } from "@/components/Card";
import { loadReplay, mean, type Replay, vehiclesAt } from "@/lib/replay";

const LABEL: Record<string, string> = {
  fixed_time: "Fixed-time (today)",
  webster: "Webster",
  dqn: "DQN (AI)",
  ippo: "IPPO (AI)",
};

/** Two synchronised canvases: the same traffic under two controllers (recorded simulation). */
export function ReplayTab() {
  const [data, setData] = useState<Replay | null | undefined>(undefined);
  const [playing, setPlaying] = useState(true);
  const [speed, setSpeed] = useState(4);
  const [t, setT] = useState(0);
  const tRef = useRef(0);
  const canvases = useRef<(HTMLCanvasElement | null)[]>([]);

  useEffect(() => {
    loadReplay()
      .then(setData)
      .catch(() => setData(null));
  }, []);

  useEffect(() => {
    if (!data) return;
    let raf = 0;
    let last = performance.now();
    let shown = -1;
    const dark = () =>
      document.documentElement.dataset.theme === "dark" ||
      (!document.documentElement.dataset.theme &&
        matchMedia("(prefers-color-scheme: dark)").matches);
    const draw = (now: number) => {
      const dt = (now - last) / 1000;
      last = now;
      if (playing) tRef.current = (tRef.current + dt * speed) % data.meta.window_s;
      const [w, h] = data.meta.size_m;
      const isDark = dark();
      data.meta.controllers.forEach((c, k) => {
        const cv = canvases.current[k];
        const ctx = cv?.getContext("2d");
        if (!cv || !ctx) return;
        const s = Math.min(cv.width / w, cv.height / h);
        ctx.fillStyle = isDark ? "#0f1318" : "#f4f5f7";
        ctx.fillRect(0, 0, cv.width, cv.height);
        ctx.strokeStyle = isDark ? "#3a4552" : "#c3cad3";
        ctx.lineWidth = 2;
        for (const r of data.roads) {
          ctx.beginPath();
          for (let i = 0; i + 1 < r.length; i += 2) {
            const x = r[i] * s;
            const y = cv.height - r[i + 1] * s;
            if (i === 0) ctx.moveTo(x, y);
            else ctx.lineTo(x, y);
          }
          ctx.stroke();
        }
        for (const [x, y, stopped] of vehiclesAt(data.runs[c], tRef.current)) {
          ctx.fillStyle = stopped ? "#d1242f" : isDark ? "#6ea0ff" : "#2f6fdb";
          ctx.fillRect(x * s - 2, cv.height - y * s - 2, 4, 4);
        }
      });
      const whole = Math.floor(tRef.current);
      if (whole !== shown) {
        shown = whole;
        setT(whole);
      }
      raf = requestAnimationFrame(draw);
    };
    raf = requestAnimationFrame(draw);
    return () => cancelAnimationFrame(raf);
  }, [data, playing, speed]);

  if (data === undefined) return <Empty>Loading the recorded simulation…</Empty>;
  if (data === null)
    return (
      <Empty>
        No replay data yet. Generate it with <code>make presentation</code> (or{" "}
        <code>python -m corridor_ai.reporting.demo_data replay</code>).
      </Empty>
    );

  const [a, b] = data.meta.controllers;
  return (
    <Card
      title="Before / after: the same traffic, two controllers"
      sub={`Recorded SUMO run, ${data.meta.fixture}, seed ${data.meta.seed}, ${data.meta.window_s} s after the warm-up. Blue = moving, red = stopped. Source: ${data.meta.source}.`}
    >
      <div className="map-tools">
        <button className="btn" onClick={() => setPlaying((p) => !p)} aria-pressed={playing}>
          {playing ? "Pause" : "Play"}
        </button>
        <label>
          Speed{" "}
          <select value={speed} onChange={(e) => setSpeed(Number(e.target.value))}>
            {[1, 2, 4, 8, 16].map((s) => (
              <option key={s} value={s}>
                ×{s}
              </option>
            ))}
          </select>
        </label>
        <input
          type="range"
          min={0}
          max={data.meta.window_s - 1}
          value={t}
          aria-label="Time in the recording"
          onChange={(e) => {
            tRef.current = Number(e.target.value);
            setT(Number(e.target.value));
          }}
        />
        <span>
          {t} / {data.meta.window_s} s
        </span>
      </div>
      <div className="grid g-2">
        {[a, b].map((c, k) => {
          const run = data.runs[c];
          return (
            <figure key={c} className="replay">
              <figcaption>
                <strong>{LABEL[c] ?? c}</strong>
                {run.controller_used !== c && ` (ran ${run.controller_used}: checkpoint missing)`} ·
                stopped now {run.halted[t] ?? 0} · mean speed {run.mean_speed_kmh[t] ?? 0} km/h ·
                window mean stopped {mean(run.halted).toFixed(0)}
              </figcaption>
              <canvas
                ref={(el) => {
                  canvases.current[k] = el;
                }}
                width={560}
                height={600}
                role="img"
                aria-label={`Vehicles under ${LABEL[c] ?? c}`}
              />
            </figure>
          );
        })}
      </div>
    </Card>
  );
}
