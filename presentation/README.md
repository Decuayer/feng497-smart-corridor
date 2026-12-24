# Presentation pack

Everything here is generated from committed data or from runs that the commands below repeat.
Results are from the **SUMO digital twin `izmir_twin_v2` only** (simulation). No number in
this folder was measured on a real traffic light.

| Path | What | Made by |
|---|---|---|
| `summary_one_page.md` | One-page summary (English): problem, approach, results with status, limitations, next steps | written from `ai/reports/results_v3.0/` and `results_v2.0/` |
| `demo_script_tr.md` | Live demo flow, 12–15 min, minute by minute, with a plan B for each step, expected numbers and the checklist (Turkish) | written |
| `qa_tr.md` | Short, honest answers to likely questions (Turkish) | written |
| `slides_outline.md` | The slides: title, key message, figure, Turkish speaker notes | written |
| `recommendation_tr.md` | Recommendation to the municipality (Turkish; English: `docs/congestion/RECOMMENDATION.md`) | written, number tables by `corridor_ai.reporting.recommendation` |
| `Izmir-Smart-Corridor.pptx`, `tables.docx`, `tables/*.csv` | Turkish deck with speaker notes; every table for Word and as CSV | `make evidence` |
| `EVIDENCE.md` | Index of the evidence pack: claim, file, source, and what is still missing (from `evidence.yaml`) | `make evidence` |
| `figures/*.png, *.svg` | Slide figures; `figures/FIGURES.md` lists every caption with its source, scenario and seeds | `make presentation` |
| `video/*.mp4` | Seven numbered videos with Turkish captions; 4 and 5 show a camera and stay in `_local/evidence/` (all gitignored) | `make evidence`; no. 7: `scripts/record_walkthrough.py` on the running demo |
| `numbers.yaml` | Every quoted number and the result field it comes from; `scripts/check_numbers.py` fails on a mismatch | written, checked in CI |

## Rebuild

```bash
make evidence            # everything: figures, tables, videos, deck, report chapter, number check
brew install ffmpeg      # once, for MP4; without it the videos become GIFs
make presentation        # figures + videos from the existing results
```

`scripts/presentation.sh`:

1. rebuilds `ai/reports/results_v2.0/` and the number tables of the recommendation if this computer ran the
   evaluation (`ai/runs/congestion/final/runs.jsonl`); otherwise it uses the committed results;
2. makes sure the dashboard's demo data exist (`scripts/demo.sh data`);
3. draws `figures/` and `video/` (`python -m corridor_ai.reporting.presentation_media`).

To repeat the measurements behind the numbers (many hours of compute, in the background):

```bash
make checkpoints                                                         # demo policies, seed 0
python -m corridor_ai.congestion.final --out ai/runs/congestion/final    # the registered evaluation
```

## Videos

They are drawn from recorded SUMO vehicle positions and signal states, the same files that the dashboard's
"Before / after" and "Green wave" tabs replay: same seed and traffic on both sides, nothing smoothed or
invented. sumo-gui recordings would need XQuartz, which is not installed (ASSUMPTION: the drawn view is
enough).

## Honesty rules used

- Every figure caption names its data source, scenario and seeds.
- Scorecard rule fixed before the numbers were read (see `ai/reports/results_v2.0/REPORT.md`):
  met / partial / not met / pending. A missed target is never rounded up.
- No camera frame, URL or image is in this folder or in git.
- Learned policies are tested over all three training seeds (test seed modulo 3); no seed was picked.
