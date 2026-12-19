"""A trained checkpoint as a controller (greedy, same masks as in training).

The environment settings the policy was trained with (control mode, observation version) are read
from the checkpoint, so a policy can only run on the lights it knows.
"""

from __future__ import annotations

import time
from dataclasses import replace

import numpy as np

from corridor_ai.common.config import ExperimentConfig
from corridor_ai.common.paths import AI_DIR, resolve
from corridor_ai.common.registry import Fixture, controlled_lights
from corridor_ai.control.topology import load_topology
from corridor_ai.marl.actions import action_mask, action_to_request
from corridor_ai.marl.observations import observation_size, observe_agents
from corridor_ai.sim.tls_model import load_tls_models


class PolicyController:
    def __init__(self, agent, agent_tls: dict[str, str], k_max: int, cfg, fixture: Fixture) -> None:
        self.agent, self.agent_tls, self.k_max, self.cfg = agent, agent_tls, k_max, cfg
        self.models = load_tls_models(fixture.net)
        self.net = str(fixture.net)
        self.tls_ids = tuple(agent_tls.values())
        self.congestion = None
        self.inference_ms: list[float] = []

    def reset(self, sim) -> None:  # noqa: ARG002 - interface
        if self.cfg.env.obs_version == 2:
            from corridor_ai.marl.pressure import CongestionState

            self.congestion = CongestionState(load_topology(self.net))
        self.inference_ms = []

    def act(self, sim) -> dict[str, int | None]:
        env, limits = self.cfg.env, self.cfg.limits
        if int(sim.time_s) % env.decision_interval_s:
            return {}
        obs = observe_agents(sim, self.agent_tls, self.models, self.k_max, limits, env,
                             self.congestion)  # fmt: skip
        o = np.stack([obs[a] for a in self.agent_tls])
        m = np.stack([action_mask(sim.machines[t], self.k_max, limits, env)
                      for t in self.agent_tls.values()])  # fmt: skip
        t0 = time.perf_counter()
        acts = self.agent(o, m)
        self.inference_ms.append(1000 * (time.perf_counter() - t0))
        return {tls: action_to_request(int(a), sim.machines[tls])
                for a, tls in zip(acts, self.agent_tls.values(), strict=True)}  # fmt: skip


def checkpoint_hold(path) -> int:
    """Minimum green of the agents (s) that the policy was trained with; 0 for older ones."""
    import torch

    return int(torch.load(path, map_location="cpu", weights_only=True).get("hold_s", 0))


def load_policy(spec: dict, fixture: Fixture, cfg: ExperimentConfig, seed: int) -> PolicyController:
    """`spec`: {checkpoints: [...], control_mode, obs_version}. With several training seeds the
    run uses checkpoint `seed % n`, so every training seed is tested (no picking of the best)."""
    from corridor_ai.marl.evaluate import checkpoint_algo

    paths = spec["checkpoints"]
    path = resolve(paths[seed % len(paths)], AI_DIR)
    env = replace(cfg.env, control_mode=spec["control_mode"], obs_version=spec["obs_version"],
                  hold_s=int(spec.get("hold_s", checkpoint_hold(path))))  # fmt: skip
    cfg = replace(cfg, env=env)
    lights = controlled_lights(fixture, spec["control_mode"])
    if checkpoint_algo(path) == "dqn":
        from corridor_ai.marl.agents.dqn import DQNAgent

        agent, extra = DQNAgent.load(path, cfg.dqn)
        act, dim = (lambda o, m: agent.act(o, m, 0.0)), agent.q.obs_dim
    else:
        from corridor_ai.marl.agents.ppo import PPOAgent

        agent, extra = PPOAgent.load(path, cfg.ppo)
        act, dim = (lambda o, m: agent.act(o, m, deterministic=True)[0]), agent.net.obs_dim
    if list(extra["agents"]) != list(lights):
        raise ValueError(f"{path}: trained for {extra['agents']}, not for {list(lights)}")
    if dim != observation_size(extra["k_max"], len(lights), env.obs_version):
        raise ValueError(f"{path}: observation size {dim} does not match obs_version")
    return PolicyController(act, lights, extra["k_max"], cfg, fixture)
