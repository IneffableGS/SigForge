"""The 17 bps conservative round trip only holds up to a measured order size.

Live profiles must keep their per-order notional cap inside that envelope; raising a
cap past it requires re-measuring execution cost (scripts/research/
measure_execution_cost.py, depth_execution_cost.py) before the constant may be used.
"""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml

from sigforge.contracts.production_costs import (
    PRODUCTION_CONSERVATIVE_TCA_BPS,
    PRODUCTION_CONSERVATIVE_TCA_VALIDATED_ORDER_NOTIONAL_USDT,
)

ROOT = Path(__file__).resolve().parents[1]
LIVE_PROFILES = ("config/small_live/sigforge.yaml", "config/soak_demo/sigforge.yaml")


@pytest.mark.parametrize("profile", LIVE_PROFILES)
def test_live_per_order_cap_inside_measured_cost_envelope(profile: str) -> None:
    cfg = yaml.safe_load((ROOT / profile).read_text(encoding="utf-8"))
    cap = float(cfg["capital_thin_limits"]["max_position_notional_usdt"])
    assert 0 < cap <= PRODUCTION_CONSERVATIVE_TCA_VALIDATED_ORDER_NOTIONAL_USDT, (
        f"{profile}: max_position_notional_usdt={cap} exceeds the size at which "
        f"{PRODUCTION_CONSERVATIVE_TCA_BPS} bps was measured; re-measure cost first"
    )


def test_conservative_cost_still_backs_the_edge_hurdle() -> None:
    from sigforge.layer7_evolution.alpha.production_contract import PRODUCTION_MIN_EDGE_BPS

    # 22 = 17 cost + 5 statistical buffer (application.cost_semantics); a cost
    # change must be decided together with the protected edge hurdle.
    assert PRODUCTION_MIN_EDGE_BPS - PRODUCTION_CONSERVATIVE_TCA_BPS == pytest.approx(5.0)
