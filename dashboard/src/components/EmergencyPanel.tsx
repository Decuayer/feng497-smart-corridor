import { prettyId } from "@/lib/locations";
import { isPreempted } from "@/lib/signals";
import type { Emergency, Signal } from "@/lib/types";
import { Empty } from "./Card";

export function EmergencyPanel({
  emergencies,
  signals,
}: {
  emergencies: Emergency[];
  signals: Record<string, Signal>;
}) {
  if (!emergencies.length)
    return <Empty>No active emergency vehicle. Normal signal control.</Empty>;
  return (
    <div className="emerg-list">
      {emergencies.map((e) => (
        <div key={e.vehicle_id} className="emerg">
          <div className="emerg-head">
            <span className="pulse" />
            <strong>{e.vehicle_id}</strong>
            <span className="badge">{e.kind}</span>
          </div>
          <div className="sub">Green corridor, next intersections in order:</div>
          <ol className="chips">
            {e.next_intersections.map((id, i) => (
              <li
                key={id}
                className={
                  isPreempted(signals[id], e)
                    ? "chip chip-green"
                    : i === 0
                      ? "chip chip-next"
                      : "chip"
                }
              >
                {prettyId(id)}
                {isPreempted(signals[id], e) && " (green)"}
              </li>
            ))}
          </ol>
        </div>
      ))}
    </div>
  );
}
