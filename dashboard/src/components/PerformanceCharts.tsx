"use client";

import {
  Area,
  AreaChart,
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { LATENCY_LIMIT_MS, LATENCY_TARGET_MS } from "@/lib/config";
import { axisProps, gridProps, legendStyle, tooltipStyle } from "@/lib/chartStyle";
import type { HistoryPoint } from "@/lib/types";
import { Empty } from "./Card";

/** Edge inference latency (from EEE1 devices) against the proposal's 85 ms target / 100 ms limit. */
export function LatencyChart({ history }: { history: HistoryPoint[] }) {
  if (history.length < 2) return <Empty>Collecting samples...</Empty>;
  return (
    <ResponsiveContainer width="100%" height={240}>
      <LineChart data={history} margin={{ top: 8, right: 64, bottom: 0, left: -8 }}>
        <CartesianGrid {...gridProps} />
        <XAxis dataKey="label" {...axisProps} minTickGap={40} />
        <YAxis {...axisProps} unit=" ms" domain={[0, 120]} />
        <Tooltip {...tooltipStyle} />
        <Legend {...legendStyle} />
        <ReferenceLine
          y={LATENCY_TARGET_MS}
          stroke="#2da44e"
          strokeDasharray="6 4"
          label={{
            value: `target ${LATENCY_TARGET_MS}`,
            fill: "#2da44e",
            fontSize: 11,
            position: "right",
          }}
        />
        <ReferenceLine
          y={LATENCY_LIMIT_MS}
          stroke="#d1242f"
          strokeDasharray="6 4"
          label={{
            value: `limit ${LATENCY_LIMIT_MS}`,
            fill: "#d1242f",
            fontSize: 11,
            position: "right",
          }}
        />
        <Line
          name="Average"
          dataKey="avgLatency"
          stroke="#4c78a8"
          strokeWidth={2}
          dot={false}
          isAnimationActive={false}
        />
        <Line
          name="Worst device"
          dataKey="maxLatency"
          stroke="#f58518"
          strokeWidth={1.5}
          dot={false}
          isAnimationActive={false}
        />
      </LineChart>
    </ResponsiveContainer>
  );
}

/** Telemetry throughput into the backend (messages per second). */
export function ThroughputChart({ history }: { history: HistoryPoint[] }) {
  if (history.length < 2) return <Empty>Collecting samples...</Empty>;
  return (
    <ResponsiveContainer width="100%" height={240}>
      <AreaChart data={history} margin={{ top: 8, right: 12, bottom: 0, left: -8 }}>
        <CartesianGrid {...gridProps} />
        <XAxis dataKey="label" {...axisProps} minTickGap={40} />
        <YAxis {...axisProps} domain={[0, (max: number) => Math.ceil(max * 1.3)]} />
        <Tooltip {...tooltipStyle} />
        <Area
          name="Messages / s"
          dataKey="msgRate"
          stroke="#54a24b"
          fill="#54a24b"
          fillOpacity={0.25}
          strokeWidth={2}
          isAnimationActive={false}
        />
      </AreaChart>
    </ResponsiveContainer>
  );
}
