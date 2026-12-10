# osm_alsancak_v1 validation (Phase 4)

> **PLACEHOLDER fixtures** (v0 = osm_corridor, v1 = osm_corridor_v1), not the real digital twin. All numbers are measured by `ai/scripts/validate_osm_v1.py`; relative comparison only. Map data © OpenStreetMap contributors, ODbL 1.0.

## 1. Structure

| fixture | passenger edges | strongly connected parts | edges in largest part | dead-end edges | edges < 2 m with > 1 lane | traffic lights | six pilots mapped | corridor connected both ways |
|---|---|---|---|---|---|---|---|---|
| v0 | 2476 | 112 | 2281 (92.1 %) | 17 | 12 | 29 | 6 | True |
| v1 | 3680 | 126 | 3477 (94.5 %) | 17 | 10 | 24 | 6 | True |

Corridor routes:

| fixture | route | length km | edges | repeated edges | edges outside largest part | dead ends on route | pilots passed in order | other lights on route | pilot TLS exist |
|---|---|---|---|---|---|---|---|---|---|
| v0 | alsancak_to_konak | 2.04 | 30 | 0 | 1 | 0 | alsancak_station → lozan → montro → basmane → cankaya → konak_pier | 1 | True |
| v0 | konak_to_alsancak | 3.18 | 47 | 2 | 0 | 0 | konak_pier → cankaya → basmane → montro → lozan → alsancak_station | 4 | True |
| v1 | alsancak_to_konak | 2.15 | 24 | 0 | 0 | 0 | alsancak_station → lozan → montro → basmane → cankaya → konak_pier | 3 | True |
| v1 | konak_to_alsancak | 3.54 | 38 | 0 | 0 | 0 | konak_pier → cankaya → basmane → montro → lozan → alsancak_station | 5 | True |

## 2. Signal correctness (v1, every light)

- Lights: 24; G/G foe conflicts: **0**; permissive overlaps without a yield: **0**; lanes never green: **0**; timing issues (green 10–60 s, yellow 3 s, all-red 1 s): **0**; lights whose every green the PhaseMachine reaches: **24/24**.
- v0 for comparison: 29 lights, timing issues 127, G/G 0, permissive overlaps without yield 0.
- Simulation (section 4): safety violations v1 = 0, drift mismatches v1 = 0.

| light | links | green phases | G/G foe conflicts | permissive overlaps without yield | lanes never green | timing issues | greens served by PhaseMachine |
|---|---|---|---|---|---|---|---|
| **alsancak_station** | 10 | 2 | 0 | 0 | 0 | 0 | 2/2 |
| **basmane** | 23 | 2 | 0 | 0 | 0 | 0 | 2/2 |
| **cankaya** | 26 | 3 | 0 | 0 | 0 | 0 | 3/3 |
| **konak_pier** | 11 | 3 | 0 | 0 | 0 | 0 | 3/3 |
| **lozan** | 16 | 3 | 0 | 0 | 0 | 0 | 3/3 |
| **montro** | 13 | 2 | 0 | 0 | 0 | 0 | 2/2 |
| `1080419017` | 3 | 2 | 0 | 0 | 0 | 0 | 2/2 |
| `14455843` | 5 | 2 | 0 | 0 | 0 | 0 | 2/2 |
| `GS_14456560` | 5 | 2 | 0 | 0 | 0 | 0 | 2/2 |
| `GS_278160719` | 8 | 2 | 0 | 0 | 0 | 0 | 2/2 |
| `GS_cluster_2986864190_7040981768` | 10 | 2 | 0 | 0 | 0 | 0 | 2/2 |
| `cluster_1080418976_14178356217_14178372183_2192839745_#3more` | 9 | 2 | 0 | 0 | 0 | 0 | 2/2 |
| `cluster_1080419028_12588600510_2314177545` | 10 | 2 | 0 | 0 | 0 | 0 | 2/2 |
| `cluster_1080419108_1080441890_14170285760_14170285762_#1more` | 10 | 2 | 0 | 0 | 0 | 0 | 2/2 |
| `cluster_1080419152_1080459419_8483284206_8483284207` | 14 | 2 | 0 | 0 | 0 | 0 | 2/2 |
| `cluster_1080431070_13770963514_13770963517` | 10 | 3 | 0 | 0 | 0 | 0 | 3/3 |
| `cluster_1080431084_12599290406_12599290411_12599290415_#1more` | 14 | 2 | 0 | 0 | 0 | 0 | 2/2 |
| `cluster_1080431099_5389418057_8008982404_8008982405` | 11 | 2 | 0 | 0 | 0 | 0 | 2/2 |
| `cluster_1080441799_2315290967` | 6 | 2 | 0 | 0 | 0 | 0 | 2/2 |
| `cluster_1080441820_1080441851_1080441873_14455564` | 6 | 2 | 0 | 0 | 0 | 0 | 2/2 |
| `cluster_1080441858_12593565884_13770844269_14455545` | 11 | 2 | 0 | 0 | 0 | 0 | 2/2 |
| `cluster_1930402880_1938542931` | 4 | 2 | 0 | 0 | 0 | 0 | 2/2 |
| `cluster_6673755277_6682188756_71240433_71240470_#6more` | 11 | 2 | 0 | 0 | 0 | 0 | 2/2 |
| `joinedS_590554829_cluster_2566049918_5594993597_5594993599_590555082_#3more` | 11 | 2 | 0 | 0 | 0 | 0 | 2/2 |

## 3. Lane audit

Six pilot lights, every approach. Movements per lane from the network (s through, l/L left, r/R right, t U-turn; lane 0 = rightmost). OSM tags from the raw extract. **needs imagery check** = OSM has no `turn:lanes`, so the lane-to-movement assignment was guessed by netconvert. **lanes cross** = a lane with a left turn lies to the right of a lane with a right turn (implausible; review first). Movements turning by more than 140° count as reversals (t): netconvert labels some reversals around a joined square as right turns.

| pilot | approach edge | street | OSM way | OSM lanes | net lanes | lane count | movements per lane (0 = rightmost) | OSM turn:lanes | turn lanes | lanes cross |
|---|---|---|---|---|---|---|---|---|---|---|
| alsancak_station | `1304275014` | Talatpaşa Bulvarı | 1304275014 | 2 | 2 | match | 0:s | 1:ls | – | needs imagery check (no OSM turn:lanes) | no |
| alsancak_station | `1359944727#0` | Talatpaşa Bulvarı | 1359944727 | 2 | 2 | match | 0:rs | 1:l | – | needs imagery check (no OSM turn:lanes) | no |
| alsancak_station | `634192220` | – | 634192220 | 1 | 1 | match | 0:L | – | needs imagery check (no OSM turn:lanes) | no |
| alsancak_station | `732268594#11` | Şair Eşref Bulvarı | 732268594 | 2 | 2 | match | 0:rs | 1:s | – | needs imagery check (no OSM turn:lanes) | no |
| basmane | `1360998513#1` | Mürsel Paşa Bulvarı | 1360998513 | 3 | 3 | match | 0:Rs | 1:Ls | 2:lt | – | needs imagery check (no OSM turn:lanes) | no |
| basmane | `711138940#1` | – | 711138940 | 3 | 3 | match | 0:Lr | 1:Ll | 2:lt | – | needs imagery check (no OSM turn:lanes) | no |
| basmane | `857609284#0` | – | 857609284 | – | 2 | OSM untagged (type default) | 0:Rrs | 1:Llr | – | needs imagery check (no OSM turn:lanes) | no |
| cankaya | `179782424#9` | Gazi Osman Paşa Bulvarı | 179782424 | 2 | 2 | match | 0:r | 1:r | – | needs imagery check (no OSM turn:lanes) | no |
| cankaya | `3038957#3` | Gazi Bulvarı | 3038957 | 3 | 3 | match | 0:Rrs | 1:s | 2:ls | – | needs imagery check (no OSM turn:lanes) | no |
| cankaya | `709905884#0` | – | 709905884 | 2 | 2 | match | 0:Rrs | 1:s | – | needs imagery check (no OSM turn:lanes) | no |
| cankaya | `711137756#2` | Gazi Osman Paşa Bulvarı | 711137756 | – | 2 | OSM untagged (type default) | 0:s | 1:Lls | – | needs imagery check (no OSM turn:lanes) | no |
| cankaya | `9381794#4` | Gazi Bulvarı | 9381794 | 3 | 3 | match | 0:Rrs | 1:s | 2:ls | – | needs imagery check (no OSM turn:lanes) | no |
| konak_pier | `-209965248#1` | Gazi Bulvarı | 209965248 | – | 1 | OSM untagged (type default) | 0:r | – | needs imagery check (no OSM turn:lanes) | no |
| konak_pier | `1557925053#5` | Cumhuriyet Bulvarı | 1557925053 | 2 | 2 | match | 0:rs | 1:s | – | needs imagery check (no OSM turn:lanes) | no |
| konak_pier | `862501938` | Gazi Bulvarı | 862501938 | 3 | 3 | match | 0:r | 1:s | 2:L | – | needs imagery check (no OSM turn:lanes) | no |
| konak_pier | `9381795#9` | Gazi Bulvarı | 9381795 | 3 | 3 | match | 0:r | 1:s | 2:L | – | needs imagery check (no OSM turn:lanes) | no |
| lozan | `732268593#2` | – | 732268593 | 2 | 2 | match | 0:Lrs | 1:Lt | – | needs imagery check (no OSM turn:lanes) | no |
| lozan | `739763293#0` | Şair Eşref Bulvarı | 739763293 | 2 | 2 | match | 0:s | 1:Lls | – | needs imagery check (no OSM turn:lanes) | no |
| lozan | `866462563#0` | Plevne Bulvarı | 866462563 | – | 1 | OSM untagged (type default) | 0:rst | – | needs imagery check (no OSM turn:lanes) | no |
| lozan | `899630555#0` | Vasıf Çınar Bulvarı | 899630555 | – | 1 | OSM untagged (type default) | 0:Llr | – | needs imagery check (no OSM turn:lanes) | no |
| montro | `178294394#0` | – | 178294394 | 2 | 2 | match | 0:s | 1:Ls | – | needs imagery check (no OSM turn:lanes) | no |
| montro | `55971741#5` | Şehit Nevres Bulvarı | 55971741 | 2 | 2 | match | 0:Rr | 1:l | – | needs imagery check (no OSM turn:lanes) | no |
| montro | `857609282#2` | Dr. Refik Saydam Bulvarı | 857609282 | – | 1 | OSM untagged (type default) | 0:ls | – | needs imagery check (no OSM turn:lanes) | no |
| montro | `900351175#1` | Şair Eşref Bulvarı | 900351175 | 2 | 2 | match | 0:Lr | 1:Lt | – | needs imagery check (no OSM turn:lanes) | no |

All lights (summary):

| light | approaches | lane-count mismatches vs OSM | approaches with OSM turn:lanes | approaches needing imagery check | approaches whose lanes cross |
|---|---|---|---|---|---|
| **alsancak_station** | 4 | 0 | 0 | 4 | 0 |
| **basmane** | 3 | 0 | 0 | 3 | 0 |
| **cankaya** | 5 | 0 | 0 | 5 | 0 |
| **konak_pier** | 4 | 0 | 0 | 4 | 0 |
| **lozan** | 4 | 0 | 0 | 4 | 0 |
| **montro** | 4 | 0 | 0 | 4 | 0 |
| `1080419017` | 2 | 0 | 0 | 2 | 0 |
| `14455843` | 3 | 0 | 0 | 3 | 0 |
| `GS_14456560` | 2 | 0 | 0 | 2 | 0 |
| `GS_278160719` | 2 | 0 | 0 | 2 | 0 |
| `GS_cluster_2986864190_7040981768` | 3 | 0 | 0 | 3 | 0 |
| `cluster_1080418976_14178356217_14178372183_2192839745_#3more` | 3 | 0 | 0 | 3 | 0 |
| `cluster_1080419028_12588600510_2314177545` | 3 | 0 | 0 | 3 | 0 |
| `cluster_1080419108_1080441890_14170285760_14170285762_#1more` | 3 | 0 | 0 | 3 | 0 |
| `cluster_1080419152_1080459419_8483284206_8483284207` | 4 | 0 | 0 | 4 | 0 |
| `cluster_1080431070_13770963514_13770963517` | 4 | 0 | 0 | 4 | 0 |
| `cluster_1080431084_12599290406_12599290411_12599290415_#1more` | 4 | 0 | 0 | 4 | 0 |
| `cluster_1080431099_5389418057_8008982404_8008982405` | 4 | 0 | 0 | 4 | 0 |
| `cluster_1080441799_2315290967` | 3 | 0 | 0 | 3 | 0 |
| `cluster_1080441820_1080441851_1080441873_14455564` | 3 | 0 | 0 | 3 | 0 |
| `cluster_1080441858_12593565884_13770844269_14455545` | 4 | 0 | 0 | 4 | 0 |
| `cluster_1930402880_1938542931` | 2 | 0 | 0 | 2 | 0 |
| `cluster_6673755277_6682188756_71240433_71240470_#6more` | 4 | 0 | 0 | 4 | 0 |
| `joinedS_590554829_cluster_2566049918_5594993597_5594993599_590555082_#3more` | 4 | 0 | 0 | 4 | 0 |

## 4. Simulation health

Fixed-time on every light, 3600 s after a 300 s warm-up, demand scale 1.0, seeds 1000, 1001, 1002, 1003, 1004. Gridlock = ≥ 10 jam teleports in a run. 'not inserted at end' = vehicles still waiting to enter (oversaturated entries). v0 alsancak_station / konak_pier are v0's nodes (not A1 / K1).

| fixture | seeds | teleports (total) | jam | yield | wrong lane | gridlocked runs | collisions | emergency braking | emergency stops | mean waiting s (mean of seeds) | vehicles inserted (mean) | not inserted at end (mean) | safety violations | drift mismatches |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| v0 | 5 | 221 | 94 | 64 | 62 | 1 | 1 | 36 | 25 | 97.4 | 4112 | 2 | 0 | 0 |
| v1 | 5 | 0 | 0 | 0 | 0 | 0 | 0 | 1 | 0 | 46.5 | 4217 | 11 | 0 | 0 |
| v1_am_peak | 5 | 3 | 1 | 2 | 0 | 0 | 0 | 1 | 0 | 275.5 | 5439 | 1712 | 0 | 0 |
| v1_am_peak_stress (STRESS TEST) | 5 | 6 | 1 | 5 | 0 | 0 | 0 | 3 | 0 | 285.1 | 5670 | 2347 | 0 | 0 |

Mean waiting per pilot light (edgeData on its approach edges: total waiting time / vehicles that left the approach, all seeds):

| pilot | v0 mean waiting per vehicle (s) | v1 mean waiting per vehicle (s) | v1_am_peak mean waiting per vehicle (s) | v1_am_peak_stress (STRESS TEST) mean waiting per vehicle (s) |
|---|---|---|---|---|
| alsancak_station | 18.9 | 14.9 | 11.8 | 11.9 |
| lozan | 31.7 | 10.5 | 29.4 | 30.4 |
| montro | 18.3 | 8.7 | 14.6 | 15.0 |
| basmane | 9.7 | 10.0 | 5.9 | 5.6 |
| cankaya | 10.3 | 29.4 | 21.8 | 21.5 |
| konak_pier | 11.6 | 17.2 | 13.3 | 15.1 |

Per run:

| fixture | seed | inserted | arrived | running at end | not inserted at end | teleports | jam | yield | wrong lane | gridlock | collisions | emergency braking | emergency stops | mean waiting s | safety violations | drift |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| v0 | 1000 | 4142 | 3206 | 594 | 5 | 159 | 89 | 57 | 13 | True | 0 | 8 | 7 | 226.5 | 0 | 0 |
| v0 | 1001 | 4110 | 3668 | 101 | 0 | 16 | 1 | 2 | 13 | False | 0 | 4 | 2 | 62.4 | 0 | 0 |
| v0 | 1002 | 4066 | 3650 | 95 | 6 | 13 | 0 | 2 | 10 | False | 1 | 12 | 10 | 60.6 | 0 | 0 |
| v0 | 1003 | 4164 | 3725 | 118 | 0 | 18 | 2 | 2 | 14 | False | 0 | 6 | 1 | 68.5 | 0 | 0 |
| v0 | 1004 | 4077 | 3557 | 174 | 0 | 15 | 2 | 1 | 12 | False | 0 | 6 | 5 | 69.2 | 0 | 0 |
| v1 | 1000 | 4245 | 3810 | 90 | 4 | 0 | 0 | 0 | 0 | False | 0 | 0 | 0 | 50.4 | 0 | 0 |
| v1 | 1001 | 4219 | 3756 | 111 | 21 | 0 | 0 | 0 | 0 | False | 0 | 0 | 0 | 47.3 | 0 | 0 |
| v1 | 1002 | 4183 | 3744 | 111 | 0 | 0 | 0 | 0 | 0 | False | 0 | 0 | 0 | 43.5 | 0 | 0 |
| v1 | 1003 | 4271 | 3795 | 118 | 13 | 0 | 0 | 0 | 0 | False | 0 | 0 | 0 | 45.7 | 0 | 0 |
| v1 | 1004 | 4166 | 3707 | 115 | 16 | 0 | 0 | 0 | 0 | False | 0 | 1 | 0 | 45.4 | 0 | 0 |
| v1_am_peak | 1000 | 5417 | 3971 | 911 | 1734 | 0 | 0 | 0 | 0 | False | 0 | 0 | 0 | 275.7 | 0 | 0 |
| v1_am_peak | 1001 | 5439 | 3983 | 915 | 1712 | 0 | 0 | 0 | 0 | False | 0 | 1 | 0 | 270.4 | 0 | 0 |
| v1_am_peak | 1002 | 5411 | 3971 | 905 | 1740 | 1 | 1 | 0 | 0 | False | 0 | 0 | 0 | 268.1 | 0 | 0 |
| v1_am_peak | 1003 | 5506 | 4010 | 969 | 1645 | 1 | 0 | 1 | 0 | False | 0 | 0 | 0 | 261.4 | 0 | 0 |
| v1_am_peak | 1004 | 5424 | 3972 | 922 | 1727 | 1 | 0 | 1 | 0 | False | 0 | 0 | 0 | 302.0 | 0 | 0 |
| v1_am_peak_stress (STRESS TEST) | 1000 | 5640 | 4062 | 1008 | 2377 | 1 | 0 | 1 | 0 | False | 0 | 1 | 0 | 264.6 | 0 | 0 |
| v1_am_peak_stress (STRESS TEST) | 1001 | 5675 | 4069 | 1035 | 2342 | 0 | 0 | 0 | 0 | False | 0 | 0 | 0 | 283.6 | 0 | 0 |
| v1_am_peak_stress (STRESS TEST) | 1002 | 5693 | 4056 | 1076 | 2324 | 3 | 1 | 2 | 0 | False | 0 | 0 | 0 | 305.7 | 0 | 0 |
| v1_am_peak_stress (STRESS TEST) | 1003 | 5703 | 4072 | 1069 | 2314 | 0 | 0 | 0 | 0 | False | 0 | 2 | 0 | 306.6 | 0 | 0 |
| v1_am_peak_stress (STRESS TEST) | 1004 | 5639 | 4033 | 1026 | 2378 | 2 | 0 | 2 | 0 | False | 0 | 0 | 0 | 265.0 | 0 | 0 |

Teleport hotspots:

| fixture | lane | cause | teleports |
|---|---|---|---|
| v0 | `295027677_0` | wrong lane | 26 |
| v0 | `295027677_1` | wrong lane | 25 |
| v0 | `652011093_0` | jam | 11 |
| v0 | `753587122#7_0` | jam | 11 |
| v0 | `753587122#6_0` | jam | 8 |
| v0 | `753587122#7_0` | yield | 7 |
| v0 | `-182681549#0_0` | yield | 6 |
| v0 | `-187397702_0` | yield | 6 |
| v0 | `1403396368#9_0` | jam | 5 |
| v0 | `-187397682#0_0` | yield | 5 |
| v1_am_peak_stress (STRESS TEST) | `492396303#2_0` | yield | 3 |
| v1_am_peak_stress (STRESS TEST) | `1505104642_0` | yield | 2 |
| v1_am_peak | `1505104642_0` | jam | 1 |
| v1_am_peak | `492396303#2_0` | yield | 1 |
| v1_am_peak | `1505104642_0` | yield | 1 |
| v1_am_peak_stress (STRESS TEST) | `-198356642#14_0` | jam | 1 |
