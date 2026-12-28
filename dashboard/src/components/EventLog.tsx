import { prettyId } from "@/lib/locations";
import type { LogEvent } from "@/lib/types";
import { Empty } from "./Card";

const CLASS: Record<string, string> = { warning: "t-warn", error: "t-bad", critical: "t-bad" };

/** System log of all modules, newest first. */
export function EventLog({ events }: { events: LogEvent[] }) {
  if (!events.length) return <Empty>No events yet.</Empty>;
  return (
    <div className="scroll">
      <table className="data">
        <tbody>
          {events.map((e) => (
            <tr key={e.event_id}>
              <td className="nowrap">{new Date(e.ts).toLocaleTimeString([], { hour12: false })}</td>
              <td className={CLASS[e.severity]}>{e.severity}</td>
              <td>{e.component}</td>
              <td>
                {e.intersection_id ? `${prettyId(e.intersection_id)}: ` : ""}
                {e.message}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
