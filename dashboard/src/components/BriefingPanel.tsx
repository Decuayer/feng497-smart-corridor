import { prettyId } from "@/lib/locations";
import type { Briefing } from "@/lib/types";
import { Empty } from "./Card";

const CLASS: Record<string, string> = { warning: "t-warn", critical: "t-bad" };

const author = (b: Briefing) =>
  b.provider === "template"
    ? b.fallback
      ? "Template (the AI text was not usable)"
      : "Template"
    : `AI: ${b.model ?? b.provider}`;

/** Summary of the recent log. The fact ids ([F2]) can be looked up in the list of facts. */
export function BriefingPanel({ briefing }: { briefing: Briefing | null }) {
  if (!briefing)
    return <Empty>No briefing yet. The AI briefing service writes one regularly.</Empty>;
  return (
    <div className="scroll">
      <p className="briefing">{briefing.summary}</p>
      <ul className="briefing">
        {briefing.alerts.map((a, i) => (
          <li key={i}>
            <span className={CLASS[a.severity]}>{a.severity}</span>{" "}
            {a.intersection_id ? `${prettyId(a.intersection_id)}, ` : ""}
            {a.time_range}: {a.text}
          </li>
        ))}
      </ul>
      <details className="briefing">
        <summary>Facts from the log ({briefing.facts.length})</summary>
        <ul>
          {briefing.facts.map((f) => (
            <li key={f.fact_id}>
              {f.fact_id}: {f.text}
            </li>
          ))}
        </ul>
      </details>
      <p className="sub">
        {author(briefing)}, {new Date(briefing.ts).toLocaleTimeString([], { hour12: false })}. Every
        statement was checked against the log.
      </p>
    </div>
  );
}
