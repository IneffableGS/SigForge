from __future__ import annotations

import json
from pathlib import Path

from sigforge.core.config.settings import ExecutionSettings


def test_portfolio_engine_v0_removed_from_settings() -> None:
    assert not hasattr(ExecutionSettings(), "portfolio_engine_v0")


def test_hardened_flags_still_present() -> None:
    settings = ExecutionSettings()
    for name in (
        "mode_runtime_v0",
        "oms_lifecycle_v0",
        "risk_guard_v0",
        "fill_immutable_v0",
        "kill_switch_v0",
    ):
        assert getattr(settings, name) is False


def test_flag_census_json_is_complete() -> None:
    census = json.loads(
        Path("docs/audits/2026-08-31-c1-flag-census.json").read_text(encoding="utf-8")
    )
    rows = {r["field"]: r for r in census["flags"]}
    assert rows["portfolio_engine_v0"]["decision"] == "RETIRE"
    assert rows["portfolio_engine_v0"]["activation_plan"]
    assert rows["portfolio_engine_v0"]["src_consumers"] == []
    assert rows["portfolio_engine_v0"]["test_consumers"]
    for field in ("policy_spine_v1", "risk_guard_v0", "command_bus_v1", "use_order_command"):
        assert field in rows
