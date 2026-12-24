# Detection dataset izmir_v1

Data card for the fine-tuning set of `edge/scripts/detection/` (report:
[`../reports/detection/REPORT.md`](../reports/detection/REPORT.md)). **No image, frame, label
file or weight is in git**: everything below lives in `data/raw/detection/` (gitignored) and is
rebuilt by the scripts.

## Sources and licences

| Source | Used for | Licence | Status |
|---|---|---|---|
| Open Images V7 boxes (Google) | train, val, test | annotations CC BY 4.0; images listed by Open Images as CC BY 2.0 (Flickr), attribution in the image metadata | used |
| Tekel camera (IZUM public stream), daylight frames, pseudo-labelled by a larger YOLO teacher, sample checked by hand | train, val (never test) | municipal public stream; frames stay local, never published | **pending** (needs today's recording) |
| Synthetic composites for rare classes (ambulance, fire truck), marked `synthetic` in the manifest | train, val only | own | **not made** |
| Synthetic night, rain and fog on the real test photos (`corridor_edge.detect.weather`) | evaluation only, never training | own | used, see `reports/detection/REPORT.md` |
| Fire-truck photos | – | – | **no source yet** (Open Images has no fire-engine class) |

## Classes

`car, bus, light_commercial, motorcycle, ambulance, fire_truck` (ids 0–5).

| Open Images label | Project class |
|---|---|
| Car, Taxi, Limousine | car (ASSUMPTION: taxis count as cars, as the brief says) |
| Bus | bus |
| Truck, Van | light_commercial (ASSUMPTION, as in `configs/class_map.yaml`) |
| Motorcycle | motorcycle |
| Ambulance | ambulance |
| – | fire_truck (no data) |

Boxes flagged `IsDepiction` (drawings, toys) are dropped.

## Splits (seed 0)

| Split | From | Images | Boxes (car / bus / light comm. / motorcycle / ambulance) |
|---|---|---|---|
| train | Open Images *train* | 2,176 | 1,734 / 996 / 1,018 / 1,218 / 405 |
| val | Open Images *train* (10 %) | 242 | 200 / 158 / 125 / 128 / 37 |
| test (real only) | Open Images *validation + test* | 369 | 209 / 161 / 160 / 156 / 94 |

One listed image could not be downloaded. The test images come from different Open Images
splits than the training images, so no image is in both. Up to 700 training images per class
are sampled; the test set takes every validation/test image with an ambulance plus 120 per
other class.

## Rebuild

```bash
# 1. the official Open Images box CSVs, filtered to the vehicle classes, in
#    data/raw/detection/openimages/meta/ (see download.log there)
# 2. images, YOLO labels, dataset.yaml and manifest.json (with input sha256s)
_local/venvs/edge/bin/python edge/scripts/detection/build_dataset.py
# 3. training (MPS), prints the sha256 of the weights
_local/venvs/edge/bin/python edge/scripts/detection/train.py \
    --config edge/configs/detection/train_izmir_v1.yaml --name izmir_v1_public
```
