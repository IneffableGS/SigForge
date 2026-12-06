"""Tests for ExploratoryResultEnvelope, 10D RunLineage, and Batch 1 metric fixes."""

from __future__ import annotations

import math
from datetime import datetime, timezone

import numpy as np
import pytest

from sigforge.application.cost_semantics import (
    COST_STATUS_ASSUMED,
    COST_STATUS_CALIBRATED,
    COST_STATUS_HYPOTHETICAL,
    COST_STATUS_NOT_MODELED,
)
from sigforge.application.exploratory_result_adapter import (
    LINEAGE_SLOTS,
    ExploratoryResultEnvelope,
    ResearchCredibility,
    RunLineage,
    ValidationProtocolSummary,
    adapt_exploratory_result,
)
from sigforge.contracts.risk_metrics import MetricsSemantics, max_drawdown, sharpe, sortino
from sigforge.indicators import MINUTE_MS, OHLCVSeries
from sigforge.layer2_factor.schema import PortfolioBacktestPeriod, PortfolioBacktestResult
from sigforge.layer7_evolution.research import deep_sequence_job as dsj
from sigforge.layer7_evolution.research.intraday_backtest import (
    AccountRiskConfig,
    EngineStepOrders,
    InstrumentSpec,
    IntradayStrategy,
    PendingOrder,
    StrategyContext,
    run_backtest,
)


class _MultiDayStrategy(IntradayStrategy):
    strategy_id = "multi_day_smoke"

    def on_bar(self, ctx: StrategyContext) -> EngineStepOrders | None:
        if ctx.open_position is None and not ctx.pending_orders and ctx.bar_index in (1, 10, 20):
            return EngineStepOrders(
                submit_orders=[
                    PendingOrder(
                        order_id=f"ord_{ctx.bar_index}",
                        side="long",
                        trigger_price=ctx.close,
                        stop_loss=ctx.close * 0.90,
                        order_type="market",
                        tp1_price=ctx.close * 1.05,
                        tp2_price=ctx.close * 1.10,
                    )
                ]
            )
        if ctx.open_position is not None and ctx.bar_index - ctx.open_position.entry_bar >= 2:
            return EngineStepOrders(close_position_reason="time_exit")
        return None


def _make_daily_span_series(*, n_bars: int = 30) -> OHLCVSeries:
    # 6-hour bars across multiple UTC days so daily_rows has >= 3 days
    tf_min = 360
    start_ts = 1_704_067_200_000  # 2024-01-01 00:00 UTC
    ts = start_ts + np.arange(n_bars, dtype=np.int64) * tf_min * MINUTE_MS
    base = 100.0 + np.cumsum(np.array([0.8, -0.4, 1.1, -0.9, 0.6] * (n_bars // 5)))
    opens = base
    closes = base + np.array([0.5, -0.3, 0.7, -0.6, 0.4] * (n_bars // 5))
    highs = np.maximum(opens, closes) + 0.5
    lows = np.minimum(opens, closes) - 0.5
    vols = np.full(n_bars, 1000.0, dtype=np.float64)
    return OHLCVSeries(
        ts=ts,
        open=opens.astype(np.float64),
        high=highs.astype(np.float64),
        low=lows.astype(np.float64),
        close=closes.astype(np.float64),
        volume=vols,
        timeframe_minutes=tf_min,
    )


def test_intraday_backtest_fixes_24x7_annualization_sortino_and_semantics() -> None:
    series = _make_daily_span_series(n_bars=30)
    risk = AccountRiskConfig(initial_equity=10_000.0, risk_per_trade=200.0, max_daily_loss=2_000.0)

    crypto_inst = InstrumentSpec(symbol="BTCUSDT", tick_size=0.1, point_value=1.0, commission_bps=4.0)
    crypto_rep = run_backtest(series, _MultiDayStrategy(), instrument=crypto_inst, risk_config=risk)
    assert crypto_rep.summary["annualization_days"] == 365.0
    assert crypto_rep.summary["metrics_semantics"]["annualization_basis"] == "calendar_365"
    assert crypto_rep.summary["metrics_semantics"]["ddof"] == 1
    assert "daily_sortino" in crypto_rep.summary
    assert "cagr" in crypto_rep.summary

    session_inst = InstrumentSpec(
        symbol="NQ",
        tick_size=0.25,
        point_value=20.0,
        qty_step=1.0,
        min_qty=1.0,
        session_open_utc_minutes=14 * 60 + 30,
        session_close_utc_minutes=21 * 60,
    )
    session_rep = run_backtest(series, _MultiDayStrategy(), instrument=session_inst, risk_config=risk)
    assert session_rep.summary["annualization_days"] == 252.0
    assert session_rep.summary["metrics_semantics"]["annualization_basis"] == "trading_days_252"


def test_deep_sequence_job_uses_ddof1_compounded_mdd_and_semantics(tmp_path) -> None:
    n = 400
    tf = 60
    start_ts = 1_727_740_800_000  # 2024-10-01 00:00 UTC
    ts = start_ts + np.arange(n, dtype=np.int64) * tf * MINUTE_MS
    rng = np.random.default_rng(11)
    closes = np.empty(n, dtype=np.float64)
    px = 100.0
    for i in range(n):
        px = max(1.0, px * (1.0 + 0.004 * math.sin(i / 6.0) + float(rng.normal(0.0, 0.004))))
        closes[i] = px
    series = OHLCVSeries(
        ts=ts,
        open=closes * 0.999,
        high=closes * 1.004,
        low=closes * 0.996,
        close=closes,
        volume=np.full(n, 2000.0, dtype=np.float64),
        timeframe_minutes=tf,
    )
    spec = {
        "engine": dsj.ENGINE,
        "protocol": dsj.PROTOCOL,
        "symbol": "ETHUSDT",
        "timeframe_minutes": tf,
        "bar_source": "1h",
        "start": "2024-10-01",
        "end": "2024-10-17",
        "architecture": "gru",
        "seq_len": 16,
        "horizon_bars": 3,
        "hidden_dim": 32,
        "num_layers": 1,
        "n_folds": 3,
        "epochs": 8,
        "dropout": 0.1,
        "lr": 0.001,
        "seed": 7,
        "cost_bps_per_side": 4.0,
    }
    res, recs, _ = dsj.run_spec(
        tmp_path,
        "DS-20261206-01",
        "Batch 1 ds check",
        spec,
        "a" * 64,
        now=datetime(2026, 12, 6, tzinfo=timezone.utc),
        series_override=series,
    )
    assert len(recs) == 1
    summ = res["summary"]
    assert summ["metrics_semantics"]["return_compounding"] == "compounded"
    assert summ["metrics_semantics"]["ddof"] == 1
    assert summ["metrics_semantics"]["mdd_basis"] == "compounded_period_returns"
    assert "sortino_annualized" in summ
    assert "cagr" in summ
    assert "additive_return_pct" in summ

    env = adapt_exploratory_result(res)
    assert env.engine_id == "deep_sequence_torch/1"
    assert env.metrics_semantics.ddof == 1
    assert env.cost_binding.by_component()["fee"].status == COST_STATUS_ASSUMED
    assert env.cost_binding.by_component()["funding"].status == COST_STATUS_NOT_MODELED


def test_adapt_weekly_and_model_experiment_results(tmp_path) -> None:
    store_file = tmp_path / "perp_daily.db"
    store_file.write_bytes(b"sqlite-placeholder")
    artifact_file = tmp_path / "result.json"
    artifact_file.write_text("{}", encoding="utf-8")

    weekly_res = {
        "record_id": "SP-20261206-01",
        "kind": "strategy_spec",
        "name": "weekly trend test",
        "spec": {
            "engine": "weekly_backtest/1",
            "universe": "index20",
            "start": "2024-01-01",
            "end": "2024-02-05",
            "cost_bps_per_side": 8.5,
        },
        "spec_sha256": "b" * 64,
        "evaluated_at": "2026-12-06T00:00:00+00:00",
        "stat_kind": "EXPLORATORY",
        "summary": {
            "weeks": 4,
            "mean_weekly": 0.01,
            "std_weekly": 0.02,
            "sharpe_annualized": sharpe([0.02, -0.01, 0.03, 0.0], periods_per_year=52),
            "total_return": 0.0398,
            "max_drawdown": max_drawdown([0.02, -0.01, 0.03, 0.0]),
            "p_positive": 0.1,
            "mean_turnover": 0.4,
        },
        "weeks": [
            {"day": "2024-01-01", "net": 0.02},
            {"day": "2024-01-08", "net": -0.01},
            {"day": "2024-01-15", "net": 0.03},
            {"day": "2024-01-22", "net": 0.00},
        ],
    }
    env1 = adapt_exploratory_result(
        weekly_res,
        store_paths={"perp_daily": store_file},
        artifact_paths={"result": artifact_file},
        universe_fingerprint="c" * 64,
    )
    weekly_res_later = {**weekly_res, "evaluated_at": "2026-12-07T00:00:00+00:00"}
    env2 = adapt_exploratory_result(
        weekly_res_later,
        store_paths={"perp_daily": store_file},
        artifact_paths={"result": artifact_file},
        universe_fingerprint="c" * 64,
    )

    assert env1.stat_kind == "EXPLORATORY"
    assert env1.authorizes_orders is False
    assert env1.raw_result == weekly_res
    assert env1.lineage.semantic_output_hash == env2.lineage.semantic_output_hash
    assert set(env1.lineage.to_dict()["completeness"]) == set(LINEAGE_SLOTS)
    assert env1.lineage.store_file_hashes is not None
    assert env1.lineage.artifact_byte_hashes is not None
    assert env1.standardized_metrics["sortino_annualized"] == pytest.approx(
        sortino([0.02, -0.01, 0.03, 0.0], periods_per_year=52)
    )
    assert env1.cost_binding.by_component()["fee"].status == COST_STATUS_CALIBRATED
    assert env1.credibility.reproducibility == "VERIFIED"

    model_res = {
        "record_id": "MX-20261206-01",
        "kind": "model_experiment",
        "spec": {
            "protocol": "ml_factor_wf/1",
            "universe": "u100",
            "walk_forward": {"oos_start": "2024-01-01", "oos_end": "2024-02-05"},
            "book": {"cost_bps_per_side": 8.5},
        },
        "spec_sha256": "d" * 64,
        "summary": {"weeks": 2, "sharpe_annualized": 1.2},
        "weeks": [{"day": "2024-01-01", "net": 0.01}, {"day": "2024-01-08", "net": 0.02}],
    }
    env_mx = adapt_exploratory_result(model_res)
    assert env_mx.engine_id == "model_experiment/1"
    assert env_mx.validation_protocol.purge_gap == 7


def test_adapt_intraday_legacy_and_phase2_manifest_and_factor_portfolio() -> None:
    legacy_intraday = {
        "record_id": "IS-20261110-01",
        "kind": "intraday_spec",
        "symbol": "BTCUSDT",
        "spec": {
            "engine": "intraday_backtest/1",
            "symbol": "BTCUSDT",
            "start": "2026-01-01",
            "end": "2026-02-01",
            "instrument": {"commission_bps": 0.0, "slippage_bps": 0.0, "funding_bps_per_8h": 0.0},
        },
        "spec_sha256": "e" * 64,
        "summary": {
            "initial_equity": 10_000.0,
            "ending_equity": 10_100.0,
            "total_return_pct": 1.0,
            "max_drawdown_pct": 2.0,
            "daily_sharpe": 0.8,
            "trading_days": 10,
            "trades": 5,
        },
        "daily_pnl": [{"net_pnl": 50.0}, {"net_pnl": -20.0}, {"net_pnl": 70.0}],
    }
    env_legacy = adapt_exploratory_result(legacy_intraday)
    # Legacy summary without metrics_semantics preserves legacy metadata faithfully
    assert env_legacy.metrics_semantics.annualization_basis == "trading_days_252"
    assert env_legacy.cost_binding.by_component()["fee"].status == COST_STATUS_NOT_MODELED
    assert env_legacy.cost_binding.by_component()["fee"].value_bps is None

    phase2_intraday = {
        **legacy_intraday,
        "config_snapshot": {
            "research_clock": "phase2_single_contract",
            "bar_source": "1m",
            "input_manifest": {
                "fingerprint_algorithm": "OHLCV_CANONICAL_V1",
                "research_series_sha256": "f" * 64,
                "origin": {"store_sha256": "1" * 64, "bar_source": "1m"},
            },
        },
    }
    env_p2 = adapt_exploratory_result(phase2_intraday)
    assert env_p2.lineage.logical_dataset_hash == "f" * 64
    assert env_p2.lineage.store_file_hashes == {"bar_store": "1" * 64}
    assert env_p2.credibility.data_integrity == "VERIFIED"

    factor_model = PortfolioBacktestResult(
        profile="crypto_default",
        horizon="24h",
        window_days=30,
        top_k=5,
        turnover_cost_bps=5.0,
        periods=2,
        total_return=0.0302,
        mean_period_return=0.015,
        sharpe=4.5,
        periods_per_year=365.0,
        max_drawdown=0.01,
        mean_turnover=0.5,
        equity_curve=[{"ts": "2026-01-01T00:00:00Z", "equity": 1.01}, {"ts": "2026-01-02T00:00:00Z", "equity": 1.0302}],
        period_details=[
            PortfolioBacktestPeriod(ts="2026-01-01T00:00:00Z", holdings=["BTCUSDT"], gross_return=0.011, net_return=0.01, turnover=0.5, equity=1.01),
            PortfolioBacktestPeriod(ts="2026-01-02T00:00:00Z", holdings=["ETHUSDT"], gross_return=0.021, net_return=0.02, turnover=0.5, equity=1.0302),
        ],
    )
    env_fac = adapt_exploratory_result(factor_model)
    assert env_fac.engine_id == "factor_portfolio_backtest/1"
    assert env_fac.cost_binding.by_component()["fee"].status == COST_STATUS_HYPOTHETICAL
    assert env_fac.standardized_metrics["cagr"] is not None


def test_fail_closed_invariants() -> None:
    with pytest.raises(ValueError, match="UNSUPPORTED_EXPLORATORY_RESULT"):
        adapt_exploratory_result({"kind": "unknown_kind"})

    with pytest.raises(ValueError, match="stat_kind"):
        ExploratoryResultEnvelope(
            engine_id="weekly_backtest/1",
            record_id=None,
            time_window={},
            universe=None,
            metrics_semantics=MetricsSemantics("compounded", "weekly_52", 52.0, 1),
            standardized_metrics={},
            cost_binding=adapt_exploratory_result(
                {"kind": "strategy_spec", "spec": {"engine": "weekly_backtest/1"}, "summary": {}}
            ).cost_binding,
            lineage=RunLineage(semantic_output_hash="x"),
            validation_protocol=ValidationProtocolSummary("p", None, "NONE", False, False, False),
            credibility=ResearchCredibility("PARTIAL", "PARTIAL", "PARTIAL", "PARTIAL"),
            raw_result={},
            stat_kind="CONFIRMATORY",
        )

    with pytest.raises(ValueError, match="authorizes_orders"):
        ExploratoryResultEnvelope(
            engine_id="weekly_backtest/1",
            record_id=None,
            time_window={},
            universe=None,
            metrics_semantics=MetricsSemantics("compounded", "weekly_52", 52.0, 1),
            standardized_metrics={},
            cost_binding=adapt_exploratory_result(
                {"kind": "strategy_spec", "spec": {"engine": "weekly_backtest/1"}, "summary": {}}
            ).cost_binding,
            lineage=RunLineage(semantic_output_hash="x"),
            validation_protocol=ValidationProtocolSummary("p", None, "NONE", False, False, False),
            credibility=ResearchCredibility("PARTIAL", "PARTIAL", "PARTIAL", "PARTIAL"),
            raw_result={},
            authorizes_orders=True,
        )
