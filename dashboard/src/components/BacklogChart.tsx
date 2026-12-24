"use client";

import {
  Area,
  AreaChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { axisProps, tooltipStyle } from "@/lib/chartStyle";
import { clock, thin, type TrailPoint } from "@/lib/simMetrics";
import { Empty } from "./Card";
import { translate } from "@/lib/tr/translate";

/** Vehicles that want to enter the model but find the first street full. */
export function BacklogChart({ trail }: { trail: TrailPoint[] }) {
  if (trail.length < 2) return <Empty>Collecting samples...</Empty>;
  const data = thin(trail, 200);
  return (
    <ResponsiveContainer width="100%" height={240}>
      <AreaChart data={data} margin={{ top: 8, right: 12, bottom: 0, left: -8 }}>
        <CartesianGrid stroke="var(--grid)" vertical={false} />
        <XAxis
          type="number"
          dataKey="sim_time_s"
          domain={["dataMin", "dataMax"]}
          tickFormatter={clock}
          {...axisProps}
        />
        <YAxis allowDecimals={false} {...axisProps} />
        <Tooltip
          {...tooltipStyle}
          labelFormatter={(t: number) => translate(`simulated time ${clock(t)}`)}
        />
        <Area
          name="Vehicles waiting to enter"
          dataKey="waiting_outside"
          stroke="var(--series-1)"
          fill="var(--series-1)"
          fillOpacity={0.15}
          strokeWidth={2}
          isAnimationActive={false}
        />
      </AreaChart>
    </ResponsiveContainer>
  );
}
