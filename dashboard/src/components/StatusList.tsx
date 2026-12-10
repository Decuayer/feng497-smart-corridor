import { colorFor } from "@/lib/chartStyle";
import { prettyId } from "@/lib/locations";
import type { IntersectionView } from "@/lib/types";
import { Empty } from "./Card";

export function StatusList({
  views,
  selected,
  onSelect,
}: {
  views: IntersectionView[];
  selected: string | null;
  onSelect: (id: string) => void;
}) {
  if (!views.length) return <Empty>Waiting for telemetry...</Empty>;
  const ids = views.map((v) => v.intersection_id);
  const max = Math.max(160, ...views.map((v) => v.total_queue_m));
  return (
    <ul className="status-list">
      {views.map((v) => (
        <li key={v.intersection_id}>
          <button
            className={selected === v.intersection_id ? "row active" : "row"}
            onClick={() => onSelect(v.intersection_id)}
          >
            <span className={`dot dot-${v.status}`} title={v.status} />
            <span className="row-name">
              {prettyId(v.intersection_id)}
              <small>{v.status}</small>
            </span>
            <span className="row-bar">
              <span
                style={{
                  width: `${Math.min(100, (v.total_queue_m / max) * 100)}%`,
                  background: colorFor(v.intersection_id, ids),
                }}
              />
            </span>
            <span className="row-val">{v.total_queue_m.toFixed(0)} m</span>
          </button>
        </li>
      ))}
    </ul>
  );
}
