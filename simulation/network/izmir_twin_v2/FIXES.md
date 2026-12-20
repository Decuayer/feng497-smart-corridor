# Network fixes of izmir_twin_v2

What was wrong with `izmir_twin_v1` at full demand, what was changed, and why. Every fix is a patch
or a rule in this folder; there are no unrecorded edits. Nothing here was surveyed in the field.
Sources checked: the OSM extract (tags, signal nodes, lane counts) and the Tekel camera view.
Satellite imagery and OSM edit history were **not** available offline and were not checked.

| Id | Location | Problem in v1 | Fix | Evidence |
|---|---|---|---|---|
| F01 | 20 arterial merges (rule) | Priority merge: a saturated main road leaves the other road 39 veh/h | Zipper merge where lanes in > lanes out | Isolated 2+2→3 merge test: 3,597 / 39 veh/h with priority, 2,652 / 2,652 with zipper |
| F02 | 16 crossings (`fixes.signals`) | Arterial crossings without a light | Traffic light, Webster plan | 7 have an OSM signal 5–33 m away; 9 are **ASSUMPTION** |
| F03 | Fevzi Paşa × Gaziler | Two lights 13 m apart with 0–22 m links between them; the queue head of Fevzi Paşa | Four nodes joined into one junction, one light | Queue continuous to this point, free flow after it |
| F04 | Eşrefpaşa Cd., four places | Stubs of 0.2–12 m cannot hold a queue | Joined | Edge lengths |
| F05 | Gaziler Cd. split | 0.2 m stub after a light | Joined | Edge length |
| F06 | 235488943 | 0.2 m stub | Joined | Edge length |
| F07 | Gaziler × Bozkurt | 0.2 m stub before the light | Joined | Edge length |
| F08 | Fevzi Paşa × Gazi Osman Paşa | 11.5 m stub before the light | Joined | Edge length |
| F09 | Ballıkuyu Cd. | 0.2 m stub | Joined | Edge length |
| F10 | Cumhuriyet → Talatpaşa (1360403889 → 93194156) | One of two lanes continues | Both lanes continue | OSM `lanes=2` on both roads; lane use **ASSUMPTION** |
| F11 | Gaziler (295027678#0 → #1) | One of two lanes continues | Both lanes continue | Both edges have 2 lanes in the net; **ASSUMPTION** (no `lanes` tag) |
| F12 | Gaziler (9380195#1 → #3) | One of two lanes continues | Both lanes continue | As F11 |
| F13 | Talatpaşa → Atatürk (1359944727 → 23615959) | One of two lanes turns | Both lanes turn | OSM `lanes=2` on both roads; **ASSUMPTION** |
| F14 | 5 lights (rule) | Extra phases that only serve a side street; at Fevzi Paşa × Gazi Osman Paşa this capped the road below its own count | Compatible phases merged, side-street links yield inside another phase; conflict check must pass | Capacity 3,392 → 3,796 veh/h; count 3,463 |
| F15 | Fevzi Paşa Blv. stop line at Basmane (739763301#7) | Five lanes, but two had no connection | Two lanes turn right into the two-lane Gaziler, the next two go straight on; no lane was added | Net geometry; the count (3,463 veh/h) needs more than the three lanes used; lane use **ASSUMPTION** |
| F16 | 6 one-way merges that also have an exit (rule), e.g. the ramp 52578714 to the Mustafa Kemal Sahil Blv. and Gaziler 9380195#11 | F01 skipped them; the ramp served 9-34 % of its demand in the first sweep | Zipper merge, only where no paths cross | `sweep_before_f15f16` runs, samples 3, 9, 20, 29 |

## Evidence before and after

AM, both counts requested at 100 %, assumed entry load 0.5, no rerouting, teleport after 300 s, 75
simulated minutes, seeds 1000 and 1001. Counts: Fevzi Paşa 3,463 and Cumhuriyet 1,872 veh/h.

| Network | Arrived | Teleports | Speed km/h | Fevzi Paşa veh/h | Cumhuriyet veh/h |
|---|---|---|---|---|---|
| F01, F02 | 10,464 / 10,323 | 276 / 308 | 13.6 / 12.8 | 632–2,088 | 700–1,328 |
| + F03, F10 | 12,728 / 12,677 | 105 / 118 | 18.1 / 17.6 | 2,276–2,720 | 1,092–1,276 |
| + F04–F09, F11, F12 | 12,916 / 13,010 | 84 / 66 | 18.3 / 18.6 | 2,896–3,152 | 1,068–1,204 |
| + F13 | 13,118 / 13,407 | 68 / 61 | 20.0 / 21.5 | 2,804–3,088 | 1,412–1,572 |

These are development runs, not the validation (`simulation/validation/REPORT_v2.md`).

**Tried and rejected:** joining Gaziler 2202656639/255970740 into F03. Served flow on Fevzi Paşa fell
to 204–1,204 veh/h and teleports rose to 471–531.

## Known limits

- Çankaya: each approach has one lane turning right to Gazi Osman Paşa. This keeps the planned
  Cumhuriyet flow about 10 % below its count. OSM gives no reason to add a lane, so none was added.
- Kerbside parking: the extract has only `no_stopping` tags on these arterials, so no parking
  friction is modelled.
- Bus stops: the positions are OSM nodes; the in-lane stop and the 20 s dwell are ASSUMPTION.
