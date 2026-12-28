export function Tile({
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
  tone?: "ok" | "warn" | "bad" | "muted";
}) {
  return (
    <div className="tile">
      <div className="tile-label">{label}</div>
      <div className="tile-value">
        <span>{value}</span>
        {unit && <span className="tile-unit"> {unit}</span>}
      </div>
      {note && <div className={`tile-note${tone ? ` tone-${tone}` : ""}`}>{note}</div>}
    </div>
  );
}
