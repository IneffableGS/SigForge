"""Sprint 8 Commit 3: additive evidence envelope emitters for producers."""

from __future__ import annotations

import json
from pathlib import Path

from sigforge.contracts.backtest_disclosure import BacktestDisclosure
from sigforge.contracts.evidence_envelope import parse_envelope
from sigforge.layer2_factor.schema import FactorICResult
from sigforge.layer7_evolution.alpha.governance import GateVerdict
from sigforge.layer7_evolution.alpha.scorecard import AlphaScorecard
from sigforge.layer7_evolution.promotion.evidence import (
    backtest_disclosure_envelope,
    factor_ic_envelope,
    governance_envelope,
    orderbook_evidence_envelope,
    risk_evidence_envelope,
    tca_envelope,
    write_evidence_envelope,
)


def _disclosure() -> BacktestDisclosure:
    return BacktestDisclosure(
        assumptions=["mean-reversion"],
        live_gap="none",
        slippage_model="bps2",
        funding_included=True,
        partial_fill_model="none",
        data_period="2024-01-01..2024-12-31",
        walk_forward_passed=True,
    )


def test_backtest_disclosure_envelope_binds_and_preserves_source() -> None:
    disclosure = _disclosure()
    before_label = disclosure.trust_label()
    envelope = backtest_disclosure_envelope(
        disclosure,
        model_id="m1",
        manifest_fingerprint="fp_manifest",
        stage="backtest",
        produced_at="2026-08-09T00:00:00+00:00",
    )
    assert envelope.model_id == "m1"
    assert envelope.manifest_fingerprint == "fp_manifest"
    assert envelope.evidence_name == "backtest_disclosure"
    assert envelope.stage == "backtest"
    assert envelope.scope == "model"
    assert envelope.data["trust_label"] == "TRUSTED"
    # source object semantics unchanged (additive)
    assert disclosure.trust_label() == before_label == "TRUSTED"


def test_factor_ic_envelope_binds_and_preserves_source() -> None:
    result = FactorICResult(
        factor_id="ob_ofi_1m",
        horizon="1m",
        window_days=30,
        ic_mean=0.03,
        ic_ir=0.8,
        hit_rate=0.55,
        sample_n=120,
    )
    before = result.model_dump(mode="json")
    envelope = factor_ic_envelope(
        result,
        model_id="m1",
        manifest_fingerprint="fp_manifest",
        stage="paper",
        produced_at="2026-08-09T00:00:00+00:00",
    )
    assert envelope.evidence_name == "oos_ic"
    assert envelope.data["factor_id"] == "ob_ofi_1m"
    assert envelope.data["ic_mean"] == 0.03
    assert envelope.data["sample_n"] == 120
    assert result.model_dump(mode="json") == before


def test_governance_envelope_binds_verdict_and_card() -> None:
    card = AlphaScorecard(
        hypothesis_id="H01",
        ic_mean=0.04,
        ic_ir=0.9,
        sharpe=1.4,
        max_dd=-0.05,
        calmar=1.1,
        stability=0.7,
        decay=0.0,
        execution_quality=None,
        sample_n=250,
        is_oos="OOS",
    )
    verdict = GateVerdict(status="passed", judgment="validated")
    envelope = governance_envelope(
        verdict,
        card,
        model_id="m1",
        manifest_fingerprint="fp_manifest",
        stage="dry_run",
        produced_at="2026-08-09T00:00:00+00:00",
    )
    assert envelope.evidence_name == "governance_pass"
    assert envelope.data["status"] == "passed"
    assert envelope.data["judgment"] == "validated"
    assert envelope.data["hypothesis_id"] == "H01"
    assert envelope.data["is_oos"] == "OOS"


def test_risk_evidence_envelope_is_system_scope() -> None:
    risk = {
        "n_samples": 100,
        "mc_max_drawdown_p95": -0.12,
        "mc_var_95": -0.05,
        "mc_cvar_95": -0.08,
        "evidence_only": True,
    }
    envelope = risk_evidence_envelope(
        risk, stage="demo", produced_at="2026-08-09T00:00:00+00:00"
    )
    assert envelope.scope == "system"
    assert envelope.evidence_name == "risk_evidence"
    assert envelope.model_id == ""
    assert envelope.data["mc_var_95"] == -0.05


def test_tca_envelope_is_system_scope() -> None:
    tca = {
        "avg_slippage_bps": 1.2,
        "p50_slippage_bps": 1.0,
        "p95_slippage_bps": 2.5,
        "sample_count": 40,
        "observation_only": True,
    }
    envelope = tca_envelope(
        tca, stage="demo", produced_at="2026-08-09T00:00:00+00:00"
    )
    assert envelope.scope == "system"
    assert envelope.evidence_name == "tca"
    assert envelope.data["sample_count"] == 40


def test_orderbook_evidence_envelope_is_research_only() -> None:
    report = {
        "factor_ids": ["ob_ofi_1m"],
        "ic_mean": {"ob_ofi_1m": 0.02},
        "oos_ic_mean": {"ob_ofi_1m": 0.01},
        "sample_windows": 120,
        "simulated": True,
        "research_only": True,
        "disclaimer": "SIMULATED / RESEARCH_ONLY",
    }
    envelope = orderbook_evidence_envelope(
        report,
        model_id="m1",
        manifest_fingerprint="fp_manifest",
        stage="research",
        produced_at="2026-08-09T00:00:00+00:00",
    )
    assert envelope.evidence_name == "oos_ic"
    assert envelope.research_only is True
    assert envelope.data["simulated"] is True
    assert "disclaimer" in envelope.data


def test_write_envelope_round_trip(tmp_path: Path) -> None:
    envelope = backtest_disclosure_envelope(
        _disclosure(),
        model_id="m1",
        manifest_fingerprint="fp_manifest",
        stage="backtest",
        produced_at="2026-08-09T00:00:00+00:00",
    )
    path = write_evidence_envelope(envelope, tmp_path / "evidence")
    assert path.name == "backtest_disclosure.json"
    parsed = parse_envelope(path.read_text(encoding="utf-8"))
    assert parsed.envelope_fingerprint == envelope.envelope_fingerprint
    assert parsed.data["trust_label"] == "TRUSTED"


def test_emitter_fingerprint_deterministic_and_produced_at_excluded() -> None:
    a = backtest_disclosure_envelope(
        _disclosure(),
        model_id="m1",
        manifest_fingerprint="fp_manifest",
        stage="backtest",
        produced_at="2026-01-01T00:00:00+00:00",
    )
    b = backtest_disclosure_envelope(
        _disclosure(),
        model_id="m1",
        manifest_fingerprint="fp_manifest",
        stage="backtest",
        produced_at="2026-08-09T00:00:00+00:00",
    )
    assert a.envelope_fingerprint == b.envelope_fingerprint
    assert json.dumps(a.to_dict()) != json.dumps(b.to_dict())  # produced_at differs
