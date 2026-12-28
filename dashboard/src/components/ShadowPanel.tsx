import { clock, fmt, savings, savingText, type SimState } from "@/lib/simMetrics";
import { Empty } from "./Card";

/** "Saved so far": the running strategy next to a second simulation with today's plans (B0). */
export function ShadowPanel({ sim }: { sim: SimState | null }) {
  const rows = savings(sim);
  if (!sim || !rows)
    return (
      <Empty>
        Off. Tick “Shadow baseline” above: a second simulation then runs today&apos;s plans (B0)
        with the same demand and seed, step by step with this one.
      </Empty>
    );
  return (
    <>
      <div className="cam-table">
        <table className="table">
          <thead>
            <tr>
              <th scope="col">Measure</th>
              <th scope="col" className="num">
                Running strategy
              </th>
              <th scope="col" className="num">
                Today&apos;s plans (B0)
              </th>
              <th scope="col">Difference</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.id}>
                <th scope="row">
                  {r.label} ({r.unit})
                </th>
                <td className="num">{fmt(r.now)}</td>
                <td className="num">{fmt(r.baseline)}</td>
                <td className={r.better > 0 ? "t-green" : r.better < 0 ? "t-bad" : undefined}>
                  {savingText(r)}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="sub">
        How to read this: both columns are simulations, {clock(sim.network.elapsed_s)} (min:s of
        simulated time) after the running strategy took over. Delay and CO₂ count from that moment;
        after a switch, the streets still hold the queues of the strategy before. This is one run
        with one seed, so it illustrates; the Results tab has the paired comparison over many seeds.
      </p>
    </>
  );
}
