"use client";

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
import { axisProps, legendStyle, tooltipStyle } from "@/lib/chartStyle";
import { thin, type TrailPoint } from "@/lib/simMetrics";
import { Empty } from "./Card";

/** Macroscopic fundamental diagram: where the network is now, and how it got there. */
export function MfdChart({ trail, critical }: { trail: TrailPoint[]; critical: number | null }) {
  if (trail.length < 2) return <Empty>Collecting samples...</Empty>;
  const path = thin(trail, 200);
  const now = trail.slice(-1);
  const top = Math.max(critical ?? 0, ...trail.map((p) => p.vehicles));
  return (
    <ResponsiveContainer width="100%" height={320}>
      <ScatterChart margin={{ top: 16, right: 24, bottom: 20, left: 12 }}>
        <CartesianGrid stroke="var(--grid)" />
        <XAxis
          type="number"
          dataKey="vehicles"
          name="Vehicles in the network"
          domain={[0, Math.ceil((top * 1.1) / 500) * 500]}
          label={{
            value: "vehicles in the network",
            position: "insideBottom",
            offset: -12,
            fill: "var(--muted)",
            fontSize: 12,
          }}
          {...axisProps}
        />
        <YAxis
          type="number"
          dataKey="production_veh_km_h"
          name="Production (veh-km/h)"
          width={64}
          label={{
            value: "veh-km per hour",
            angle: -90,
            position: "insideLeft",
            fill: "var(--muted)",
            fontSize: 12,
          }}
          {...axisProps}
        />
        <Tooltip {...tooltipStyle} cursor={{ stroke: "var(--border)" }} />
        <Legend {...legendStyle} verticalAlign="top" />
        {critical && (
          <ReferenceLine
            x={critical}
            stroke="var(--bad)"
            strokeDasharray="5 4"
            label={{
              value: `critical ${critical}`,
              fill: "var(--text)",
              fontSize: 12,
              position: "insideTopRight",
            }}
          />
        )}
        <Scatter
          name="Last minutes"
          data={path}
          fill="var(--series-1)"
          fillOpacity={0.35}
          line={{ stroke: "var(--series-1)", strokeWidth: 1.5 }}
          shape={<Dot r={2.5} />}
          isAnimationActive={false}
        />
        <Scatter
          name="Now"
          data={now}
          fill="var(--series-2)"
          shape={<Dot r={7} />}
          isAnimationActive={false}
        />
      </ScatterChart>
    </ResponsiveContainer>
  );
}

function Dot({ cx, cy, fill, fillOpacity, r }: Record<string, number | string | undefined>) {
  return (
    <circle
      cx={cx}
      cy={cy}
      r={r}
      fill={String(fill)}
      fillOpacity={fillOpacity}
      stroke="var(--card)"
    />
  );
}
