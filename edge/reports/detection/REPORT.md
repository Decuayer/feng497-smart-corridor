# Detection report: izmir_v1 (YOLOv8n fine-tune on public data)

2026-12-18. Author: Demir Cücü (project manager, on behalf of the edge module; handoff to Nihat in
[`../../docs/HANDOFF_detection.md`](../../docs/HANDOFF_detection.md)).
Data: [`eval_public.json`](eval_public.json), [`export.json`](export.json),
[`benchmark.json`](benchmark.json). Charts: [`figures/`](figures/). Dataset:
[`../../docs/dataset.md`](../../docs/dataset.md).

## Summary

| Question | Answer |
|---|---|
| Does the fine-tuned model see ambulances? | **Yes on public photos:** recall 0.80, precision 0.75, AP50 0.85 on 94 held-out real test boxes. Stock COCO YOLOv8n cannot (no such class). |
| Fire trucks? | **No.** Open Images has no fire-engine class; there is no training or test data. `fire_truck` stays `null` (unknown), never 0. |
| Is it better than COCO on the common classes? | **No.** Mean AP50 over car, bus, light commercial and motorcycle: 0.675 after against 0.694 before; **cars are worse** (AP50 0.50 against 0.59). Light commercial is better (0.62 against 0.58). |
| Does it work on the Tekel camera? | **Not measured.** The Tekel daylight pseudo-label set and its hand-checked sample are pending (see Limits). |
| Fast enough (85 ms per frame)? | **Yes on the development Mac** for every runtime: p95 from 15.7 ms (PyTorch MPS) to 19.8 ms (PyTorch CPU). **Jetson / TensorRT: pending hardware.** |
| ONNX parity | **Pass:** 211 of 211 boxes matched, mean confidence difference 6 × 10⁻⁷ (100 test images). |

**Recommendation.** For counting, keep the stock COCO model (better on cars, which dominate the
traffic). Use the fine-tuned model only where an ambulance observation is wanted, and only as
an observability event: camera data never drives signal control (ADR 0006, ADR 0008). Before
either goes into the edge config, the Tekel day sample must be checked (pending).

## Update 2026-12-20: the car regression, and a fault in the test labels

**Fix: a model per class.** The stock COCO model keeps every class it knows (car, bus, light
commercial, motorcycle); the fine-tuned model may only *add* ambulance (`model.extra` in the edge
configuration, off by default). The code refuses a second model for a class the main model already
sees, so counting can no longer use a detector that is worse on cars. Counting (`flows`, `run`)
always used the stock model; the regression never reached a count.

**Fault found on the way.** Open Images labels 88 of the 94 test ambulances a second time, as van or
truck (7 as car), so the table below expects two detections for one vehicle. A pipeline that rightly
reports one box per vehicle then loses on light commercial (AP50 0.22 with the original labels,
[`eval_per_class.json`](eval_per_class.json)). The table here keeps only the ambulance label on such a
vehicle, for all three models alike (`evaluate.py --one-label`,
[`eval_one_label.json`](eval_one_label.json)). The rule was added after seeing that result.

| AP50 (one label per ambulance) | Test boxes | Stock COCO | Fine-tuned | **Per class** |
|---|---|---|---|---|
| car | 202 | 0.59 | 0.52 | **0.60** |
| bus | 161 | 0.82 | 0.79 | 0.81 |
| light_commercial | 73 | 0.22 | 0.40 | 0.40 |
| motorcycle | 156 | 0.79 | 0.78 | 0.79 |
| ambulance | 94 | 0 | 0.85 | 0.85 |
| **mean of the 5 classes** | 686 | 0.49 | 0.67 | **0.69** |

- Cars are back at the stock level. Small differences (0.59/0.60, 0.82/0.81) are noise at this size.
- Two models cost about twice the inference time; on the Jetson this is not measured.
- The *training* labels have the same fault (223 of 405 ambulances). A retraining should clean them
  first; that was not done here.

## Synthetic night, rain and fog (2026-12-24)

Objective 3.4 names weather images. The 369 real test photos were darkened, rained on or fogged by
image processing ([`weather.py`](../../src/corridor_edge/detect/weather.py)) and evaluated with the
same labels ([`weather.json`](weather.json)). Recall over 592 cars, buses, light commercial vehicles
and motorcycles at the deployment confidence 0.25:

| Condition | YOLOv8n (live) | YOLOv8m (offline) |
|---|---|---|
| clear | 0.73 | 0.79 |
| night / dark night | 0.66 / 0.38 | 0.77 / 0.66 |
| rain / heavy rain | 0.61 / 0.27 | 0.67 / 0.45 |
| fog / heavy fog | 0.69 / 0.60 | 0.79 / 0.78 |

![Recall under synthetic weather](figures/weather_recall.png)

- The small live model loses half of its recall on a dark night and more in heavy rain. Counts from
  such hours must not be used as demand without a correction.
- The larger model hardly notices fog and moderate darkness; heavy rain hurts both.
- **ASSUMPTION:** simple image models without headlight glare, wet reflections or drops on the lens.
  This shows how sensitive the models are, not how good the Tekel camera is on a rainy night: these
  are photos from other places, and the live contact rules allow daylight recordings only.

Reproduce: `python edge/scripts/detection/weather.py --model live=edge/models/yolov8n.pt:coco
--model offline=edge/models/yolov8m.pt:coco`.

## Setup

- **Model:** YOLOv8n from the COCO weights, 60 epochs, 640 px, batch 16, seed 0, deterministic,
  MPS (Apple M-series), ultralytics 8.4.245, torch 2.16
  ([`../../configs/detection/train_izmir_v1.yaml`](../../configs/detection/train_izmir_v1.yaml)).
  2.0 h. One training run (seed 0): no seed variance is reported.
- **Weights (gitignored):** `best.pt` sha256 `4937123c16e1e0b92c14463634b09809d88133b83cd3fe2f1a8ac1e2daf68330`.
- **Test set:** 369 real photos from the Open Images V7 *validation and test* splits, 780 boxes.
  Training and validation images come from the *train* split only, so test images were never
  seen. No synthetic images and no Tekel frames are in the test set.
- **Metrics** ([`../../scripts/detection/evaluate.py`](../../scripts/detection/evaluate.py), the
  same code for both models): precision and recall at the deployment confidence 0.25 and IoU 0.5;
  AP50 and AP50-95 (ultralytics `ap_per_class`); confusion matrix at conf 0.25 and IoU 0.45.
  The COCO model's classes are mapped as in `configs/class_map.yaml` (truck → light commercial,
  an ASSUMPTION).

## Results per class (held-out real-only test split)

| Class | Test boxes | P before | R before | AP50 before | AP50-95 before | P after | R after | AP50 after | AP50-95 after |
|---|---|---|---|---|---|---|---|---|---|
| car | 209 | 0.51 | 0.67 | 0.59 | 0.45 | 0.51 | 0.51 | 0.50 | 0.37 |
| bus | 161 | 0.73 | 0.83 | 0.82 | 0.71 | 0.76 | 0.80 | 0.79 | 0.69 |
| light_commercial | 160 | 0.56 | 0.67 | 0.58 | 0.50 | 0.71 | 0.64 | 0.62 | 0.52 |
| motorcycle | 156 | 0.72 | 0.76 | 0.79 | 0.64 | 0.69 | 0.79 | 0.78 | 0.57 |
| ambulance | 94 | 0 | 0 | 0 | 0 | 0.75 | 0.80 | 0.85 | 0.74 |
| fire_truck | 0 | – | – | – | – | – | – | – | – |
| **mean of the 4 common classes** | 686 | 0.63 | 0.73 | **0.69** | 0.57 | 0.67 | 0.68 | **0.68** | 0.53 |

"Before" = stock COCO YOLOv8n with mapped classes. "After" = fine-tuned izmir_v1.

![AP50 per class](figures/ap50_per_class.png)

![Confusion matrix](figures/confusion_matrix.png)

- The fine-tuned model misses more cars (92 of 209 left as background against 57) and confuses
  ambulances with light commercial vehicles (9 of 94). About 2,000 training images cannot
  replace the COCO training on cars.
- COCO calls most ambulances "truck" (64 of 94), which the class map turns into light
  commercial. That is why the "before" light-commercial precision is low.

## Model supports (rule: real-test recall ≥ 0.6)

| Class | Real-test recall | In `model.supports` |
|---|---|---|
| ambulance | 0.80 | yes, with [`class_map_izmir_v1.yaml`](../../configs/detection/class_map_izmir_v1.yaml) |
| fire_truck | no test data | **no** (stays `null`) |

The rule is applied to public photos. Ambulances seen by the Tekel camera are a different
viewpoint (high, far, night): the rule has to be re-checked on the Tekel sample (pending).

## Runtimes and latency (development Mac, Apple M-series, 640×640, one frame at a time)

| Runtime | Inference p50 / p95 (ms) | Frame total p50 / p95 (ms) | 85 ms target |
|---|---|---|---|
| PyTorch, MPS | 4.6 / 8.0 | 6.9 / 15.7 | met |
| PyTorch, CPU | 18.7 / 19.2 | 19.3 / 19.8 | met |
| CoreML (mlpackage) | 16.2 / 16.8 | 16.7 / 17.4 | met |
| ONNX Runtime, CPU EP | 11.7 / 16.7 | 12.4 / 18.2 | met |
| ONNX Runtime, CoreML EP | 11.1 / 16.6 | 11.8 / 18.2 | met |
| TensorRT FP16, Jetson | – | – | **pending hardware** |
| TensorRT INT8, Jetson | – | – | **pending hardware** |

- 300 frames after 20 warm-up frames, letterboxed to 640×640 beforehand; total = pre-processing
  + inference + NMS. A Mac is not the edge device: these numbers only show that the exports
  work and are in the right range.
- **Exports** ([`export.json`](export.json)): ONNX opset 17 (pinned), static 1×3×640×640,
  simplified; CoreML mlpackage without embedded NMS. They are built in a separate Python 3.12
  venv: coremltools has no native build for Python 3.14 (ASSUMPTION, see the handoff).
- **TensorRT:** `trt_build.py` (FP16, and INT8 calibrated on ≥ 100 Tekel daylight frames) and
  `trt_benchmark.py` are written and untested; the edge runtime can load an `.engine`
  (`model.runtime: tensorrt`, mocked tests).

## Limits

1. **No Tekel evaluation.** The plan was to pseudo-label Tekel daylight frames with a larger YOLO
   teacher, check a sample by hand and fine-tune again. This is pending: it needs the frames of
   today's recording and a person to check the sample. Until then nothing here says how the
   model does on Izmir cameras.
2. **No fire-truck data.** A source is needed (e.g. openly licensed photos of Turkish fire
   engines, labelled and checked by hand).
3. **No synthetic composites yet** for the rare classes. If added later they go to train/val
   only and are marked synthetic in the manifest; the test set stays real-only.
4. **One seed.** The differences between the models are single runs on 369 images; small gaps
   (e.g. bus 0.79 against 0.82) are within what another seed could change.
5. **Open Images is not traffic-camera footage:** close-up photos, many parked vehicles.
