"""Draws the launcher icons and launch images of the app (needs Pillow). Own artwork.

    python mobile/tool/make_icons.py

A signal head on a street that runs to the horizon, with the green light on.
"""

import json
from pathlib import Path

from PIL import Image, ImageDraw

MOBILE = Path(__file__).resolve().parents[1]
RES = MOBILE / "android/app/src/main/res"
ASSETS = MOBILE / "ios/Runner/Assets.xcassets"
BLUE, DARK, WHITE = (11, 110, 153), (16, 42, 56), (255, 255, 255)
OFF_RED, OFF_AMBER, GREEN = (112, 48, 48), (112, 92, 40), (66, 214, 124)


def icon(size: int, background: bool = True) -> Image.Image:
    s = 1024
    img = Image.new("RGBA", (s, s), (*BLUE, 255) if background else (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    if background:
        d.polygon([(150, s), (874, s), (572, 250), (452, 250)], fill=(9, 84, 118))
        for y0, y1, w in ((900, 1024, 26), (770, 850, 20)):
            d.rectangle([512 - w, y0, 512 + w, y1], fill=WHITE)
    d.rounded_rectangle([352, 150, 672, 730], radius=90, fill=DARK, outline=WHITE, width=22)
    for y, colour in ((262, OFF_RED), (440, OFF_AMBER), (618, GREEN)):
        d.ellipse([512 - 74, y - 74, 512 + 74, y + 74], fill=colour)
    return img.resize((size, size), Image.LANCZOS)


def main() -> None:
    for name, size in {"mdpi": 48, "hdpi": 72, "xhdpi": 96, "xxhdpi": 144, "xxxhdpi": 192}.items():
        out = RES / f"mipmap-{name}" / "ic_launcher.png"
        out.parent.mkdir(parents=True, exist_ok=True)
        icon(size).save(out, optimize=True)
    folder = ASSETS / "AppIcon.appiconset"
    for entry in json.loads((folder / "Contents.json").read_text("utf-8"))["images"]:
        side = float(entry["size"].split("x")[0]) * int(entry["scale"].rstrip("x"))
        # the App Store icon must not have an alpha channel
        icon(round(side)).convert("RGB").save(folder / entry["filename"], optimize=True)
    for suffix, scale in (("", 1), ("@2x", 2), ("@3x", 3)):
        out = ASSETS / "LaunchImage.imageset" / f"LaunchImage{suffix}.png"
        icon(120 * scale, background=False).save(out, optimize=True)


if __name__ == "__main__":
    main()
