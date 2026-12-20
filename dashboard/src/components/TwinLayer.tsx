"use client";

import L from "leaflet";
import { useEffect, useRef } from "react";
import { Marker, Tooltip, useMap } from "react-leaflet";
import { prettyId } from "@/lib/locations";
import type { Preclear } from "@/lib/greenwave";
import { shownPhase, signalMode } from "@/lib/signals";
import { LOS_TEXT, LOS_TONE, type Los, type SimState, speedClass } from "@/lib/simMetrics";
import { pairs, type TwinMap } from "@/lib/twinMap";
import type { Signal } from "@/lib/types";

export type MapLayer = "los" | "speed";

const FILL = { ok: "#1a7f37", warn: "#9a6700", bad: "#cf222e", muted: "#57606a" } as const;
const icons = new Map<string, L.DivIcon>();

/** A light: its LOS letter, its phase number and, when its exit is full, a "!" badge. */
function lightIcon(los: Los | null, phase: string, spill: boolean, size: number): L.DivIcon {
  const key = `${los}-${phase}-${spill}-${size}`;
  let icon = icons.get(key);
  if (!icon) {
    const colour = FILL[los ? LOS_TONE[los] : "muted"];
    const small = phase ? `<small>${phase}</small>` : "";
    icon = L.divIcon({
      className: "los-icon",
      html:
        `<span class="los-mark${spill ? " los-spill" : ""}" style="width:${size}px;height:${size}px;` +
        `background:${colour}">${los ?? "–"}${small}</span>${spill ? '<b class="los-alert">!</b>' : ""}`,
      iconSize: [size, size],
      iconAnchor: [size / 2, size / 2],
    });
    icons.set(key, icon);
  }
  return icon;
}

/** Only a short phase id ("p2", "2") fits into the marker; the tooltip has all of it. */
const shortPhase = (s: Signal | undefined): string =>
  s ? (/(\d{1,2})$/.exec(shownPhase(s))?.[1] ?? "") : "";

/** The running twin on the map: speeds of the main streets, LOS, queues, phases, spillback. */
export function TwinLayer({
  sim,
  twin,
  layer,
  signals,
  preclears,
  selectedLink,
  onPickLink,
  onSelect,
}: {
  sim: SimState;
  twin: TwinMap | null;
  layer: MapLayer;
  signals: Record<string, Signal>;
  preclears: Preclear[];
  selectedLink?: string;
  onPickLink?: (id: string) => void;
  onSelect: (id: string) => void;
}) {
  return (
    <>
      {twin && (
        <Streets
          sim={sim}
          twin={twin}
          showSpeed={layer === "speed"}
          selected={selectedLink}
          onPick={onPickLink}
        />
      )}
      {sim.lights.map((l) => {
        const eta = preclears.find((p) => p.intersectionId === l.id);
        const s = signals[l.id];
        const size = 22 + Math.min(18, Math.round(l.queue_veh / 10) * 2);
        const los = l.los as Los | null;
        return (
          <Marker
            key={`${l.id}-${!!eta}`}
            position={[l.y, l.x]}
            icon={lightIcon(los, shortPhase(s), l.spillback, layer === "speed" ? 20 : size)}
            title={prettyId(l.id)}
            alt={`${prettyId(l.id)}: level of service ${los ?? "unknown"}${l.spillback ? ", spillback" : ""}`}
            zIndexOffset={l.spillback ? 300 : 200}
            eventHandlers={{ click: () => onSelect(l.id) }}
          >
            <Tooltip permanent={!!eta} direction="top" className={eta ? "eta-tip" : undefined}>
              {eta ? (
                <strong>{eta.etaS === null ? "arriving" : `ETA ${eta.etaS} s`}</strong>
              ) : (
                <>
                  <strong>{prettyId(l.id)}</strong> (simulation)
                  <br />
                  {los
                    ? `Level of service ${los}: ${LOS_TEXT[los]}, ${l.delay_s} s per vehicle`
                    : "No vehicles in the last 5 min"}
                  <br />
                  {l.queue_veh} vehicles waiting
                  {s && (
                    <>
                      <br />
                      Phase {shownPhase(s)} · {signalMode(s)}
                    </>
                  )}
                  {l.spillback && (
                    <>
                      <br />
                      <strong>Spillback: the street behind the light is full</strong>
                    </>
                  )}
                </>
              )}
            </Tooltip>
          </Marker>
        );
      })}
    </>
  );
}

/** 700 street sections, drawn once on a canvas and only restyled when the speeds change. */
function Streets({
  sim,
  twin,
  showSpeed,
  selected,
  onPick,
}: {
  sim: SimState;
  twin: TwinMap;
  showSpeed: boolean;
  selected?: string;
  onPick?: (id: string) => void;
}) {
  const map = useMap();
  const lines = useRef<L.Polyline[]>([]);
  const pick = useRef(onPick);
  const speeds = useRef(new Map<number, number>());
  useEffect(() => {
    pick.current = onPick;
  });
  useEffect(() => {
    const renderer = L.canvas({ tolerance: 5 });
    const group = L.layerGroup().addTo(map);
    lines.current = twin.links.map((l, i) =>
      L.polyline(pairs(l.line), { renderer, weight: 2, color: "#7d8794", opacity: 0 })
        .on("click", () => l.lanes.length && pick.current?.(l.id))
        .bindTooltip(
          () => {
            const pct = speeds.current.get(i);
            return `${l.name || "(unnamed)"}: ${pct === undefined ? "no traffic now" : `${pct} % of the speed limit`} (simulation)`;
          },
          { sticky: true },
        )
        .addTo(group),
    );
    return () => {
      group.remove();
      renderer.remove();
      lines.current = [];
    };
  }, [map, twin]);
  useEffect(() => {
    speeds.current = new Map(sim.link_speeds as [number, number][]);
    twin.links.forEach((l, i) => {
      const pct = speeds.current.get(i);
      const c = speedClass(pct ?? 100);
      const chosen = l.id === selected;
      lines.current[i]?.setStyle(
        chosen
          ? { color: "#8250df", weight: 9, opacity: 1 }
          : { color: c.colour, weight: c.width, opacity: showSpeed ? 0.9 : 0 },
      );
    });
  }, [sim.link_speeds, showSpeed, selected, twin]);
  return null;
}
