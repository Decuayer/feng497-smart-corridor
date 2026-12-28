"""Learned strategy selection: which lights should adapt, and which keep the coordinated plan.

    CORRIDOR_TWIN=izmir_twin_v3 python -m corridor_ai.congestion.select_lights --train-seed 0

The learned controllers of results v2.0 chose every phase of 38 lights and lost to rules. This
policy learns a much smaller thing on top of rules that already work: one bit per light, S1-fair or
the B1 plan. Training is a population search (PBIL, Baluja 1994): each generation draws `population`
selections from a probability per light, runs each once on the same traffic, and moves the
probabilities towards the best quarter. The demand grows from 80 % to 110 % (curriculum).

Score = total delay relative to B1 on the same traffic + `side_weight` x the same for the side
streets, so a selection cannot win by starving them. Training uses its own SUMO seeds
(2100 + 100 x train seed ...), never the calibration, validation or test seeds.
"""

from __future__ import annotations

import argparse
import json
import random
from collections.abc import Callable
from pathlib import Path
from typing import Any

SCENARIO = "am_peak_100"  # the peak that rests on observed counts
FIRST_SEED = 2100
P_MIN = 0.05


def demand_scale(generation: int, generations: int) -> float:
    """80 % at the start, 110 % in the last third."""
    ramp = min(1.0, generation / max(1, round(generations * 2 / 3)))
    return round(0.8 + 0.3 * ramp, 2)


def score(row: dict[str, Any], base: dict[str, Any], side_weight: float) -> float:
    delay = row["total_delay_veh_h"] / base["total_delay_veh_h"]
    side = row["side_street_delay_p95_s"] / max(base["side_street_delay_p95_s"], 1.0)
    return delay + side_weight * side


def update(p: dict[str, float], elite: list[frozenset[str]], rate: float) -> dict[str, float]:
    out = {}
    for light, value in p.items():
        share = sum(light in e for e in elite) / len(elite)
        out[light] = min(1 - P_MIN, max(P_MIN, (1 - rate) * value + rate * share))
    return out


def search(
    lights: list[str],
    evaluate: Callable[..., list[float]],
    generations: int,
    population: int,
    train_seed: int,
    rate: float = 0.35,
    log=print,
) -> dict[str, Any]:
    """`evaluate(selections, seed, scale)` -> one score per selection (lower is better); a
    selection is the set of lights that keep the plan."""
    rng = random.Random(train_seed)
    p = dict.fromkeys(lights, 0.5)
    history = []
    for g in range(generations):
        picks = [frozenset(t for t in lights if rng.random() < p[t]) for _ in range(population - 1)]
        picks.append(frozenset(t for t in lights if p[t] > 0.5))  # what would be deployed now
        seed, scale = FIRST_SEED + 100 * train_seed + g, demand_scale(g, generations)
        scores = evaluate(picks, seed, scale)
        order = sorted(range(population), key=lambda i: scores[i])
        p = update(p, [picks[i] for i in order[: max(2, population // 4)]], rate)
        history.append({"generation": g, "seed": seed, "scale": scale, "best": scores[order[0]],
                        "mean": sum(scores) / population, "deployed": scores[-1],
                        "undecided": sum(0.2 < v < 0.8 for v in p.values())})  # fmt: skip
        log(json.dumps(history[-1]))
    return {"plan_lights": sorted(t for t in lights if p[t] > 0.5), "p": p, "history": history}


def main(argv: list[str] | None = None) -> int:
    from corridor_ai.common.paths import AI_DIR
    from corridor_ai.common.registry import active_twin, controlled_lights, load_fixture
    from corridor_ai.congestion.evaluate import portfolio, run_batch

    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("--train-seed", type=int, required=True)
    ap.add_argument("--generations", type=int, default=15)
    ap.add_argument("--population", type=int, default=12)
    ap.add_argument("--side-weight", type=float, default=0.25)
    ap.add_argument("--jobs", type=int, default=12)
    ap.add_argument("--out", type=Path, default=AI_DIR / "runs" / "congestion" / "select")
    args = ap.parse_args(argv)
    fixture = load_fixture(f"{active_twin()}_{SCENARIO}")
    lights = sorted(controlled_lights(fixture, "network").values())
    fair = portfolio()["fair"]
    out = args.out.resolve() / f"seed{args.train_seed}"

    def evaluate(picks, seed, scale):
        jobs = [(SCENARIO, "b1", seed, scale, None)]
        jobs += [(SCENARIO, "s1_fair", seed, scale,
                  {"tag": f"n{i}", "fair": {**fair, "plan_lights": sorted(x)}})
                 for i, x in enumerate(picks)]  # fmt: skip
        rows = {r.get("tag", ""): r for r in run_batch(jobs, out, args.jobs)
                if r["seed"] == seed and r["scale"] == scale}  # fmt: skip
        bad = [r["error"] for r in rows.values() if "error" in r]
        if bad:
            raise RuntimeError(bad[0])
        return [score(rows[f"n{i}"], rows[""], args.side_weight) for i in range(len(picks))]

    res = search(lights, evaluate, args.generations, args.population, args.train_seed)
    res |= {"twin": active_twin(), "train_seed": args.train_seed, "side_weight": args.side_weight}
    (out / "selection.json").write_text(json.dumps(res, indent=1) + "\n", "utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
