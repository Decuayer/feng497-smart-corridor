# Handoff: detection fine-tune, exports and runtimes (for Nihat)

2026-12-18, Demir Cücü. Everything is in `edge/` and touches the live pipeline only through an
optional config switch; the default stays the stock COCO YOLOv8n on PyTorch.

## What exists

| Piece | Where | State |
|---|---|---|
| Dataset builder (Open Images V7) | `scripts/detection/build_dataset.py`, [`dataset.md`](dataset.md) | done |
| Training (MPS, seed 0) | `scripts/detection/train.py`, `configs/detection/train_izmir_v1.yaml` | done, 1 run |
| Evaluation (same code for every model) | `scripts/detection/evaluate.py` → `reports/detection/eval_public.json` | done |
| Report and charts | [`../reports/detection/REPORT.md`](../reports/detection/REPORT.md), `scripts/detection/figures.py` | done |
| ONNX (opset 17, static 640) and CoreML export, ONNX parity | `scripts/detection/export.py` → `export.json`; `tests/test_detect_parity.py` (skipped without local files) | done, parity passes |
| Latency benchmark | `scripts/detection/benchmark.py` → `benchmark.json` | done on the Mac |
| TensorRT FP16/INT8 build and benchmark | `scripts/detection/trt_build.py`, `trt_benchmark.py` | **written, never run (pending hardware)** |
| Runtime switch in the pipeline | `model.runtime: pytorch \| onnx \| coreml \| tensorrt`, `model.class_map` in `detect/detector.py`; `tests/test_detect_runtime.py` (mocked) | done |
| Class map of the fine-tuned model | `configs/detection/class_map_izmir_v1.yaml` (ambulance yes, fire_truck no) | done |

## How to use it

```yaml
# configs/live.yaml (or a local override)
model:
  weights: /abs/path/data/raw/detection/runs/izmir_v1_public/weights/best.pt
  runtime: onnx            # uses best.onnx next to it; coreml -> best.mlpackage
  class_map: detection/class_map_izmir_v1.yaml
```

- Exports: `_local/venvs/export/bin/python edge/scripts/detection/export.py --weights <best.pt>
  --out edge/reports/detection/export.json`. The export venv is Python 3.12 with torch 2.7,
  ultralytics 8.4.245, coremltools 9.0, onnx, onnxruntime (ASSUMPTION: coremltools has no native
  build for Python 3.14, the edge venv's version). Create it with
  `uv venv -p 3.12 --python-preference only-managed _local/venvs/export` and `uv pip install`.
- Jetson: `python edge/scripts/detection/trt_build.py --weights best.pt --precision fp16`, then
  `--precision int8 --calib-dir <≥100 Tekel daylight frames>`; benchmark with
  `trt_benchmark.py`; set `model.runtime: tensorrt` (device cuda).

## Open points for you

1. **Tekel evaluation** (most important): pseudo-label daylight Tekel frames with a larger
   teacher (e.g. YOLOv8x), check a sample by hand, add them to train/val, fine-tune again, and
   measure on a hand-labelled Tekel sample. Frames stay in `data/` (gitignored).
2. **Cars got worse** than stock COCO (AP50 0.50 against 0.59). Options: more car images, a lower
   learning rate / frozen backbone, or keep COCO for counting and use the fine-tuned model only
   for the ambulance observation.
3. **Fire trucks:** no data source yet. Until there is one, `fire_truck` stays `null`.
4. **TensorRT on the Jetson:** run the two scripts and fill the pending rows of the report.
5. The ambulance observation is **observability only** (backend log and dashboard event); it
   never triggers preemption. Keep it that way (ADR 0006, ADR 0008).
