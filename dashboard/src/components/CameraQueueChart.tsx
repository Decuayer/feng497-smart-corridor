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
import { laneLabel } from "@/lib/cameras";
import { axisProps, colorFor, gridProps, legendStyle, tooltipStyle } from "@/lib/chartStyle";
import type { CameraHistoryPoint, CameraLaneInfo } from "@/lib/types";
import { Empty } from "./Card";

/** Queue per camera lane over the last 10 minutes (1 Hz), one line per lane. */
export function CameraQueueChart({
  lanes,
  history,
  estimate,
}: {
  lanes: CameraLaneInfo[];
  history: Record<string, CameraHistoryPoint[]>;
  estimate: boolean;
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
      row[lane] = p.queue_m;
      bySecond.set(t, row);
    }
  }
  const data = [...bySecond.values()].sort((a, b) => Number(a.t) - Number(b.t));
  if (data.length < 2) return <Empty>Collecting camera samples...</Empty>;
  return (
    <div>
      <div className="mini-title">
        Queue per lane, last 10 minutes (m){estimate ? " · ≈ estimate" : ""}
      </div>
      <ResponsiveContainer width="100%" height={220}>
        <LineChart data={data} margin={{ top: 8, right: 16, bottom: 0, left: -12 }}>
          <CartesianGrid {...gridProps} />
          <XAxis dataKey="label" {...axisProps} minTickGap={48} />
          <YAxis {...axisProps} unit=" m" domain={[0, (max: number) => Math.max(30, max)]} />
          <Tooltip {...tooltipStyle} />
          <Legend {...legendStyle} />
          {lanes.map((l) => (
            <Line
              key={l.lane_id}
              dataKey={l.lane_id}
              name={laneLabel(l)}
              stroke={colorFor(l.lane_id, ids)}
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
