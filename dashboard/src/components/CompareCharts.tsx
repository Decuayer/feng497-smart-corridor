"use client";

import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { axisProps, colorFor, gridProps, legendStyle, tooltipStyle } from "@/lib/chartStyle";
import { prettyId } from "@/lib/locations";
import type { IntersectionView } from "@/lib/types";
import { Empty } from "./Card";

/** Current total queue per intersection, sorted, so the worst bottleneck is on top. */
export function QueueRanking({ views }: { views: IntersectionView[] }) {
  if (!views.length) return <Empty>Waiting for telemetry...</Empty>;
  const ids = views.map((v) => v.intersection_id);
  const data = [...views]
    .sort((a, b) => b.total_queue_m - a.total_queue_m)
    .map((v) => ({
      id: v.intersection_id,
      name: prettyId(v.intersection_id),
      queue: v.total_queue_m,
    }));
  return (
    <ResponsiveContainer width="100%" height={Math.max(180, data.length * 44 + 30)}>
      <BarChart data={data} layout="vertical" margin={{ top: 4, right: 24, bottom: 0, left: 8 }}>
        <CartesianGrid {...gridProps} horizontal={false} />
        <XAxis type="number" {...axisProps} unit=" m" />
        <YAxis type="category" dataKey="name" width={110} {...axisProps} />
        <Tooltip {...tooltipStyle} cursor={{ fill: "var(--grid)" }} />
        <Bar
          dataKey="queue"
          name="Total queue (m)"
          radius={[0, 4, 4, 0]}
          isAnimationActive={false}
          label={{ position: "right", fill: "var(--muted)", fontSize: 12 }}
        >
          {data.map((d) => (
            <Cell key={d.id} fill={colorFor(d.id, ids)} />
          ))}
        </Bar>
      </BarChart>
    </ResponsiveContainer>
  );
}

/** Vehicles currently seen, by class (car / bus / emergency), stacked per intersection. */
export function VehicleMix({ views }: { views: IntersectionView[] }) {
  if (!views.length) return <Empty>Waiting for telemetry...</Empty>;
  const data = views.map((v) => {
    const arms = Object.values(v.approaches);
    return {
      name: prettyId(v.intersection_id),
      Cars: arms.reduce((s, r) => s + (r.vehicle_counts.car ?? 0), 0),
      Buses: arms.reduce((s, r) => s + (r.vehicle_counts.bus ?? 0), 0),
      Emergency: arms.reduce(
        (s, r) => s + (r.vehicle_counts.ambulance ?? 0) + (r.vehicle_counts.fire_truck ?? 0),
        0,
      ),
    };
  });
  return (
    <ResponsiveContainer width="100%" height={Math.max(180, data.length * 44 + 50)}>
      <BarChart data={data} layout="vertical" margin={{ top: 4, right: 24, bottom: 0, left: 8 }}>
        <CartesianGrid {...gridProps} horizontal={false} />
        <XAxis type="number" {...axisProps} />
        <YAxis type="category" dataKey="name" width={110} {...axisProps} />
        <Tooltip {...tooltipStyle} cursor={{ fill: "var(--grid)" }} />
        <Legend {...legendStyle} />
        <Bar dataKey="Cars" stackId="v" fill="#4c78a8" isAnimationActive={false} />
        <Bar dataKey="Buses" stackId="v" fill="#f58518" isAnimationActive={false} />
        <Bar
          dataKey="Emergency"
          stackId="v"
          fill="#d1242f"
          radius={[0, 4, 4, 0]}
          isAnimationActive={false}
        />
      </BarChart>
    </ResponsiveContainer>
  );
}
