"""Izmir Smart Corridor: live vision pipeline on the public IZUM traffic-camera streams."""

from importlib import metadata

__version__ = "0.1.0"


def check_opencv_install() -> None:
    """Both OpenCV wheels write the same `cv2` folder, so having both breaks one of them."""
    found = []
    for name in ("opencv-python", "opencv-python-headless"):
        try:
            metadata.version(name)
        except metadata.PackageNotFoundError:
            continue
        found.append(name)
    if len(found) > 1:
        raise SystemExit(
            "opencv-python and opencv-python-headless are both installed in this virtualenv. "
            "Recreate it with only one of them (see edge/README.md)."
        )
