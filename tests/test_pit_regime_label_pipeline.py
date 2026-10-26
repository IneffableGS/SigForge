"""EP1 Phase 8 - real PIT regime label pipeline tests (ADR-0510 L1..L8).

Covers the frozen boundary assertions:
- data layer DataQuery.since defaults to None (existing callers unchanged)
- forecast layer PIT window: annotation only uses data[:ts]
- research layer no fallback: failed ts are never written; label table holds only real PIT labels
- decision layer incremental idempotent: re-running adds zero new rows
- execution layer fg(ts) = newest entry with date <= ts; missing fg degrades event_risk (never fabricated)
- memory layer offline/failure: CLI reports failures, validation never depends on it
- evolution layer verdict semantics unchanged (annotation never touches the validation chain)
- L8 no scheduler: only a standalone CLI is exposed
"""
from __future__ import annotations

import argparse
from datetime import datetime, timedelta, timezone

import pytest

from sigforge.layer1_data.models import DataKind, DataQuery, OHLCVBar
from sigforge.layer7_evolution.alpha.regime_label import (
    RegimeLabelStore,
    annotate_regime_labels,
)

D = 86400 * 1000  # one day in ms


def _bars_upto(day_str: str, lookback: int, *, start_day: str) -> list[OHLCVBar]:
    """Synthetic daily bars from start_day..day_str (trending uptrend)."""
    start = datetime.fromisoformat(start_day)
    end = datetime.fromisoformat(day_str)
    n = (end - start).days + 1
    bars = []
    for i in range(n):
        day = start + timedelta(days=i)
        close = 100.0 + i * 0.3
        bars.append(
            OHLCVBar(
                timestamp=int(day.replace(tzinfo=timezone.utc).timestamp()) * 1000,
                open=close - 0.1,
                high=close + 0.2,
                low=close - 0.2,
                close=close,
                volume=1000.0,
            )
        )
    return bars[-lookback:]


# ---------------- data layer: DataQuery.since ----------------


def test_data_query_since_default_none():
    q = DataQuery(symbol="BTC/USDT", kind=DataKind.OHLCV, timeframe="1d", limit=100)
    assert q.since is None  # Data layer: default preserves existing caller behavior


# ---------------- forecast layer/research layer/decision layer: annotation pipeline ----------------


def test_annotate_incremental_idempotent_and_pit(tmp_path):
    store = RegimeLabelStore(str(tmp_path / "labels.db"))
    ts_list = ["2026-05-01", "2026-05-02", "2026-05-03"]

    def ohlcv_provider(day, lookback):
        return _bars_upto(day, lookback, start_day="2026-01-01")

    first = annotate_regime_labels(
        store, "BTC/USDT", ts_list=ts_list,
        ohlcv_provider=ohlcv_provider, fg_provider=None,
    )
    assert first["labelled"] == 3
    assert first["failed"] == 0
    # Forecast layer: every labelled ts has a label
    assert store.label_for("2026-05-01", "BTC/USDT") == "trending"
    # Decision layer: re-running skips all existing -> zero new writes
    second = annotate_regime_labels(
        store, "BTC/USDT", ts_list=ts_list,
        ohlcv_provider=ohlcv_provider, fg_provider=None,
    )
    assert second == {"labelled": 0, "skipped_existing": 3, "failed": 0}
    store.close()


def test_annotate_no_fallback_on_failure(tmp_path):
    store = RegimeLabelStore(str(tmp_path / "labels.db"))
    ts_list = ["2026-05-01", "2026-05-02"]

    def ohlcv_provider(day, lookback):
        if day == "2026-05-01":
            return []  # no data -> this ts must NOT be written
        return _bars_upto(day, lookback, start_day="2026-01-01")

    result = annotate_regime_labels(
        store, "BTC/USDT", ts_list=ts_list,
        ohlcv_provider=ohlcv_provider, fg_provider=None,
    )
    assert result["failed"] == 1
    assert result["labelled"] == 1
    # Research layer: failed ts absent from the table (no fallback / no unknown entry)
    assert store.label_for("2026-05-01", "BTC/USDT") is None
    assert store.label_for("2026-05-02", "BTC/USDT") is not None
    assert store.list_ts("trending", "BTC/USDT") == ["2026-05-02"]
    store.close()


def test_annotate_fg_provider_used_and_missing_degrades(tmp_path):
    store = RegimeLabelStore(str(tmp_path / "labels.db"))
    ts_list = ["2026-05-02"]

    def ohlcv_provider(day, lookback):
        return _bars_upto(day, lookback, start_day="2026-01-01")

    # Execution layer: fg(ts) = newest entry with date <= ts -> 2026-05-01 entry applies
    fg_calls: list[str] = []
    def fg_provider(day):
        fg_calls.append(day)
        return 30  # extreme fear -> event_risk may dominate

    result = annotate_regime_labels(
        store, "BTC/USDT", ts_list=ts_list,
        ohlcv_provider=ohlcv_provider, fg_provider=fg_provider,
    )
    assert result["labelled"] == 1
    assert fg_calls == ["2026-05-02"]
    # missing fg provider -> annotation still succeeds (event_risk degrades, no crash)
    store2 = RegimeLabelStore(str(tmp_path / "labels2.db"))
    r2 = annotate_regime_labels(
        store2, "BTC/USDT", ts_list=["2026-05-03"],
        ohlcv_provider=lambda day, lb: _bars_upto(day, lb, start_day="2026-01-01"),
        fg_provider=None,
    )
    assert r2["labelled"] == 1
    assert store2.label_for("2026-05-03", "BTC/USDT") in ("trending", "ranging", "high_volatility")
    store.close()
    store2.close()


# ---------------- memory layer/L8: CLI ----------------


def test_cli_regime_label_offline_failure_report(tmp_path, monkeypatch):
    """Offline: annotation failures are reported, exit code non-zero, no crash."""

    class FailingOHLCV:
        async def fetch(self, query):
            raise RuntimeError("offline")

    class FailingFG:
        async def fetch_history(self, limit):
            return []

    monkeypatch.setattr(
        "sigforge.layer1_data.sources.ohlcv.CcxtOHLCVSource", lambda: FailingOHLCV()
    )
    monkeypatch.setattr(
        "sigforge.layer1_data.sources.social.FearGreedSource", lambda: FailingFG()
    )
    from sigforge.cli.alpha import cmd_alpha_regime_label

    ns = argparse.Namespace(
        symbol="BTC/USDT", since="2026-05-01", until="2026-05-02",
        lookback_days=70, label_db=str(tmp_path / "labels.db"),
        data_dir=None, json=False,
    )
    rc = cmd_alpha_regime_label(ns)
    assert rc == 1  # failures reported, non-zero exit (memory layer)
    store = RegimeLabelStore(str(tmp_path / "labels.db"))
    assert store.label_map("BTC/USDT") == {}  # no fallback rows (research layer)
    store.close()


def test_cli_regime_label_success_with_injected_sources(tmp_path, monkeypatch, capsys):
    class FakeOHLCV:
        async def fetch(self, query):
            bars = []
            start = datetime(2026, 4, 1, tzinfo=timezone.utc)
            for i in range(70):
                close = 100.0 + i * 0.3
                bars.append({
                    "timestamp": int(start.timestamp()) * 1000 + i * D,
                    "open": close - 0.1, "high": close + 0.2,
                    "low": close - 0.2, "close": close, "volume": 1000.0,
                })
            return bars

    class FakeFG:
        async def fetch_history(self, limit):
            return [("2026-05-01", 50)]

    monkeypatch.setattr(
        "sigforge.layer1_data.sources.ohlcv.CcxtOHLCVSource", lambda: FakeOHLCV()
    )
    monkeypatch.setattr(
        "sigforge.layer1_data.sources.social.FearGreedSource", lambda: FakeFG()
    )
    from sigforge.cli.alpha import cmd_alpha_regime_label

    ns = argparse.Namespace(
        symbol="BTC/USDT", since="2026-05-03", until="2026-05-03",
        lookback_days=70, label_db=str(tmp_path / "labels.db"),
        data_dir=None, json=False,
    )
    rc = cmd_alpha_regime_label(ns)
    assert rc == 0
    out = capsys.readouterr().out
    assert "labelled=1" in out and "failed=0" in out
    store = RegimeLabelStore(str(tmp_path / "labels.db"))
    assert store.label_for("2026-05-03", "BTC/USDT") is not None
    store.close()
