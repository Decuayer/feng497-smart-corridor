"""Green wave on top of a congestion strategy: override, configuration, EV results (no SUMO)."""

from types import SimpleNamespace

from corridor_ai.common.config import load_experiment_config
from corridor_ai.congestion.evaluate import portfolio
from corridor_ai.congestion.greenwave import GreenWave, configure, ev_result


def _ctrl(**req):
    return SimpleNamespace(tls_ids=tuple(req), act=lambda sim: req, reset=lambda sim: None)


def test_the_green_wave_overrides_only_the_lights_it_needs():
    manager = SimpleNamespace(requests=lambda sim: {"b": 2})
    gw = GreenWave([_ctrl(a=0, b=1), _ctrl(c=None)], manager)
    assert gw.act(None) == {"a": 0, "b": 2, "c": None}
    assert gw.tls_ids == ("a", "b", "c")


def test_variants_differ_only_in_the_green_wave():
    cfg = load_experiment_config()
    v = {k: configure(cfg, x).emergency for k, x in portfolio()["green_wave"].items()}
    assert {e.ev_count for e in v.values()} == {cfg.emergency.ev_count}
    assert v["none"] == v["wave"]  # only `preempt`, which the runner reads, differs
    assert v["flush"].lookahead > v["wave"].lookahead
    assert [k for k, e in v.items() if e.yielding] == [
        "none_yield",
        "wave_yield",
        "flush_yield",
        "ceiling_yield",
    ]
    assert configure(cfg, {}).limits == cfg.limits  # the safety limits never change


def test_unfinished_emergency_trips_are_counted_not_hidden(tmp_path):
    f = tmp_path / "t.xml"
    f.write_text(
        '<tripinfos><tripinfo id="ev0" vType="emergency" depart="10" arrival="400" duration="390" '
        'routeLength="3000" waitingTime="5" waitingCount="1" timeLoss="9" departDelay="12"/>'
        '<tripinfo id="ev1" vType="firebrigade" depart="20" arrival="-1" duration="900" '
        'routeLength="100" waitingTime="5" waitingCount="1" timeLoss="9" departDelay="0"/>'
        "</tripinfos>"
    )
    manager = SimpleNamespace(activations=[1, 2], releases=[{"reason": "hold_timeout"}])
    got = ev_result(f, load_experiment_config(), manager)
    assert got["trips"] == {
        "ev0": {"time_s": 402.0, "arrived": True},
        "ev1": {"time_s": 900.0, "arrived": False},
    }
    assert got["planned"] == 10
    assert got["hold_timeouts"] == 1
