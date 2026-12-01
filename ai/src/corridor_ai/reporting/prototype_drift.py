"""Re-measure the legacy prototype's controller/SUMO phase mismatch (about 3 s).

The prototype (ai/prototype) switched lights with ``setPhase`` without pinning the phase
duration, so SUMO's own program kept advancing. This runs it for 600 s with every agent
always choosing KEEP and counts, after every 5 s step, how often the controller's phase
index differs from the phase SUMO actually shows.

    python -m corridor_ai.reporting.prototype_drift
writes ai/runs/reporting/prototype_drift.json.
"""

from __future__ import annotations

import json
import sys
import time

from corridor_ai.common.paths import AI_DIR, RUNS_DIR

OUT = RUNS_DIR / "reporting" / "prototype_drift.json"


def measure(sim_s: int = 600, seed: int = 42) -> dict:
    sys.path.insert(0, str(AI_DIR / "prototype"))
    import traci  # noqa: PLC0415 - optional dependency of this tool only
    from envs.sumo_marl_env import SumoTTLEnv  # noqa: PLC0415
    from prototype_paths import CONFIG_PATH, NET_FILE, ROUTE_FILE  # noqa: PLC0415

    env = SumoTTLEnv(CONFIG_PATH, NET_FILE, ROUTE_FILE, use_gui=False, delta_time=5, min_green=10)
    traci.start(["sumo", "-n", NET_FILE, "-r", ROUTE_FILE, "--no-warnings", "true",
                 "--no-step-log", "true", "--seed", str(seed)])  # fmt: skip
    checks = mismatches = 0
    t0 = time.time()
    try:
        while traci.simulation.getTime() < sim_s:
            env.step({a: 0 for a in env.agents})
            for a in env.agents:
                checks += 1
                shown = traci.trafficlight.getPhase(env.config[a]["tls_id"])
                mismatches += int(env.current_phase_idx[a] != shown)
    finally:
        traci.close()
    return {
        "what": "legacy prototype, keep-only actions, controller phase index vs SUMO phase",
        "network": "ai/sim_fixtures/osm_alsancak_v0 (osm.passenger.trips.xml)",
        "agents": len(env.agents),
        "sim_s": sim_s,
        "seed": seed,
        "checks": checks,
        "mismatches": mismatches,
        "wall_s": round(time.time() - t0, 1),
    }


def main() -> None:
    res = measure()
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(res, indent=1), "utf-8")
    print(json.dumps(res))


if __name__ == "__main__":
    main()
