"""EP1 Phase 7 - regime-sliced validation tests (ADR-0509 R1..R7).

Covers the frozen boundary assertions:
- R1 all = baseline: IC series identical with/without slicing (HR-1)
- R2 regime slicing keeps only matching point-in-time labels
- R3 point-in-time contract: labels never use future data
- R4 declared_regime vs measured_regime both preserved; sample_n < 200 ->
  insufficient_evidence -> backlog, no terminal verdict (HR-2)
- R5 no labelled ts for the regime -> no_ic_points (data-insufficient)
- R6 judgment_min_samples = 200 unchanged
- R7 scorecard/gate/verdict semantics unchanged (Approval Record)
"""
from __future__ import annotations

import random
import sqlite3
from datetime import datetime, timedelta, timezone

import pytest

from sigforge.layer1_data.models import OHLCVBar
from sigforge.layer2_factor.store import FactorPanelStore
from sigforge.layer7_evolution.alpha.hypothesis_registry import (
    AlphaHypothesis,
    HypothesisRegistry,
)
from sigforge.layer7_evolution.alpha.lifecycle import LifecycleLedger
from sigforge.layer7_evolution.alpha.measure import factor_ic_series_with_returns
from sigforge.layer7_evolution.alpha.regime_label import (
    RegimeLabelStore,
    label_regime_from_bars,
)
from sigforge.layer7_evolution.alpha.validation_runner import (
    can_auto_validate,
    run_validation,
)
from sigforge.layer7_evolution.ledger import EvaluationLedger

SEED = 42
EXCHANGE = "binance"
HORIZON = "4h"
WINDOW_DAYS = 60


# ---------------- fixtures ----------------


def _make_ts(t: int) -> str:
    base = datetime(2026, 1, 1, tzinfo=timezone.utc) + timedelta(hours=t)
    return base.isoformat()


@pytest.fixture(scope="module")
def panel(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("p7_panel")
    store = FactorPanelStore(str(tmp / "panel.db"))
    rng = random.Random(SEED)
    symbols = [f"SYM{i}/USDT" for i in range(8)]
    for t in range(WINDOW_DAYS * 6):
        ts = _make_ts(t)
        panel: dict[str, dict[str, float]] = {}
        fwd: dict[str, float] = {}
        for i, sym in enumerate(symbols):
            factor_val = float(i + t * 0.1)
            panel[sym] = {"return_7d": factor_val}
            noise = rng.uniform(-0.3, 0.3) * (0.25 + abs(factor_val) * 0.05)
            fwd[sym] = factor_val * 0.01 + noise
        for sym, fac in panel.items():
            store.upsert_factors(ts=ts, exchange=EXCHANGE, symbol=sym, factors=fac, tier="fast")
        for sym, ret in fwd.items():
            store.upsert_forward_returns(ts=ts, exchange=EXCHANGE, symbol=sym, returns={HORIZON: ret})
    return store


def _h(hypothesis_id: str, source: str, *, regime: str = "all") -> AlphaHypothesis:
    return AlphaHypothesis(
        hypothesis_id=hypothesis_id,
        name=source,
        source=source,
        expected_direction="long",
        effective_regime=regime,  # type: ignore[arg-type]
        falsifiable_ic_range=(-0.02, 0.02),
        invalidation_condition="IC inside range for 200+ samples OOS",
    )


def _registry(*hypotheses: AlphaHypothesis, tmp_path) -> HypothesisRegistry:
    ledger = LifecycleLedger(str(tmp_path / "lifecycle.db"))
    return HypothesisRegistry(hypotheses=list(hypotheses), ledger=ledger)


# ---------------- R1/R2: factor slicing ----------------


def test_all_baseline_parity_no_slicing_diff(panel):
    baseline = factor_ic_series_with_returns(
        panel, exchange=EXCHANGE, factor_id="return_7d",
        horizon=HORIZON, window_days=WINDOW_DAYS,
    )
    sliced = factor_ic_series_with_returns(
        panel, exchange=EXCHANGE, factor_id="return_7d",
        horizon=HORIZON, window_days=WINDOW_DAYS,
        regime="all", label_provider=lambda ts: "trending",
    )
    assert sliced[0] == baseline[0]  # R1: all never filters
    assert sliced[1] == baseline[1]


def test_regime_slicing_keeps_only_matching_ts(panel):
    # matching days must be inside list_timestamps' recent window
    recent = panel.list_timestamps(exchange=EXCHANGE, limit=60)
    matching = {str(t)[:10] for t in recent[:3]}

    def provider(ts: str) -> str | None:
        day = str(ts)[:10]
        return "trending" if day in matching else "ranging"

    points, _returns = factor_ic_series_with_returns(
        panel, exchange=EXCHANGE, factor_id="return_7d",
        horizon=HORIZON, window_days=WINDOW_DAYS,
        regime="trending", label_provider=provider,
    )
    assert points, "expected at least some matching ts"
    assert all(str(p.ts)[:10] in matching for p in points)  # R2
    full, _ = factor_ic_series_with_returns(
        panel, exchange=EXCHANGE, factor_id="return_7d",
        horizon=HORIZON, window_days=WINDOW_DAYS,
    )
    assert len(points) <= len(full)


def test_regime_no_labelled_ts_no_ic_points(tmp_path, panel):
    registry = _registry(
        _h("H1", "return_7d", regime="event_risk"), tmp_path=tmp_path,
    )
    evaluation = EvaluationLedger(str(tmp_path / "eval.db"))
    run = run_validation(
        registry, evaluation, hypothesis_id="H1",
        source_spec=__import__(
            "sigforge.layer7_evolution.alpha.spec", fromlist=["SourceSpec"]
        ).SourceSpec.for_factor("return_7d"),
        factor_store=panel, exchange=EXCHANGE,
        regime="event_risk", label_provider=lambda ts: None,
    )
    assert run.measured == 0
    assert run.skipped_reason == "no_ic_points"  # R5: data-insufficient, not unsupported


# ---------------- R4: declared vs measured + sample threshold ----------------


def test_measured_regime_in_evidence_and_sample_threshold(tmp_path, panel):
    registry = _registry(
        _h("H1", "return_7d", regime="trending"), tmp_path=tmp_path,
    )
    evaluation = EvaluationLedger(str(tmp_path / "eval.db"))
    # only 3 labelled ts (inside the recent window) -> sample_n < 200
    recent = panel.list_timestamps(exchange=EXCHANGE, limit=60)
    matching = {str(t)[:10] for t in recent[:3]}

    def provider(ts: str) -> str | None:
        return "trending" if str(ts)[:10] in matching else None

    run = run_validation(
        registry, evaluation, hypothesis_id="H1",
        source_spec=__import__(
            "sigforge.layer7_evolution.alpha.spec", fromlist=["SourceSpec"]
        ).SourceSpec.for_factor("return_7d"),
        factor_store=panel, exchange=EXCHANGE,
        regime="trending", label_provider=provider,
    )
    assert run.sample_n < 200  # R6/R4: sliced samples are sparse
    assert run.gate_status == "backlog"  # insufficient_evidence, not killed
    assert registry.get("H1").status == "validating"  # no terminal verdict (HR-2)
    rows = evaluation.by_kind("alpha_validation")
    assert len(rows) == 1
    payload = rows[0]["payload"]
    assert payload["declared_regime"] == "trending"
    assert payload["measured_regime"] == "trending"
    # both preserved side by side (guardrail 4 / HR-2)


def test_declared_vs_measured_both_preserved_all(tmp_path, panel):
    registry = _registry(_h("H1", "return_7d"), tmp_path=tmp_path)
    evaluation = EvaluationLedger(str(tmp_path / "eval.db"))
    run = run_validation(
        registry, evaluation, hypothesis_id="H1",
        source_spec=__import__(
            "sigforge.layer7_evolution.alpha.spec", fromlist=["SourceSpec"]
        ).SourceSpec.for_factor("return_7d"),
        factor_store=panel, exchange=EXCHANGE,
        regime="all",
    )
    assert run.measured > 0
    payload = evaluation.by_kind("alpha_validation")[0]["payload"]
    assert payload["declared_regime"] == "all"
    assert payload["measured_regime"] == "all"


# ---------------- R7: guardrail + verdict semantics ----------------


def test_guardrail_no_longer_skips_regime(tmp_path):
    ok, reason = can_auto_validate(
        effective_regime="trending", current_status="backlog",
    )
    assert ok is True and reason == ""  # AD-8: regime enters auto-validation


def test_terminal_still_not_revalidated(tmp_path):
    ok, reason = can_auto_validate(
        effective_regime="all", current_status="passed",
    )
    assert ok is False and reason == "already_terminal"


# ---------------- R3: point-in-time label contract ----------------


def test_label_regime_from_bars_trending():
    bars = []
    base = datetime(2026, 1, 1, tzinfo=timezone.utc)
    for i in range(80):
        close = 100.0 + i * 0.3  # steady uptrend -> MA20 > MA50 gap
        bars.append(
            OHLCVBar(
                timestamp=int(base.timestamp()) + i * 3600,
                open=close - 0.1,
                high=close + 0.2,
                low=close - 0.2,
                close=close,
                volume=1000.0,
            )
        )
    label = label_regime_from_bars(bars)
    assert label == "trending"


def test_label_regime_from_bars_ranging():
    bars = []
    base = datetime(2026, 1, 1, tzinfo=timezone.utc)
    for i in range(80):
        close = 100.0 + (1.0 if i % 2 == 0 else -1.0) * 0.1  # flat chop
        bars.append(
            OHLCVBar(
                timestamp=int(base.timestamp()) + i * 3600,
                open=close,
                high=close + 0.1,
                low=close - 0.1,
                close=close,
                volume=1000.0,
            )
        )
    label = label_regime_from_bars(bars)
    assert label in ("ranging", "high_volatility")  # no trend -> ranging-ish


def test_detect_training_regime_not_used_by_label_module():
    import inspect
    from sigforge.layer7_evolution.alpha import regime_label as rl
    src = inspect.getsource(rl)
    # HR-3: training annotation is never imported or called by the label module
    # (docstring mention is documentation, not usage)
    assert "detect_training_regime(" not in src
    assert "import detect_training_regime" not in src
