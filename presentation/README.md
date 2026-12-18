# Presentation pack

Everything here is generated from committed data or from runs that the commands below repeat.
Results are from the **SUMO digital twin `izmir_twin_v1` only** (simulation). No number in
this folder was measured on a real traffic light.

| Path | What | Made by |
|---|---|---|
| `summary_one_page.md` | One-page summary (English): problem, approach, results with status, limitations, next steps | written from `ai/reports/results_v1.0/` |
| `demo_script_tr.md` | Live demo flow, 12–15 min, minute by minute, with expected numbers, fallback, professor questions and the checklist (Turkish) | written |
| `slides_outline.md` | 11 slides: title, key message, figure, Turkish speaker notes | written |
| `figures/*.png, *.svg` | Slide figures; `figures/FIGURES.md` lists every caption with its source, scenario and seeds | `make presentation` |
| `video/*.gif` | Animations drawn from recorded SUMO runs (gitignored, rebuild locally) | `make presentation` |

## Rebuild

```bash
make presentation        # figures + animations from the existing results
```

`scripts/presentation.sh` does four things in order:

1. rebuilds `ai/reports/results_v1.0/` if the evaluation runs exist (`ai/runs/eval/v1_0/`);
2. makes sure the dashboard's demo data exist (`dashboard/public/data/`: replay and green wave);
3. copies `results.json` to the dashboard;
4. runs `python -m corridor_ai.reporting.presentation_media`, which draws `figures/` and `video/`.

To repeat the measurements behind the numbers (hours of compute, all in the background):

```bash
make checkpoints                                                  # DQN + IPPO seed 0 (demo)
cd ai && python -m corridor_ai.reporting.eval_v1_0 all --jobs 10    # 4 controllers x 5 scenarios x 10 held-out seeds
python -m corridor_ai.reporting.greenwave_v1_0 ...                  # see ai/reports/results_v1.0/REPORT.md
python -m corridor_ai.reporting.results_v1_0                        # report, scorecard, figures
```

## Video

The brief asked for sumo-gui recordings encoded as H.264. On the presentation laptop there is
no ffmpeg, and sumo-gui needs XQuartz on macOS, which is not installed. ASSUMPTION: the
animations are drawn instead from the same recorded SUMO vehicle positions and signal states
that the dashboard's "Before / after" and "Green wave" tabs replay. They show the same seed and
the same traffic, but not the sumo-gui look. To make real sumo-gui videos later, run
`sumo-gui` with `--start --quit-on-end` and TraCI `gui.screenshot` per step on a machine with
X11, then `ffmpeg -framerate 10 -i frame_%05d.png -c:v libx264 -pix_fmt yuv420p out.mp4`.

## Honesty rules used

- Every figure caption names its data source, scenario and seeds.
- Scorecard rule fixed before the numbers were read (see `ai/reports/results_v1.0/REPORT.md`):
  met / partial / not met / pending. A missed target is never rounded up.
- No camera frame, URL or image is in this folder or in git.
- DQN/IPPO numbers are the mean of three training seeds per held-out seed; no seed was picked.
