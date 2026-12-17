"""shared/contracts/registry matches the twin izmir_twin_v1 and the AI's own light selection."""

import sys

from corridor_ai.common.paths import AI_DIR
from corridor_ai.common.registry import controlled_lights, intersection_ids, load_fixture

sys.path.insert(0, str(AI_DIR / "scripts"))
import export_contract_registry as ecr  # noqa: E402


def test_exported_registry_is_up_to_date():
    assert ecr.main(["--check"]) == 0


def test_registry_classes_match_the_control_modes():
    fx = load_fixture("izmir_twin_v1")
    lights = ecr.lights()
    data = ecr.yaml.safe_load((ecr.CONTRACTS_DIR / "intersections.yaml").read_text("utf-8"))
    corridor = {x["prototype_fixture_v1"]["tls_id"] for x in data["network_lights"]
                if x["class"] == "corridor"}  # fmt: skip
    assert set(controlled_lights(fx, "network").values()) == set(lights.values())
    six = set(controlled_lights(fx, "six").values())
    assert set(controlled_lights(fx, "corridor").values()) == six | corridor
    # the v0.1 ids used by the AI are still the six pilots
    assert len(intersection_ids()) == 6
