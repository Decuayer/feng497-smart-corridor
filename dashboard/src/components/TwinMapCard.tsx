"use client";

import dynamic from "next/dynamic";
import { type ComponentProps, useState } from "react";
import { LOS_TEXT, type Los, SPEED_CLASSES } from "@/lib/simMetrics";
import { Empty } from "./Card";
import type { MapLayer } from "./TwinLayer";

// Leaflet touches `window`, so it must only load in the browser.
const MapView = dynamic(() => import("@/components/MapView"), {
  ssr: false,
  loading: () => <Empty>Loading map...</Empty>,
});

/** The map with a switch between level of service and speeds, and its legend. */
export function TwinMapCard({
  start = "los",
  ...map
}: { start?: MapLayer } & Omit<ComponentProps<typeof MapView>, "layer">) {
  const [layer, setLayer] = useState<MapLayer>(start);
  return (
    <>
      <div className="map-tools">
        <div className="seg" role="group" aria-label="Map layer">
          {(
            [
              ["los", "Level of service and queues"],
              ["speed", "Speeds"],
            ] as const
          ).map(([id, label]) => (
            <button
              key={id}
              className={layer === id ? "btn btn-on" : "btn btn-ghost"}
              aria-pressed={layer === id}
              onClick={() => setLayer(id)}
            >
              {label}
            </button>
          ))}
        </div>
      </div>
      <MapView {...map} layer={layer} />
      <ul className="cam-legend" aria-label="Map legend">
        {layer === "speed"
          ? SPEED_CLASSES.map((c) => (
              <li key={c.id}>
                <span
                  className="sw-line"
                  style={{ background: c.colour, height: c.width }}
                  aria-hidden
                />{" "}
                {c.label}
              </li>
            ))
          : (
              [
                ["C", "ok"],
                ["E", "warn"],
                ["F", "bad"],
              ] as [Los, string][]
            ).map(([l, tone]) => (
              <li key={l}>
                <span className={`los-chip los-${tone}`}>{l}</span>{" "}
                {l === "C"
                  ? "A–C: acceptable waits"
                  : l === "E"
                    ? "D–E: long waits"
                    : `F: ${LOS_TEXT.F}`}
              </li>
            ))}
        <li>
          <b className="los-alert los-alert-inline">!</b> spillback
        </li>
        <li>bigger circle = more vehicles waiting; small number = phase</li>
      </ul>
    </>
  );
}
