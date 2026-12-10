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
import { axisProps, colorFor, gridProps, legendStyle, tooltipStyle } from "@/lib/chartStyle";
import { prettyId } from "@/lib/locations";
import type { HistoryPoint } from "@/lib/types";
import { Empty } from "./Card";

export function QueueTimeline({
  history,
  ids,
  selected,
}: {
  history: HistoryPoint[];
  ids: string[];
  selected: string | null;
}) {
  if (history.length < 2) return <Empty>Collecting samples...</Empty>;
  return (
    <ResponsiveContainer width="100%" height={300}>
      <LineChart data={history} margin={{ top: 8, right: 12, bottom: 0, left: -8 }}>
        <CartesianGrid {...gridProps} />
        <XAxis dataKey="label" {...axisProps} minTickGap={40} />
        <YAxis {...axisProps} unit=" m" />
        <Tooltip {...tooltipStyle} />
        <Legend {...legendStyle} />
        {ids.map((id) => (
          <Line
            key={id}
            name={prettyId(id)}
            dataKey={(d: HistoryPoint) => d.queues[id]}
            stroke={colorFor(id, ids)}
            strokeWidth={id === selected ? 3 : 1.5}
            strokeOpacity={selected && id !== selected ? 0.45 : 1}
            dot={false}
            isAnimationActive={false}
          />
        ))}
        <Line
          name="Average"
          dataKey="avgQueue"
          stroke="var(--text)"
          strokeDasharray="5 4"
          strokeWidth={1.5}
          dot={false}
          isAnimationActive={false}
        />
      </LineChart>
    </ResponsiveContainer>
  );
}
