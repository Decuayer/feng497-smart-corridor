import { prettyId } from "@/lib/locations";
import { signalAlert, signalMode, shownPhase } from "@/lib/signals";
import type { Signal } from "@/lib/types";
import { Empty } from "./Card";

/** What was requested for each light and what its controller reports. */
export function SignalPanel({ signals }: { signals: Signal[] }) {
  if (!signals.length) return <Empty>No signal commands or controller reports yet.</Empty>;
  return (
    <div className="scroll">
      <table className="data">
        <thead>
          <tr>
            <th>Intersection</th>
            <th>Phase</th>
            <th>Mode</th>
            <th>Controller</th>
          </tr>
        </thead>
        <tbody>
          {signals.map((s) => {
            const alert = signalAlert(s);
            return (
              <tr key={s.intersection_id}>
                <td>{prettyId(s.intersection_id)}</td>
                <td>{shownPhase(s)}</td>
                <td className={s.command_mode === "preemption" ? "t-green" : undefined}>
                  {signalMode(s)}
                </td>
                <td className={alert ? "t-bad" : undefined}>
                  {alert ?? s.controller?.mode ?? "not connected"}
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}
