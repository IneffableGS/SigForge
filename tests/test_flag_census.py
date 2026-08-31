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
    for field in ("risk_guard_v0", "command_bus_v1", "strategy_port_v0"):
        assert field in rows
    for retired in (
        "portfolio_engine_v0",
        "policy_spine_v1",
        "use_order_command",
        "risk_split_v0",
        "trading_state_v0",
    ):
        assert retired not in rows, retired
