"""Tests for claim evidence loading + real-market provenance (ADR-0514 / EP1 Phase 11 I2).

Covers: injected evidence exclusion, REAL-PROV checks (trace / universe /
panel / real provenance) and HG-1 label_version provenance completeness.
"""

from __future__ import annotations

import sqlite3

from sigforge.layer7_evolution.alpha.claim_evidence import (
    ClaimEvidenceSet,
    ClaimInsufficiency,
    ClaimSubmission,
    load_claim_evidence,
)
from sigforge.layer7_evolution.alpha.memory import (
    ValidationEvidence,
    record_validation_evidence,
)
from sigforge.layer7_evolution.ledger import EvaluationLedger

REAL_UNIVERSE = "binance_spot_v1"
REAL_FINGERPRINT = "973815b94920"
REAL_PANEL = "data/factor_panel_phase10.db"


def make_evidence(
    hypothesis_id: str = "H-T1",
    *,
    measurement_source: str = "measured",
    measured_regime: str = "all",
) -> ValidationEvidence:
    return ValidationEvidence(
        hypothesis_id=hypothesis_id,
        ic_mean=0.05,
        ic_ir=0.5,
        sample_n=210,
        verdict_status="passed",
        judgment="validated",
        ic_method="cross_sectional_pearson",
        factor_id="ret_4h",
        normalized_ic_mean=0.05,
        falsifiable_ic_range=(-0.02, 0.02),
        ic_series=[0.05] * 210,
        timestamp="2026-08-01T00:00:00+00:00",
        declared_regime="all",
        measured_regime=measured_regime,
        measurement_source=measurement_source,
    )


def seed_ledger(tmp_path, *, source: str = "measured") -> EvaluationLedger:
    ledger = EvaluationLedger(tmp_path / "eval.db")
    record_validation_evidence(
        ledger,
        make_evidence(measurement_source=source),
        trace_id="val-H-T1-1",
        regime="all",
    )
    return ledger


def make_synthetic_panel(db_path, *, symbols: int = 12, timestamps: int = 220) -> None:
    conn = sqlite3.connect(str(db_path))
    try:
        conn.executescript(
            """
            CREATE TABLE factor_values (
                ts TEXT NOT NULL,
                exchange TEXT NOT NULL,
                symbol TEXT NOT NULL,
                factor_id TEXT NOT NULL,
                value REAL,
                tier TEXT NOT NULL DEFAULT 'fast',
                PRIMARY KEY (ts, exchange, symbol, factor_id)
            )
            """
        )
        for i in range(timestamps):
            ts = f"2026-01-01T{(i % 24):02d}:00:00+00:00"
            for j in range(symbols):
                conn.execute(
                    "INSERT OR REPLACE INTO factor_values VALUES (?, 'binance', ?, 'ret_4h', ?, 'fast')",
                    (ts, f"SYM{j:02d}", 0.01 * (j + 1)),
                )
        conn.commit()
    finally:
        conn.close()


def base_submission(**overrides) -> ClaimSubmission:
    kwargs = dict(
        hypothesis_id="H-T1",
        claim_type="all",
        data_cutoff="2026-07-01",
        window_end="2026-08-04",
        universe_version=REAL_UNIVERSE,
        fingerprint=REAL_FINGERPRINT,
        panel_db=REAL_PANEL,
    )
    kwargs.update(overrides)
    return ClaimSubmission(**kwargs)


def test_injected_evidence_rejected(tmp_path) -> None:
    ledger = seed_ledger(tmp_path, source="injected")
    result = load_claim_evidence(base_submission(), ledger)
    assert isinstance(result, ClaimInsufficiency)
    assert result.reason == "injected_evidence_only"


def test_real_provenance_missing_for_synthetic_panel(tmp_path) -> None:
    ledger = seed_ledger(tmp_path)
    panel = tmp_path / "synthetic_panel.db"
    make_synthetic_panel(panel)
    submission = base_submission(
        universe_version="synthetic_xyz",
        fingerprint="deadbeef",
        panel_db=str(panel),
    )
    result = load_claim_evidence(submission, ledger)
    assert isinstance(result, ClaimInsufficiency)
    assert result.reason == "real_provenance_missing"


def test_universe_fingerprint_mismatch(tmp_path) -> None:
    ledger = seed_ledger(tmp_path)
    result = load_claim_evidence(base_submission(fingerprint="WRONG_FINGERPRINT"), ledger)
    assert isinstance(result, ClaimInsufficiency)
    assert result.reason == "universe_fingerprint_mismatch"


def test_panel_unavailable(tmp_path) -> None:
    ledger = seed_ledger(tmp_path)
    missing = tmp_path / "missing_panel.db"
    result = load_claim_evidence(base_submission(panel_db=str(missing)), ledger)
    assert isinstance(result, ClaimInsufficiency)
    assert result.reason == "panel_unavailable"


def test_label_provenance_incomplete(tmp_path) -> None:
    ledger = seed_ledger(tmp_path)
    missing_version = base_submission(
        claim_type="per_regime", label_version="", label_coverage=0.8, label_source="regime_engine_v2"
    )
    result = load_claim_evidence(missing_version, ledger)
    assert isinstance(result, ClaimInsufficiency)
    assert result.reason == "label_provenance_incomplete"

    missing_coverage = base_submission(
        claim_type="per_regime", label_version="pit_v1", label_coverage=None, label_source="regime_engine_v2"
    )
    result = load_claim_evidence(missing_coverage, ledger)
    assert isinstance(result, ClaimInsufficiency)
    assert result.reason == "label_provenance_incomplete"


def test_label_provenance_complete(tmp_path) -> None:
    ledger = seed_ledger(tmp_path)
    submission = base_submission(
        claim_type="per_regime",
        label_version="pit_v1",
        label_coverage=0.8,
        label_source="regime_engine_v2",
    )
    result = load_claim_evidence(submission, ledger)
    assert isinstance(result, ClaimEvidenceSet)


def test_phase10_panel_passes_real_prov() -> None:
    ledger = EvaluationLedger("data/phase10_r1/sigforge_evaluation.db")
    submission = base_submission(
        hypothesis_id="H-R1",
        data_cutoff="2026-08-01",
        window_end="2026-08-04",
    )
    result = load_claim_evidence(submission, ledger)
    assert isinstance(result, ClaimEvidenceSet)
    assert any(e.hypothesis_id == "H-R1" for e in result.evidence)
    assert result.panel_summary["symbols"] >= 10
    assert result.panel_summary["timestamps"] >= 210
    assert len(result.trace_ids) == len(result.evidence)
