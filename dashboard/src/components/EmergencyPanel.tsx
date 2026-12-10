import { prettyId } from "@/lib/locations";
import type { Emergency } from "@/lib/types";
import { Empty } from "./Card";

export function EmergencyPanel({ emergencies }: { emergencies: Emergency[] }) {
  if (!emergencies.length) return <Empty>No active emergency vehicle. Normal MARL control.</Empty>;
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
              <li key={id} className={i === 0 ? "chip chip-next" : "chip"}>
                {prettyId(id)}
              </li>
            ))}
          </ol>
        </div>
      ))}
    </div>
  );
}
