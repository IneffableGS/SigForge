"""H-XREV-4H evaluator: reversal portfolio, cost, freeze, single-evaluation gate."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path

from sigforge.layer2_factor.store import FactorPanelStore
from sigforge.layer7_evolution.research.h_xrev import (
    COST_BPS,
    MIN_PERIODS,
    build_periods,
    evaluate,
    periods_after,
)
from sigforge.layer7_evolution.research.regime_mean_reversion import PanelTrade

T0 = datetime(2026, 10, 26, 0, 0, tzinfo=timezone.utc)


def _seed(path: Path, n_ts: int) -> list[str]:
    store = FactorPanelStore(path)
    stamps = []
    for i in range(n_ts):
        ts = (T0 + timedelta(hours=4 * i)).isoformat()
        stamps.append(ts)
        for k in range(10):
            # losers (low ret_4h) bounce: forward return = -0.5 * past return
            past = (k - 4.5) / 100
            store.upsert_factors(ts=ts, exchange="binance", symbol=f"S{k}/USDT", factors={"ret_4h": past}, tier="t")
            store.upsert_forward_returns(ts=ts, exchange="binance", symbol=f"S{k}/USDT",
                                         returns={"4h": -0.5 * past})
    return stamps


def test_reversal_portfolio_is_long_losers_net_of_cost(tmp_path: Path) -> None:
    stamps = _seed(tmp_path / "p.db", 3)
    periods = build_periods(FactorPanelStore(tmp_path / "p.db"), exchange="binance", timestamps=stamps)
    assert len(periods) == 3
    # bottom 3 past returns -4.5..-2.5% -> mean +1.75%; top 3 +2.5..4.5% -> mean -1.75%: spread 3.5%
    expected_net = 350.0 - 2 * COST_BPS
    assert all(abs(p.net_bps - expected_net) < 1e-6 for p in periods)
    assert all(abs(p.gross_bps - 350.0) < 1e-6 for p in periods)


def test_freeze_and_gate(tmp_path: Path) -> None:
    stamps = [(T0 + timedelta(hours=4 * i)).isoformat() for i in range(5)]
    assert periods_after(stamps, T0 + timedelta(hours=8)) == stamps[2:]

    def p(i: int, net: float) -> PanelTrade:
        return PanelTrade(symbol="portfolio", timestamp=i * 14400, direction=1, regime="all",
                          gross_bps=net + 34, net_bps=net, mae_bps=None)

    assert evaluate([p(i, 40.0) for i in range(MIN_PERIODS - 1)])["verdict"] == "EVIDENCE MISSING"
    assert evaluate([p(i, 40.0 + i % 4) for i in range(MIN_PERIODS)])["verdict"] == "PASS"
    assert evaluate([p(i, (-1) ** i * 30.0) for i in range(MIN_PERIODS)])["verdict"] == "FAIL"


def test_frozen_files_match_the_preregistration_lock() -> None:
    import hashlib
    import json

    root = Path(__file__).resolve().parents[1]
    lock = json.loads((root / "docs/audits/2026-10-26-h-xrev-4h-preregistration-lock.json").read_text(encoding="utf-8"))
    for rel, digest in lock["files"].items():
        data = (root / rel).read_bytes().replace(b"\r\n", b"\n")
        assert hashlib.sha256(data).hexdigest() == digest, f"{rel} changed after the H-XREV-4H freeze"
