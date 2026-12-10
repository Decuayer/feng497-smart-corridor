"use client";

import { useEffect, useState } from "react";
import { Bar, BarChart, Cell, LabelList, ResponsiveContainer, XAxis, YAxis } from "recharts";
import { axisProps } from "@/lib/chartStyle";
import type { KpiItem } from "@/lib/types";
import { Empty } from "./Card";

const COLORS = { Baseline: "#8a8f98", Target: "#4c78a8", Measured: "#2da44e" };

function KpiCard({ k }: { k: KpiItem }) {
  const data = [
    { name: "Baseline", value: k.baseline },
    { name: "Target", value: k.target },
    ...(k.measured != null ? [{ name: "Measured", value: k.measured }] : []),
  ];
  const final = k.measured ?? k.target;
  const change = ((final - k.baseline) / k.baseline) * 100;
  return (
    <div className="kpi-card">
      <div className="kpi-top">
        <span>{k.label}</span>
        <span className={change <= 0 ? "tone-ok" : "tone-bad"}>
          {change > 0 ? "+" : ""}
          {change.toFixed(1)}%
        </span>
      </div>
      <ResponsiveContainer width="100%" height={150}>
        <BarChart data={data} margin={{ top: 18, right: 4, bottom: 0, left: 4 }}>
          <XAxis dataKey="name" {...axisProps} />
          <YAxis hide domain={[0, k.baseline * 1.15]} />
          <Bar dataKey="value" radius={[4, 4, 0, 0]} isAnimationActive={false}>
            {data.map((d) => (
              <Cell key={d.name} fill={COLORS[d.name as keyof typeof COLORS]} />
            ))}
            <LabelList
              dataKey="value"
              position="top"
              fill="var(--text)"
              fontSize={12}
              formatter={(v: number) => `${v} ${k.unit}`}
            />
          </Bar>
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}

/** Baseline vs target (and measured, when you add it) for the proposal KPIs. Data lives in public/kpi.json. */
export function KpiTargets() {
  const [items, setItems] = useState<KpiItem[] | null>(null);
  const [err, setErr] = useState(false);
  useEffect(() => {
    fetch("/kpi.json")
      .then((r) => r.json())
      .then((j: { items: KpiItem[] }) => setItems(j.items))
      .catch(() => setErr(true));
  }, []);
  if (err) return <Empty>Could not load /kpi.json</Empty>;
  if (!items) return <Empty>Loading...</Empty>;
  return (
    <div className="kpi-grid">
      {items.map((k) => (
        <KpiCard key={k.id} k={k} />
      ))}
    </div>
  );
}
