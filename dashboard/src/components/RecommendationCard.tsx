import { Card } from "@/components/Card";
import {
  changeText,
  type Recommendation,
  rangeText,
  type ResultsV2,
  verdictText,
  versusToday,
} from "@/lib/resultsV2";

const IMPACT: [keyof Omit<Recommendation["impact"][number], "strategy">, string, number][] = [
  ["delay_veh_h_per_day", "Vehicle hours saved per working day", 1],
  ["delay_veh_h", "Vehicle hours saved per year", 1],
  ["fuel_l", "Fuel saved per year (litres)", 1],
  ["co2_t", "CO₂ avoided per year (t)", 1],
  ["time_tl", "Value of the time (million TL per year)", 1e6],
  ["fuel_tl", "Value of the fuel (million TL per year)", 1e6],
];

/** Options appraisal and yearly estimate: the short form of docs/congestion/RECOMMENDATION.md. */
export function RecommendationCard({ r, source }: { r: ResultsV2; source: string }) {
  const rec = r.recommendation;
  if (!rec) return null;
  const label = (id: string) => rec.options.find((o) => o.strategy === id)?.label ?? id;
  const effect = (strategy: string, scenario: string, metric: string) => {
    const c = versusToday(r, strategy, scenario, metric);
    return c ? (
      <>
        {changeText(c)} <div className="sub">{verdictText(c, r.metrics[metric].better)}</div>
      </>
    ) : (
      "–"
    );
  };
  return (
    <Card
      title="Options and recommendation"
      sub="Every option against today's plans on today's streets. Additions are shown on top of the recommended strategy."
    >
      <table className="table">
        <thead>
          <tr>
            <th scope="col">Option</th>
            <th scope="col">Evening delay</th>
            <th scope="col">Morning delay</th>
            <th scope="col">Side streets, evening</th>
            <th scope="col">Cost tier</th>
            <th scope="col">Complexity</th>
            <th scope="col">Main risk</th>
          </tr>
        </thead>
        <tbody>
          {rec.options.map((o) => (
            <tr key={o.strategy}>
              <th scope="row">
                {o.label}
                {o.strategy === r.meta.package && <div className="sub">★ recommended signals</div>}
                {o.addition && <div className="sub">added to the recommended signals</div>}
              </th>
              <td>{effect(o.strategy, "pm_peak_100", "delay")}</td>
              <td>{effect(o.strategy, "am_peak_100", "delay")}</td>
              <td>{effect(o.strategy, "pm_peak_100", "side_street")}</td>
              <td>{o.cost_tier}</td>
              <td>{o.complexity}</td>
              <td>{o.risk}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <p className="sub">
        Signals do not create capacity: above it they only decide who waits and where. Cost tier,
        complexity and risk are engineering judgement (ASSUMPTION), not results.
      </p>
      {rec.impact.length > 0 && (
        <>
          <h4>What it could be worth (estimate from the simulation)</h4>
          <table className="table">
            <thead>
              <tr>
                <th scope="col">Quantity</th>
                {rec.impact.map((i) => (
                  <th scope="col" key={i.strategy}>
                    {label(i.strategy)}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {IMPACT.map(([key, text, divisor]) => (
                <tr key={key}>
                  <th scope="row">{text}</th>
                  {rec.impact.map((i) => (
                    <td key={i.strategy}>{rangeText(i[key], divisor)}</td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
          <p className="sub">
            Only two 90-minute peaks per working day are counted. The unit values and their sources
            are in docs/congestion/RECOMMENDATION.md. Investment and running costs are not included
            (pending: Ayça). {source}
          </p>
        </>
      )}
    </Card>
  );
}
