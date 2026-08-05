"""Tests for claim evidence loading + real-market provenance (ADR-0514 / EP1 Phase 11 I2).

Covers: injected evidence exclusion, REAL-PROV checks (trace / universe /
panel / real provenance) and HG-1 label_version provenance completeness.
"""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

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

UNIVERSE_VERSION = "binance_spot_v1"
FINGERPRINT = "973815b94920"
PANEL_SYMBOLS = (
    "BTC/USDT", "ETH/USDT", "SOL/USDT", "XRP/USDT", "ADA/USDT",
    "DOGE/USDT", "AVAX/USDT", "LINK/USDT", "DOT/USDT", "UNI/USDT",
)

REAL_ARTIFACTS = (
    Path("data/factor_panel_phase10.db").is_file()
    and Path("data/phase10_r1/sigforge_evaluation.db").is_file()
)


def make_evidence(
    hypothesis_id: str = "H-T1",
    *,
    measurement_source: str = "measured",
    measured_regime: str = "all",
    factor_id: str = "ret_4h",
    sample_n: int = 210,
) -> ValidationEvidence:
    return ValidationEvidence(
        hypothesis_id=hypothesis_id,
        ic_mean=0.05,
        ic_ir=0.5,
        sample_n=sample_n,
        verdict_status="passed",
        judgment="validated",
        ic_method="cross_sectional_pearson",
        factor_id=factor_id,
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


def make_panel(
    db_path,
    *,
    symbols: tuple[str, ...] = PANEL_SYMBOLS,
    timestamps: int = 220,
    gap_hours: int = 4,
    factor_id: str = "ret_4h",
) -> None:
    conn = sqlite3.connect(str(db_path))
    try:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS factor_values (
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
        start = datetime(2026, 1, 1, tzinfo=timezone.utc)
        for i in range(timestamps):
            ts = (start + timedelta(hours=i * gap_hours)).isoformat()
            for symbol in symbols:
                conn.execute(
                    "INSERT OR REPLACE INTO factor_values VALUES (?, 'binance', ?, 'ret_4h', ?, 'fast')",
                    (ts, symbol, 0.01),
                )
        conn.commit()
    finally:
        conn.close()


def make_universe(
    tmp_path,
    *,
    version: str = UNIVERSE_VERSION,
    fingerprint: str = FINGERPRINT,
    symbols: tuple[str, ...] = PANEL_SYMBOLS,
) -> Path:
    directory = Path(tmp_path) / "universe"
    directory.mkdir(parents=True, exist_ok=True)
    (directory / f"{version}.json").write_text(
        json.dumps(
            {
                "fingerprint": fingerprint,
                "symbols": list(symbols),
                "testnet": False,
                "market_type": "spot",
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    return directory


def local_submission(tmp_path, **overrides) -> ClaimSubmission:
    """Self-contained submission: tmp universe contract + tmp factor panel."""
    universe_dir = make_universe(tmp_path)
    panel = Path(tmp_path) / "panel.db"
    make_panel(panel, symbols=PANEL_SYMBOLS)
    kwargs = dict(
        hypothesis_id="H-T1",
        claim_type="all",
        data_cutoff="2026-01-01",
        window_end="2026-06-01",
        universe_version=UNIVERSE_VERSION,
        fingerprint=FINGERPRINT,
        panel_db=str(panel),
        universe_dir=str(universe_dir),
    )
    kwargs.update(overrides)
    return ClaimSubmission(**kwargs)


def make_label_store(db_path, *, version: str = "pit_v1") -> None:
    conn = sqlite3.connect(str(db_path))
    try:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS regime_label (
                ts TEXT NOT NULL,
                symbol TEXT NOT NULL,
                label TEXT NOT NULL,
                label_version TEXT NOT NULL,
                source TEXT NOT NULL DEFAULT 'regime_engine_v2',
                PRIMARY KEY (ts, symbol, label_version)
            )
            """
        )
        conn.execute(
            "INSERT OR REPLACE INTO regime_label VALUES ('2026-01-01', 'BTC/USDT', 'trending', ?, 'regime_engine_v2')",
            (version,),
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
    make_panel(panel)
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
    result = load_claim_evidence(local_submission(tmp_path, fingerprint="WRONG_FINGERPRINT"), ledger)
    assert isinstance(result, ClaimInsufficiency)
    assert result.reason == "universe_fingerprint_mismatch"


def test_panel_unavailable(tmp_path) -> None:
    ledger = seed_ledger(tmp_path)
    missing = tmp_path / "missing_panel.db"
    result = load_claim_evidence(local_submission(tmp_path, panel_db=str(missing)), ledger)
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
    label_db = tmp_path / "labels.db"
    make_label_store(label_db, version="pit_v1")
    submission = local_submission(
        tmp_path,
        claim_type="per_regime",
        label_version="pit_v1",
        label_coverage=0.8,
        label_source="regime_engine_v2",
        label_db=str(label_db),
    )
    result = load_claim_evidence(submission, ledger)
    assert isinstance(result, ClaimEvidenceSet)


@pytest.mark.skipif(
    not REAL_ARTIFACTS,
    reason="real Phase 10 artifacts absent (CI checkout has no data/)",
)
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


def test_label_db_required(tmp_path) -> None:
    ledger = seed_ledger(tmp_path)
    submission = base_submission(
        claim_type="per_regime",
        label_version="pit_v1",
        label_coverage=0.8,
        label_source="regime_engine_v2",
        label_db="",
    )
    result = load_claim_evidence(submission, ledger)
    assert isinstance(result, ClaimInsufficiency)
    assert result.reason == "label_provenance_incomplete"


def test_label_version_not_in_store(tmp_path) -> None:
    ledger = seed_ledger(tmp_path)
    label_db = tmp_path / "labels.db"
    make_label_store(label_db, version="pit_v1")
    submission = base_submission(
        claim_type="per_regime",
        label_version="pit_v9",
        label_coverage=0.8,
        label_source="regime_engine_v2",
        label_db=str(label_db),
    )
    result = load_claim_evidence(submission, ledger)
    assert isinstance(result, ClaimInsufficiency)
    assert result.reason == "label_provenance_incomplete"


def test_factor_mismatch_insufficient(tmp_path) -> None:
    ledger = EvaluationLedger(tmp_path / "eval.db")
    record_validation_evidence(
        ledger,
        make_evidence(factor_id="bogus_factor"),
        trace_id="val-H-T1-1",
        regime="all",
    )
    result = load_claim_evidence(local_submission(tmp_path), ledger)
    assert isinstance(result, ClaimInsufficiency)
    assert result.reason == "factor_mismatch"


def test_sample_mismatch_insufficient(tmp_path) -> None:
    ledger = EvaluationLedger(tmp_path / "eval.db")
    record_validation_evidence(
        ledger,
        make_evidence(sample_n=99999),
        trace_id="val-H-T1-1",
        regime="all",
    )
    result = load_claim_evidence(local_submission(tmp_path), ledger)
    assert isinstance(result, ClaimInsufficiency)
    assert result.reason == "sample_mismatch"


def test_panel_timeframe_mismatch(tmp_path) -> None:
    ledger = seed_ledger(tmp_path)
    panel = tmp_path / "daily_panel.db"
    make_panel(
        panel,
        symbols=PANEL_SYMBOLS,
        gap_hours=24,
    )
    result = load_claim_evidence(local_submission(tmp_path, panel_db=str(panel)), ledger)
    assert isinstance(result, ClaimInsufficiency)
    assert result.reason == "panel_timeframe_mismatch"


def test_panel_symbol_mismatch(tmp_path) -> None:
    ledger = seed_ledger(tmp_path)
    panel = tmp_path / "unknown_symbol_panel.db"
    make_panel(
        panel,
        symbols=PANEL_SYMBOLS + ("NOT_IN_UNIVERSE/USDT",),
    )
    result = load_claim_evidence(local_submission(tmp_path, panel_db=str(panel)), ledger)
    assert isinstance(result, ClaimInsufficiency)
    assert result.reason == "panel_symbol_mismatch"


def test_duplicate_trace_ids_rejected(tmp_path) -> None:
    ledger = EvaluationLedger(tmp_path / "eval.db")
    record_validation_evidence(ledger, make_evidence(), trace_id="dup-1", regime="all")
    record_validation_evidence(ledger, make_evidence(), trace_id="dup-1", regime="all")
    result = load_claim_evidence(base_submission(), ledger)
    assert isinstance(result, ClaimInsufficiency)
    assert result.reason == "evidence_trace_unresolvable"
