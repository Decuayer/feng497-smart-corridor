"""The hold of the agents travels with the checkpoint, from training to every loader."""

import importlib.util
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

import pytest

torch = pytest.importorskip("torch")

from corridor_ai.bridge.policy import MarlController  # noqa: E402
from corridor_ai.common.config import load_experiment_config  # noqa: E402
from corridor_ai.congestion.policy import checkpoint_hold  # noqa: E402
from corridor_ai.marl.agents.dqn import DQNAgent  # noqa: E402
from corridor_ai.marl.observations import observation_size  # noqa: E402

MODELS = {"t1": SimpleNamespace(n_phases=3)}


def _checkpoint(path: Path, **extra) -> Path:
    cfg = load_experiment_config()
    agent = DQNAgent(observation_size(3, 1, 1), 4, cfg.dqn, seed=0)
    agent.save(path, {"fixture": "f", "agents": ["t1"], "k_max": 3, **extra})
    return path


@pytest.mark.parametrize(("extra", "hold"), [({}, 0), ({"hold_s": 20}, 20)])
def test_the_bridge_and_the_evaluation_read_the_same_hold(tmp_path, extra, hold):
    path = _checkpoint(tmp_path / "model_final.pt", **extra)
    cfg = load_experiment_config()
    cfg = replace(cfg, env=replace(cfg.env, k_max=3))
    assert MarlController(path, cfg, MODELS, {"t1": "t1"}).env.hold_s == hold
    assert checkpoint_hold(path) == hold


def test_stamping_takes_the_value_of_the_run_and_keeps_the_weights(tmp_path):
    file = Path(__file__).resolve().parents[2] / "scripts" / "stamp_hold.py"
    spec = importlib.util.spec_from_file_location("stamp_hold", file)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    path = _checkpoint(tmp_path / "model_final.pt")
    before = torch.load(path, weights_only=True)
    (tmp_path / "config.yaml").write_text("env: {hold_s: 35}")
    assert mod.stamp(tmp_path, tmp_path) == 35 and checkpoint_hold(path) == 35
    after = torch.load(path, weights_only=True)
    net = next(k for k, v in before.items() if isinstance(v, dict) and any(
        torch.is_tensor(x) for x in v.values()))  # fmt: skip
    assert all(torch.equal(before[net][k], after[net][k]) for k in before[net])
    (tmp_path / "config.yaml").write_text("env: {hold_s: 20}")
    with pytest.raises(ValueError, match="says hold 35"):
        mod.stamp(tmp_path, tmp_path)
