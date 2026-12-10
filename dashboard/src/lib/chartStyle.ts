// Shared look for every chart. Colours come from CSS variables so light/dark both work.
export const PALETTE = [
  "#4c78a8",
  "#f58518",
  "#54a24b",
  "#b279a2",
  "#e45756",
  "#72b7b2",
  "#eeca3b",
  "#9d755d",
];

export const colorFor = (id: string, ids: string[]) =>
  PALETTE[Math.max(0, ids.indexOf(id)) % PALETTE.length];

export const axisProps = {
  stroke: "var(--border)",
  tick: { fill: "var(--muted)", fontSize: 12 },
};

export const gridProps = { stroke: "var(--grid)", strokeDasharray: "3 3" } as const;

export const tooltipStyle = {
  contentStyle: {
    background: "var(--card)",
    border: "1px solid var(--border)",
    borderRadius: 8,
    color: "var(--text)",
    fontSize: 13,
  },
  labelStyle: { color: "var(--muted)" },
  itemStyle: { color: "var(--text)" },
} as const;

export const legendStyle = { wrapperStyle: { fontSize: 12, color: "var(--muted)" } } as const;
