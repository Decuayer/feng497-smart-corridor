# Adding a pilot area

A pilot area is a folder with a configuration file. The network build, the signal plans and the demand need
no new code. Example: [`simulation/network/izmir_pilot_b/build_config.yaml`](../simulation/network/izmir_pilot_b/build_config.yaml)
(Yeşilyurt – Köstence Köprüsü).

State on 2026-12-24: steps 1 to 3 work for area B. Steps 4 to 6 are **not done yet** for any new area.

1. **Streets.** Save an Overpass extract of the area and its query under `data/raw/osm/<area>/` (not in git).
   Take all roads inside the box and the main roads around it.
2. **Configuration.** Copy `izmir_pilot_b/build_config.yaml` to `simulation/network/izmir_<area>/` and change:
   - `osm.file` and `osm.sha256`;
   - `pilot`: contract id -> one OSM node inside each junction. The build stops and lists the junctions if a node
     matches none or several;
   - `corridor`: the order of the lights in both directions;
   - `demand.izum.points`: streets with a published count, or `{}`. **Without a count the demand is an assumption**
     from road classes and `entry_load`. Say so wherever a result is shown;
   - `demand.buses`: leave it out when no line data fits the area;
   - `tls_rules.absorb_rounds`: raise it if the build says "short-link joins did not converge".
3. **Build.** `python -m corridor_twin --twin izmir_<area> build`. Then draw the network and compare every
   light with the map or a camera picture: large junctions with slip roads may be joined too widely.
4. **Validation and evaluation** with separate seeds, as in `simulation/validation/`. An area without counts can be
   checked for deadlocks and teleports, not for realism.
5. **Contracts (DRAFT).** Add the lights to `shared/contracts/intersections.yaml` and run
   `python scripts/validate_contracts.py`.
6. **Dashboard and app:** the area selector.

## Known limits of area B

- No traffic count exists inside it. Its demand is assumed, so its results show how the system behaves there, not how
  much time İzmir would save.
- The light at Köstence Köprüsü joins slip roads over about 80 m. The flyover itself passes without a light.
- No camera view has been checked yet (`kostence-koprusu-kavsagi`, `yesilyurt-kavsagi`).
