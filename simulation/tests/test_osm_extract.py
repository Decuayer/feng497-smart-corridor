"""Composing a twin's OSM input: core extract + feeder roads (no SUMO needed)."""

import gzip
import xml.etree.ElementTree as ET

import pytest
from corridor_twin.osm_extract import compose

NODES = {  # id: (lat, lon); one main road west to east, about 870 m between nodes
    "1": (38.40, 27.10), "2": (38.40, 27.11), "3": (38.40, 27.12), "4": (38.40, 27.13),
    "5": (38.41, 27.11),
}  # fmt: skip


def osm(nodes, ways) -> str:
    n = "".join(f'<node id="{i}" lat="{NODES[i][0]}" lon="{NODES[i][1]}"/>' for i in nodes)
    w = "".join(
        f'<way id="{i}">'
        + "".join(f'<nd ref="{r}"/>' for r in refs)
        + "".join(f'<tag k="{k}" v="{v}"/>' for k, v in tags.items())
        + "</way>"
        for i, refs, tags in ways
    )
    return f'<osm version="0.6">{n}{w}</osm>'


@pytest.fixture
def files(tmp_path):
    main = {"highway": "primary", "name": "Main"}
    (tmp_path / "core.osm").write_text(osm(["3", "4"], [("30", ["3", "4"], main)]))
    (tmp_path / "wide.osm").write_text(
        osm(NODES, [("10", ["1", "2", "3"], main), ("30", ["3", "4"], main),
                    ("20", ["2", "5"], {"highway": "residential", "name": "Side"})])
    )  # fmt: skip
    return tmp_path


def ways(path):
    with gzip.open(path) as f:
        return {w.get("id"): [n.get("ref") for n in w.iter("nd")]
                for w in ET.parse(f).getroot().iter("way")}  # fmt: skip


def spec(outside):
    return {"feeders": [{"name": "west", "streets": ["Main"], "outside": outside,
                         "core": [38.40, 27.12]}]}  # fmt: skip


def test_feeder_adds_the_road_but_not_its_side_streets(files):
    added = compose(files / "core.osm", files / "wide.osm", spec([38.40, 27.10]), files / "o.gz")
    assert ways(files / "o.gz") == {"10": ["1", "2", "3"], "30": ["3", "4"]}
    assert added["west"] == pytest.approx(2 * 1745, rel=0.01)  # both directions


def test_feeder_is_cut_at_its_outer_point(files):
    compose(files / "core.osm", files / "wide.osm", spec([38.40, 27.11]), files / "o.gz")
    assert ways(files / "o.gz")["10"] == ["2", "3"]


def test_the_same_input_gives_the_same_bytes(files):
    for name in ("a.gz", "b.gz"):
        compose(files / "core.osm", files / "wide.osm", spec([38.40, 27.10]), files / name)
    assert (files / "a.gz").read_bytes() == (files / "b.gz").read_bytes()


def test_a_feeder_that_does_not_reach_the_core_is_an_error(files):
    with pytest.raises(ValueError, match="no road"):
        compose(files / "core.osm", files / "wide.osm", spec([38.45, 27.10]), files / "o.gz")
