"""roi-tool: draw lanes, a stop line and (optionally) 4 measuring points on one picture."""

from dataclasses import dataclass, field

import cv2
import numpy as np

from .models import Point

HELP = """\
roi-tool controls (click into the picture window first, so it gets the keys):
  Draw the kerb lane of each approach first: lane ids are {approach}_1 at the kerb, _2 next.
  left click     add a corner to the current lane (go round the lane, 3 or more corners)
  right click/n  close the current lane and start the next one
  u              undo the last corner (or reopen the last lane)
  s              stop line: then click its 2 ends (left end first)
  h              measuring points: then click 4 points whose ground position you know
  Enter or w     save and quit (an open lane with 3+ corners is closed first)
  Esc or q       quit without saving
After saving, the terminal asks for each lane: approach, lane id, direction, description."""

LANE, STOP, HOMOGRAPHY = "lane", "stop_line", "homography"
NEEDED = {STOP: 2, HOMOGRAPHY: 4}
COLOURS = {LANE: (0, 220, 255), STOP: (0, 0, 255), HOMOGRAPHY: (255, 0, 255)}


@dataclass
class Editor:
    """Everything the window does, without the window: testable."""

    lanes: list[list[Point]] = field(default_factory=list)
    stop_line: list[Point] = field(default_factory=list)
    homography: list[Point] = field(default_factory=list)
    mode: str = LANE
    current: list[Point] = field(default_factory=list)
    message: str = "left click: lane corners | right click: close lane | Enter: save | Esc: quit"

    def click(self, x: float, y: float) -> None:
        if self.mode == LANE:
            self.current.append((x, y))
            return
        target = self.stop_line if self.mode == STOP else self.homography
        target.append((x, y))
        if len(target) == NEEDED[self.mode]:
            self.message = f"{self.mode} done; back to lanes"
            self.mode = LANE

    def key(self, key: str) -> str | None:
        """Returns "save" or "quit" when the editing ends."""
        if key == "n":
            self.finish_lane()
        elif key in ("s", "h"):
            self.finish_lane(quiet=True)
            self.mode = STOP if key == "s" else HOMOGRAPHY
            target = self.stop_line if key == "s" else self.homography
            target.clear()
            self.message = f"click {NEEDED[self.mode]} points for the {self.mode}"
        elif key == "u":
            self.undo()
        elif key in ("\r", "\n", "w"):
            self.finish_lane(quiet=True)
            if not self.lanes:
                self.message = "draw at least one lane first"
                return None
            if self.mode != LANE:
                self.message = f"finish the {self.mode} first"
                return None
            return "save"
        elif key in ("\x1b", "q"):
            return "quit"
        return None

    def finish_lane(self, quiet: bool = False) -> None:
        if len(self.current) >= 3:
            self.lanes.append(self.current)
            self.message = f"lane {len(self.lanes)} done"
        elif self.current and not quiet:
            self.message = "a lane needs 3 or more points"
            return
        self.current = []

    def undo(self) -> None:
        if self.mode != LANE:
            target = self.stop_line if self.mode == STOP else self.homography
            if target:
                target.pop()
        elif self.current:
            self.current.pop()
        elif self.lanes:
            self.current = self.lanes.pop()

    def draw(self, image: np.ndarray) -> np.ndarray:
        out = image.copy()
        for k, lane in enumerate(self.lanes, 1):
            pts = np.array(lane, np.int32)
            cv2.polylines(out, [pts], True, COLOURS[LANE], 2)
            cv2.putText(
                out, f"L{k}", tuple(pts[0]), cv2.FONT_HERSHEY_SIMPLEX, 0.6, COLOURS[LANE], 2
            )
        for points, kind, closed in (
            (self.current, LANE, False),
            (self.stop_line, STOP, False),
            (self.homography, HOMOGRAPHY, True),
        ):
            if points:
                pts = np.array(points, np.int32)
                cv2.polylines(out, [pts], closed and len(points) == 4, COLOURS[kind], 2)
                for p in pts:
                    cv2.circle(out, tuple(p), 4, COLOURS[kind], -1)
        cv2.putText(out, self.message, (8, out.shape[0] - 10), cv2.FONT_HERSHEY_SIMPLEX, 0.55,
                    (255, 255, 255), 2, cv2.LINE_AA)  # fmt: skip
        return out


def edit(image: np.ndarray, title: str, editor: Editor | None = None) -> Editor | None:
    """Opens the window. Returns the editor on save, None on quit."""
    editor = editor or Editor()
    cv2.namedWindow(title, cv2.WINDOW_AUTOSIZE)

    def mouse(event: int, x: int, y: int, *_) -> None:
        if event == cv2.EVENT_LBUTTONDOWN:
            editor.click(x, y)
        elif event == cv2.EVENT_RBUTTONDOWN:
            editor.key("n")

    cv2.setMouseCallback(title, mouse)
    try:
        while True:
            cv2.imshow(title, editor.draw(image))
            code = cv2.waitKey(30)
            if code < 0:
                continue
            result = editor.key(chr(code & 0xFF))
            if result:
                return editor if result == "save" else None
    finally:
        cv2.destroyWindow(title)
        cv2.waitKey(1)
