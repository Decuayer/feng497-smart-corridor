"""izmir_twin_v1: the SUMO digital twin of the Alsancak–Konak corridor.

Build pipeline (`python -m corridor_twin build`):

1. network: OSM extract (pinned by sha256) -> netconvert stages 1-3 of the osm_alsancak_v1
   pipeline (corridor_ai.netbuild.osm_v1, reused) with the twin's patches;
2. demand: IZUM-calibrated O/D as Poisson route flows (routeSampler) + ESHOT buses;
3. signal plans: Webster on the design-hour demand, within the project limits;
4. scenarios: base, am_peak, pm_peak, incident, emergency (+ camera-calibrated);
5. validation: GEH on the count points, travel times, teleports.
"""
