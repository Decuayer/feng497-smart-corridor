"use client";

import {
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { laneLabel, roundTicks } from "@/lib/cameras";
import { axisProps, colorFor, gridProps, legendStyle, tooltipStyle } from "@/lib/chartStyle";
import type { CameraHistoryPoint, CameraLaneInfo } from "@/lib/types";
import { Empty } from "./Card";

const DASHES = ["0", "6 3", "2 3", "8 3 2 3"];

/** Queue per camera lane over the last 10 minutes (1 Hz), one line per lane. */
export function CameraQueueChart({
  lanes,
  history,
  title,
  muted = false,
}: {
  lanes: CameraLaneInfo[];
  history: Record<string, CameraHistoryPoint[]>;
  title: string;
  /** Last known values: grey lines, told apart by their dash pattern. */
  muted?: boolean;
}) {
  const ids = lanes.map((l) => l.lane_id);
  const bySecond = new Map<number, Record<string, number | string>>();
  for (const lane of ids) {
    for (const p of history[lane] ?? []) {
      const t = Math.floor(Date.parse(p.ts) / 1000);
      const row = bySecond.get(t) ?? {
        t,
        label: new Date(t * 1000).toLocaleTimeString([], { hour12: false }),
      };
      if (p.queue_m !== null) row[lane] = p.queue_m; // not estimated: a gap, never 0
      bySecond.set(t, row);
    }
  }
  const data = [...bySecond.values()].sort((a, b) => Number(a.t) - Number(b.t));
  if (data.length < 2) return <Empty>Collecting camera samples...</Empty>;
  const top = Math.max(
    0,
    ...data.flatMap((row) => ids.map((id) => (typeof row[id] === "number" ? row[id] : 0))),
  );
  const ticks = roundTicks(top);
  const series = lanes.map((l, i) => ({
    id: l.lane_id,
    name: laneLabel(l),
    colour: muted ? "var(--muted)" : colorFor(l.lane_id, ids),
    dash: muted ? DASHES[i % DASHES.length] : undefined,
  }));
  return (
    <div>
      <div className="mini-title">{title}</div>
      <ResponsiveContainer width="100%" height={220}>
        <LineChart data={data} margin={{ top: 8, right: 16, bottom: 0, left: -12 }}>
          <CartesianGrid {...gridProps} />
          <XAxis dataKey="label" {...axisProps} minTickGap={48} />
          <YAxis
            {...axisProps}
            unit=" m"
            domain={[0, ticks[ticks.length - 1]]}
            ticks={ticks}
            interval={0}
            allowDecimals={false}
          />
          <Tooltip {...tooltipStyle} />
          <Legend
            {...legendStyle}
            content={() => (
              <ul className="cam-legend">
                {series.map((x) => (
                  <li key={x.id}>
                    <svg width="28" height="10" aria-hidden="true">
                      <line
                        x1="1"
                        y1="5"
                        x2="27"
                        y2="5"
                        stroke={x.colour}
                        strokeWidth="2"
                        strokeDasharray={x.dash}
                      />
                    </svg>
                    {x.name}
                  </li>
                ))}
              </ul>
            )}
          />
          {series.map((x) => (
            <Line
              key={x.id}
              dataKey={x.id}
              name={x.name}
              stroke={x.colour}
              strokeDasharray={x.dash}
              dot={false}
              strokeWidth={2}
              connectNulls
              isAnimationActive={false}
            />
          ))}
        </LineChart>
      </ResponsiveContainer>
    </div>
  );
}
