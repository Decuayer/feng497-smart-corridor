import { fmt, isLive, networkState, type SimState } from "@/lib/simMetrics";
import type { Emergency } from "@/lib/types";
import { Empty } from "./Card";
import { Tile } from "./Tile";

/** The network in numbers. Source: the running simulation. */
export function NetworkTiles({
  sim,
  now,
  emergencies,
}: {
  sim: SimState | null;
  now: number;
  emergencies: Emergency[];
}) {
  if (!sim) return <Empty>No measurements from the simulation yet.</Empty>;
  const n = sim.network;
  const state = networkState(n.vehicles, n.critical_vehicles);
  return (
    <>
      <p className="sub">
        <SimBadge sim={sim} now={now} /> Every number comes from the running digital twin, not from
        the street.
      </p>
      <div className="tiles">
        <Tile
          label="Vehicles in the network"
          value={fmt(n.vehicles)}
          unit={n.critical_vehicles ? `of ${fmt(n.critical_vehicles)} critical` : undefined}
          note={state.text}
          tone={state.tone}
        />
        <Tile
          label="Waiting to enter"
          value={fmt(n.waiting_outside)}
          unit="veh"
          note={n.waiting_outside ? "queues reach the edge of the model" : "no backlog"}
          tone={n.waiting_outside ? "warn" : "ok"}
        />
        <Tile
          label="Finished trips"
          value={fmt(n.throughput_veh_h)}
          unit="veh/h"
          note="last 5 simulated min"
        />
        <Tile
          label="Network speed"
          value={fmt(n.mean_speed_kmh)}
          unit="km/h"
          note="all vehicles, stops included"
        />
        <Tile
          label="Total delay so far"
          value={fmt(n.total_delay_veh_h)}
          unit="veh-h"
          note="against free driving, waiting to enter included"
        />
        <Tile
          label="Lights with spillback"
          value={String(n.spillback_lights)}
          unit={`of ${sim.lights.length}`}
          note={n.spillback_lights ? "green, but no room behind the light" : "none now"}
          tone={n.spillback_lights ? "bad" : "ok"}
        />
        <Tile
          label="Emergency vehicles"
          value={String(emergencies.length)}
          note={emergencies.length ? "green wave requested" : "none"}
        />
      </div>
    </>
  );
}

export function SimBadge({ sim, now }: { sim: SimState | null; now: number }) {
  return isLive(sim, now) ? (
    <span className="badge badge-live">simulation (live)</span>
  ) : (
    <span className="badge badge-rec">
      {sim ? "simulation, last known values" : "simulation not reporting"}
    </span>
  );
}
