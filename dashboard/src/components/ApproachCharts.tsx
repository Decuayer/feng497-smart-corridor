"use client";

import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { axisProps, gridProps, tooltipStyle } from "@/lib/chartStyle";
import { APPROACHES, type IntersectionView } from "@/lib/types";
import { Empty } from "./Card";

const ARM_NAMES = { N: "North", S: "South", E: "East", W: "West" } as const;

// Fill goes red when an arm's queue/occupancy is high, so hotspots pop out.
const level = (pct: number) => (pct >= 75 ? "#d1242f" : pct >= 50 ? "#e0a100" : "#4c78a8");

export function ApproachCharts({ view }: { view: IntersectionView | undefined }) {
  if (!view) return <Empty>Select an intersection on the map or in the list.</Empty>;
  const data = APPROACHES.map((a) => {
    const r = view.approaches[a];
    return { arm: ARM_NAMES[a], queue: r?.queue_length_m ?? 0, occupancy: r?.occupancy_pct ?? 0 };
  });
  return (
    <div className="two">
      <div>
        <div className="mini-title">Queue length per approach (m)</div>
        <ResponsiveContainer width="100%" height={220}>
          <BarChart data={data} margin={{ top: 8, right: 8, bottom: 0, left: -12 }}>
            <CartesianGrid {...gridProps} vertical={false} />
            <XAxis dataKey="arm" {...axisProps} />
            <YAxis {...axisProps} domain={[0, 80]} />
            <Tooltip {...tooltipStyle} cursor={{ fill: "var(--grid)" }} />
            <Bar dataKey="queue" name="Queue (m)" radius={[4, 4, 0, 0]} isAnimationActive={false}>
              {data.map((d) => (
                <Cell key={d.arm} fill={level((d.queue / 80) * 100)} />
              ))}
            </Bar>
          </BarChart>
        </ResponsiveContainer>
      </div>
      <div>
        <div className="mini-title">Lane occupancy per approach (%)</div>
        <ResponsiveContainer width="100%" height={220}>
          <BarChart data={data} margin={{ top: 8, right: 8, bottom: 0, left: -12 }}>
            <CartesianGrid {...gridProps} vertical={false} />
            <XAxis dataKey="arm" {...axisProps} />
            <YAxis {...axisProps} domain={[0, 100]} />
            <Tooltip {...tooltipStyle} cursor={{ fill: "var(--grid)" }} />
            <Bar
              dataKey="occupancy"
              name="Occupancy (%)"
              radius={[4, 4, 0, 0]}
              isAnimationActive={false}
            >
              {data.map((d) => (
                <Cell key={d.arm} fill={level(d.occupancy)} />
              ))}
            </Bar>
          </BarChart>
        </ResponsiveContainer>
      </div>
    </div>
  );
}
