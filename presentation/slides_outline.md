# Slide outline (15 slides and 6 backup slides)

The deck `Izmir-Smart-Corridor.pptx` is built by `corridor_ai.reporting.evidence_deck` from the result files; the text
and the Turkish speaker notes are in `ai/src/corridor_ai/reporting/evidence_story.py`. Change them there, not in PowerPoint
only, or the next `make evidence` writes over them. v3.0 and v2.0 name the evaluation behind a slide.

| # | Key message | Shows | Source |
|---|---|---|---|
| 1 | What can signals do about the jam in Alsancak–Konak? | team, close-up | – |
| 2 | In the overload more cars come than the streets can serve | video 1 | v2.0 |
| 3 | The demand stands on real municipal counts | `real_counts` | open data |
| 4 | One safety layer between every decision and every light | `system_architecture` | – |
| 5 | The twin shows the jam but is not a perfect copy | `v2_geh_scatter` | validation |
| 6 | Green is lost because the street ahead is full | `spillback_map` | v2.0 |
| 7 | Learning which lights to adapt cut the delay most | chart, both peaks | v3.0 |
| 8 | Same traffic, two kinds of control | video 2 | one run; v2.0 |
| 9 | Max-pressure makes side streets wait, the learned choice does not | chart | v3.0 |
| 10 | The method works in one pilot area and fails in the other | `areas_vs_b0` | area runs |
| 11 | The green wave almost halves the ambulance trip | video 3 | v3.0 |
| 12 | Eight real cameras count traffic and control no light | `real_cameras_new` | recordings |
| 13 | Scorecard: safety met, gains below target | table | v2.0, overload |
| 14 | Data first, then plans, adaptive control last | four steps | – |
| 15 | Live demo | `demo_script_tr.md` | – |
| 16–21 | Backup: street works, is it real, did AI help, which cameras are live, failing detectors, costs | | |
