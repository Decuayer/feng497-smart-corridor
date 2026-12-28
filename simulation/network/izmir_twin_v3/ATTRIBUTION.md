# Attribution and licence of the network data

`twin.net.xml.gz`, `corridor.yaml` and the files in `generated/` are derived from
**OpenStreetMap** data: © OpenStreetMap contributors, available under the
[Open Database License (ODbL) 1.0](https://opendatacommons.org/licenses/odbl/1-0/)
(<https://www.openstreetmap.org/copyright>).

- Extract: Overpass API, bounding box 27.1216–27.1584 E, 38.4123–38.4437 N (the pilot area
  38.4150–38.4410 N, 27.1250–27.1550 E plus about 300 m), data timestamp
  2026-12-10T10:29:21Z, sha256 recorded in `build_config.yaml`. The raw extract is not
  committed (`data/raw/osm/alsancak_v1/`, see `data/README.md`).
- Second extract for the entry roads: Overpass API, 2026-12-24, all roads in 27.1185–27.1584 E, 38.4105–38.4437 N and
  trunk, primary and secondary roads in 27.0800–27.2050 E, 38.3850–38.4620 N. Also pinned by sha256 and not committed
  (`data/raw/osm/izmir_v3/`).
- Derived database: the SUMO network is a derivative database under the ODbL; if it is
  shared outside the project it must stay under the ODbL and keep this attribution.

Demand calibration data (not redistributed here, aggregates only in `generated/`):
İzmir Büyükşehir Belediyesi open data (IZUM main-artery counts, segment travel times)
and ESHOT bus lines and timetables, under the terms of the İzmir open data portal.
