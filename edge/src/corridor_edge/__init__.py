"""Izmir Smart Corridor: live vision pipeline on the public IZUM traffic-camera streams."""

from importlib import metadata

__version__ = "0.1.0"


def check_opencv_install() -> None:
    """Both OpenCV wheels write the same `cv2` folder; this project uses opencv-python only."""
    try:
        metadata.version("opencv-python-headless")
    except metadata.PackageNotFoundError:
        return
    raise SystemExit(
        "opencv-python-headless is installed in this virtualenv and breaks opencv-python. "
        "Delete edge/.venv and create it again (see edge/README.md)."
    )
