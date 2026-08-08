"""Phase AL-1 D: Shadow Portfolio Layer tests."""

from __future__ import annotations

from datetime import datetime, timezone

import pytest

from sigforge.layer7_evolution.shadow_portfolio import (
    ShadowPortfolioConfig,
    ShadowPortfolioService,
)


class _FakeLedger:
    def __init__(self, records: list[dict]) -> None:
        self._records = records

    def by_kind(self, kind: str) -> list[dict]:
        if kind != "shadow_alpha":
            return []
        return list(self._records)


def _rec(
    day: int,
    *,
    family: str,
    symbol: str,
    ret: float,
    pnl: float,
) -> dict:
    return {
        "trace_id": f"shadow-{family}-{symbol}-{day}",
        "symbol": symbol,
        "kind": "shadow_alpha",
        "regime": "trend",
        "created_at": f"2026-08-{day:02d}T10:00:00+00:00",
        "payload": {
            "symbol": symbol,
            "family": family,
            "pnl": pnl,
            "return_pct": ret,
            "qty": 1.0,
        },
    }


def test_multi_strategy_multi_symbol_aggregation() -> None:
    ledger = _FakeLedger(
        [
            _rec(1, family="momentum", symbol="BTC/USDT", ret=0.01, pnl=10.0),
            _rec(1, family="mean_reversion", symbol="ETH/USDT", ret=0.02, pnl=20.0),
            _rec(2, family="momentum", symbol="ETH/USDT", ret=-0.005, pnl=-5.0),
        ]
    )
    svc = ShadowPortfolioService(
        ledger,
        config=ShadowPortfolioConfig(window_days=30),
    )
    metrics = svc.metrics(now=datetime(2026, 8, 8, tzinfo=timezone.utc))
    assert metrics.records == 3
    assert metrics.days == 2
    assert metrics.total_pnl == pytest.approx(25.0)
    assert set(metrics.strategies) == {"momentum", "mean_reversion"}
    assert set(metrics.symbols) == {"BTC/USDT", "ETH/USDT"}
    assert metrics.strategies["momentum"].records == 2
    assert metrics.strategies["momentum"].pnl == pytest.approx(5.0)


def test_sharpe_and_drawdown_math() -> None:
    # Daily returns: +1%, -2%, +1%  -> cumulative: 0.01, -0.01, 0.0
    ledger = _FakeLedger(
        [
            _rec(1, family="momentum", symbol="BTC/USDT", ret=0.01, pnl=1.0),
            _rec(2, family="momentum", symbol="BTC/USDT", ret=-0.02, pnl=-2.0),
            _rec(3, family="momentum", symbol="BTC/USDT", ret=0.01, pnl=1.0),
        ]
    )
    svc = ShadowPortfolioService(ledger)
    stats = svc.metrics(now=datetime(2026, 8, 8, tzinfo=timezone.utc)).strategies[
        "momentum"
    ]
    assert stats.return_pct == pytest.approx(0.0)
    assert stats.max_drawdown == pytest.approx(2.0)  # (0.01 - -0.01) / 0.01
    assert stats.sharpe is not None
    assert stats.annualized_sharpe == pytest.approx(stats.sharpe * (365 ** 0.5))


def test_portfolio_equal_weight_strategy_daily() -> None:
    ledger = _FakeLedger(
        [
            _rec(1, family="momentum", symbol="BTC/USDT", ret=0.01, pnl=1.0),
            _rec(1, family="mean_reversion", symbol="ETH/USDT", ret=-0.01, pnl=-1.0),
            _rec(2, family="momentum", symbol="BTC/USDT", ret=0.03, pnl=3.0),
            _rec(2, family="mean_reversion", symbol="ETH/USDT", ret=0.01, pnl=1.0),
        ]
    )
    svc = ShadowPortfolioService(ledger)
    portfolio = svc.metrics(now=datetime(2026, 8, 8, tzinfo=timezone.utc)).portfolio
    # Day 1: (0.01 + -0.01)/2 = 0.0 ; Day 2: (0.03 + 0.01)/2 = 0.02
    assert portfolio.return_pct == pytest.approx(0.02)
    assert portfolio.records == 4
    assert portfolio.pnl == pytest.approx(4.0)


def test_empty_ledger_no_raise() -> None:
    svc = ShadowPortfolioService(_FakeLedger([]))
    metrics = svc.metrics(now=datetime(2026, 8, 8, tzinfo=timezone.utc))
    assert metrics.records == 0
    assert metrics.days == 0
    assert metrics.total_pnl == 0.0
    assert metrics.strategies == {}
    assert metrics.portfolio.return_pct is None
    snapshot = svc.snapshot(now=datetime(2026, 8, 8, tzinfo=timezone.utc))
    assert snapshot["recommendation_only"] is True


def test_window_filters_old_records() -> None:
    ledger = _FakeLedger(
        [
            _rec(1, family="momentum", symbol="BTC/USDT", ret=0.01, pnl=1.0),
            _rec(8, family="momentum", symbol="BTC/USDT", ret=0.02, pnl=2.0),
        ]
    )
    svc = ShadowPortfolioService(
        ledger,
        config=ShadowPortfolioConfig(window_days=3),
    )
    metrics = svc.metrics(now=datetime(2026, 8, 8, tzinfo=timezone.utc))
    assert metrics.records == 1
    assert metrics.total_pnl == pytest.approx(2.0)
