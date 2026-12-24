# Attribution and licence of the network data

`twin.net.xml.gz`, `corridor.yaml` and the files in `generated/` are derived from
**OpenStreetMap** data: © OpenStreetMap contributors, available under the
[Open Database License (ODbL) 1.0](https://opendatacommons.org/licenses/odbl/1-0/)
(<https://www.openstreetmap.org/copyright>).

- Extract: Overpass API, data timestamp 2026-12-24T05:12:52Z. All roads in 27.1125–27.1350 E,
  38.3955–38.4062 N and the main roads in 27.1000–27.1480 E, 38.3880–38.4140 N. The sha256 is in
  `build_config.yaml`. The raw extract is not committed (`data/raw/osm/izmir_pilot_b/`).
- Derived database: the SUMO network is a derivative database under the ODbL; if it is
  shared outside the project it must stay under the ODbL and keep this attribution.

Demand: no count exists inside the area. Entry volumes are an ASSUMPTION from road classes. Only the
time-of-day profile comes from data (İzmir Büyükşehir Belediyesi open data, IZUM main-artery counts).
