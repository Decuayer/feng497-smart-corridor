"""Draw a saved ROI over a picture, to check it by eye."""

import cv2
import numpy as np

from .models import Roi, kerb_lane_ids

COLOURS = [(0, 220, 255), (255, 160, 0), (0, 200, 0), (255, 0, 200), (0, 120, 255), (200, 200, 0)]


def render(image: np.ndarray, roi: Roi) -> np.ndarray:
    h, w = image.shape[:2]
    sx, sy = w / roi.image_size[0], h / roi.image_size[1]

    def px(points) -> np.ndarray:
        return np.array([(x * sx, y * sy) for x, y in points], np.int32)

    fill = image.copy()
    for k, lane in enumerate(roi.lanes):
        cv2.fillPoly(fill, [px(lane.polygon)], COLOURS[k % len(COLOURS)])
    out = cv2.addWeighted(fill, 0.25, image, 0.75, 0)
    font = cv2.FONT_HERSHEY_SIMPLEX
    kerb = kerb_lane_ids(roi.lanes)
    for k, lane in enumerate(roi.lanes):
        pts = px(lane.polygon)
        colour = COLOURS[k % len(COLOURS)]
        cv2.polylines(out, [pts], True, colour, 2)
        # Labels sit on the lower half of the lane, centred: lanes drawn in perspective are wide
        # there, so neighbouring labels do not overlap.
        lower = pts[pts[:, 1] >= pts[:, 1].mean()]
        x, y = (lower if len(lower) else pts).mean(axis=0).astype(int)
        name = f"{lane.id} (kerb)" if lane.id in kerb else lane.id
        for text, dy in ((name, 0), (f"{lane.approach} {lane.direction}", 18)):
            (tw, _), _ = cv2.getTextSize(text, font, 0.5, 1)
            at = (int(x - tw / 2), int(y + dy))
            cv2.putText(out, text, at, font, 0.5, (0, 0, 0), 3, cv2.LINE_AA)
            cv2.putText(out, text, at, font, 0.5, colour, 1, cv2.LINE_AA)
    if roi.stop_line:
        a, b = px(roi.stop_line)
        cv2.line(out, tuple(a), tuple(b), (0, 0, 255), 3)
        cv2.putText(out, "stop line", tuple(a + (0, -6)), font, 0.5, (0, 0, 255), 2, cv2.LINE_AA)
    if roi.homography:
        for k, (p, g) in enumerate(
            zip(px(roi.homography.image), roi.homography.ground_m, strict=True), 1
        ):
            cv2.circle(out, tuple(p), 5, (255, 0, 255), -1)
            label = f"M{k} ({g[0]:g}, {g[1]:g}) m"
            cv2.putText(out, label, tuple(p + (6, -6)), font, 0.45, (255, 0, 255), 1, cv2.LINE_AA)
    caption = f"{roi.camera_id}: {len(roi.lanes)} lanes, drawn on {roi.drawn_on}"
    cv2.putText(out, caption, (8, 20), font, 0.55, (255, 255, 255), 2, cv2.LINE_AA)
    return out
