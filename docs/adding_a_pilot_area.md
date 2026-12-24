# Adding a pilot area

A pilot area is a folder with a configuration file. The network build, the signal plans and the demand need
no new code. Example: [`simulation/network/izmir_pilot_b/build_config.yaml`](../simulation/network/izmir_pilot_b/build_config.yaml)
(Yeşilyurt – Köstence Köprüsü).

State on 2026-12-24: steps 1 to 4 work for area B up to the gridlock check. The comparison of strategies and
steps 5 and 6 are **not done yet** for any new area.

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
5. **Contracts (DRAFT).** Add the lights to `shared/contracts/intersections.yaml` and run
   `python scripts/validate_contracts.py`.
6. **Dashboard and app:** the area selector.

## Known limits of area B

- No traffic count exists inside it. Its demand is assumed, so its results show how the system behaves there, not how
  much time İzmir would save.
- Six lights come from OSM. Four more are an ASSUMPTION: Eşrefpaşa Cd. × 574. Sokak, Ali Rıza Avni Blv. × Saim
  Çıkrıkçı Cd., Halide Edip Adıvar Cd. × 510. Sokak and Ordu Cd. × Ant Cd. Without them the network locks up at
  4,400 veh/h.
- With them, two runs each of the morning, evening and off-peak hour (seeds 2000 and 2001) had no teleport and every
  vehicle got in. There is little congestion: 64 to 98 s lost per trip.
- The light at Köstence Köprüsü joins slip roads over about 80 m. The flyover itself passes without a light.
- No camera view has been checked yet (`kostence-koprusu-kavsagi`, `yesilyurt-kavsagi`).
