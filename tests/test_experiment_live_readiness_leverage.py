"""8.4A-19: experiment live readiness gate + leverage probe tests."""

from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest

from sigforge.experiments.contracts import ExperimentalStrategyDefinition
from sigforge.experiments.leverage_probe import (
    LeverageEvidence,
    probe_leverage_feasibility,
)
from sigforge.experiments.live_readiness import (
    EXPERIMENT_LIVE_BLOCKED,
    EXPERIMENT_LIVE_INVALID,
    EXPERIMENT_LIVE_READY,
    evaluate_experiment_live_readiness,
)


def _definition() -> ExperimentalStrategyDefinition:
    return ExperimentalStrategyDefinition(
        experiment_id="exp-0",
        strategy_id="ma-cross-5-20",
        strategy_version="v1",
    )


def _admission() -> dict:
    return {
        "status": "APPROVED",
        "approver": "human-1",
        "experiment_id": "exp-0",
        "strategy_fingerprint": _definition().fingerprint(),
    }


def _kwargs(**overrides) -> dict:
    base = {
        "definition": _definition(),
        "admission": _admission(),
        "runtime_truth_ok": True,
        "venue_readiness_ok": True,
        "i1": True,
        "i2": True,
        "i3": True,
        "hitl_ok": True,
        "protector_enabled": True,
        "open_position": False,
        "conflicting_experiment": False,
        "recovery_ready": True,
        "kill_switch_ok": True,
        "now": datetime(2026, 9, 8, tzinfo=timezone.utc),
    }
    base.update(overrides)
    return base


def test_readiness_ready_when_all_true() -> None:
    verdict = evaluate_experiment_live_readiness(**_kwargs())
    assert verdict.verdict == EXPERIMENT_LIVE_READY
    assert verdict.fingerprint


@pytest.mark.parametrize(
    "override",
    [
        {"runtime_truth_ok": False},
        {"venue_readiness_ok": False},
        {"i1": None},
        {"i2": None},
        {"i3": None},
        {"hitl_ok": False},
        {"protector_enabled": False},
        {"open_position": True},
        {"conflicting_experiment": True},
        {"recovery_ready": False},
        {"kill_switch_ok": False},
        {"admission": None},
    ],
)
def test_readiness_blocked_on_any_false_or_missing(override) -> None:
    verdict = evaluate_experiment_live_readiness(**_kwargs(**override))
    assert verdict.verdict == EXPERIMENT_LIVE_BLOCKED


def test_readiness_invalid_on_fingerprint_mismatch() -> None:
    admission = _admission()
    admission["strategy_fingerprint"] = "0" * 64
    verdict = evaluate_experiment_live_readiness(
        **_kwargs(admission=admission)
    )
    assert verdict.verdict == EXPERIMENT_LIVE_INVALID


def test_readiness_invalid_on_wrong_symbol_or_caps() -> None:
    definition = _definition()
    wrong_symbol = replace(definition, symbol="BTCUSDT")
    verdict = evaluate_experiment_live_readiness(
        **_kwargs(
            definition=wrong_symbol,
            admission={
                **_admission(),
                "strategy_fingerprint": wrong_symbol.fingerprint(),
            },
        )
    )
    assert verdict.verdict == EXPERIMENT_LIVE_INVALID


def test_readiness_expired_is_blocked() -> None:
    now = datetime(2026, 9, 8, tzinfo=timezone.utc)
    verdict = evaluate_experiment_live_readiness(
        **_kwargs(
            now=now,
            admission={**_admission(), "approved_at_utc": (now - timedelta(days=2)).isoformat()},
        ),
        admission_max_age_seconds=3600,
    )
    assert verdict.verdict == EXPERIMENT_LIVE_BLOCKED


class _RawTiers:
    def __init__(self, tiers):
        self._tiers = tiers

    def fetch_leverage_tiers(self, market_symbol: str) -> list[dict]:
        return self._tiers


class _RawTiersBySymbol:
    def __init__(self, mapping):
        self._mapping = mapping

    def fetch_leverage_tiers(self, symbols) -> dict:
        return self._mapping


class _Exchange:
    def __init__(self, raw=None, filters=None):
        self.raw = raw
        self._filters = filters or {
            "market_symbol": "SOL/USDT:USDT",
            "min_qty": "0.01",
            "step_size": "0.01",
            "min_notional": "5",
        }

    def market_filters(self, symbol: str) -> dict:
        return self._filters


def test_leverage_pass_when_tier_supports_5x_at_50() -> None:
    tiers = [
        {"maxLeverage": "5", "notionalCap": 10000, "info": {"symbol": "SOLUSDT"}},
        {"maxLeverage": "10", "notionalCap": 50000, "info": {"symbol": "SOLUSDT"}},
    ]
    exchange = _Exchange(raw=_RawTiers(tiers))
    evidence = probe_leverage_feasibility(exchange)
    assert evidence.verdict == "PASS"
    assert evidence.market_symbol == "SOL/USDT:USDT"
    assert isinstance(evidence, LeverageEvidence)


def test_leverage_pass_with_dict_response_shape() -> None:
    mapping = {
        "SOL/USDT:USDT": [
            {"maxLeverage": "5", "notionalCap": 10000},
        ]
    }
    exchange = _Exchange(raw=_RawTiersBySymbol(mapping))
    evidence = probe_leverage_feasibility(exchange)
    assert evidence.verdict == "PASS"


def test_leverage_fail_when_max_under_5() -> None:
    tiers = [{"maxLeverage": "3", "notionalCap": 10000}]
    evidence = probe_leverage_feasibility(_Exchange(raw=_RawTiers(tiers)))
    assert evidence.verdict == "FAIL"


def test_leverage_fail_when_notional_outside_tier() -> None:
    tiers = [{"maxLeverage": "5", "notionalCap": 20}]
    evidence = probe_leverage_feasibility(_Exchange(raw=_RawTiers(tiers)))
    assert evidence.verdict == "FAIL"


def test_leverage_unknown_when_method_missing() -> None:
    evidence = probe_leverage_feasibility(_Exchange(raw=object()))
    assert evidence.verdict == "UNKNOWN"


def test_leverage_unknown_on_exception() -> None:
    class BadRaw:
        def fetch_leverage_tiers(self, market_symbol: str) -> list[dict]:
            raise RuntimeError("boom")

    evidence = probe_leverage_feasibility(_Exchange(raw=BadRaw()))
    assert evidence.verdict == "UNKNOWN"


def test_leverage_blocked_without_raw() -> None:
    evidence = probe_leverage_feasibility(_Exchange(raw=None))
    assert evidence.verdict == "BLOCKED"


def test_leverage_fingerprint_is_deterministic_and_excludes_timestamp() -> None:
    tiers = [{"maxLeverage": "5", "notionalCap": 10000}]
    one = probe_leverage_feasibility(_Exchange(raw=_RawTiers(tiers)))
    two = probe_leverage_feasibility(_Exchange(raw=_RawTiers(tiers)))
    assert one.fingerprint == two.fingerprint
    assert len(one.fingerprint) == 64
