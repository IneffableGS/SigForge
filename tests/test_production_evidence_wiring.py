"""P0-B production evidence provider wiring tests.

Proves the production evidence provider is fail-closed and reuses the single
existing certification authority (``validate_alpha_evidence``). Synthetic data
is written only into a per-test ``EvaluationLedger`` (never production data).
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

from sigforge.application.production_evidence import build_production_evidence_provider
from sigforge.application.candidate_lifecycle import candidate_from_opportunity_and_evidence
from sigforge.layer2_factor.opportunity import CandidateOpportunity
from sigforge.layer7_evolution.ledger import EvaluationLedger


HYP = "h1"
SYMBOL = "SOL/USDT"
# validate_alpha_evidence rejects records older than max_age_days (30); a fixed
# calendar date silently ages out, so "recent" is anchored to the wall clock.
RECENT = (datetime.now(timezone.utc) - timedelta(days=1)).isoformat()


def _record(**overrides) -> dict:
    record = {
        "hypothesis_id": HYP,
        "measurement_source": "measured",
        "sample_n": 60,
        "window_returns": [0.0039] * 60,
        "window_returns_source": "signal_bucket_mean_v0.1",
        "timestamp": RECENT,
        "horizon": "6",
    }
    record.update(overrides)
    return record


def _app(tmp_path, symbols=None):
    return SimpleNamespace(
        data_dir=tmp_path / "data",
        settings=SimpleNamespace(
            alpha=SimpleNamespace(production_evidence_symbols=dict(symbols or {}))
        ),
    )


def _write_measured(tmp_path, hypothesis_id=HYP, symbol=SYMBOL, **overrides):
    data_dir = tmp_path / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    ledger = EvaluationLedger(data_dir / "sigforge_evaluation.db")
    payload = _record(**overrides)
    payload["hypothesis_id"] = hypothesis_id
    ledger.append(
        trace_id=f"trace-{hypothesis_id}",
        symbol=symbol,
        kind="alpha_validation",
        payload=payload,
    )
    return data_dir


def test_provider_returns_certified_evidence(tmp_path):
    _write_measured(tmp_path)
    app = _app(tmp_path, {SYMBOL: HYP})
    provider = build_production_evidence_provider(app, horizon=6)
    evidence = provider(SYMBOL)
    assert evidence is not None
    assert evidence.hypothesis_id == HYP
    assert evidence.certified is True
    assert evidence.ci_low >= 22.0


def test_provider_missing_binding_fails_closed(tmp_path):
    _write_measured(tmp_path)
    app = _app(tmp_path, {})  # empty binding
    provider = build_production_evidence_provider(app, horizon=6)
    assert provider(SYMBOL) is None


def test_provider_no_evidence_store_fails_closed(tmp_path):
    # No ledger created at all -> provider returns None without creating one.
    app = _app(tmp_path, {SYMBOL: HYP})
    provider = build_production_evidence_provider(app, horizon=6)
    assert provider(SYMBOL) is None
    assert not (tmp_path / "data" / "sigforge_evaluation.db").exists()


def test_provider_hypothesis_not_present_fails_closed(tmp_path):
    _write_measured(tmp_path, hypothesis_id="other")
    app = _app(tmp_path, {SYMBOL: HYP})
    provider = build_production_evidence_provider(app, horizon=6)
    assert provider(SYMBOL) is None


def test_provider_insufficient_samples_fails_closed(tmp_path):
    _write_measured(tmp_path, sample_n=4, window_returns=[0.0039] * 4)
    app = _app(tmp_path, {SYMBOL: HYP})
    provider = build_production_evidence_provider(app, horizon=6)
    assert provider(SYMBOL) is None


def test_provider_low_ci_returns_uncertified(tmp_path):
    _write_measured(tmp_path, window_returns=[0.0038] * 60)
    app = _app(tmp_path, {SYMBOL: HYP})
    provider = build_production_evidence_provider(app, horizon=6)
    evidence = provider(SYMBOL)
    assert evidence is not None
    assert evidence.certified is False


def test_provider_injected_evidence_fails_closed(tmp_path):
    _write_measured(tmp_path, measurement_source="injected")
    app = _app(tmp_path, {SYMBOL: HYP})
    provider = build_production_evidence_provider(app, horizon=6)
    assert provider(SYMBOL) is None


def test_provider_horizon_mismatch_fails_closed(tmp_path):
    _write_measured(tmp_path)
    app = _app(tmp_path, {SYMBOL: HYP})
    provider = build_production_evidence_provider(app, horizon=12)
    assert provider(SYMBOL) is None


def test_provider_feeds_certified_first_order_candidate(tmp_path):
    _write_measured(tmp_path)
    app = _app(tmp_path, {SYMBOL: HYP})
    provider = build_production_evidence_provider(app, horizon=6)
    opportunity = CandidateOpportunity(
        symbol=SYMBOL,
        candidate_rank=1,
        composite_score=0.9,
        selection_reason="rank_top_k",
    )
    candidate = candidate_from_opportunity_and_evidence(
        opportunity,
        provider(SYMBOL),
        horizon=6,
        direction="long",
    )
    # DEC-CERTAUTH-2026-09-16 (Phase 7): evidence-level validation no longer
    # grants ``certified``. Certification requires a verified
    # CertificationDecision via CertifiedCandidateFactory.
    assert candidate.certified is False
    assert candidate.evidence_gate_passed is True
    assert candidate.strategy_id == HYP
    assert candidate.ci_low_bps >= 22.0


def test_provider_none_keeps_candidate_uncertified(tmp_path):
    app = _app(tmp_path, {SYMBOL: HYP})
    provider = build_production_evidence_provider(app, horizon=6)
    opportunity = CandidateOpportunity(
        symbol=SYMBOL,
        candidate_rank=1,
        composite_score=0.9,
        selection_reason="rank_top_k",
    )
    candidate = candidate_from_opportunity_and_evidence(
        opportunity,
        provider(SYMBOL),
        horizon=6,
        direction="long",
    )
    assert candidate.certified is False
