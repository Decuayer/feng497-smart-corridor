import shutil

import pytest


def pytest_collection_modifyitems(config, items):
    """SUMO-marked tests need the SUMO binaries and corridor_ai (the ai venv)."""
    have_sumo = shutil.which("sumo") is not None and shutil.which("netconvert") is not None
    try:
        import corridor_ai  # noqa: F401
    except ImportError:
        have_sumo = False
    if have_sumo:
        return
    skip = pytest.mark.skip(reason="needs SUMO and corridor_ai (run in the ai venv)")
    for item in items:
        if "sumo" in item.keywords:
            item.add_marker(skip)
