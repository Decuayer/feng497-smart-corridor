# Adding a pilot area

A pilot area is a folder with a configuration file. The network build, the signal plans and the demand need
no new code. Example: [`simulation/network/izmir_pilot_b/build_config.yaml`](../simulation/network/izmir_pilot_b/build_config.yaml)
(Yeşilyurt – Köstence Köprüsü).

Both areas run in the simulation, the dashboard and the app. In the dashboard and the app they are **recorded**
simulations: the live demo runs the core network only.

1. **Streets.** Save an Overpass extract of the area and its query under `data/raw/osm/<area>/` (not in git).
   Take only the roads that touch the box. A first version of area B also had the main roads up to 1.5 km around it;
   it locked up on crossings that have nothing to do with the area.
2. **Configuration.** Copy `izmir_pilot_b/build_config.yaml` to `simulation/network/izmir_<area>/` and change:
   - `osm.file` and `osm.sha256`;
   - `pilot`: contract id -> one OSM node inside each junction. The build stops and lists the junctions if a node
     matches none or several;
   - `corridor`: the order of the lights in both directions;
   - `demand.izum.points`: streets with a published count, or `{}`. **Without a count the demand is an assumption**
     from road classes and `entry_load`. Say so wherever a result is shown;
   - `demand.buses`: leave it out when no line data fits the area;
   - `demand.lp.exit_slack`: needed without counts. Otherwise every entry uses its nearest exits and the pilot lights
     get no traffic at all;
   - `tls_rules.absorb_rounds`: raise it if the build says "short-link joins did not converge".
3. **Build.** `python -m corridor_twin --twin izmir_<area> build`. Then draw the network and compare every
   light with the map or a camera picture: large junctions with slip roads may be joined too widely.
   Read `generated/build_report.md`: a light with `Y` 0 has no traffic.
4. **Check in SUMO.** Run every scenario and look at teleports and at vehicles that never got in. The usual cause of a
   lock-up is a divided road whose two halves became two junctions with a 0 m link between them. Join them in
   `patches/nodes.nod.xml`, and add a light in `fixes.signals` where two arterials cross (ASSUMPTION if OSM has none).
   Then compare the strategies on separate seeds. An area without counts can be checked for deadlocks, not for realism.
5. **Contracts (DRAFT).** Add the area to the section `areas` of `shared/contracts/intersections.yaml` (its lights,
   its network, `demand: counted` or `assumed`), add the network to `ai/configs/fixtures.yaml` and copy
   `ai/configs/strategies_izmir_pilot_b.yaml`. Then `python scripts/validate_contracts.py`.
6. **Compare the strategies.** Choose the B1 cycle on seeds 2000 to 2002, write the plan down, then run once on seeds
   that nobody used:

   ```bash
   CORRIDOR_TWIN=izmir_<area> python -m corridor_ai.congestion.evaluate --final \
     --scenarios am_peak_100 pm_peak_100 --strategies b0 b1 s1_acyclic s1_fair \
     --seeds 1100 1101 ... 1111 --out ai/runs/congestion/final_<area>
   python -m corridor_ai.reporting.areas <area id>=ai/runs/congestion/final_<area>
   python scripts/generate_contract_models.py
   ```

   The last two commands write `shared/contracts/registry/area_results.json` and the registry that the backend serves.
7. **Dashboard and app.** Nothing to write: the area selector of the dashboard and the screen "Pilot areas" of the app
   read the registry. `make demo-data` records the before/after view of every area it does not have yet.

## Results on held-out seeds

Total delay against today's assumed plans, seeds 1100 to 1111, 96 runs per area, no safety violation
([plan](delivery/evaluation_plan_areas.md), figure `presentation/figures/areas_vs_b0.png`):

| | Area B, morning | Area B, evening | Area A, morning | Area A, evening |
|---|---|---|---|---|
| B1 re-timed plans | −35.4 % ± 2.7 | −29.1 % ± 4.8 | +3.7 % ± 3.9 | +11.4 % ± 5.6 |
| S1 max-pressure | **−51.1 % ± 4.2** | **−36.8 % ± 6.6** | +80.1 % ± 8.4 | +111.8 % ± 24.8 |
| S1-fair | −48.0 % ± 4.5 | −34.4 % ± 7.0 | +78.0 % ± 9.3 | +110.5 % ± 20.6 |

- **The method transfers to area B and fails in area A.** So a new area needs its own simulation before anything else.
- In area B, S1 lengthens the slowest side streets in the morning (28 s to 41 s, +46 % ± 37). S1-fair shows no clear rise
  (+8 % ± 21) and keeps almost the whole gain.
- The traffic is assumed. These are not savings for İzmir.

## Known limits of area B

- No traffic count exists inside it. Its demand is assumed, so its results show how the system behaves there, not how
  much time İzmir would save.
- Six lights come from OSM. Five more are an ASSUMPTION: Eşrefpaşa Cd. × 574. Sokak, Ali Rıza Avni Blv. × Saim
  Çıkrıkçı Cd., Halide Edip Adıvar Cd. × 510. Sokak, Ordu Cd. × Ant Cd. and Gökdere Cd., and Ali Rıza Avni Blv. ×
  Eski İzmir Cd. Without them the network locks up.
- Morning peak, seeds 2000 to 2007, plans of today: no teleport. 80 to 166 of about 8,900 vehicles still wait at the
  edge of the map when the run ends. A check with two seeds had missed a lock-up that seed 2002 showed: use at least
  eight.
- The light at Köstence Köprüsü joins slip roads over about 80 m. The flyover itself passes without a light.
- No camera view has been checked yet (`kostence-koprusu-kavsagi`, `yesilyurt-kavsagi`).

## Area A, Konak south-west (`izmir_pilot_a`)

- **Max-pressure does worse than the fixed plans here.** The Mithatpaşa approach starts at the edge of the map, 236 m
  before the light. Its queue grows outside the map, where the controller cannot see it. A real detector that is too
  short has the same effect.
- Built from its configuration file alone, without new code or node patches. Three lights, one of them from OSM signals
  at the junction (Halil Rıfat Paşa Cd.); Mithatpaşa Cd. × Konak is an ASSUMPTION.
- One İZUM count lies inside it (Fevzi Paşa Blv.). The demand meets it in the evening and off-peak hour (both scaled
  from the morning count by the daily profile) and stays 7 % below it in the morning (3,231 of 3,462 veh/h).
- The same streets are part of `izmir_twin_v3`.
