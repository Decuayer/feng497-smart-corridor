"""Small TraCI layer of the twin izmir_twin_v1.

    from twin_traci import TwinSim

    with TwinSim("am_peak", seed=1000) as sim:          # headless (libsumo if available)
        ctl = sim.control("alsancak_station")           # safety layer (PhaseMachine)
        while sim.time < 600:
            ctl.request(1)                               # ask for green phase 1
            sim.step()                                   # 1 s; the machine drives the light
        print(sim.lane_metrics(["1304275014_0"]))
        print(sim.signal("alsancak_station"))

Rules:

* Signals change only through the safety layer: `control(tls)` attaches corridor_ai's
  PhaseMachine (min green 10 s, max green 60 s, yellow 3 s, all-red 1 s, no conflicting
  greens). There is deliberately no raw "set phase" method. Lights without a controller
  run the twin's own program (Webster plans).
* Lane metrics: vehicles, halted vehicles (speed < 0.1 m/s), queue in vehicles and metres
  (halted vehicles' length + gap), accumulated waiting time, occupancy (%).
"""

from twin_traci.api import LaneMetrics, SignalInfo, TwinSim, scenario_config

__all__ = ["LaneMetrics", "SignalInfo", "TwinSim", "scenario_config"]
