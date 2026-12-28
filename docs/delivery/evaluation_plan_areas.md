# Evaluation plan: pilot areas A and B

Status: **REGISTERED** on 2026-12-24, before any run on the held-out seeds 1100-1111 of these networks.
Simulation only.

## Question

Do the strategies that were developed on the core network behave the same in two areas they were never tuned on?
This is a test of transfer. It is **not** an estimate of a benefit for İzmir: the traffic of area B is assumed, and
only one street of area A is counted.

## Design

- **Networks:** `izmir_pilot_a` (Konak south-west), `izmir_pilot_b` (Yeşilyurt – Köstence Köprüsü).
- **Scenarios:** am_peak_100, pm_peak_100.
- **Strategies:** b0, b1, s1_acyclic, s1_fair. S1 and S1-fair keep the parameters of the core network. B1 gets one
  cycle per area and period out of 60, 90 and 120 s: the lowest mean delay on seeds 2000-2002.
- **Seeds:** 1100-1111, once.
- **Statistics:** paired differences against B0 with a 95 % t-interval. No significance claim and no ranking across
  areas. Every run is reported; one safety violation disqualifies a strategy.

## Known before the run (seeds 2000-2002, tuning)

- B1 cycles by the rule above, mean delay in veh-h for 60 / 90 / 120 s. Area A: morning 510 / 270 / **209**, evening
  397 / 172 / **107**. Area B: morning 285.4 / **284.9** / 611, evening **105** / 119 / 115. With 120 s area B locked up
  on one morning seed (156 teleports).
- B0 is a Webster plan computed for exactly this assumed traffic. That favours B0, more than on the core network.
- Area A: no strategy beat B0. S1 lost most at the Mithatpaşa approach, which starts at the edge of the map after
  236 m. The queue grows outside the map, where max-pressure cannot see it. The network was not changed for that.
