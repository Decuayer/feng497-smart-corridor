"""The learned policy as a Controller for the live bridge."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path
from typing import TYPE_CHECKING

import numpy as np

from corridor_ai.common.config import ExperimentConfig
from corridor_ai.control.topology import Topology
from corridor_ai.marl.actions import action_mask, action_to_request
from corridor_ai.marl.observations import observation_size, observe_agents
from corridor_ai.sim.tls_model import TLSModel

if TYPE_CHECKING:
    from corridor_ai.sim.core import CorridorSim


class PolicyError(RuntimeError):
    """The policy gave no usable action; the bridge switches to Webster."""


class MarlController:
    """Greedy IPPO / DQN checkpoint, one decision every ``decision_interval_s`` seconds.

    Only legal actions (``action_mask``) are used, and the PhaseMachine enforces the limits again.
    """

    def __init__(
        self,
        checkpoint: Path,
        cfg: ExperimentConfig,
        models: dict[str, TLSModel],
        agent_tls: dict[str, str],
        topology: Topology | None = None,
    ) -> None:
        """``topology`` is needed for policies with the congestion observation (version 2)."""
        import torch

        from corridor_ai.marl.agents.dqn import DQNAgent
        from corridor_ai.marl.agents.ppo import PPOAgent
        from corridor_ai.marl.evaluate import checkpoint_algo

        self.cfg, self.models, self.agent_tls = cfg, models, agent_tls
        self.tls_ids = tuple(agent_tls.values())
        self.k_max = cfg.env.k_max or max(models[t].n_phases for t in self.tls_ids)
        self.topology, self.congestion = topology, None
        if checkpoint_algo(checkpoint) == "dqn":
            agent, info = DQNAgent.load(checkpoint, cfg.dqn)
            net, self._choose = agent.q, agent.act
            self.issuer = "marl_dqn"
        else:
            agent, info = PPOAgent.load(checkpoint, cfg.ppo)
            net = agent.net
            self._choose = lambda o, m: agent.act(o, m, deterministic=True)[0]
            self.issuer = "marl_ppo"
        versions = {observation_size(self.k_max, len(agent_tls), v): v
                    for v in ((1, 2) if topology else (1,))}  # fmt: skip
        # the hold is part of what the policy learned: without it, it switches far too often
        self.env = replace(cfg.env, obs_version=versions.get(info["obs_dim"], 1),
                           hold_s=int(info.get("hold_s", 0)))  # fmt: skip
        expected = " or ".join(map(str, versions))
        if info["obs_dim"] not in versions or info["n_actions"] != self.k_max + 1:
            raise ValueError(
                f"{checkpoint} was trained on {info.get('fixture', 'another fixture')} "
                f"(obs_dim {info['obs_dim']}); this fixture and control mode need {expected}"
            )
        if not all(torch.isfinite(p).all() for p in net.parameters()):
            raise ValueError(f"{checkpoint} contains non-finite weights")
        self.fixture = info.get("fixture")

    def reset(self, sim: CorridorSim) -> None:  # noqa: ARG002 - interface
        if self.env.obs_version == 2:
            from corridor_ai.marl.pressure import CongestionState

            self.congestion = CongestionState(self.topology)

    def act(self, sim: CorridorSim) -> dict[str, int | None]:
        limits, env = self.cfg.limits, self.env
        if int(sim.time_s) % env.decision_interval_s:
            return {}
        obs = observe_agents(sim, self.agent_tls, self.models, self.k_max, limits, env,
                             self.congestion)  # fmt: skip
        masks = [action_mask(sim.machines[t], self.k_max, limits, env) for t in self.tls_ids]
        try:
            actions = self._choose(np.stack(list(obs.values())), np.stack(masks))
        except (ValueError, RuntimeError) as exc:
            raise PolicyError(f"policy failed: {exc}") from exc
        requests = {}
        for tls, action, mask in zip(self.tls_ids, actions, masks, strict=True):
            if not 0 <= int(action) < len(mask) or not mask[int(action)]:
                raise PolicyError(f"illegal action {int(action)} for {tls}")
            requests[tls] = action_to_request(int(action), sim.machines[tls])
        return requests
