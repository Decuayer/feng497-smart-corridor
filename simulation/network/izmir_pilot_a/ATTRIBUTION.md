# Attribution and licence of the network data

`twin.net.xml.gz`, `corridor.yaml` and the files in `generated/` are derived from
**OpenStreetMap** data: © OpenStreetMap contributors, available under the
[Open Database License (ODbL) 1.0](https://opendatacommons.org/licenses/odbl/1-0/)
(<https://www.openstreetmap.org/copyright>).

- Extract: Overpass API, data timestamp 2026-12-24T05:47:44Z. All roads that touch 27.12037–27.13367 E,
  38.41281–38.42383 N. The sha256 is in `build_config.yaml`. The raw extract is not committed (`data/raw/osm/izmir_pilot_a/`).
- Derived database: the SUMO network is a derivative database under the ODbL; if it is
  shared outside the project it must stay under the ODbL and keep this attribution.

Demand: İzmir Büyükşehir Belediyesi open data (IZUM main-artery counts, Cumhuriyet Blv. towards Fevzi Paşa; aggregates
only in `generated/`). All other entry volumes are an ASSUMPTION from road classes.
