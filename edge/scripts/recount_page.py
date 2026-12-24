"""A page on which a person recounts a recorded window in about ten minutes.

    python edge/scripts/recount_page.py data/raw/tekel_flows/<session> --start 360 --seconds 300 \
        --out _local/recount/test_window

Opens in a browser without a server: `index.html` next to `clip.mp4` (camera pictures, LOCAL ONLY).
Keys 1, 2, 3 count a vehicle on that line at the current time, M marks the next one as a motorcycle,
B as a bus or truck, Backspace undoes, Space pauses, arrows jump 2 s. "Save" writes a CSV in the format
of `edge/reports/flows/hand_*.csv`; compare it with `edge/scripts/count_accuracy.py --hand`.
The page never shows the automatic count, so it cannot influence the person.
"""

# ruff: noqa: E501  (the page)

from __future__ import annotations

import argparse
import json
import subprocess
from pathlib import Path

import cv2

from corridor_edge import paths
from corridor_edge.flow.offline import read_index
from corridor_edge.roi.models import Roi

FPS = 12
REACTION_S = 1.2  # a person presses the key after the vehicle: the interval reaches back this far
PAGE = """<!doctype html><html lang="tr"><meta charset="utf-8"><title>Elle sayım</title>
<style>body{font:17px system-ui;margin:20px;max-width:1240px}video{width:100%;background:#000}
kbd{border:1px solid #888;border-radius:4px;padding:1px 7px}.row{display:flex;gap:26px;flex-wrap:wrap;margin:10px 0}
.n{font-size:34px;font-weight:700}button,select,input{font:inherit;padding:6px 12px}</style>
<h1>Elle sayım: __CAMERA__, __SECONDS__ saniye</h1>
<p>Araç çizgiyi <b>ok yönünde</b> geçtiği anda çizginin numarasına bas. Yaya ve bisiklet sayılmaz.
<kbd>1</kbd> <kbd>2</kbd> <kbd>3</kbd> say · <kbd>M</kbd> sıradaki motosiklet · <kbd>B</kbd> sıradaki otobüs/kamyon ·
<kbd>⌫</kbd> geri al · <kbd>Boşluk</kbd> durdur · <kbd>←</kbd> <kbd>→</kbd> 2 s atla</p>
<video id="v" src="clip.mp4" controls></video>
<div class="row" id="c"></div>
<div class="row"><label>Hız <select id="r"><option>0.5</option><option selected>1</option><option>1.5</option></select></label>
<label>Adın <input id="who" size="16"></label><button id="s">CSV olarak kaydet</button><span id="next"></span></div>
<script>
const LINES=__LINES__,START=__START__,REACT=__REACT__,v=document.getElementById('v');let rows=[],cls='car';
const show=()=>{document.getElementById('c').innerHTML=LINES.map((l,i)=>`<div>${i+1}: ${l.name}<div class="n">${rows.filter(r=>r.line===l.id).length}</div></div>`).join('');
document.getElementById('next').textContent=cls==='car'?'':'Sıradaki: '+(cls==='bus'?'otobüs/kamyon':'motosiklet')};
document.getElementById('r').onchange=e=>v.playbackRate=+e.target.value;
addEventListener('keydown',e=>{if(e.target.id==='who')return;const k=e.key.toLowerCase(),i=+k-1;
if(LINES[i])rows.push({line:LINES[i].id,t:START+v.currentTime,cls}),cls='car';
else if(k==='m')cls=cls==='motorcycle'?'car':'motorcycle';else if(k==='b')cls=cls==='bus'?'car':'bus';
else if(k==='backspace')rows.pop();else if(k===' ')v.paused?v.play():v.pause();
else if(k==='arrowleft')v.currentTime-=2;else if(k==='arrowright')v.currentTime+=2;else return;e.preventDefault();show()});
document.getElementById('s').onclick=()=>{const who=document.getElementById('who').value.trim()||'adı yazılmadı';
const text=`# Hand count, session __SESSION__, seconds ${START}-${START+__SECONDS__} after the first picture.\\n# Counted by a person: ${who}, ${new Date().toISOString().slice(0,10)}, on recount_page.py, without seeing the automatic count.\\nline_id,t_in_s,t_out_s,cls\\n`+
rows.sort((a,b)=>a.t-b.t).map(r=>[r.line,Math.max(0,r.t-REACT).toFixed(1),r.t.toFixed(1),r.cls].join()).join('\\n')+'\\n';
const a=document.createElement('a');a.href=URL.createObjectURL(new Blob([text],{type:'text/csv'}));a.download='hand___SESSION__.csv';a.click()};show();
</script></html>
"""


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("session", type=Path)
    ap.add_argument("--camera", default="tekel-meydani")
    ap.add_argument("--start", type=float, default=0.0)
    ap.add_argument("--seconds", type=float, default=300.0)
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()
    if not {"_local", "raw"} & set(args.out.resolve().parts):
        ap.error(f"{args.out}: camera pictures may only go to _local/ or data/raw/")
    roi = Roi.load(paths.ROI / f"{args.camera}.yaml")
    index = read_index(args.session)
    t0 = index[0]["t"] + args.start
    rows = [r for r in index if t0 <= r["t"] <= t0 + args.seconds]
    if not rows:
        ap.error("no pictures in that window")
    args.out.mkdir(parents=True, exist_ok=True)
    w, h = 1200, 720
    film = subprocess.Popen(
        ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s",
         f"{w}x{h}", "-r", str(FPS), "-i", "-", "-an", "-c:v", "libx264", "-crf", "20",
         "-g", str(FPS), "-pix_fmt", "yuv420p", "-movflags", "+faststart",
         str(args.out / "clip.mp4")], stdin=subprocess.PIPE)  # fmt: skip
    sx, sy = w / roi.image_size[0], h / roi.image_size[1]
    k, page = 0, None
    for i in range(int(args.seconds * FPS)):  # the picture that was on air at that moment
        while k < len(rows) and rows[k]["t"] <= t0 + i / FPS:
            img = cv2.resize(cv2.imread(str(args.session / rows[k]["file"])), (w, h),
                             interpolation=cv2.INTER_CUBIC)  # fmt: skip
            for n, ln in enumerate(roi.count_lines, 1):
                (ax, ay), (bx, by) = ln.points
                a, b = (int(ax * sx), int(ay * sy)), (int(bx * sx), int(by * sy))
                cv2.line(img, a, b, (40, 196, 250), 2, cv2.LINE_AA)
                mx, my = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
                # the positive side is on the right hand when walking from point 1 to point 2
                side = 1 if ln.inbound == "positive" else -1
                length = max(((b[0] - a[0]) ** 2 + (b[1] - a[1]) ** 2) ** 0.5, 1)
                dx, dy = -(b[1] - a[1]) / length * side, (b[0] - a[0]) / length * side
                cv2.arrowedLine(img, (int(mx), int(my)), (int(mx + 45 * dx), int(my + 45 * dy)),
                                (40, 196, 250), 3, cv2.LINE_AA, tipLength=0.35)  # fmt: skip
                cv2.putText(img, str(n), (int(mx - 45 * dx - 9), int(my - 25 * dy + 9)),
                            cv2.FONT_HERSHEY_SIMPLEX, 1.0, (40, 196, 250), 3,
                            cv2.LINE_AA)  # fmt: skip
            page = img.tobytes()
            k += 1
        film.stdin.write(page if page is not None else bytes(w * h * 3))
    film.stdin.close()
    if film.wait():
        raise SystemExit("ffmpeg failed")
    lines = [{"id": ln.id, "name": ln.description.split(";")[0] or ln.id} for ln in roi.count_lines]
    html = PAGE
    for key, value in (("LINES", json.dumps(lines)), ("START", f"{args.start:g}"),
                       ("SECONDS", f"{args.seconds:g}"), ("REACT", str(REACTION_S)),
                       ("SESSION", args.session.name), ("CAMERA", args.camera)):  # fmt: skip
        html = html.replace(f"__{key}__", value)
    (args.out / "index.html").write_text(html, "utf-8")
    print(args.out / "index.html")


if __name__ == "__main__":
    main()
