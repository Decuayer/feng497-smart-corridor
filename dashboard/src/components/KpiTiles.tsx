import { LATENCY_LIMIT_MS, LATENCY_TARGET_MS } from "@/lib/config";
import { prettyId } from "@/lib/locations";
import { isPilot } from "@/lib/registry";
import type { Emergency, HistoryPoint, IntersectionView, Metrics } from "@/lib/types";

function Tile({
  label,
  value,
  unit,
  note,
  tone,
}: {
  label: string;
  value: string;
  unit?: string;
  note?: string;
  tone?: "ok" | "warn" | "bad";
}) {
  return (
    <div className="tile">
      <div className="tile-label">{label}</div>
      <div className="tile-value">
        <span className={tone ? `tone-${tone}` : ""}>{value}</span>
        {unit && <span className="tile-unit"> {unit}</span>}
      </div>
      {note && <div className="tile-note">{note}</div>}
    </div>
  );
}

export function KpiTiles({
  views: allViews,
  history,
  metrics,
  emergencies,
}: {
  views: IntersectionView[];
  history: HistoryPoint[];
  metrics: Metrics | null;
  emergencies: Emergency[];
}) {
  const views = allViews.filter((v) => isPilot(v.intersection_id));
  const online = views.filter((v) => v.status === "online");
  const last = history[history.length - 1];
  const busiest = [...online].sort((a, b) => b.total_queue_m - a.total_queue_m)[0];
  const lat = last?.avgLatency ?? null;
  const latTone =
    lat == null
      ? undefined
      : lat <= LATENCY_TARGET_MS
        ? "ok"
        : lat <= LATENCY_LIMIT_MS
          ? "warn"
          : "bad";
  const rejected = metrics?.messages_rejected ?? 0;

  return (
    <div className="tiles">
      <Tile
        label="Pilot intersections online"
        value={`${online.length}/${views.length}`}
        note={
          views.length - online.length > 0
            ? `${views.length - online.length} stale or offline`
            : "all reporting"
        }
        tone={views.length && online.length === views.length ? "ok" : "warn"}
      />
      <Tile
        label="Avg total queue"
        value={last ? last.avgQueue.toFixed(0) : "-"}
        unit="m"
        note="sum of all arms, per pilot"
      />
      <Tile
        label="Busiest intersection"
        value={busiest ? busiest.total_queue_m.toFixed(0) : "-"}
        unit="m"
        note={busiest ? prettyId(busiest.intersection_id) : undefined}
      />
      <Tile
        label="Edge inference latency (sim)"
        value={lat != null ? lat.toFixed(0) : "-"}
        unit="ms"
        note={`target < ${LATENCY_TARGET_MS} ms`}
        tone={latTone}
      />
      <Tile
        label="Messages / s"
        value={last ? String(last.msgRate) : "-"}
        note={metrics ? `${metrics.messages_ingested.toLocaleString()} total` : undefined}
      />
      <Tile
        label="Rejected messages"
        value={String(rejected)}
        note="intersection messages that failed validation"
        tone={rejected > 0 ? "warn" : "ok"}
      />
      <Tile
        label="Active emergencies"
        value={String(emergencies.length)}
        note={emergencies.length ? "green corridor active" : "none"}
        tone={emergencies.length ? "bad" : undefined}
      />
    </div>
  );
}
