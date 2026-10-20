"""Gate 1 / R2 + R4: hourly research cycle + certified strategy version tests."""

from __future__ import annotations

import ast
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path

from sigforge.application.certification_provenance import (
    _recompute_decision_fingerprint,
)
from sigforge.application.decision_store import DecisionStore
from sigforge.application.hourly_research_cycle import (
    ACTION_NO_CERTIFIED_STRATEGY,
    ACTION_NO_DECISION,
    ACTION_OPEN,
    run_hourly_cycle,
)
from sigforge.application.strategy_authority import (
    STATUS_SUPERSEDED,
    bind_certified_strategy_version,
    requires_recertification,
    supersede,
)
from sigforge.application.strategy_engine.contract import (
    ExitPlan,
    MarketContext,
    RiskContext,
)
from sigforge.application.strategy_engine.strategy_intent_resolver import (
    EvidenceMeta,
    StrategyIntentResolver,
)
from sigforge.contracts.certification_decision import CertificationDecision
from sigforge.contracts.first_order_candidate import FirstOrderCandidate
from sigforge.layer1_data.models import OHLCVBar
from sigforge.layer7_evolution.alpha.strategy_candidate import CandidateStatus
from sigforge.layer7_evolution.research.rolling_window import INTERVAL_MS

FIRST_OPEN_MS = 1_700_000_000_000
WINDOW = 72

FP_EVIDENCE = "a" * 64
FP_DECISION = "b" * 64


def _bars(n: int = WINDOW + 4) -> list[OHLCVBar]:
    bars = []
    for i in range(n):
        close = 100.0 + i * 0.5  # deterministic uptrend
        bars.append(
            OHLCVBar(
                timestamp=FIRST_OPEN_MS + i * INTERVAL_MS,
                open=close - 0.2,
                high=close + 0.3,
                low=close - 0.4,
                close=close,
                volume=2.0,
            )
        )
    return bars


def _as_of(bars) -> int:
    return int(bars[-1].timestamp) + INTERVAL_MS


def _candidate(*, certified: bool = True, ci_low: float = 25.0) -> FirstOrderCandidate:
    return FirstOrderCandidate(
        symbol="BTCUSDT",
        horizon=6,
        direction="long",
        candidate_id="h1-rolling-30d-v1",
        strategy_id="h1-rolling-30d-v1",
        model_id="heuristic-v1",
        gross_edge_bps=40.0,
        tca_bps=17.0,
        net_edge_bps=23.0,
        ci_low_bps=ci_low,
        ci_high_bps=80.0,
        certified=certified,
        evidence_fingerprint=FP_EVIDENCE,
        certification_decision_ref=CERT_REF,
        certification_decision_fingerprint=FP_DECISION,
        liquidity_available=True,
        venue_feasible=True,
    )


def _decision(*, decision: str = "CERTIFIED", version: str = "v1") -> CertificationDecision:
    base = CertificationDecision(
        candidate_id=f"h1-rolling-30d-{version}",
        research_run_id="run-1",
        hypothesis_id=f"h1-rolling-30d-{version}",
        decision=decision,
        decision_reason="test fixture",
        criteria_results={
            "oos": "PASS",
            "robustness": "PASS",
            "replication": "PASS",
            "multiplicity": "PASS",
            "evidence_integrity": "PASS",
            "provenance_integrity": "PASS",
            "ci_low_ge_22bps": "PASS",
            "n_ge_50": "PASS",
            "net_gt_0": "PASS",
        },
        evidence_fingerprint=FP_EVIDENCE,
        certification_rules_version="cert-v1",
        decision_id="0" * 64,
        decision_fingerprint=FP_DECISION,
        decision_timestamp_utc=datetime(2026, 9, 16, tzinfo=timezone.utc),
    )
    # integrity: decision_id is content-addressed (as the canonical producer
    # ``research_certification.evaluate_certification`` derives it) and the
    # stored fingerprint must be recomputable from the fields.
    base = base.model_copy(update={"decision_id": base.computed_decision_id})
    return base.model_copy(
        update={"decision_fingerprint": _recompute_decision_fingerprint(base)}
    )


FP_DECISION = _decision().decision_fingerprint
CERT_REF = _decision().decision_id


def _seed(tmp_path: Path) -> DecisionStore:
    """Persist the fixture decision into a per-test canonical store."""
    store = DecisionStore([tmp_path])
    store.write(_decision(), tmp_path / "certification_decision.json")
    return store


def _market() -> MarketContext:
    return MarketContext(
        symbol="BTCUSDT",
        timestamp=datetime(2026, 9, 16, 6, tzinfo=timezone.utc),
        regime="trending",
        liquidity_usdt=Decimal("1000000"),
    )


def _risk() -> RiskContext:
    return RiskContext(
        equity_usdt=Decimal("1000"),
        allowed_leverage=1,
        max_leverage=3,
        max_position_usdt=Decimal("200"),
    )


def _exit_plan() -> ExitPlan:
    return ExitPlan(
        risk_budget_pct=Decimal("0.01"),
        stop_distance_pct=Decimal("0.02"),
        take_profit_pct=Decimal("0.05"),
    )


def _evidence() -> EvidenceMeta:
    return EvidenceMeta(
        evidence_id=FP_EVIDENCE,
        model_version="heuristic-v1",
        feature_version="1h-rolling-30d-v1",
        sample_count=120,
        confidence=Decimal("0.6"),
    )


def test_candidate_status_value_is_certified() -> None:
    assert CandidateStatus.CERTIFIED.value == "certified"


def test_no_certified_strategy_never_produces_decision_or_intent() -> None:
    bars = _bars()
    result = run_hourly_cycle(
        bars=bars,
        symbol="BTCUSDT",
        as_of_ms=_as_of(bars),
        source="market-data-hub",
        window_bars=WINDOW,
        market=_market(),
        risk=_risk(),
        exit_plan=_exit_plan(),
    )
    assert result.action == ACTION_NO_CERTIFIED_STRATEGY
    assert result.decision is None
    assert result.intent is None
    assert result.context is not None
    assert result.context.window.bar_count == WINDOW


def test_certified_version_produces_decision_and_intent(tmp_path) -> None:
    bars = _bars()
    store = _seed(tmp_path)
    version = bind_certified_strategy_version(
        candidate=_candidate(), certification_decision=_decision(), decision_store=store
    )
    assert version is not None
    result = run_hourly_cycle(
        bars=bars,
        symbol="BTCUSDT",
        as_of_ms=_as_of(bars),
        source="market-data-hub",
        certified_version=version,
        evidence=_evidence(),
        window_bars=WINDOW,
        market=_market(),
        risk=_risk(),
        exit_plan=_exit_plan(),
        decision_store=store,
    )
    assert result.action == ACTION_OPEN
    assert result.decision is not None
    assert result.intent is not None
    assert result.intent.symbol == "BTCUSDT"
    assert result.strategy_version_id == version.version_id
    assert result.context is not None
    assert len(result.context.feature_fingerprint) == 64
    # the hourly cycle produces objects only: it never drives Policy/OMS
    assert not hasattr(result, "order")


def test_unverifiable_binding_reference_fails_closed(tmp_path) -> None:
    """Format-valid refs without a canonical artifact must never bind."""
    empty_store = DecisionStore([tmp_path])
    assert (
        bind_certified_strategy_version(
            candidate=_candidate(),
            certification_decision=_decision(),
            decision_store=empty_store,
        )
        is None
    )


def test_cycle_agrees_with_sanctioned_resolver(tmp_path) -> None:
    bars = _bars()
    store = _seed(tmp_path)
    cand = _candidate()
    version = bind_certified_strategy_version(
        candidate=cand,
        certification_decision=_decision(),
        decision_store=store,
    )
    assert version is not None
    from tests.certauth_helpers import seed_registry

    registry = seed_registry(
        _decision(), path=tmp_path / "strategy_registry.json", strategy_version="heuristic-v1"
    )
    resolver_intent = StrategyIntentResolver().resolve(
        candidate=cand,
        market=_market(),
        equity_usdt=Decimal("1000"),
        exit_plan=_exit_plan(),
        evidence=_evidence(),
        decision_store=store,
        strategy_registry=registry,
    )
    cycle = run_hourly_cycle(
        bars=bars,
        symbol="BTCUSDT",
        as_of_ms=_as_of(bars),
        source="market-data-hub",
        certified_version=version,
        evidence=_evidence(),
        window_bars=WINDOW,
        market=_market(),
        risk=_risk(),
        exit_plan=_exit_plan(),
        decision_store=store,
    )
    assert (resolver_intent is not None) == (cycle.intent is not None)
    assert cycle.intent is not None and resolver_intent is not None
    assert cycle.intent.intent_type == resolver_intent.intent_type


def test_certified_version_without_evidence_fails_closed(tmp_path) -> None:
    """No certified evidence facts supplied -> no intent (never fabricated)."""
    bars = _bars()
    store = _seed(tmp_path)
    version = bind_certified_strategy_version(
        candidate=_candidate(),
        certification_decision=_decision(),
        decision_store=store,
    )
    assert version is not None
    result = run_hourly_cycle(
        bars=bars,
        symbol="BTCUSDT",
        as_of_ms=_as_of(bars),
        source="market-data-hub",
        certified_version=version,
        window_bars=WINDOW,
        market=_market(),
        risk=_risk(),
        exit_plan=_exit_plan(),
        decision_store=store,
    )
    assert result.intent is None
    assert result.action in {"REJECT", "NO_DECISION"}
    assert result.decision is not None
    assert "sample" in str(result.reason).lower() or "SAMPLE" in str(result.reason)


def test_uncertified_or_mismatched_bindings_are_refused(tmp_path) -> None:
    store = _seed(tmp_path)
    assert (
        bind_certified_strategy_version(
            candidate=_candidate(certified=False),
            certification_decision=_decision(),
            decision_store=store,
        )
        is None
    )
    assert (
        bind_certified_strategy_version(
            candidate=_candidate(),
            certification_decision=_decision(decision="NOT_CERTIFIED"),
            decision_store=store,
        )
        is None
    )
    bad = _candidate().model_copy(update={"certification_decision_fingerprint": "e" * 64})
    assert (
        bind_certified_strategy_version(
            candidate=bad, certification_decision=_decision(), decision_store=store
        )
        is None
    )
    assert (
        bind_certified_strategy_version(
            candidate=_candidate(ci_low=21.9),
            certification_decision=_decision(),
            decision_store=store,
        )
        is None
    )


def test_stale_or_gapped_window_fails_closed_without_intent(tmp_path) -> None:
    bars = _bars()
    store = _seed(tmp_path)
    version = bind_certified_strategy_version(
        candidate=_candidate(),
        certification_decision=_decision(),
        decision_store=store,
    )
    stale = run_hourly_cycle(
        bars=bars,
        symbol="BTCUSDT",
        as_of_ms=_as_of(bars) + 5 * INTERVAL_MS,
        source="market-data-hub",
        certified_version=version,
        window_bars=WINDOW,
        market=_market(),
        risk=_risk(),
        exit_plan=_exit_plan(),
        decision_store=store,
    )
    assert stale.action == ACTION_NO_DECISION and stale.reason == "STALE_DATA"
    assert stale.intent is None

    gapped = _bars()
    del gapped[5]
    gap = run_hourly_cycle(
        bars=gapped,
        symbol="BTCUSDT",
        as_of_ms=_as_of(gapped),
        source="market-data-hub",
        certified_version=version,
        window_bars=WINDOW,
        market=_market(),
        risk=_risk(),
        exit_plan=_exit_plan(),
        decision_store=store,
    )
    assert gap.action == ACTION_NO_DECISION
    assert gap.reason == "WRONG_TIMEFRAME_OR_GAP"
    assert gap.intent is None


def test_future_bars_do_not_change_the_hourly_context() -> None:
    bars = _bars(WINDOW + 4)
    boundary = _as_of(bars[:-2])
    prefix = bars[:-2]
    with_future = run_hourly_cycle(
        bars=bars,
        symbol="BTCUSDT",
        as_of_ms=boundary,
        source="market-data-hub",
        window_bars=WINDOW,
    )
    without_future = run_hourly_cycle(
        bars=prefix,
        symbol="BTCUSDT",
        as_of_ms=boundary,
        source="market-data-hub",
        window_bars=WINDOW,
    )
    assert with_future.context is not None and without_future.context is not None
    assert (
        with_future.context.feature_fingerprint
        == without_future.context.feature_fingerprint
    )
    assert (
        with_future.context.window.fingerprint
        == without_future.context.window.fingerprint
    )


def test_recertification_is_definitional_not_hourly(tmp_path) -> None:
    store = _seed(tmp_path)
    base = bind_certified_strategy_version(
        candidate=_candidate(),
        certification_decision=_decision(),
        decision_store=store,
    )
    assert base is not None
    same = bind_certified_strategy_version(
        candidate=_candidate(),
        certification_decision=_decision(),
        decision_store=store,
    )
    assert same is not None
    # identical definition/evidence/certification -> no re-certification
    assert requires_recertification(base, same) is False

    # a different strategy identity does require re-certification; under GAP-B
    # the new identity needs its OWN certification decision bound to it.
    decision2 = _decision(version="v2")
    store.write(decision2, tmp_path / "v2" / "certification_decision.json")
    other_candidate = _candidate().model_copy(
        update={
            "strategy_id": "h1-rolling-30d-v2",
            "candidate_id": "h1-rolling-30d-v2",
            "certification_decision_ref": decision2.decision_id,
            "certification_decision_fingerprint": decision2.decision_fingerprint,
        }
    )
    other = bind_certified_strategy_version(
        candidate=other_candidate,
        certification_decision=decision2,
        decision_store=store,
    )
    assert other is not None
    assert requires_recertification(base, other) is True

    # an hourly market context cannot create a version at all
    assert (
        bind_certified_strategy_version(candidate=None, certification_decision=None)
        is None
    )
    superseded = supersede(base)
    assert superseded.status == STATUS_SUPERSEDED
    assert base.is_active() and not superseded.is_active()


def test_modules_never_import_execution_or_policy() -> None:
    root = Path(__file__).resolve().parents[1] / "src" / "sigforge" / "application"
    forbidden = (
        "layer5_execution",
        ".oms",
        "pipeline",
        "approval",
        "protector",
        "exchange",
    )
    for name in ("hourly_research_cycle.py", "strategy_authority.py"):
        tree = ast.parse((root / name).read_text(encoding="utf-8"))
        imported: list[str] = []
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.module:
                imported.append(node.module)
            elif isinstance(node, ast.Import):
                imported.extend(alias.name for alias in node.names)
        for module in imported:
            for token in forbidden:
                assert token not in module, f"{name} must not import {module}"
