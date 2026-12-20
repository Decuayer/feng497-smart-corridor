"""shared/contracts/registry matches the twin izmir_twin_v2 and the AI's own light selection."""

import sys

from corridor_ai.bridge.messages import twin_tls
from corridor_ai.common.paths import AI_DIR
from corridor_ai.common.registry import controlled_lights, intersection_ids, load_fixture

sys.path.insert(0, str(AI_DIR / "scripts"))
import export_contract_registry as ecr  # noqa: E402


def test_exported_registry_is_up_to_date():
    assert ecr.main(["--check"]) == 0


def test_registry_classes_match_the_control_modes():
    fx = load_fixture("izmir_twin_v2_pm_peak_100")
    lights = ecr.lights()
    data = ecr.yaml.safe_load((ecr.CONTRACTS_DIR / "intersections.yaml").read_text("utf-8"))
    corridor = {twin_tls(x) for x in data["network_lights"]
                if x["class"] == "corridor"}  # fmt: skip
    # 14 lights of v2 have no contract id: they run in the simulation only
    assert set(controlled_lights(fx, "network").values()) > set(lights.values())
    assert len(controlled_lights(fx, "network")) == 24 + 14
    six = set(controlled_lights(fx, "six").values())
    assert set(controlled_lights(fx, "corridor").values()) & set(lights.values()) <= (
        six | corridor
    )
    # the v0.1 ids used by the AI are still the six pilots
    assert len(intersection_ids()) == 6
