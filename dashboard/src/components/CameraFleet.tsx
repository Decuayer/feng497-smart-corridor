"use client";

import { useState } from "react";
import {
  ageSeconds,
  cameraStatus,
  formatAge,
  syntheticText,
  type CameraEntry,
} from "@/lib/cameras";
import {
  cameraMode,
  filterFleet,
  hasRoi,
  HEALTH_GROUPS,
  mappingText,
  NO_FILTER,
  paginate,
  refreshText,
  reviewText,
  sortFleet,
  SORT_LABELS,
  summarise,
  vehicleCount,
  type FleetFilter,
  type SortKey,
} from "@/lib/fleet";
import { prettyId } from "@/lib/locations";
import type { CameraListStatus } from "@/lib/useCameraStream";
import { Empty } from "./Card";
import { ProvenanceBadge } from "./LiveCameras";

const PAGE_SIZE = 15;

/**
 * Every camera of the edge fleet as a table: filter by health, mode, mapping and ROI, sort by
 * vehicles, availability or last seen. Paged, so 60+ cameras stay light. Selecting a row opens
 * the camera card (and the live-vs-simulation panel when it is mapped to a pilot).
 * Observability only, numbers only: no pictures and no stream links.
 */
export function CameraFleet({
  cameras,
  status,
  now,
  selected,
  onSelect,
}: {
  cameras: CameraEntry[];
  status: CameraListStatus;
  now: number;
  selected: string | null;
  onSelect: (cameraId: string) => void;
}) {
  const [filter, setFilter] = useState<FleetFilter>(NO_FILTER);
  const [sort, setSort] = useState<SortKey>("tier");
  const [descending, setDescending] = useState(false);
  const [page, setPage] = useState(1);

  if (!cameras.length) {
    if (status === "loading") return <Empty>Loading cameras...</Empty>;
    if (status === "error") return <Empty>Camera list unavailable, retrying...</Empty>;
    return <Empty>No cameras configured.</Empty>;
  }
  const sum = summarise(cameras, now);
  const synthetic = syntheticText(cameras);
  const shown = sortFleet(filterFleet(cameras, filter, now), sort, descending, now);
  const { rows, page: current, pages } = paginate(shown, page, PAGE_SIZE);
  const set = (patch: Partial<FleetFilter>) => {
    setFilter({ ...filter, ...patch });
    setPage(1);
  };
  const sortBy = (key: SortKey) => {
    if (key === sort) setDescending(!descending);
    else {
      setSort(key);
      // Numbers: biggest first; names and priority: A-Z / 1-3.
      setDescending(key === "vehicles" || key === "availability" || key === "last_seen");
    }
  };
  const arrow = (key: SortKey) => (key === sort ? (descending ? " ↓" : " ↑") : "");
  const ariaSort = (key: SortKey) =>
    key === sort ? (descending ? "descending" : "ascending") : "none";

  return (
    <div className="fleet">
      <p className="fleet-sum" role="status">
        <strong>{sum.total} cameras</strong>
        <span className="cam-sep">{sum.current + sum.degraded} online</span>
        <span className="cam-sep">{sum.stale} stale</span>
        <span className="cam-sep">{sum.down} down</span>
        <span className="cam-sep">{sum.nodata} no data yet</span>
        <span className="cam-sep">
          {sum.stream} stream · {sum.snapshot} snapshot
        </span>
        <span className="cam-sep">{sum.mapped} mapped to a light</span>
      </p>

      {synthetic && (
        <p>
          <strong>{synthetic}</strong>
        </p>
      )}

      <div className="fleet-filters" role="group" aria-label="Filter cameras">
        <label>
          Health
          <select
            value={filter.health}
            onChange={(e) => set({ health: e.target.value as FleetFilter["health"] })}
          >
            <option value="all">All</option>
            {HEALTH_GROUPS.map((g) => (
              <option key={g.value} value={g.value}>
                {g.label}
              </option>
            ))}
          </select>
        </label>
        <label>
          Mode
          <select
            value={filter.mode}
            onChange={(e) => set({ mode: e.target.value as FleetFilter["mode"] })}
          >
            <option value="all">All</option>
            <option value="stream">Stream</option>
            <option value="snapshot">Snapshot</option>
          </select>
        </label>
        <label>
          Mapping
          <select
            value={filter.mapped}
            onChange={(e) => set({ mapped: e.target.value as FleetFilter["mapped"] })}
          >
            <option value="all">All</option>
            <option value="mapped">Mapped to a light</option>
            <option value="unmapped">Not mapped</option>
          </select>
        </label>
        <label>
          Lanes (ROI)
          <select
            value={filter.roi}
            onChange={(e) => set({ roi: e.target.value as FleetFilter["roi"] })}
          >
            <option value="all">All</option>
            <option value="yes">Lanes drawn</option>
            <option value="no">Whole picture only</option>
          </select>
        </label>
        <label className="fleet-search">
          Search
          <input
            type="search"
            value={filter.q}
            placeholder="Name or id"
            onChange={(e) => set({ q: e.target.value })}
          />
        </label>
      </div>

      {rows.length === 0 ? (
        <Empty>No camera matches these filters.</Empty>
      ) : (
        <div className="cam-table">
          <table className="table stack-table fleet-table">
            <caption className="sr-only">
              Cameras {(current - 1) * PAGE_SIZE + 1} to {(current - 1) * PAGE_SIZE + rows.length}{" "}
              of {shown.length}, sorted by {SORT_LABELS[sort]}
            </caption>
            <thead>
              <tr>
                <SortHead k="name" label="Camera" sortBy={sortBy} arrow={arrow} aria={ariaSort} />
                <th scope="col">Health</th>
                <th scope="col">Refresh</th>
                <SortHead
                  k="vehicles"
                  label="Vehicles"
                  num
                  sortBy={sortBy}
                  arrow={arrow}
                  aria={ariaSort}
                />
                <SortHead
                  k="availability"
                  label="Availability"
                  num
                  sortBy={sortBy}
                  arrow={arrow}
                  aria={ariaSort}
                />
                <SortHead
                  k="last_seen"
                  label="Last seen"
                  sortBy={sortBy}
                  arrow={arrow}
                  aria={ariaSort}
                />
                <th scope="col">Mapping</th>
                <SortHead k="tier" label="Priority" sortBy={sortBy} arrow={arrow} aria={ariaSort} />
              </tr>
            </thead>
            <tbody>
              {rows.map((c) => {
                const v = c.view;
                const st = cameraStatus(c, now);
                const vehicles = vehicleCount(v);
                const review = reviewText(v);
                const isSel = v.camera_id === selected;
                return (
                  <tr key={v.camera_id} className={isSel ? "fleet-row selected" : "fleet-row"}>
                    <th scope="row" className="stack-head">
                      <button
                        className="linkish"
                        aria-pressed={isSel}
                        onClick={() => onSelect(v.camera_id)}
                      >
                        {v.display_name}
                      </button>
                      <div className="cam-desc">
                        <code>{v.camera_id}</code>
                        {!hasRoi(v) && " · whole picture"} <ProvenanceBadge entry={c} />
                      </div>
                      {review && (
                        <div className="cam-desc">
                          {review.verdict} (checked {review.date})
                        </div>
                      )}
                    </th>
                    <td data-label="Health">
                      <span>
                        <span className={`dot tone-dot-${st.tone}`} aria-hidden /> {st.text}
                      </span>
                    </td>
                    <td data-label="Refresh">
                      <span className={`mode mode-${cameraMode(v)}`}>{refreshText(v)}</span>
                    </td>
                    <td className="num" data-label="Vehicles">
                      {vehicles ?? "—"}
                    </td>
                    <td className="num" data-label="Availability">
                      {v.availability === null ? "—" : `${(v.availability * 100).toFixed(0)} %`}
                    </td>
                    <td data-label="Last seen">{formatAge(ageSeconds(c, now))}</td>
                    <td data-label="Mapping">
                      <span className={v.intersection ? "" : "unmapped"}>
                        {mappingText(v, prettyId)}
                      </span>
                    </td>
                    <td data-label="Priority">
                      {v.priority_tier ? `Tier ${v.priority_tier}` : "—"}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}

      {pages > 1 && (
        <nav className="fleet-pages" aria-label="Camera pages">
          <button
            className="btn btn-ghost"
            disabled={current <= 1}
            onClick={() => setPage(current - 1)}
          >
            ← Previous
          </button>
          <span>
            Page {current} of {pages} ({shown.length} cameras)
          </span>
          <button
            className="btn btn-ghost"
            disabled={current >= pages}
            onClick={() => setPage(current + 1)}
          >
            Next →
          </button>
        </nav>
      )}
    </div>
  );
}

function SortHead({
  k,
  label,
  num = false,
  sortBy,
  arrow,
  aria,
}: {
  k: SortKey;
  label: string;
  num?: boolean;
  sortBy: (key: SortKey) => void;
  arrow: (key: SortKey) => string;
  aria: (key: SortKey) => "ascending" | "descending" | "none";
}) {
  return (
    <th scope="col" className={num ? "num" : undefined} aria-sort={aria(k)}>
      <button className="sort" onClick={() => sortBy(k)}>
        {label}
        {arrow(k)}
      </button>
    </th>
  );
}
