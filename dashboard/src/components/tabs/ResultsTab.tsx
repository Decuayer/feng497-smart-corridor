"use client";

import { useEffect, useState } from "react";
import { Card, Empty } from "@/components/Card";
import { measureLabel, strategyLabel } from "@/lib/replay";
import { STATUS_LABEL } from "@/lib/results";
import { FinalResultsCard } from "@/components/FinalResultsCard";
import type { ResultsV3 } from "@/lib/resultsV3";
import { RecommendationCard } from "@/components/RecommendationCard";
import {
  type Baseline,
  changeText,
  meaning,
  plainSummary,
  type ResultsV2,
  signed,
  type SortKey,
  type Table,
  tableRows,
  variantText,
  verdictText,
} from "@/lib/resultsV2";

const CASE_TEXT: Record<string, string> = {
  demand80: "20 % less traffic",
  demand90: "10 % less traffic",
  demand110: "10 % more traffic",
  demand120: "20 % more traffic",
  dropout10: "10 % of the lane detectors fail",
  dropout30: "30 % of the lane detectors fail",
  noise20: "Random count errors of ±20 %",
  bias30: "Counts wrong by ±30 %, per lane",
  link_loss: "Central link lost in mid-peak",
};
const BASE_LABEL: Record<Baseline, string> = {
  b0: "today's plans (B0)",
  b1: "re-timed fixed plans (B1)",
};

/** "S1 max-pressure + street package" */
function name(id: string): string {
  return strategyLabel(id);
}

function CompareTable({
  r,
  table,
  scenario,
  metric,
  base,
}: {
  r: ResultsV2;
  table: Table;
  scenario: string;
  metric: string;
  base: Baseline;
}) {
  const [sort, setSort] = useState<{ key: SortKey; desc: boolean }>({ key: "change", desc: false });
  const m = r.metrics[metric];
  const head = (key: SortKey, label: string) => (
    <th
      scope="col"
      aria-sort={sort.key === key ? (sort.desc ? "descending" : "ascending") : "none"}
    >
      <button
        className="btn btn-ghost"
        onClick={() => setSort({ key, desc: sort.key === key && !sort.desc })}
      >
        {label} {sort.key === key ? (sort.desc ? "↓" : "↑") : ""}
      </button>
    </th>
  );
  return (
    <table className="table">
      <thead>
        <tr>
          {head("strategy", "Strategy")}
          {head("mean", `${m.label}${m.unit ? ` (${m.unit})` : ""}`)}
          {head("change", `Change against ${BASE_LABEL[base]}`)}
          <th scope="col">In words</th>
        </tr>
      </thead>
      <tbody>
        {tableRows(table, scenario, metric, base, sort.key, sort.desc).map((x) => (
          <tr key={x.strategy}>
            <th scope="row">{name(x.strategy)}</th>
            <td>
              {x.cell.mean.toFixed(1)} ± {x.cell.ci95.toFixed(1)}
            </td>
            <td>{x.vs ? changeText(x.vs, m.unit) : "baseline"}</td>
            <td>{x.vs ? verdictText(x.vs, m.better) : ""}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

/** Scorecard and comparisons of results v2.0; every number comes from the results file. */
export function ResultsTab() {
  const [r, setR] = useState<ResultsV2 | null | undefined>(undefined);
  const [scenario, setScenario] = useState("");
  const [metric, setMetric] = useState("delay");
  const [base, setBase] = useState<Baseline>("b0");
  const [final, setFinal] = useState<ResultsV3 | null>(null);
  useEffect(() => {
    fetch("/data/results_v3_0.json")
      .then((x) => (x.ok ? x.json() : null))
      .then(setFinal)
      .catch(() => setFinal(null));
    fetch("/data/results_v2_0.json")
      .then((x) => (x.ok ? x.json() : null))
      .then((d: ResultsV2 | null) => {
        setR(d);
        if (d) setScenario(d.meta.primary);
      })
      .catch(() => setR(null));
  }, []);
  if (r === undefined) return <Empty>Loading…</Empty>;
  if (r === null)
    return (
      <Empty>
        No results v2.0 here yet. They are built from the registered evaluation runs with{" "}
        <code>python -m corridor_ai.reporting.results_v2_0</code>.
      </Empty>
    );
  const source = `Source: ${r.meta.source}; ${r.meta.runs} runs, seeds ${r.meta.seeds[0]}–${r.meta.seeds.at(-1)}.`;
  const show = { r, scenario, metric, base };

  const plain = plainSummary(r);

  return (
    <>
      {final && <FinalResultsCard r={final} />}
      <Card
        title="Earlier evaluation v2.0 in one minute"
        sub={`Better traffic light control (${name(r.meta.package)}) against today's fixed plans. Its evening is an overload: the demand factor was too high.`}
      >
        <div className="plain-summary">
          <div>
            <h4>What gets better</h4>
            <ul>
              {plain.good.map((x) => (
                <li key={x}>{x}</li>
              ))}
            </ul>
          </div>
          <div>
            <h4>What does not</h4>
            <ul>
              {plain.bad.map((x) => (
                <li key={x}>{x}</li>
              ))}
            </ul>
          </div>
        </div>
      </Card>
      <Card
        title="Scorecard: proposal targets"
        sub={`Recommended strategy: ${name(r.meta.package)}. Simulation only, not measured in the street.`}
      >
        <p className="sub">
          How to read this: &quot;met&quot; needs the full target and a statistically clear change;
          &quot;partial&quot; means clearly better, but less than the target.
        </p>
        <table className="table">
          <thead>
            <tr>
              <th scope="col">KPI</th>
              <th scope="col">Target</th>
              <th scope="col">Measured</th>
              <th scope="col">Status</th>
            </tr>
          </thead>
          <tbody>
            {r.scorecard.map((s) => (
              <tr key={s.kpi}>
                <th scope="row">{s.kpi}</th>
                <td>{s.target}</td>
                <td>
                  {s.owner ? (
                    <em>pending: {s.owner}</em>
                  ) : s.measured_pct !== undefined ? (
                    changeText({
                      pct: s.measured_pct,
                      pct_ci95: s.ci95_pct ?? 0,
                      diff: 0,
                      ci95: 0,
                    })
                  ) : (
                    (s.measured_text ?? s.measured)
                  )}
                  {s.with_measures?.map((w) => (
                    <div key={w.package}>
                      {changeText({ pct: w.measured_pct, pct_ci95: w.ci95_pct, diff: 0, ci95: 0 })}{" "}
                      with {measureLabel(w.package)} ({STATUS_LABEL[w.status]})
                    </div>
                  ))}
                  {s.conditions && <div className="sub">{s.conditions}</div>}
                </td>
                <td>
                  <span className={`status status-${s.status}`}>{STATUS_LABEL[s.status]}</span>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
        <p className="sub">{source}</p>
      </Card>

      <RecommendationCard r={r} source={source} />

      <Card title="Strategies compared" sub={r.metrics[metric].note}>
        <div className="map-tools">
          <select
            value={scenario}
            onChange={(e) => setScenario(e.target.value)}
            aria-label="Scenario"
          >
            {Object.keys(r.strategies).map((s) => (
              <option key={s} value={s}>
                {r.scenario_names[s] ?? s}
              </option>
            ))}
          </select>
          <select value={metric} onChange={(e) => setMetric(e.target.value)} aria-label="KPI">
            {Object.entries(r.metrics).map(([k, m]) => (
              <option key={k} value={k}>
                {m.label}
              </option>
            ))}
          </select>
          <select
            value={base}
            onChange={(e) => setBase(e.target.value as Baseline)}
            aria-label="Compared with"
          >
            {(["b0", "b1"] as const).map((b) => (
              <option key={b} value={b}>
                against {BASE_LABEL[b]}
              </option>
            ))}
          </select>
        </div>
        <p className="sub">
          How to read this: {r.metrics[metric].better} is better. ± is the 95 % confidence interval
          over the seeds. &quot;Clearly&quot; means p &lt; 0.05 after the Holm correction for all
          strategies and scenarios; &quot;likely&quot; means the interval excludes zero but this
          stricter test is not passed. Click a column to sort.
        </p>
        <CompareTable table={r.strategies} {...show} />
        <p>
          <strong>What this means:</strong> {meaning(r, scenario, metric, base)}
        </p>
        {r.measures[scenario] && (
          <>
            <h4>With street measures (recommendation, needs a field decision)</h4>
            <CompareTable table={r.measures} {...show} />
          </>
        )}
        <p className="sub">{source}</p>
      </Card>

      {r.robustness.length > 0 && (
        <Card
          title="Robustness of the recommended strategy (total delay)"
          sub="What happens when the demand, the detectors or the central link are not as planned."
        >
          <table className="table">
            <thead>
              <tr>
                <th scope="col">Case</th>
                <th scope="col">Against today&apos;s plans (B0)</th>
                <th scope="col">Against B1</th>
                <th scope="col">Against normal conditions</th>
              </tr>
            </thead>
            <tbody>
              {r.robustness.map((x) => (
                <tr key={x.case}>
                  <th scope="row">{CASE_TEXT[x.case] ?? x.case.replace(/_/g, " ")}</th>
                  {[x.vs_b0, x.vs_b1, x.vs_normal].map((c, i) => (
                    <td key={i}>
                      {changeText(c)} <div className="sub">{verdictText(c)}</div>
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
          <p className="sub">{source}</p>
        </Card>
      )}

      {r.emergency.length > 0 && (
        <Card
          title="Ambulance green wave"
          sub="The ceiling is the same trip on a nearly empty corridor with every light pre-cleared: no signal strategy can save more."
        >
          <table className="table">
            <thead>
              <tr>
                <th scope="col">Scenario and strategy</th>
                <th scope="col">Trip without → with</th>
                <th scope="col">Change</th>
                <th scope="col">Ceiling</th>
                <th scope="col">Share of the ceiling</th>
                <th scope="col">Target −50 %</th>
              </tr>
            </thead>
            <tbody>
              {r.emergency.map((e) => (
                <tr key={`${e.scenario}-${e.strategy}-${e.variant}`}>
                  <th scope="row">
                    {name(e.strategy)}, {variantText(e.variant)}
                    <div className="sub">{r.scenario_names[e.scenario] ?? e.scenario}</div>
                  </th>
                  <td>
                    {Math.round(e.base_s)} → {Math.round(e.time_s)} s
                  </td>
                  <td>
                    {changeText(e.change)} <div className="sub">{verdictText(e.change)}</div>
                  </td>
                  <td>{signed(e.ceiling_pct)} %</td>
                  <td>{Math.round(e.share_of_ceiling_pct)} %</td>
                  <td>{e.target_met ? "✓ met" : "✗ not met"}</td>
                </tr>
              ))}
            </tbody>
          </table>
          <p className="sub">
            Rows where drivers make way are an ASSUMPTION about behaviour. {source}
          </p>
        </Card>
      )}
    </>
  );
}
