"""F2: Online Adaptation Phase 1 tests (read-only, no auto-retrain)."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from sigforge.layer7_evolution.online_adaptation import (
    OnlineAdaptationConfig,
    run_adaptation_tick,
)


class FakeLedger:
    """Deterministic ledger double with controllable created_at."""

    def __init__(self, records=None):
        self.records = list(records or [])
        self.appended: list[dict] = []

    def by_kind(self, kind: str):
        return [r for r in self.records if r["kind"] == kind]

    def append(self, *, trace_id, symbol, kind, payload, regime=""):
        self.appended.append(
            {
                "kind": kind,
                "payload": payload,
                "created_at": payload.get("created_at")
                or datetime.now(timezone.utc).isoformat(),
            }
        )
        self.records.append(self.appended[-1])


def _outcomes(n: int, ts: datetime) -> list[dict]:
    return [
        {
            "kind": "paper_alpha",
            "payload": {"return_pct": 0.01, "symbol": "BTC/USDT"},
            "created_at": ts.isoformat(),
        }
        for _ in range(n)
    ]


def _rewards(n: int, value: float, ts: datetime) -> list[dict]:
    return [
        {
            "kind": "bandit_outcome_reward",
            "payload": {"reward": value, "symbol": "BTC/USDT"},
            "created_at": ts.isoformat(),
        }
        for _ in range(n)
    ]


def test_insufficient_outcomes_no_decay_no_candidate() -> None:
    now = datetime(2026, 8, 8, tzinfo=timezone.utc)
    ledger = FakeLedger(_outcomes(5, now))
    result = run_adaptation_tick(ledger=ledger, now=now)
    assert result.window_outcomes == 5
    assert result.decay_detected is False
    assert result.refresh_candidate is False
    assert any("insufficient outcomes 5 < 20" in r for r in result.reasons)


def test_mean_reward_proxy_decay_and_cooldown() -> None:
    now = datetime(2026, 8, 8, tzinfo=timezone.utc)
    seed_ts = now + timedelta(hours=20)  # stays inside the 7d window for all ticks
    ledger = FakeLedger(
        _outcomes(25, seed_ts) + _rewards(25, -0.01, seed_ts)
    )
    cfg = OnlineAdaptationConfig(min_outcomes=20, mean_reward_threshold=0.0)

    first = run_adaptation_tick(ledger=ledger, config=cfg, now=now)
    assert first.decay_detected is True
    assert first.mean_reward == pytest.approx(-0.01)
    assert first.refresh_candidate is True

    # same window, cooldown active -> no new candidate
    second = run_adaptation_tick(ledger=ledger, config=cfg, now=now + timedelta(hours=1))
    assert second.decay_detected is True
    assert second.refresh_candidate is False

    # cooldown expired and outcomes still in window -> candidate again
    third = run_adaptation_tick(ledger=ledger, config=cfg, now=now + timedelta(hours=26))
    assert third.decay_detected is True
    assert third.refresh_candidate is True


def test_ic_path_drives_decay() -> None:
    now = datetime(2026, 8, 8, tzinfo=timezone.utc)
    ledger = FakeLedger(_outcomes(25, now))

    neg = run_adaptation_tick(
        ledger=ledger,
        config=OnlineAdaptationConfig(min_outcomes=20, decay_threshold_ic=0.0),
        information_coefficient_fn=lambda: -0.1,
        now=now,
    )
    assert neg.decay_detected is True
    assert neg.information_coefficient == -0.1

    pos = run_adaptation_tick(
        ledger=ledger,
        config=OnlineAdaptationConfig(min_outcomes=20, decay_threshold_ic=0.0),
        information_coefficient_fn=lambda: 0.1,
        now=now,
    )
    assert pos.decay_detected is False


def test_tick_writes_only_audit_record() -> None:
    now = datetime(2026, 8, 8, tzinfo=timezone.utc)
    ledger = FakeLedger(_outcomes(25, now) + _rewards(25, 0.0, now))
    result = run_adaptation_tick(ledger=ledger, now=now)
    assert result.scorecard_updated is False  # recorder owns scorecard updates
    assert len(ledger.appended) == 1
    assert ledger.appended[0]["kind"] == "online_adaptation_tick"


def test_real_ledger_integration(tmp_path) -> None:
    from sigforge.layer7_evolution.ledger import EvaluationLedger

    ledger = EvaluationLedger(tmp_path / "ad.db")
    for _ in range(25):
        ledger.append(
            trace_id=f"t-{_}",
            symbol="BTC/USDT",
            kind="paper_alpha",
            payload={"return_pct": -0.005, "symbol": "BTC/USDT"},
        )
        ledger.append(
            trace_id=f"t-{_}",
            symbol="BTC/USDT",
            kind="bandit_outcome_reward",
            payload={"reward": -0.005, "symbol": "BTC/USDT"},
        )
    result = run_adaptation_tick(
        ledger=ledger,
        config=OnlineAdaptationConfig(min_outcomes=20, mean_reward_threshold=0.0),
    )
    assert result.window_outcomes >= 25
    assert result.mean_reward == pytest.approx(-0.005)
    assert result.decay_detected is True
    assert result.refresh_candidate is True
    assert ledger.count("online_adaptation_tick") == 1
