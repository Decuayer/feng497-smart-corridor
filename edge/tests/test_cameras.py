from datetime import datetime

import pytest
from openpyxl import Workbook

from corridor_edge import paths
from corridor_edge.cameras.importer import COLUMNS, ImportFailed, import_cameras
from corridor_edge.cameras.mapping import PilotArea
from corridor_edge.cameras.registry import (
    load_registry,
    load_streams,
    save_registry,
    save_streams,
    unique_streams,
)
from corridor_edge.cameras.text import slugify

DAY = datetime(2026, 12, 11)


def url(n: int) -> str:
    return f"https://cams.example/mjpeg/00000000-0000-4000-8000-{n:012d}"


ROWS = [
    ("ŞAİR EŞREF BULVARI", 38.431798, 27.142943, "Görüntü sabit", url(1), DAY, None),
    ("TEKEL MEYDANI", 38.43644519, 27.14703929, "Yayın açıldı", url(2), DAY, None),
    ("ALSANCAK GAR", 38.439648, 27.147222, "Yayın açıldı", url(3), DAY, "ama görüntü kötü"),
    ("CUMHURİYET MEYDANI", 38.42917408, 27.1345674, "Yayın açıldı", url(4), DAY, None),
    ("GÜMRÜK BORSA", "38,424549", "27,134156", "Yayın açıldı", url(4), DAY, None),
    ("GÜNDOĞDU MEYDANI", 38.4354, 27.1399, "Yayın açıldı", url(5), DAY, "Kamera yola bakmıyor"),
    ("ÇANKAYA", 38.42259084, 27.137685, "Yayın açılmadı", None, DAY, None),
    ("TAYPARK", None, None, "Yayın açıldı", url(6), DAY, None),
    ("IŞIKKENT", 38.5, 27.3, "Haritada bulunamadı", None, None, None),
    ("IŞIKKENT", 38.6, 27.3, "Kontrol edilmedi", None, None, None),
]


def workbook(path, rows=ROWS, header=COLUMNS):
    book = Workbook()
    sheet = book.active
    sheet.title = "Kameralar"
    for c, value in enumerate(header, 2):
        sheet.cell(8, c, value)
    for r, row in enumerate(rows, 9):
        for c, value in enumerate(row, 2):
            sheet.cell(r, c, value)
    book.save(path)
    return path


@pytest.fixture(scope="module")
def area():
    return PilotArea.load(paths.INTERSECTIONS)


@pytest.fixture
def result(tmp_path, area):
    return import_cameras(workbook(tmp_path / "list.xlsx"), area)


def test_slugs_are_ascii():
    assert slugify("ŞAİR EŞREF BULVARI") == "sair-esref-bulvari"
    assert slugify("MİTHATPAŞA END. MES.LİS.") == "mithatpasa-end-mes-lis"
    assert slugify("IŞIKKENT ığüçö") == "isikkent-iguco"


def test_reports(result):
    assert result.duplicate_streams == [["cumhuriyet-meydani", "gumruk-borsa"]]
    assert result.missing_coordinates == ["taypark"]
    assert result.missing_urls == ["cankaya", "isikkent", "isikkent-2"]
    assert result.renamed_ids == ["isikkent-2"]


def test_mapping(result):
    cameras = result.registry.by_id()
    tekel, gar = cameras["tekel-meydani"].intersection, cameras["alsancak-gar"].intersection
    assert (tekel.id, tekel.relation, tekel.name_match) == ("alsancak_station", "own", False)
    assert (gar.id, gar.relation, gar.name_match) == ("alsancak_station", "proxy", True)
    borsa = cameras["gumruk-borsa"].intersection
    assert (borsa.id, [n.id for n in borsa.also_near]) == ("konak_pier", ["cankaya"])
    assert all(c.intersection.needs_manual_verification for c in cameras.values() if c.intersection)
    assert cameras["taypark"].intersection is None
    assert cameras["isikkent"].intersection is None


def test_tags(result):
    cameras = result.registry.by_id()
    assert cameras["alsancak-gar"].tags == ["corridor_bbox", "pilot", "poor_quality"]
    assert cameras["gundogdu-meydani"].tags == ["corridor_bbox", "not_road_facing"]


def test_output_is_deterministic_and_row_order_does_not_matter(tmp_path, area):
    outputs = []
    for k, rows in enumerate((ROWS, ROWS, ROWS[:8][::-1] + ROWS[8:])):
        res = import_cameras(workbook(tmp_path / f"{k}.xlsx", rows), area)
        save_registry(res.registry, tmp_path / "r.yaml")
        save_streams(res.streams, tmp_path / "s.yaml")
        outputs.append(((tmp_path / "r.yaml").read_bytes(), (tmp_path / "s.yaml").read_bytes()))
    assert outputs[0] == outputs[1] == outputs[2]


def test_committed_file_holds_no_stream_url(tmp_path, result):
    save_registry(result.registry, tmp_path / "r.yaml")
    text = (tmp_path / "r.yaml").read_text(encoding="utf-8")
    assert "cams.example" not in text
    assert "00000000-0000" not in text
    assert load_registry(tmp_path / "r.yaml") == result.registry


def test_shared_stream_is_opened_once(tmp_path, result):
    save_streams(result.streams, tmp_path / "s.yaml")
    groups = unique_streams(result.registry.cameras, load_streams(tmp_path / "s.yaml"))
    assert len(groups) == 6
    assert ["cumhuriyet-meydani", "gumruk-borsa"] in [ids for _, ids in groups]


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ({"header": ("x", *COLUMNS[1:])}, "row 8"),
        ({"rows": [("A", 1, 2, "Bilinmiyor", None, DAY, None)]}, "unknown status"),
        ({"rows": [("A", "north", 2, "Yayın açıldı", None, DAY, None)]}, "not a number"),
        ({"rows": [("A", 1, 2, "Yayın açıldı", "javascript:x", DAY, None)]}, "not a stream URL"),
    ],
)
def test_bad_workbooks_are_refused(tmp_path, area, change, message):
    with pytest.raises(ImportFailed, match=message):
        import_cameras(workbook(tmp_path / "bad.xlsx", **change), area)


def test_the_committed_registry_is_valid_and_clean():
    registry = load_registry(paths.REGISTRY)
    assert len(registry.cameras) == 101
    assert "mjpeg/" not in paths.REGISTRY.read_text(encoding="utf-8")
