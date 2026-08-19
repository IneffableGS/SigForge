from sigforge.core.config.settings import load_sigforge_settings
from sigforge.layer7_evolution.ledger import EvaluationLedger
import pytest


def test_alpha_settings_defaults(tmp_path):
    cfg = tmp_path / "sigforge.yaml"
    cfg.write_text("alpha:\n  enabled: true\n  decay_metric: ic\n", encoding="utf-8")
    s = load_sigforge_settings(config_dir=tmp_path)
    assert s.alpha.enabled is True
    assert s.alpha.min_edge_bps == 22
    assert s.alpha.decay_metric == "ic"


def test_ledger_append_alpha_kind(tmp_path):
    ledger = EvaluationLedger(tmp_path / "eval.db")
    row_id = ledger.append(
        trace_id="t1",
        symbol="BTC/USDT",
        kind="live_alpha",
        payload={"alpha_bps": 12.5, "benchmark_bps": 0.0},
        regime="trending",
    )
    assert row_id >= 1
    rows = ledger.by_trace("t1")
    assert rows[0]["kind"] == "live_alpha"


def test_alpha_gate_blocks_low_edge():
    from sigforge.core.config.settings import AlphaSettings
    from sigforge.layer7_evolution.alpha.gate import AlphaGate

    gate = AlphaGate(AlphaSettings(min_edge_bps=8))
    r = gate.allow(expected_edge_bps=3.0, regime="ranging", symbol="BTC/USDT")
    assert r.allowed is False
    assert "min_edge" in r.reason


def test_alpha_gate_disabled_passes():
    from sigforge.core.config.settings import AlphaSettings
    from sigforge.layer7_evolution.alpha.gate import AlphaGate

    gate = AlphaGate(AlphaSettings(enabled=False))
    r = gate.allow(expected_edge_bps=1.0, regime="x", symbol="BTC/USDT")
    assert r.allowed is True


def test_alpha_gate_blocks_on_decay_hit_rate(tmp_path):
    from sigforge.core.config.settings import AlphaSettings
    from sigforge.layer7_evolution.alpha.decay import AlphaDecayMonitor
    from sigforge.layer7_evolution.alpha.gate import AlphaGate
    from sigforge.persistence.signal_store import SignalStore

    store = SignalStore(tmp_path / "signals.db")
    for i in range(12):
        sid = store.record(
            trace_id=f"t{i}",
            symbol="BTC/USDT",
            regime="ranging",
            bias="long",
            confidence=0.7,
            price_at_signal=100.0,
            agent_votes={},
        )
        store.mark_outcome(sid, price_after=99.0, return_pct=-0.01, correct=False)

    monitor = AlphaDecayMonitor(store, window_days=30, min_samples=10, metric="hit_rate")
    gate = AlphaGate(
        AlphaSettings(min_edge_bps=1, decay_halt_threshold=-0.05),
        decay_monitor=monitor,
    )
    r = gate.allow(expected_edge_bps=20.0, regime="ranging", symbol="BTC/USDT")
    assert r.allowed is False
    assert "decay" in r.reason


def test_information_coefficient_negative(tmp_path):
    from sigforge.layer7_evolution.alpha.decay import information_coefficient
    from sigforge.persistence.signal_store import SignalStore

    store = SignalStore(tmp_path / "signals.db")
    for i in range(10):
        bias = "long" if i % 2 == 0 else "short"
        ret = -0.02 if i % 2 == 0 else 0.02
        sid = store.record(
            trace_id=f"ic{i}",
            symbol="BTC/USDT",
            regime="ranging",
            bias=bias,
            confidence=0.7,
            price_at_signal=100.0,
            agent_votes={},
        )
        store.mark_outcome(sid, price_after=99.0, return_pct=ret, correct=False)

    signals = store.evaluated_in_window(
        symbol="BTC/USDT",
        since_iso="2000-01-01T00:00:00+00:00",
    )
    ic = information_coefficient(signals)
    assert ic is not None
    assert ic < -0.5


def test_build_execution_gap_report(tmp_path):
    from sigforge.layer7_evolution.alpha.execution_gap import build_execution_gap_report

    ledger = EvaluationLedger(tmp_path / "eval.db")
    ledger.append(
        trace_id="t1",
        symbol="BTC/USDT",
        kind="execution_gap",
        payload={"gap_bps": 12.0, "fill_price": 100.0, "expected_price": 99.88},
        regime="trending",
    )
    ledger.append(
        trace_id="t2",
        symbol="BTC/USDT",
        kind="execution_gap",
        payload={"gap_bps": -8.0, "fill_price": 100.0, "expected_price": 100.08},
        regime="trending",
    )
    report = build_execution_gap_report(ledger)
    assert report.count == 2
    assert report.mean_gap_bps is not None
    assert report.p50_gap_bps == 8.0


def test_alpha_optimize_insufficient_samples(tmp_path):
    import asyncio
    from dataclasses import dataclass

    from sigforge.core.config.settings import EvolutionSettings, SigForgeSettings
    from sigforge.layer7_evolution.alpha.optimizer_run import run_alpha_optimize

    @dataclass
    class _App:
        evaluation_ledger: EvaluationLedger
        settings: SigForgeSettings

    ledger = EvaluationLedger(tmp_path / "eval.db")
    settings = SigForgeSettings(evolution=EvolutionSettings(optimizer_min_trades=20))
    app = _App(evaluation_ledger=ledger, settings=settings)
    patch = asyncio.run(run_alpha_optimize(app, apply=False))  # type: ignore[arg-type]
    assert "不足" in patch.message


def test_live_outcomes_from_ledger_reads_regime_probability(tmp_path):
    from sigforge.layer7_evolution.alpha.optimizer_run import (
        _live_outcomes_from_ledger,
    )

    ledger = EvaluationLedger(tmp_path / "eval.db")
    ledger.append(
        trace_id="t1",
        symbol="BTC/USDT",
        kind="live_alpha",
        payload={
            "pnl_pct": 0.02,
            "success": True,
            "side": "long",
            "regime_probability": {"trending": 0.7, "ranging": 0.3},
        },
        regime="trending",
    )
    ledger.append(
        trace_id="t2",
        symbol="BTC/USDT",
        kind="live_alpha",
        payload={"pnl_pct": -0.01, "success": False, "side": "short"},
        regime="ranging",
    )
    outcomes = _live_outcomes_from_ledger(ledger.db_path, limit=10)
    assert outcomes[0][1].regime_probability == {"trending": 0.7, "ranging": 0.3}
    assert outcomes[1][1].regime_probability is None


def test_build_alpha_report_from_ledger(tmp_path):
    from sigforge.core.config.settings import AlphaSettings
    from sigforge.layer7_evolution.alpha.report import build_alpha_report

    ledger = EvaluationLedger(tmp_path / "eval.db")
    ledger.append(
        trace_id="t1",
        symbol="BTC/USDT",
        kind="live_alpha",
        payload={"alpha_bps": 10.0, "excess_alpha_bps": 5.0},
        regime="trending",
    )
    ledger.append(
        trace_id="t2",
        symbol="BTC/USDT",
        kind="signal_alpha",
        payload={"status": "rejected", "reason": "min_edge"},
        regime="",
    )
    report = build_alpha_report(
        ledger=ledger,
        alpha_settings=AlphaSettings(),
        benchmark_summary={"excess_alpha_bps": 5.0, "benchmark": "btc_buy_hold"},
    )
    assert report.layers["live_alpha"].count >= 1
    assert report.layers["signal_alpha"].rejected_count == 1
    assert report.benchmark is not None


@pytest.mark.asyncio
async def test_benchmark_summary_with_static_hub(tmp_path):
    from sigforge.core.config.settings import AlphaSettings
    from sigforge.layer7_evolution.alpha.benchmark import build_benchmark_summary
    from sigforge.layer1_data.hub import MarketDataHub
    from sigforge.layer1_data.sources.ohlcv import StaticOHLCVSource

    ledger = EvaluationLedger(tmp_path / "eval.db")
    ledger.append(
        trace_id="t1",
        symbol="BTC/USDT",
        kind="live_alpha",
        payload={"alpha_bps": 20.0},
        regime="trending",
    )

    bars = [
        {"timestamp": 1, "open": 100.0, "high": 101.0, "low": 99.0, "close": 100.0, "volume": 1.0},
        {"timestamp": 2, "open": 100.0, "high": 105.0, "low": 100.0, "close": 104.0, "volume": 1.0},
    ]
    hub = MarketDataHub()
    hub.register(StaticOHLCVSource(bars))
    summary = await build_benchmark_summary(ledger, AlphaSettings(), hub, window_bars=10)
    assert summary.live_count == 1
    assert summary.mean_live_alpha_bps == 20.0
    assert summary.benchmark_return_bps == pytest.approx(400.0, rel=0.01)
    assert summary.excess_alpha_bps == pytest.approx(-380.0, rel=0.01)
