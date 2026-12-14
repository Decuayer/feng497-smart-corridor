# Pilot expansion: decision memo (PROPOSAL)

**Status:** proposal for Demir (PM), 2026-12-14. Nothing here changes `simulation/`, `analysis/`,
`ai/` or `shared/contracts/intersections.yaml`. Adding a pilot needs Öykü (SUMO network), Ayça
(baselines) and the AI owner to agree, and a separate PR to `intersections.yaml`.

**Data basis, read this first.** The camera availability comes from **one probe round on
2026-12-11** (`edge/reports/probe/summary_2026-12-11_round1.csv`), not from fleet runs: the live
window (09:00–17:00 Istanbul) was closed while this analysis was made, so no fleet run and no ramp
test have happened yet. One round is a snapshot, not an availability figure. **No traffic has
been measured** at any candidate: the traffic criterion is a neutral 0.5 everywhere, so it does
not change the ranking today. Re-run `scripts/pilot_candidates.py` after the first fleet runs:
it then reads `data/raw/edge_telemetry/fleet_*.json` (availability) and the live JSONL
(vehicles per picture) by itself.

## Reproduce

```bash
cd edge
.venv/bin/python scripts/pilot_candidates.py            # from the cached OSM extract
.venv/bin/python scripts/pilot_candidates.py --refresh  # ask Overpass again (needs network)
```

Outputs here: [candidates.md](candidates.md) (ranked tables, extension options, sensitivity),
[candidates.csv](candidates.csv) (every candidate with its reasons),
[candidates.geojson](candidates.geojson) (also the dashboard layer
`dashboard/public/pilot_candidates.geojson`), [osm_junctions.geojson](osm_junctions.geojson)
(every signalised junction in the camera area), [sumo_extension.md](sumo_extension.md) (boxes and
signal lists for Öykü), [intersections_proposal.yaml](intersections_proposal.yaml) (DRAFT entries,
not applied). The OSM answers are cached in `data/raw/osm/` (gitignored).

## Method

1. **Signalised junctions:** every `highway=traffic_signals` node of OpenStreetMap in the camera
   area (38.30–38.56 N, 26.90–27.27 E): 648 nodes, joined into **219 junctions** when closer
   than 50 m (ASSUMPTION: about what `netconvert --junctions.join` does; 32 junctions (15 %)
   join more than 4 nodes and are flagged "check the extent"). 26 of them lie in today's network
   box; the other **193 are candidates**.
2. **Cameras:** the 92 IZUM cameras with a position; own camera ≤ 60 m, proxy ≤ 400 m (as the
   camera mapping of ADR 0006).
3. **Score** (0–100) = weighted sum of six criteria in 0..1, weights decided by Demir:

   | Criterion | Weight | Measured as |
   |---|---|---|
   | Camera coverage × availability | 30 % | 1 for an own camera, 0.6→0.2 for a proxy (60→400 m), × measured availability, combined over all cameras in reach |
   | View quality / verification | 15 % | 1 verified, 0.5 usable but unchecked, lower for poor or not road-facing views (camera_review.yaml) |
   | Observed traffic | 15 % | vehicles per picture from fleet runs, scaled to the busiest; 0.5 when not measured (all today) |
   | Connectivity to the corridor | 25 % | 1 within 500 m of a current light, 0 from 3 km |
   | Signalised neighbours | 10 % | other signalised junctions within 600 m (cap 8) |
   | Data availability | 5 % | ESHOT bus stops within 300 m (cap 6) and an IZUM camera in reach. ASSUMPTION: bus stops stand in for ESHOT lines; IZUM counting-station data is not available to us, so it is not scored |

4. **Two lists:** contiguous corridor extensions (≤ 1.5 km from a current light; ASSUMPTION:
   about two signal spacings) and separate clusters (further away, linked when closer than
   700 m). A cluster is ranked by the mean score of its best three junctions.
5. **Sensitivity:** each weight ±50 % (others renormalised) and equal weights, 13 scenarios.
   The two best junctions stay in the top 10 in **13/13** scenarios, the next three in 12/13:
   Halil Rıfat Paşa drops to rank 14 when the connectivity weight is halved, the two Kostence
   junctions to ranks 11 and 13 with equal weights.

## Options

### Option A (recommended): extend the corridor south-west towards Konak

- **Junctions:** Halil Rıfat Paşa Caddesi (`osm_4046547861`, score **59.2**, best contiguous
  candidate) and Mustafa Kemal Sahil Bulvarı (`osm_6871161294`, 50.8), about 950 m beyond
  `fevzi_pasa_x_sehit_fethi_bey`.
- **Cameras:** `konak-dis-hastanesi` (proxy, 120 m, worked in the probe), `varyant` (243 m) and
  `bayramyeri` (365 m), both inconclusive in the probe.
- **SUMO size:** box `38.41281,27.12037,38.42383,27.13367`: 4 signalised junctions, 185 OSM ways,
  **32.8 km** of road (+24 % on today's 139 km), overlapping the current network so it can be
  merged.
- **For:** continues the green wave and the emergency corridor along the arterial; small
  network change; the score survives every weight scenario.
- **Against:** proxy cameras only, none of their views checked; two of three cameras unproven.

### Option B: extend north-east along Şehitler Caddesi

- **Junctions:** Şehitler Caddesi (`osm_6919645149`, 51.9) and its neighbour
  (`osm_6919645150`, 46.2), about 1.2 km beyond `liman_x_sehitler`.
- **Camera:** `meslek-fabrikasi` (proxy, 139 m, worked in the probe).
- **SUMO size:** box `38.43541,27.14734,38.44115,27.16479`: 4 signals, 88 ways, **18.1 km**:
  the smallest change.
- **For:** cheapest to model; extends the Alsancak end of the corridor.
- **Against:** one proxy camera; lower score; less through-traffic relevance than option A
  (to be checked with Ayça's counts).

### Option C: a separate, camera-rich test area at Kostence Köprüsü / Yeşilyurt

- **Junctions:** the best separate cluster by cluster score (`cluster_osm_2503094370`, 6
  junctions, mean 50.1), 2.5 km south of the network, around `osm_2503094370` (57.0),
  Halide Edip Adıvar Caddesi (`osm_11357635443`, 56.5) and Ali Rıza Avni Bulvarı × Gazeteci
  Hasan Tahsin Caddesi (`osm_5462749000`, 56.2).
- **Cameras:** **own** cameras `kostence-koprusu-kavsagi` (24–49 m) and `yesilyurt-kavsagi`
  (58 m), plus `esrefpasa` (proxy); all worked in the probe.
- **SUMO size:** box `38.39672,27.11394,38.40507,27.13379`: 7 signals, 340 ways, **64.7 km**: a
  second network, not an extension.
- **For:** the best camera coverage of all options, a good place to compare live and simulated
  queues; independent of the corridor's network.
- **Against:** no green-wave or emergency-corridor link to the pilot; a second SUMO network
  and demand model to build and calibrate.

The two single best junctions are separate ones with own cameras: Zübeyde Hanım Kavşağı
(`osm_470335067`, 60.0, 3.8 km away) and Ege Üniversitesi Kavşağı (`osm_1886756065`, 59.6,
5.7 km). They are strong camera sites but far from the corridor; see candidates.md.

**Recommendation:** option A as the next pilot step (it serves the project's corridor and
emergency goals and is a modest SUMO change), and option C as the place to validate the camera
pipeline against the simulation, if the team has time for a second network. Decide only after
the checks below.

## What Demir must verify by eye

1. Do `konak-dis-hastanesi`, `varyant` and `bayramyeri` (option A), `meslek-fabrikasi`
   (option B) and `kostence-koprusu-kavsagi`, `yesilyurt-kavsagi` (option C) actually show the
   candidate junction, and which approaches? (Preview: `python -m corridor_edge fleet --live
   --preview`, or `fleet-snapshots --live`, then mark the result in `configs/camera_review.yaml`.)
2. Are the OSM signals real and current (satellite or street view, or a visit)? Junctions with
   many joined nodes are flagged in candidates.csv ("check the extent").
3. After one or two daytime fleet runs: re-run the script; availability then comes from the
   fleet, and traffic from real pictures.

## What we need from others

- **Öykü (simulation/):** netconvert of the chosen box (commands in
  [sumo_extension.md](sumo_extension.md)), merge with `osm_alsancak_v1`, SUMO tls ids for the
  new lights, demand (O/D) for the extension; then the real ids for `intersections.yaml`.
- **Ayça (analysis/):** Webster baselines and queueing estimates for the new junctions; any
  count data that supports or contradicts the choice (through traffic, bus lines).
- **AI owner (ai/):** impact of more agents on the MARL setup (observation and action spaces,
  training time), and whether the emergency corridor logic needs the new route.
- **Nihat (edge/):** ROI lanes for the chosen cameras once their views are verified.

## Risks

- **One probe round** stands in for availability; cameras that timed out once may work.
- **Views unverified:** every candidate camera is "view not checked yet"; the coverage score
  assumes the camera sees the junction.
- **OSM quality:** signal tags may be missing, outdated or split; the 50 m join is a heuristic.
- **Weights are judgement:** the sensitivity check shows the top is stable, but the lists below
  rank 5 reshuffle with the weights.
- **Traffic not measured:** the 15 % traffic weight does not differentiate today.

---
Signalised junctions, street names, roads and bus stops: © OpenStreetMap contributors, available
under the Open Database Licence (ODbL) 1.0, https://www.openstreetmap.org/copyright. Camera names
and positions: İzmir Büyükşehir Belediyesi, Trafik Kameraları, CC BY 4.0.
