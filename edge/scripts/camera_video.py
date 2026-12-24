"""Annotated video of a recorded session: boxes, tracks, count lines and running counts.

    python edge/scripts/camera_video.py data/raw/tekel_flows/<session> --start 60 --seconds 90 \
        --out _local/evidence/4_gercek_kamera_sayim.mp4

LOCAL ONLY. The output is a camera picture: it must stay in a gitignored folder, and the script
refuses any other place. People and the plate area of every vehicle are blurred before anything is
drawn. The numbers come from the same tracker and counter as `corridor_edge flows`.
"""

from __future__ import annotations

import argparse
import subprocess
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

from corridor_edge import paths
from corridor_edge.detect.detector import load_class_map, make_detector
from corridor_edge.flow.engine import FlowEngine, FlowSettings
from corridor_edge.flow.offline import detect_all, frames_with_gaps, read_index
from corridor_edge.ingest.config import LiveSettings
from corridor_edge.roi.models import Roi

W, H, FPS = 1920, 1080, 30
PIC = (1500, 900)
INK, SOFT, PAPER = (24, 28, 34), (96, 102, 110), (250, 250, 248)
MOVING, STOPPED, LINE = (32, 110, 210), (214, 40, 40), (250, 196, 40)
CLASSES = {"car": "otomobil", "light_commercial": "hafif ticari", "heavy": "ağır araç",
           "bus": "otobüs", "truck": "kamyon", "motorcycle": "motosiklet",
           "ambulance": "ambulans"}  # fmt: skip
LINES = {"tp_kerb": "Talatpaşa Blv., sağ şerit", "tp_median": "Talatpaşa Blv., orta şerit",
         "zg_link": "Ziya Gökalp Blv. bağlantısı"}  # fmt: skip
FONTS = ("/System/Library/Fonts/Supplemental/Arial{}.ttf",
         "/usr/share/fonts/truetype/dejavu/DejaVuSans{}.ttf")  # fmt: skip


def font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont:
    for path, mark in zip(FONTS, (" Bold", "-Bold"), strict=True):
        p = Path(path.format(mark if bold else ""))
        if p.exists():
            return ImageFont.truetype(str(p), size)
    raise FileNotFoundError("no font with Turkish letters")


def blur(img: np.ndarray, box: tuple[float, float, float, float]) -> None:
    """Pixelate and smooth a box in place."""
    h, w = img.shape[:2]
    x0, y0, x1, y1 = (int(max(0, box[0])), int(max(0, box[1])),
                      int(min(w, box[2] + 1)), int(min(h, box[3] + 1)))  # fmt: skip
    if x1 - x0 < 2 or y1 - y0 < 2:
        return
    part = img[y0:y1, x0:x1]
    small = cv2.resize(part, (max(1, (x1 - x0) // 9), max(1, (y1 - y0) // 9)), cv2.INTER_AREA)
    img[y0:y1, x0:x1] = cv2.GaussianBlur(
        cv2.resize(small, (x1 - x0, y1 - y0), interpolation=cv2.INTER_LINEAR), (9, 9), 0
    )


class Privacy:
    """Finds people and vehicles with a very low threshold, so that a weak box is blurred too."""

    def __init__(self, weights: Path, device: str) -> None:
        from ultralytics import YOLO

        self.model, self.device = YOLO(str(weights)), device

    def __call__(self, img: np.ndarray, known: list[tuple[float, float, float, float]]) -> None:
        r = self.model.predict(img, imgsz=960, conf=0.05, classes=[0, 1, 2, 3, 5, 7], verbose=False,
                               device=self.device)[0]  # fmt: skip
        found = [
            (int(c), tuple(b))
            for c, b in zip(r.boxes.cls.tolist(), r.boxes.xyxy.tolist(), strict=True)
        ]
        vehicles = [b for c, b in found if c not in (0, 1)] + known
        for x0, y0, x1, y1 in vehicles:  # the plate is in the lower half, windows in the upper
            blur(img, (x0 + 0.08 * (x1 - x0), y0 + 0.45 * (y1 - y0), x1 - 0.08 * (x1 - x0), y1))
        for c, (x0, y0, x1, y1) in found:
            if c in (0, 1):  # the whole person, or the cyclist above the bicycle
                blur(img, (x0 - 3, y0 - (y1 - y0) * (0.6 if c else 0.05), x1 + 3, y1))


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("session", type=Path)
    ap.add_argument("--camera", default="tekel-meydani")
    ap.add_argument("--start", type=float, default=0.0, help="seconds into the recording")
    ap.add_argument("--seconds", type=float, default=90.0, help="seconds of the recording")
    ap.add_argument("--speed", type=float, default=2.0)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--still", type=Path, help="also save one frame from the middle")
    args = ap.parse_args()
    for p in filter(None, (args.out, args.still)):
        if not {"_local", "raw"} & set(p.resolve().parts):
            ap.error(f"{p}: camera pictures may only go to _local/ or data/raw/")

    settings = LiveSettings.load(paths.LIVE_CONFIG)
    model = settings.offline_model or settings.model
    detector = make_detector(model, load_class_map(model, paths.CLASS_MAP), paths.MODELS)
    roi = Roi.load(paths.ROI / f"{args.camera}.yaml")
    index = read_index(args.session)
    t0 = index[0]["t"] + args.start
    # tracks need a run-up; counting starts with the clip
    clip = [r for r in index if t0 - 10 <= r["t"] <= t0 + args.seconds]
    dets = detect_all(args.session, clip, detector)
    engine = FlowEngine(roi, FlowSettings())
    hide = Privacy(paths.MODELS / "yolov8m.pt", detector.device)
    counts = {ln.id: 0 for ln in roi.count_lines}
    flash = {ln.id: -9.0 for ln in roi.count_lines}
    by_class: dict[str, int] = {}
    args.out.parent.mkdir(parents=True, exist_ok=True)
    film = subprocess.Popen(
        ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s",
         f"{W}x{H}", "-r", str(FPS), "-i", "-", "-an", "-c:v", "libx264", "-crf", "20",
         "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(args.out)],
        stdin=subprocess.PIPE)  # fmt: skip
    from datetime import datetime
    from zoneinfo import ZoneInfo

    shown = 0
    page = None
    for row, gap in frames_with_gaps(clip, engine.settings.max_gap_s):
        if gap:
            engine.gap()
        new = engine.process(dets.get(row["seq"], []), row["t"], row["width"], row["height"])
        if row["t"] < t0:
            continue
        now = (row["t"] - t0) / args.speed
        while page is not None and shown / FPS < now:  # hold the last picture until this one
            film.stdin.write(page)
            shown += 1
        for c in new:
            if c.direction == "inbound":
                counts[c.line_id] += 1
                flash[c.line_id] = row["t"]
                by_class[c.cls] = by_class.get(c.cls, 0) + 1
        img = cv2.cvtColor(cv2.imread(str(args.session / row["file"])), cv2.COLOR_BGR2RGB)
        hide(img, [d.xyxy for d in dets.get(row["seq"], [])])
        k = min(PIC[0] / row["width"], PIC[1] / row["height"])
        img = cv2.resize(img, None, fx=k, fy=k, interpolation=cv2.INTER_CUBIC)
        for ln in roi.count_lines:
            a, b = engine.counter.scaled()[ln.id]
            hit = row["t"] - flash[ln.id] < 0.8
            cv2.line(img, tuple(np.int32(a * k)), tuple(np.int32(b * k)),
                     (60, 220, 110) if hit else LINE, 7 if hit else 4, cv2.LINE_AA)  # fmt: skip
        stopped = 0
        tags = []
        for tr in engine.tracker.confirmed():
            if tr.t != row["t"]:
                continue
            v = tr.speed_px_s()
            still = v is not None and v < engine.settings.stopped_speed_px_s
            stopped += still
            colour = STOPPED if still else MOVING
            x0, y0, x1, y1 = (int(q * k) for q in tr.box)
            cv2.rectangle(img, (x0, y0), (x1, y1), colour, 2, cv2.LINE_AA)
            trail = np.int32([np.array(p) * k for _, p in tr.path[-25:]])
            cv2.polylines(img, [trail], False, colour, 2, cv2.LINE_AA)
            tags.append((x0, y0, CLASSES.get(tr.cls, tr.cls), colour))
        canvas = Image.new("RGB", (W, H), PAPER)
        canvas.paste(Image.fromarray(img), (0, 78))
        d = ImageDraw.Draw(canvas)
        for x, y, text, colour in tags:
            d.text((x + 2, 78 + y - 22), text, font=font(18, True), fill=colour,
                   stroke_width=3, stroke_fill=(255, 255, 255))  # fmt: skip
        when = datetime.fromtimestamp(row["t"], ZoneInfo("Europe/Istanbul"))
        d.text((30, 39), "Gerçek kamera: algılama, takip ve sayım", font=font(34, True), fill=INK,
               anchor="lm")  # fmt: skip
        d.text((W - 30, 39), f"{when:%d.%m.%Y %H:%M:%S}", font=font(28), fill=SOFT, anchor="rm")
        x = PIC[0] + 30
        d.text((x, 110), "Çizgiyi geçen araç", font=font(27, True), fill=INK)
        y = 165
        for ln, n in counts.items():
            d.text((x, y), LINES.get(ln, ln), font=font(21), fill=SOFT)
            d.text((x, y + 28), str(n), font=font(52, True), fill=INK)
            y += 112
        d.text((x, y + 10), f"Şu an duran: {stopped}", font=font(27, True), fill=STOPPED)
        y += 70
        for cls, n in sorted(by_class.items(), key=lambda q: -q[1]):
            d.text((x, y), f"{CLASSES.get(cls, cls)}: {n}", font=font(24), fill=INK)
            y += 34
        d.text((W / 2, H - 62), "Kamera yalnızca sayar. Trafik ışıklarını yönetmez.",
               font=font(29, True), fill=INK, anchor="mm")  # fmt: skip
        d.text((W / 2, H - 24),
               f"GERÇEK KAYIT · {args.camera} · {args.speed:g}× hız · otomatik sayım, eksik sayar "
               "(edge/reports/flows) · yüzler ve plakalar bulanık · yalnız yerel kullanım",
               font=font(19), fill=SOFT, anchor="mm")  # fmt: skip
        page = np.asarray(canvas).tobytes()
        if args.still and now >= args.seconds / args.speed / 2:
            args.still.parent.mkdir(parents=True, exist_ok=True)
            canvas.save(args.still)
            args.still = None
    for _ in range(FPS):
        film.stdin.write(page)
    film.stdin.close()
    if film.wait():
        raise SystemExit("ffmpeg failed")
    print(args.out, counts, by_class)


if __name__ == "__main__":
    main()
