from corridor_ai.reporting import evidence_index as E


def index(**x):
    item = {"id": "F1", "status": "ready", "where": "git", "claim": "c", "source": "s", **x}
    return {"videos": [], "figures": [item], "documents": []}


def test_a_ready_item_needs_its_file(tmp_path):
    assert E.problems(index(file="a.png"), tmp_path, True) == ["F1: a.png is missing"]
    (tmp_path / "a.png").write_text("x")
    assert E.problems(index(file="a.png"), tmp_path, True) == []


def test_built_files_are_only_checked_after_a_build(tmp_path):
    x = index(file="v.mp4", where="built")
    assert E.problems(x, tmp_path, True) == []
    assert E.problems(x, tmp_path, False) == ["F1: v.mp4 is missing"]


def test_an_open_item_says_what_is_missing(tmp_path):
    assert E.problems(index(status="open"), tmp_path, True) == ["F1: open without a reason"]
    assert "**yok:** kayıt" in E.render(index(status="open", missing="kayıt"))


def test_the_committed_index_is_current():
    assert E.main(["--check"]) == 0
