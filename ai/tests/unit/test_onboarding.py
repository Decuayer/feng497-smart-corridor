"""Real-network onboarding kit: static checks, corridor, fixture files (sumolib, no SUMO run)."""

from __future__ import annotations

import dataclasses
import shutil

import pytest
import yaml

from corridor_ai.common.paths import CONFIG_DIR
from corridor_ai.common.registry import load_fixture
from corridor_ai.onboarding import (
    Report,
    append_to_fixtures,
    corridor_checks,
    render,
    static_checks,
    write_fixture,
)
from corridor_ai.sim import tls_model

TOY = load_fixture("toy_corridor")
ORDER = list(TOY.agents)


def _status(rep, name):
    return next(c.status for c in rep.checks if c.name == name)


def test_static_checks_pass_on_the_toy_network():
    rep = Report("t")
    net = static_checks(TOY.net, dict(TOY.agents), rep)
    assert net is not None and not rep.failed, [c for c in rep.checks if c.status == "FAIL"]
    assert rep.info["k_auto"] == 2
    assert _status(rep, "lozan: no conflicting greens") == "PASS"


def test_missing_and_unknown_tls_ids_fail():
    rep = Report("t")
    assert static_checks(TOY.net, dict(TOY.agents) | {"lozan": None}, rep) is None
    assert _status(rep, "six TLS ids given") == "FAIL"
    rep = Report("t")
    assert static_checks(TOY.net, dict(TOY.agents) | {"lozan": "nope"}, rep) is None
    assert _status(rep, "TLS ids exist in the network") == "FAIL"


def test_conflicting_green_phase_fails(monkeypatch):
    real = tls_model.load_tls_models(str(TOY.net))
    m = real["J2"]
    bad = dataclasses.replace(m, green_states=("G" * m.n_links,) + m.green_states[1:])
    assert bad.conflicting_greens(bad.green_states[0])  # all-green shows foe pairs
    monkeypatch.setattr(tls_model, "load_tls_models", lambda _p: real | {"J2": bad})
    rep = Report("t")
    static_checks(TOY.net, dict(TOY.agents), rep)
    assert _status(rep, "lozan: no conflicting greens") == "FAIL" and rep.failed


def test_corridor_routes_and_fixture_roundtrip(tmp_path):
    rep = Report("t")
    net = static_checks(TOY.net, dict(TOY.agents), rep)
    routes = corridor_checks(net, dict(TOY.agents), ORDER, rep)
    assert list(routes) == ["alsancak_to_konak", "konak_to_alsancak"]
    fwd = routes["alsancak_to_konak"]
    assert fwd["agents_in_order"] == ORDER and fwd["background_lights"] == []
    assert fwd["edges"] == list(TOY.corridor_routes["eastbound"])
    edge_sum = sum(net.getEdge(e).getLength() for e in fwd["edges"])
    assert fwd["length_m"] == pytest.approx(edge_sum, abs=0.1)  # regression: no edge dropped
    assert 2800 < fwd["length_m"] < 3000  # 3.0 km nominal incl. junction interiors
    assert not rep.failed and all(c.status == "PASS" for c in rep.checks)
    routes_file = tmp_path / "given.rou.xml"
    routes_file.write_text("<routes/>\n")
    entry = write_fixture("real_test", TOY.net, dict(TOY.agents), routes, "alsancak_to_konak",
                          routes_file, tmp_path / "fx", rep)  # fmt: skip
    fx = load_fixture("real_test", fixtures_file=entry)
    assert fx.agents == TOY.agents and fx.net == TOY.net.resolve()
    assert fx.corridor_edges == tuple(fwd["edges"]) and fx.demand["type"] == "file"
    assert "READY" in render(rep, [], "real_test")


def test_append_to_fixtures_refuses_duplicates(tmp_path):
    fixtures = tmp_path / "fixtures.yaml"
    shutil.copy(CONFIG_DIR / "fixtures.yaml", fixtures)
    entry = tmp_path / "entry.yaml"
    entry.write_text(yaml.safe_dump({"real_test": {"net": "x", "agents": {}}}))
    append_to_fixtures(entry, fixtures)
    assert "real_test" in yaml.safe_load(fixtures.read_text())
    assert "toy_corridor" in yaml.safe_load(fixtures.read_text())
    with pytest.raises(ValueError, match="already exists"):
        append_to_fixtures(entry, fixtures)
