"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import {
  CartesianGrid,
  Legend,
  ReferenceLine,
  ResponsiveContainer,
  Scatter,
  ScatterChart,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { Card, Empty } from "@/components/Card";
import { SCENARIOS } from "@/lib/aiControl";
import { axisProps, legendStyle, tooltipStyle } from "@/lib/chartStyle";
import {
  AREA_SCENARIO,
  ChunkLoader,
  loadIndex,
  loadMeta,
  type ReplayMeta,
  type SeriesName,
  SLOW_KMH,
  STOPPED_KMH,
  strategyLabel,
  valueAt,
} from "@/lib/replay";
import { clock, fmt, LOS_TONE, type Los } from "@/lib/simMetrics";

const DEFAULT_SCENARIO = "pm_peak_100";
const ZOOM = 3.5;
const LOS_FILL = { ok: "#1a7f37", warn: "#9a6700", bad: "#cf222e", muted: "#57606a" } as const;
const THEME = {
  light: {
    ground: "#f4f5f7",
    road: "#d3d8df",
    moving: "#257de0",
    slow: "#d9730d",
    stop: "#c4162a",
  },
  dark: { ground: "#0f1318", road: "#2c3541", moving: "#6aabf1", slow: "#f2a45c", stop: "#ff6b63" },
};
const COUNTERS: { id: SeriesName; label: string; unit: string; less: boolean }[] = [
  { id: "vehicles", label: "In the network", unit: "veh", less: true },
  { id: "waiting_outside", label: "Waiting to enter", unit: "veh", less: true },
  { id: "throughput_veh_h", label: "Finished trips (5 min)", unit: "veh/h", less: false },
  { id: "total_delay_veh_h", label: "Total delay so far", unit: "veh-h", less: true },
  { id: "mean_speed_kmh", label: "Network speed", unit: "km/h", less: false },
  { id: "spillback_lights", label: "Lights with spillback", unit: "", less: true },
];

const isDark = () =>
  document.documentElement.dataset.theme === "dark" ||
  (!document.documentElement.dataset.theme && matchMedia("(prefers-color-scheme: dark)").matches);

/** Two synchronised recordings of the same traffic under two strategies (simulation). */
export function ReplayTab({ area = "" }: { area?: string }) {
  const [index, setIndex] = useState<Record<string, string[]> | null | undefined>(undefined);
  const [scenario, setScenario] = useState("");
  const [meta, setMeta] = useState<ReplayMeta | null>(null);
  const [pair, setPair] = useState<[string, string]>(["", ""]);

  useEffect(() => {
    loadIndex(area)
      .then((i) => {
        setIndex(i);
        const all = Object.keys(i ?? {});
        setScenario(all.includes(DEFAULT_SCENARIO) ? DEFAULT_SCENARIO : (all[0] ?? ""));
      })
      .catch(() => setIndex(null));
  }, [area]);
  useEffect(() => {
    if (!scenario) return;
    let live = true;
    loadMeta(scenario, area)
      .then((m) => {
        if (!live || !m) return;
        const s = Object.keys(m.runs); // the first is today's plans, the last the package
        setPair([s[0], s[s.length - 1]]);
        setMeta(m);
      })
      .catch(() => {});
    return () => {
      live = false;
    };
  }, [scenario, area]);

  if (index === undefined) return <Empty>Loading the recorded simulation…</Empty>;
  if (!index || !Object.keys(index).length)
    return (
      <Empty>
        No recordings yet. Make them with <code>make presentation</code> (or{" "}
        <code>python -m corridor_ai.reporting.replay_v2</code>).
      </Empty>
    );
  return (
    <Card
      title="Before / after: the same traffic, two strategies"
      sub={
        meta
          ? `Recorded simulation, seed ${meta.seed}, ${meta.window_s / 60} min from the moment the strategy takes over. Source: ${meta.source}.`
          : "Loading…"
      }
      right={
        <select
          aria-label="Scenario"
          value={scenario}
          onChange={(e) => setScenario(e.target.value)}
        >
          {Object.keys(index).map((s) => (
            <option key={s} value={s}>
              {/* "counted" holds for the core network only */}
              {(area ? AREA_SCENARIO[s] : SCENARIOS.find((x) => x.id === s)?.label) ?? s}
            </option>
          ))}
        </select>
      }
    >
      {meta && pair[0] && (
        <Player
          key={`${meta.scenario}-${pair.join("-")}`}
          meta={meta}
          area={area}
          pair={pair}
          onPair={setPair}
        />
      )}
    </Card>
  );
}

function Player({
  meta,
  area,
  pair,
  onPair,
}: {
  meta: ReplayMeta;
  area: string;
  pair: [string, string];
  onPair: (p: [string, string]) => void;
}) {
  const [playing, setPlaying] = useState(
    () => !matchMedia("(prefers-reduced-motion: reduce)").matches,
  );
  const [speed, setSpeed] = useState(8);
  const [t, setT] = useState(0);
  const [loading, setLoading] = useState(true);
  const [focus, setFocus] = useState<[number, number] | null>(null); // metres
  const tRef = useRef(0);
  const canvases = useRef<(HTMLCanvasElement | null)[]>([]);
  const loaders = useMemo(
    () => pair.map((s) => new ChunkLoader(meta, s, undefined, area)),
    [meta, pair, area],
  );
  const [w, h] = meta.size_m;

  useEffect(() => {
    let raf = 0;
    let last = performance.now();
    let shown = -1;
    let wasReady = false;
    const ground: { key: string; img: HTMLCanvasElement }[] = [];
    const draw = (now: number) => {
      raf = requestAnimationFrame(draw);
      const dt = Math.min((now - last) / 1000, 0.25);
      last = now;
      // Both sides wait for each other, so they always show the same second.
      const ready = loaders.map((l) => l.prepare(tRef.current)).every(Boolean);
      if (ready !== wasReady) {
        wasReady = ready;
        setLoading(!ready);
      }
      if (!ready) return;
      if (playing) tRef.current = (tRef.current + dt * speed) % (meta.window_s - 1);
      const dark = isDark();
      const c = THEME[dark ? "dark" : "light"];
      loaders.forEach((loader, k) => {
        const cv = canvases.current[k];
        const ctx = cv?.getContext("2d");
        if (!cv || !ctx || !cv.clientWidth) return;
        const dpr = Math.min(devicePixelRatio || 1, 2);
        const cw = Math.round(cv.clientWidth * dpr);
        const ch = Math.round((cw * h) / w);
        if (cv.width !== cw || cv.height !== ch) {
          cv.width = cw;
          cv.height = ch;
        }
        const s = (cw / w) * (focus ? ZOOM : 1);
        // the clicked place in the middle, without leaving the area
        const half = cw / s / 2;
        const halfH = ch / s / 2;
        const ox = focus ? Math.min(Math.max(focus[0] - half, 0), w - 2 * half) : 0;
        const oy = focus ? Math.min(Math.max(focus[1] - halfH, 0), h - 2 * halfH) : 0;
        const px = (x: number) => (x - ox) * s;
        const py = (y: number) => ch - (y - oy) * s;
        // Roads do not change: draw them once per size, view and theme.
        const key = `${cw}-${ox}-${oy}-${s}-${dark}`;
        if (ground[k]?.key !== key) {
          const img = document.createElement("canvas");
          img.width = cw;
          img.height = ch;
          const g = img.getContext("2d")!;
          g.fillStyle = c.ground;
          g.fillRect(0, 0, cw, ch);
          g.strokeStyle = c.road;
          g.lineCap = "round";
          for (const r of meta.roads) {
            g.lineWidth = Math.max(1, r[0] * 3.2 * s);
            g.beginPath();
            for (let i = 1; i + 1 < r.length; i += 2) g.lineTo(px(r[i]), py(r[i + 1]));
            g.stroke();
          }
          ground[k] = { key, img };
        }
        ctx.drawImage(ground[k].img, 0, 0);
        const size = Math.max(2 * dpr, 4 * s); // a car is about 4 m
        const slots = [c.moving, c.slow, c.stop].map((fill) => ({ fill, path: new Path2D() }));
        loader.each(tRef.current, (x, y, kmh) => {
          const slot = slots[kmh < STOPPED_KMH ? 2 : kmh < SLOW_KMH ? 1 : 0];
          slot.path.rect(px(x) - size / 2, py(y) - size / 2, size, size);
        });
        for (const slot of slots) {
          ctx.fillStyle = slot.fill;
          ctx.fill(slot.path);
        }
        const los = meta.runs[pair[k]].los;
        const letters =
          los[Math.max(0, Math.min(los.length - 1, Math.floor(tRef.current / meta.sample_s) - 1))];
        const r = (focus ? 11 : 8) * dpr;
        ctx.font = `700 ${r * 1.25}px system-ui`;
        ctx.textAlign = "center";
        ctx.textBaseline = "middle";
        meta.lights.forEach(([x, y], i) => {
          const l = letters?.[i];
          if (!l || l === "-") return;
          ctx.beginPath();
          ctx.arc(px(x), py(y), r, 0, 7);
          ctx.fillStyle = LOS_FILL[LOS_TONE[l as Los]];
          ctx.fill();
          ctx.fillStyle = "#ffffff";
          ctx.fillText(l, px(x), py(y) + 0.5 * dpr);
        });
      });
      const sample = Math.floor(tRef.current / meta.sample_s);
      if (sample !== shown) {
        shown = sample;
        setT(Math.floor(tRef.current));
      }
    };
    raf = requestAnimationFrame(draw);
    return () => cancelAnimationFrame(raf);
  }, [loaders, meta, pair, playing, speed, focus, w, h]);

  const zoomAt = (e: React.MouseEvent<HTMLCanvasElement>) => {
    if (focus) return setFocus(null);
    const b = e.currentTarget.getBoundingClientRect();
    setFocus([((e.clientX - b.left) / b.width) * w, (1 - (e.clientY - b.top) / b.height) * h]);
  };
  const strategies = Object.keys(meta.runs);

  return (
    <>
      <div className="map-tools">
        <button className="btn" onClick={() => setPlaying((p) => !p)} aria-pressed={playing}>
          {playing ? "Pause" : "Play"}
        </button>
        <label>
          Speed{" "}
          <select value={speed} onChange={(e) => setSpeed(Number(e.target.value))}>
            {[1, 4, 8, 16, 32].map((s) => (
              <option key={s} value={s}>
                ×{s}
              </option>
            ))}
          </select>
        </label>
        <input
          type="range"
          className="grow"
          min={0}
          max={meta.window_s - 2}
          value={t}
          aria-label="Time in the recording"
          aria-valuetext={clock(t)}
          onChange={(e) => {
            tRef.current = Number(e.target.value);
            setT(Number(e.target.value));
          }}
        />
        <span className="nowrap">
          {clock(t)} / {clock(meta.window_s)} min
        </span>
        <span role="status">{loading ? "loading…" : ""}</span>
        {focus && (
          <button className="btn btn-ghost" onClick={() => setFocus(null)}>
            Show the whole area
          </button>
        )}
      </div>
      <div className="grid g-2">
        {pair.map((c, k) => (
          <figure key={k} className="replay">
            <figcaption>
              <select
                aria-label={k ? "Strategy on the right" : "Strategy on the left"}
                value={c}
                onChange={(e) => onPair(k ? [pair[0], e.target.value] : [e.target.value, pair[1]])}
              >
                {strategies.map((s) => (
                  <option key={s} value={s}>
                    {strategyLabel(s)}
                  </option>
                ))}
              </select>
            </figcaption>
            <canvas
              ref={(el) => {
                canvases.current[k] = el;
              }}
              style={{ aspectRatio: `${w} / ${h}` }}
              onClick={zoomAt}
              role="img"
              aria-label={`Vehicles under ${strategyLabel(c)}; the numbers are in the table below`}
            />
          </figure>
        ))}
      </div>
      <ul className="cam-legend" aria-label="Legend">
        <li>
          <span className="sq" style={{ background: "#257de0" }} /> over {SLOW_KMH} km/h
        </li>
        <li>
          <span className="sq" style={{ background: "#d9730d" }} /> {STOPPED_KMH}–{SLOW_KMH} km/h
        </li>
        <li>
          <span className="sq" style={{ background: "#c4162a" }} /> standing (under {STOPPED_KMH}{" "}
          km/h)
        </li>
        <li>letter = level of service of the light, A best, F over capacity</li>
        <li>click a place to zoom in</li>
      </ul>
      <div className="grid g-2 g-top">
        <div className="cam-table">
          <table className="table">
            <thead>
              <tr>
                <th scope="col">At {clock(t)} min</th>
                {pair.map((s, k) => (
                  <th key={k} scope="col" className="num">
                    {strategyLabel(s)}
                  </th>
                ))}
                <th scope="col">Right side is</th>
              </tr>
            </thead>
            <tbody>
              {COUNTERS.map((m) => {
                const [a, b] = pair.map((s) =>
                  valueAt(meta.runs[s].series[m.id], t, meta.sample_s),
                );
                const diff = a === null || b === null ? 0 : b - a;
                const d = fmt(Math.abs(diff)) === "0" ? 0 : diff; // what reads as 0 is the same
                const better = m.less ? d < 0 : d > 0;
                return (
                  <tr key={m.id}>
                    <th scope="row">
                      {m.label}
                      {m.unit && ` (${m.unit})`}
                    </th>
                    <td className="num">{a === null ? "–" : fmt(a)}</td>
                    <td className="num">{b === null ? "–" : fmt(b)}</td>
                    <td className={d ? (better ? "t-green" : "t-bad") : undefined}>
                      {d
                        ? `${fmt(Math.abs(d))} ${d < 0 ? "less" : "more"}, ${better ? "better" : "worse"}`
                        : "the same"}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
          <p className="sub">
            {area
              ? "How to read this: one recorded run per side with the same vehicles and seed. The table above has the comparison over many seeds."
              : "How to read this: one recorded run per side with the same vehicles and seed. It shows how the strategies behave; the proof over many seeds is in the Results tab."}
          </p>
        </div>
        {meta.critical_vehicles && (
          <Mfd meta={meta} critical={meta.critical_vehicles} pair={pair} t={t} />
        )}
      </div>
    </>
  );
}

/** Both runs on the MFD up to the playhead. */
function Mfd({
  meta,
  critical,
  pair,
  t,
}: {
  meta: ReplayMeta;
  critical: number;
  pair: [string, string];
  t: number;
}) {
  const upto = Math.max(1, Math.floor(t / meta.sample_s));
  const rows = (s: string) =>
    meta.runs[s].series.vehicles
      .map((v, i) => ({
        vehicles: v,
        production: meta.runs[s].series.production_veh_km_h[i],
      }))
      .slice(Math.max(0, upto - 120), upto);
  const max = Math.max(critical, ...pair.flatMap((s) => meta.runs[s].series.vehicles));
  return (
    <figure className="chart">
      <figcaption>
        Traffic moved for the vehicles in the network (MFD), last 10 min. Right of the critical line
        the streets block each other.
      </figcaption>
      <ResponsiveContainer width="100%" height={280}>
        <ScatterChart margin={{ top: 12, right: 16, bottom: 18, left: 8 }}>
          <CartesianGrid stroke="var(--grid)" />
          <XAxis
            type="number"
            dataKey="vehicles"
            name="Vehicles"
            domain={[0, Math.ceil(max / 500) * 500]}
            label={{
              value: "vehicles in the network",
              position: "insideBottom",
              offset: -10,
              fill: "var(--muted)",
              fontSize: 12,
            }}
            {...axisProps}
          />
          <YAxis
            type="number"
            dataKey="production"
            name="veh-km/h"
            width={60}
            domain={[0, "auto"]}
            {...axisProps}
          />
          <Tooltip {...tooltipStyle} />
          <Legend {...legendStyle} verticalAlign="top" />
          <ReferenceLine
            x={critical}
            stroke="var(--bad)"
            strokeDasharray="5 4"
            label={{ value: "critical", fill: "var(--text)", fontSize: 12, position: "insideTop" }}
          />
          {pair.map((s, k) => (
            <Scatter
              key={k}
              name={strategyLabel(s)}
              data={rows(s)}
              fill={`var(--series-${k ? 1 : 2})`}
              fillOpacity={0.7}
              isAnimationActive={false}
            />
          ))}
        </ScatterChart>
      </ResponsiveContainer>
    </figure>
  );
}
