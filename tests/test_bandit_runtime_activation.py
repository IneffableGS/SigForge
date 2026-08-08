"""Phase P0-1c: Bandit runtime observation-only activation tests."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from sigforge.application.decision_pipeline import record_bandit_observation
from sigforge.layer7_evolution.bandit.arms import ARM_IDS
from sigforge.layer7_evolution.bandit.context import CONTEXT_DIM
from sigforge.layer7_evolution.bandit.policy import DiscountedLinUCB
from sigforge.layer7_evolution.bandit.recorder import BanditRecorder
from sigforge.layer7_evolution.bandit.reward import RewardConfig
from sigforge.layer7_evolution.bandit.scorecard import StrategyScorecard


class _FakeLedger:
    def __init__(self) -> None:
        self._records: list[dict] = []

    def append(self, *, trace_id, symbol, kind, payload) -> None:
        self._records.append(
            {
                "trace_id": trace_id,
                "symbol": symbol,
                "kind": kind,
                "payload": payload,
            }
        )

    def by_kind(self, kind: str) -> list[dict]:
        return [r for r in self._records if r["kind"] == kind]

    def pending(self) -> list[dict]:
        return self.by_kind("bandit_pending")


def _recorder(ledger: _FakeLedger) -> BanditRecorder:
    return BanditRecorder(
        ledger=ledger,
        policy=DiscountedLinUCB(
            arms=ARM_IDS,
            dim=CONTEXT_DIM,
            alpha=1.0,
            gamma=0.98,
        ),
        scorecard=StrategyScorecard(),
        reward_config=RewardConfig(),
    )


def _app(ledger: _FakeLedger, recorder: BanditRecorder, *, enabled: bool):
    return SimpleNamespace(
        settings=SimpleNamespace(
            forecast=SimpleNamespace(
                bandit_runtime=SimpleNamespace(enabled=enabled)
            )
        ),
        bandit_recorder=recorder,
        evaluation_ledger=ledger,
    )


def _alpha_result(*, status: str = "validated") -> dict:
    return {
        "mode": "audit_only",
        "decision_id": "analyze-t1-momentum",
        "strategy_id": "momentum",
        "status": status,
        "regime": "trending",
    }


def _snapshot() -> SimpleNamespace:
    return SimpleNamespace(
        symbol="BTC/USDT",
        metadata={"regime_v2": {"trend": 1.0}},
    )


def test_disabled_no_observation() -> None:
    ledger = _FakeLedger()
    recorder = _recorder(ledger)
    app = _app(ledger, recorder, enabled=False)
    result = record_bandit_observation(
        app, _alpha_result(), _snapshot(), "t1"
    )
    assert result is None
    assert ledger.pending() == []


def test_enabled_writes_observation_with_full_schema() -> None:
    ledger = _FakeLedger()
    recorder = _recorder(ledger)
    app = _app(ledger, recorder, enabled=True)
    result = record_bandit_observation(
        app, _alpha_result(), _snapshot(), "t1"
    )
    assert result is not None
    pending = ledger.pending()
    assert len(pending) == 1
    payload = pending[0]["payload"]
    assert payload["decision_id"] == "analyze-t1-momentum"
    assert payload["strategy_id"] == "momentum"
    assert payload["symbol"] == "BTC/USDT"
    assert payload["regime"] == "trending"
    assert payload["timestamp"]
    assert payload["arm"] == "momentum"
    assert payload["family"] == "momentum"
    assert isinstance(payload["context"], list)
    assert len(payload["context"]) == CONTEXT_DIM
    assert payload["observation_only"] is True
    for key in ("probability", "confidence", "expected_reward"):
        assert key in payload


def test_idempotent_same_decision_id() -> None:
    ledger = _FakeLedger()
    recorder = _recorder(ledger)
    app = _app(ledger, recorder, enabled=True)
    first = record_bandit_observation(
        app, _alpha_result(), _snapshot(), "t1"
    )
    second = record_bandit_observation(
        app, _alpha_result(), _snapshot(), "t1"
    )
    assert first is not None
    assert second is None
    assert len(ledger.pending()) == 1


def test_policy_state_unchanged_after_observation() -> None:
    ledger = _FakeLedger()
    recorder = _recorder(ledger)
    before = recorder.policy.to_state()
    record_bandit_observation(
        _app(ledger, recorder, enabled=True),
        _alpha_result(),
        _snapshot(),
        "t1",
    )
    assert recorder.policy.to_state() == before


def test_scorecard_unchanged_after_observation() -> None:
    ledger = _FakeLedger()
    recorder = _recorder(ledger)
    record_bandit_observation(
        _app(ledger, recorder, enabled=True),
        _alpha_result(),
        _snapshot(),
        "t1",
    )
    assert recorder.scorecard.snapshot() == {}


def test_settle_never_invoked() -> None:
    ledger = _FakeLedger()
    recorder = _recorder(ledger)
    record_bandit_observation(
        _app(ledger, recorder, enabled=True),
        _alpha_result(),
        _snapshot(),
        "t1",
    )
    assert ledger.by_kind("bandit_settled") == []
    assert ledger.by_kind("bandit_outcome_reward") == []


def test_rejected_decision_no_observation() -> None:
    ledger = _FakeLedger()
    recorder = _recorder(ledger)
    result = record_bandit_observation(
        _app(ledger, recorder, enabled=True),
        _alpha_result(status="rejected"),
        _snapshot(),
        "t1",
    )
    assert result is None
    assert ledger.pending() == []


def test_missing_strategy_id_recorded_as_none() -> None:
    ledger = _FakeLedger()
    recorder = _recorder(ledger)
    result = recorder.record_observation(
        trace_id="t1",
        decision_id="d1",
        strategy_id=None,
        symbol="BTC/USDT",
        regime="",
        context=[0.0] * CONTEXT_DIM,
    )
    assert result["strategy_id"] is None
    assert result["arm"] is None
    assert result["family"] is None


def test_build_bandit_recorder_factory():
    from sigforge.application.factory import _build_bandit_recorder
    from sigforge.core.config.settings import SigForgeSettings

    ledger = _FakeLedger()
    recorder = _build_bandit_recorder(SigForgeSettings(), ledger)
    assert recorder is not None
    assert recorder.scorecard.snapshot() == {}


def test_factory_modes_mount_bandit_recorder(tmp_path, monkeypatch) -> None:
    from sigforge.application.factory import build_app

    # testnet requires demo credentials (existence check only, never traded).
    monkeypatch.setenv("BINANCE_DEMO_API_KEY", "dummy")
    monkeypatch.setenv("BINANCE_DEMO_API_SECRET", "dummy")
    for mode in ("paper", "dry_run", "testnet"):
        sf = build_app(
            mode,
            data_dir=tmp_path / f"sf_{mode}",
            with_execution=False,
        )
        assert sf.bandit_recorder is not None
        assert sf.bandit_recorder.scorecard.snapshot() == {}


def test_factory_live_build_point_present() -> None:
    # Live app construction is guarded by the trading-profile gate; verify the
    # recorder injection exists in all four build functions statically.
    import re
    from pathlib import Path

    source = Path("src/sigforge/application/factory.py").read_text(
        encoding="utf-8"
    )
    count = len(
        re.findall(
            r"bandit_recorder = _build_bandit_recorder\(settings, evaluation_ledger\)",
            source,
        )
    )
    assert count == 4
