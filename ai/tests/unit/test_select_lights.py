"""Learned strategy selection (no SUMO needed)."""

from corridor_ai.congestion.select_lights import demand_scale, score, search, update


def test_search_finds_the_lights_that_should_keep_the_plan():
    lights = [f"t{i}" for i in range(12)]
    good = {"t1", "t4", "t7"}

    def evaluate(picks, seed, scale):  # distance to the right answer
        return [len(set(x) ^ good) + 0.01 * (seed % 3) for x in picks]

    res = search(lights, evaluate, 40, 16, train_seed=0, log=lambda _: None)
    assert len(set(res["plan_lights"]) ^ good) <= 1
    assert res["history"][-1]["mean"] < res["history"][0]["mean"]


def test_training_seeds_are_not_the_held_out_ones():
    seen = []
    for s in range(3):
        search(["a"], lambda picks, seed, scale: seen.append(seed) or [0.0] * len(picks), 15, 4, s,
               log=lambda _: None)  # fmt: skip
    assert min(seen) >= 2100 and max(seen) < 3000 and len(set(seen)) == 45


def test_curriculum_and_score():
    assert [demand_scale(g, 15) for g in (0, 10, 14)] == [0.8, 1.1, 1.1]
    base = {"total_delay_veh_h": 100.0, "side_street_delay_p95_s": 50.0}
    starved = {"total_delay_veh_h": 95.0, "side_street_delay_p95_s": 100.0}
    assert score(starved, base, 0.25) > score(base, base, 0.25)


def test_no_light_is_ever_decided_for_good():
    p = {"a": 0.05, "b": 0.95}
    assert update(p, [frozenset("a")], 1.0) == {"a": 0.95, "b": 0.05}
