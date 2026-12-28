# osm_alsancak_v1 build report (GENERATED)

> PLACEHOLDER fixture, not the real digital twin. Map data © OpenStreetMap contributors, ODbL 1.0.

- OSM extract: `data/raw/osm/alsancak_v1/alsancak_v1_bbox.osm.xml.gz`, sha256 `87cd45a0441c584de9efbf916f477b0994ece5a937282f7809a936af7f2b8b48`, OSM data as of 2026-12-10T10:29:21Z
- Traffic lights in the final network: **24**, compliant (signal checks): **24/24**

## Pilot intersections (one joined junction, one controller each)

| Contract id | Name | Junction (stage 1) | Links | Green phases |
|---|---|---|---|---|
| alsancak_station | Şair Eşref Blv. × Talatpaşa Blv. | `cluster_1080419133_1080419144` | 10 | 2 |
| lozan | Lozan Meydanı | `cluster_11889575372_1886774615_1886774622_1886774623_#7more` | 16 | 3 |
| montro | Montrö Meydanı | `cluster_13283235321_1886602288_1886774642_71240389_#6more` | 13 | 2 |
| basmane | 9 Eylül Meydanı (Basmane) | `cluster_14455445_14456558_1665255536_1937306516_#7more` | 23 | 2 |
| cankaya | Gazi Blv. × Şair Eşref Blv. (Çankaya) | `cluster_12092253125_12092253126_12092253127_12092253128_#10more` | 26 | 3 |
| konak_pier | Gazi Blv. × Cumhuriyet Blv. | `cluster_12610689217_14456360_255783303_5125174311_#4more` | 11 | 3 |

## Traffic-light rules applied

- Controllers merged (signalised nodes < 25 m apart): 1
  - `1080419017` <- `1080419017`, `8441362836`
- Single-phase lights unset (no conflicting vehicle streams): 2: `14170285764`, `6874153509`
- Near-duplicate green states dropped: 1
  - `konak_pier`: dropped `rrrrGGGrrrr` (kept `rrrrGGgrrrG`)
- Conflicting greens resolved (G->g where the right-of-way matrix makes the link yield, else red in that phase): 28
  - `alsancak_station`: GGGGrrrGGG: link 0 G->g (yields to 1)
  - `alsancak_station`: GGGGrrrGGG: link 9 G->g (yields to 1)
  - `cankaya`: GGrrrrrrrrrrrrGGGGGGGrrrrr: link 0 G->g (yields to 16)
  - `cankaya`: GGrrrrrrrrrrrrGGGGGGGrrrrr: link 1 G->g (yields to 16)
  - `cankaya`: GGrrrrrGGGGGGGrrrrrrrrrrrr: link 0 G->g (yields to 9)
  - `cankaya`: GGrrrrrGGGGGGGrrrrrrrrrrrr: link 1 G->g (yields to 9)
  - `cankaya`: GGGGGGGrrrrrrrrrrrrrrGGGGG: link 0 G->g (yields to 3)
  - `cankaya`: GGGGGGGrrrrrrrrrrrrrrGGGGG: link 1 G->g (yields to 3)
  - `cankaya`: GGGGGGGrrrrrrrrrrrrrrGGGGG: link 23 G->g (yields to 3)
  - `cankaya`: GGGGGGGrrrrrrrrrrrrrrGGGGG: link 24 G->g (yields to 4)
  - `cankaya`: GGGGGGGrrrrrrrrrrrrrrGGGGG: link 25 G->g (yields to 5)
  - `cluster_1080419108_1080441890_14170285760_14170285762_#1more`: GGGrrrGGGG: link 9 G->g (yields to 0)
  - `cluster_1080419152_1080459419_8483284206_8483284207`: GGGGrrrGGGGrrr: link 10 G->g (yields to 0)
  - `cluster_1080419152_1080459419_8483284206_8483284207`: GGGGrrrGGGGrrr: link 3 G->g (yields to 7)
  - `cluster_1080419152_1080459419_8483284206_8483284207`: rrrrGGGrrrrGGG: link 13 G->g (yields to 5)
  - `cluster_1080419152_1080459419_8483284206_8483284207`: rrrrGGGrrrrGGG: link 6 G->g (yields to 12)
  - `lozan`: rrrrGGGGGGGGGrrr: link 11 G->g (yields to 4)
  - `lozan`: rrrrGGGGGGGGGrrr: link 12 G->g (yields to 5)
  - `lozan`: rrrrGGGGGGGGGrrr: link 8 G->g (yields to 9)
  - `lozan`: rrrrGGGGGrrrrGGG: link 15 G->g (yields to 4)
  - `lozan`: rrrrGGGGGrrrrGGG: link 13 G->g (yields to 6)
  - `lozan`: rrrrGGGGGrrrrGGG: link 14 G->g (yields to 6)
  - `lozan`: rrrrGGGGGrrrrGGG: link 6 G->g (yields to 15)
  - `lozan`: rrrrGGGGGrrrrGGG: link 7 G->g (yields to 15)
  - `montro`: rrrGGGrrrrGGG: link 12 G->g (yields to 3)
  - `montro`: rrrGGGrrrrGGG: link 5 G->g (yields to 11)
  - `montro`: GGGrrrGGGGrrr: link 9 G->g (yields to 0)
  - `montro`: GGGrrrGGGGrrr: link 2 G->g (yields to 6)
- Plans synthesized by approach groups (fewer phases than netconvert's): 6: `alsancak_station`, `cankaya`, `cluster_1080419108_1080441890_14170285760_14170285762_#1more`, `cluster_1080419152_1080459419_8483284206_8483284207`, `lozan`, `montro`

## Signal checks (every light)

| Light | Plan | Links | Greens (s) | G/G conflicts | Unyielded overlaps | Unserved lanes | Timing |
|---|---|---|---|---|---|---|---|
| `alsancak_station` | synthesized | 10 | 41, 41 | 0 | 0 | 0 | ok |
| `basmane` | netconvert | 23 | 38, 37 | 0 | 0 | 0 | ok |
| `cankaya` | synthesized | 26 | 26, 26, 26 | 0 | 0 | 0 | ok |
| `konak_pier` | netconvert | 11 | 21, 22, 22 | 0 | 0 | 0 | ok |
| `lozan` | synthesized | 16 | 26, 26, 26 | 0 | 0 | 0 | ok |
| `montro` | synthesized | 13 | 41, 41 | 0 | 0 | 0 | ok |
| `1080419017` | netconvert | 3 | 41, 41 | 0 | 0 | 0 | ok |
| `14455843` | netconvert | 5 | 41, 41 | 0 | 0 | 0 | ok |
| `GS_14456560` | netconvert | 5 | 41, 41 | 0 | 0 | 0 | ok |
| `GS_278160719` | netconvert | 8 | 41, 41 | 0 | 0 | 0 | ok |
| `GS_cluster_2986864190_7040981768` | netconvert | 10 | 41, 41 | 0 | 0 | 0 | ok |
| `cluster_1080418976_14178356217_14178372183_2192839745_#3more` | netconvert | 9 | 41, 41 | 0 | 0 | 0 | ok |
| `cluster_1080419028_12588600510_2314177545` | netconvert | 10 | 41, 41 | 0 | 0 | 0 | ok |
| `cluster_1080419108_1080441890_14170285760_14170285762_#1more` | synthesized | 10 | 41, 41 | 0 | 0 | 0 | ok |
| `cluster_1080419152_1080459419_8483284206_8483284207` | synthesized | 14 | 41, 41 | 0 | 0 | 0 | ok |
| `cluster_1080431070_13770963514_13770963517` | netconvert | 10 | 25, 26, 26 | 0 | 0 | 0 | ok |
| `cluster_1080431084_12599290406_12599290411_12599290415_#1more` | netconvert | 14 | 41, 41 | 0 | 0 | 0 | ok |
| `cluster_1080431099_5389418057_8008982404_8008982405` | netconvert | 11 | 41, 41 | 0 | 0 | 0 | ok |
| `cluster_1080441799_2315290967` | netconvert | 6 | 41, 41 | 0 | 0 | 0 | ok |
| `cluster_1080441820_1080441851_1080441873_14455564` | netconvert | 6 | 41, 41 | 0 | 0 | 0 | ok |
| `cluster_1080441858_12593565884_13770844269_14455545` | netconvert | 11 | 41, 41 | 0 | 0 | 0 | ok |
| `cluster_1930402880_1938542931` | netconvert | 4 | 41, 41 | 0 | 0 | 0 | ok |
| `cluster_6673755277_6682188756_71240433_71240470_#6more` | netconvert | 11 | 41, 41 | 0 | 0 | 0 | ok |
| `joinedS_590554829_cluster_2566049918_5594993597_5594993599_590555082_#3more` | netconvert | 11 | 41, 41 | 0 | 0 | 0 | ok |

## Corridor

- **alsancak_to_konak**: 2.15 km, 24 edges, lights 9 (background: cluster_1080418976_14178356217_14178372183_2192839745_#3more, 1080419017, cluster_1080431099_5389418057_8008982404_8008982405); streets: Talatpaşa Bulvarı → Şair Eşref Bulvarı → - → Dr. Refik Saydam Bulvarı → - → Gazi Bulvarı → Cumhuriyet Bulvarı
- **konak_to_alsancak**: 3.54 km, 38 edges, lights 11 (background: cluster_1080441820_1080441851_1080441873_14455564, cluster_6673755277_6682188756_71240433_71240470_#6more, GS_14456560, cluster_1080431099_5389418057_8008982404_8008982405, cluster_1080418976_14178356217_14178372183_2192839745_#3more); streets: Gazi Bulvarı → Cumhuriyet Bulvarı → Gazi Osman Paşa Bulvarı → Şevket Özçelik Sokak → Hürriyet Bulvarı → - → Gazi Osman Paşa Bulvarı → Fevzi Paşa Bulvarı → - → Dr. Refik Saydam Bulvarı → Şair Eşref Bulvarı → Atatürk Caddesi
