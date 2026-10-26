"""Phase 12 claim correctness guards — RED-first (EP1 / ADR-0514).

Two P1 guards that must land before any real CLAIMED:
  P1-1 selection-before-cutoff: hypothesis creation/approval timestamp must be
       <= data_cutoff (research freeze integrity).
  P1-2 per-cycle measurement-window independence: runs in different cycles
       must measure disjoint underlying panel windows (no re-run inflation).

This file is RED by design: it references capabilities that do not exist yet
(claim_guards module, evaluate_claim guard wiring) and asserts behaviors the
current claim gate does not yet enforce.
"""

from __future__ import annotations

import hashlib
import json
import math
import shutil
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from sigforge.layer7_evolution.alpha.claim_evidence import ClaimSubmission
from sigforge.layer7_evolution.alpha.claim_guards import (  # RED: module does not exist
    cross_cycle_windows_independent,
    derive_measurement_window,
    selection_before_cutoff,
    selection_timestamp,
)
from sigforge.layer7_evolution.alpha.claim_verdict import evaluate_claim
from sigforge.layer7_evolution.alpha.cycle_ledger import (
    CYCLE_STATUS_ADVANCED,
    CycleEvent,
    CycleLedger,
)
from sigforge.layer7_evolution.alpha.lifecycle import (
    HypothesisTransitionEvent,
    LifecycleLedger,
    TransitionReason,
)
from sigforge.layer7_evolution.alpha.memory import (
    ValidationEvidence,
    record_validation_evidence,
)
from sigforge.layer7_evolution.ledger import EvaluationLedger

UNIVERSE_VERSION = "binance_spot_v1"
FINGERPRINT = "973815b94920"
PANEL_SYMBOLS = (
    "BTC/USDT", "ETH/USDT", "SOL/USDT", "XRP/USDT", "ADA/USDT",
    "DOGE/USDT", "AVAX/USDT", "LINK/USDT", "DOT/USDT", "UNI/USDT",
)
WINDOW_DAYS = 210


def ts_at(index: int) -> str:
    base = datetime(2026, 1, 1, tzinfo=timezone.utc)
    return (base + timedelta(hours=index * 4)).isoformat()


def make_panel(db_path: Path, *, n_ts: int = 700) -> None:
    conn = sqlite3.connect(str(db_path))
    try:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS factor_values (
                ts TEXT NOT NULL, exchange TEXT NOT NULL, symbol TEXT NOT NULL,
                factor_id TEXT NOT NULL, value REAL, tier TEXT NOT NULL DEFAULT 'fast',
                PRIMARY KEY (ts, exchange, symbol, factor_id)
            )
            """
        )
        for i in range(n_ts):
            for symbol in PANEL_SYMBOLS:
                conn.execute(
                    "INSERT OR REPLACE INTO factor_values VALUES (?, 'binance', ?, 'ret_4h', ?, 'fast')",
                    (ts_at(i), symbol, 0.01),
                )
        conn.commit()
    finally:
        conn.close()


def make_universe(tmp_path: Path) -> str:
    directory = tmp_path / "universe"
    directory.mkdir(parents=True, exist_ok=True)
    (directory / f"{UNIVERSE_VERSION}.json").write_text(
        json.dumps(
            {
                "fingerprint": FINGERPRINT,
                "symbols": list(PANEL_SYMBOLS),
                "testnet": False,
                "market_type": "spot",
            }
        ),
        encoding="utf-8",
    )
    return str(directory)


def make_cycle_db(
    tmp_path: Path,
    *,
    boundaries: tuple[str, str, str],
    data_cutoff: str,
) -> str:
    """Three ADVANCED cycles covering (data_cutoff+1d, boundaries[2]]."""
    ledger = CycleLedger(tmp_path / "alpha_cycle.db")
    events = [
        ("B3C-1", None, boundaries[0]),
        ("B3C-2", boundaries[0], boundaries[1]),
        ("B3C-3", boundaries[1], boundaries[2]),
    ]
    for index, (cycle_id, cycle_start, boundary) in enumerate(events, start=1):
        ledger.append(
            CycleEvent(
                cycle_id=cycle_id,
                status=CYCLE_STATUS_ADVANCED,
                cycle_start=cycle_start,
                boundary=boundary,
                advanced_at=f"{data_cutoff}T00:{index:02d}:00+00:00",
            )
        )
    ledger.close()
    return str(tmp_path / "alpha_cycle.db")


def make_lifecycle(
    tmp_path: Path,
    hypothesis_id: str,
    creation_ts: str,
) -> str:
    ledger = LifecycleLedger(tmp_path / "life.db")
    ledger.append(
        HypothesisTransitionEvent(
            hypothesis_id=hypothesis_id,
            from_status="",
            to_status="backlog",
            reason=TransitionReason(primary="", evidence="initial registration"),
            timestamp=creation_ts,
        )
    )
    ledger.close()
    return str(tmp_path / "life.db")


def make_evidence(
    hypothesis_id: str,
    run_ts: str,
    ics: list[float],
) -> ValidationEvidence:
    return ValidationEvidence(
        hypothesis_id=hypothesis_id,
        ic_mean=sum(ics) / len(ics),
        ic_ir=0.5,
        sample_n=len(ics),
        verdict_status="passed",
        judgment="validated",
        ic_method="cross_sectional_pearson",
        factor_id="ret_4h",
        normalized_ic_mean=sum(ics) / len(ics),
        falsifiable_ic_range=(-0.02, 0.02),
        ic_series=list(ics),
        timestamp=run_ts,
        declared_regime="all",
        measured_regime="all",
        measurement_source="measured",
    )


def positive_ics(n: int = 210) -> list[float]:
    return [0.05 + 0.001 * math.sin(i) for i in range(n)]


def seed_evidence(
    ledger: EvaluationLedger,
    hypothesis_id: str,
    runs: list[tuple[str, list[float]]],
) -> None:
    for index, (run_ts, ics) in enumerate(runs):
        record_validation_evidence(
            ledger,
            make_evidence(hypothesis_id, run_ts, ics),
            trace_id=f"p12-{hypothesis_id}-{index}",
            regime="all",
        )


def build_submission(
    tmp_path: Path,
    hypothesis_id: str,
    *,
    data_cutoff: str,
    window_end: str,
    cycle_db: str,
) -> ClaimSubmission:
    universe_dir = make_universe(tmp_path)
    panel = tmp_path / "panel.db"
    make_panel(panel)
    return ClaimSubmission(
        hypothesis_id=hypothesis_id,
        claim_type="all",
        data_cutoff=data_cutoff,
        window_end=window_end,
        universe_version=UNIVERSE_VERSION,
        fingerprint=FINGERPRINT,
        panel_db=str(panel),
        universe_dir=universe_dir,
        cycle_db=cycle_db,
    )


def run_claim(
    tmp_path: Path,
    submission: ClaimSubmission,
    lifecycle_db: str,
    runs: list[tuple[str, list[float]]],
) -> object:
    ledger = EvaluationLedger(tmp_path / "eval.db")
    seed_evidence(ledger, submission.hypothesis_id, runs)
    return evaluate_claim(
        submission,
        ledger,
        expected_direction="long",
        falsifiable_ic_range=(-0.02, 0.02),
        lifecycle_db=lifecycle_db,
        submissions_dir=tmp_path / "subs",
        record=True,
    )


DATA_CUTOFF = "2026-01-01"


# ---------------------------------------------------------------------------
# Unit: selection timestamp / cutoff guard (P1-1)
# ---------------------------------------------------------------------------

def test_selection_timestamp_uses_creation_event() -> None:
    events = [
        {"hypothesis_id": "H", "from_status": "", "to_status": "backlog",
         "reason_primary": "", "timestamp": "2025-12-01T00:00:00+00:00"},
    ]
    assert selection_timestamp(events) == "2025-12-01T00:00:00+00:00"


def test_selection_before_cutoff_ok() -> None:
    events = [{"hypothesis_id": "H", "from_status": "", "to_status": "backlog",
               "reason_primary": "", "timestamp": "2025-12-01T00:00:00+00:00"}]
    ok, reason = selection_before_cutoff(events, "2026-01-01")
    assert ok is True
    assert reason == ""


def test_selection_equal_cutoff_ok() -> None:
    events = [{"hypothesis_id": "H", "from_status": "", "to_status": "backlog",
               "reason_primary": "", "timestamp": "2026-01-01T00:00:00+00:00"}]
    ok, reason = selection_before_cutoff(events, "2026-01-01")
    assert ok is True


def test_selection_after_cutoff_detected() -> None:
    events = [{"hypothesis_id": "H", "from_status": "", "to_status": "backlog",
               "reason_primary": "", "timestamp": "2026-02-01T00:00:00+00:00"}]
    ok, reason = selection_before_cutoff(events, "2026-01-01")
    assert ok is False
    assert reason == "selection_after_cutoff"


# ---------------------------------------------------------------------------
# Unit: measurement window derivation / independence (P1-2)
# ---------------------------------------------------------------------------

def test_derive_measurement_window_uses_last_window_days_ts() -> None:
    panel_ts = [ts_at(i) for i in range(700)]
    window = derive_measurement_window(panel_ts, ts_at(209), WINDOW_DAYS)
    assert len(window) == WINDOW_DAYS
    assert ts_at(0) in window and ts_at(209) in window
    assert ts_at(210) not in window


def test_cross_cycle_windows_disjoint_ok() -> None:
    panel_ts = [ts_at(i) for i in range(700)]
    by_cycle = [
        [derive_measurement_window(panel_ts, ts_at(209), WINDOW_DAYS)],
        [derive_measurement_window(panel_ts, ts_at(419), WINDOW_DAYS)],
        [derive_measurement_window(panel_ts, ts_at(629), WINDOW_DAYS)],
    ]
    assert cross_cycle_windows_independent(by_cycle) is True


def test_cross_cycle_windows_overlap_detected() -> None:
    panel_ts = [ts_at(i) for i in range(700)]
    by_cycle = [
        [derive_measurement_window(panel_ts, ts_at(209), WINDOW_DAYS)],
        [derive_measurement_window(panel_ts, ts_at(300), WINDOW_DAYS)],
    ]
    assert cross_cycle_windows_independent(by_cycle) is False


# ---------------------------------------------------------------------------
# Integration: P1-1 selection-before-cutoff (through evaluate_claim)
# ---------------------------------------------------------------------------

def _three_runs_independent() -> list[tuple[str, list[float]]]:
    return [
        (ts_at(209), positive_ics()),
        (ts_at(419), positive_ics()),
        (ts_at(629), positive_ics()),
    ]


def _boundaries_for_independent() -> tuple[str, str, str]:
    return ("2026-02-10", "2026-03-15", "2026-04-20")


def test_selection_before_cutoff_claim_passes(tmp_path) -> None:
    cycle_db = make_cycle_db(tmp_path, boundaries=_boundaries_for_independent(),
                             data_cutoff=DATA_CUTOFF)
    lifecycle_db = make_lifecycle(tmp_path, "H-S1", "2025-12-01T00:00:00+00:00")
    submission = build_submission(tmp_path, "H-S1", data_cutoff=DATA_CUTOFF,
                                  window_end="2026-05-01", cycle_db=cycle_db)
    verdict = run_claim(tmp_path, submission, lifecycle_db, _three_runs_independent())
    assert verdict.status == "CLAIMED"


def test_selection_equal_cutoff_claim_passes(tmp_path) -> None:
    cycle_db = make_cycle_db(tmp_path, boundaries=_boundaries_for_independent(),
                             data_cutoff=DATA_CUTOFF)
    lifecycle_db = make_lifecycle(tmp_path, "H-S2", "2026-01-01T00:00:00+00:00")
    submission = build_submission(tmp_path, "H-S2", data_cutoff=DATA_CUTOFF,
                                  window_end="2026-05-01", cycle_db=cycle_db)
    verdict = run_claim(tmp_path, submission, lifecycle_db, _three_runs_independent())
    assert verdict.status == "CLAIMED"


def test_selection_after_cutoff_not_clamed(tmp_path) -> None:
    cycle_db = make_cycle_db(tmp_path, boundaries=_boundaries_for_independent(),
                             data_cutoff=DATA_CUTOFF)
    lifecycle_db = make_lifecycle(tmp_path, "H-S3", "2026-02-01T00:00:00+00:00")
    submission = build_submission(tmp_path, "H-S3", data_cutoff=DATA_CUTOFF,
                                  window_end="2026-05-01", cycle_db=cycle_db)
    verdict = run_claim(tmp_path, submission, lifecycle_db, _three_runs_independent())
    assert verdict.status == "NOT_CLAIMED"
    assert verdict.reason == "selection_after_cutoff"


def test_missing_selection_provenance_conservative(tmp_path) -> None:
    cycle_db = make_cycle_db(tmp_path, boundaries=_boundaries_for_independent(),
                             data_cutoff=DATA_CUTOFF)
    lifecycle_db = tmp_path / "empty_life.db"
    ledger = LifecycleLedger(lifecycle_db)
    ledger.close()
    submission = build_submission(tmp_path, "H-S4", data_cutoff=DATA_CUTOFF,
                                  window_end="2026-05-01", cycle_db=cycle_db)
    verdict = run_claim(tmp_path, submission, str(lifecycle_db),
                        _three_runs_independent())
    assert verdict.status == "NOT_CLAIMED"
    assert verdict.reason == "missing_selection_provenance"


# ---------------------------------------------------------------------------
# Integration: P1-2 measurement-window independence (through evaluate_claim)
# ---------------------------------------------------------------------------

def test_three_independent_windows_claim_passes(tmp_path) -> None:
    cycle_db = make_cycle_db(tmp_path, boundaries=_boundaries_for_independent(),
                             data_cutoff=DATA_CUTOFF)
    lifecycle_db = make_lifecycle(tmp_path, "H-W1", "2025-12-01T00:00:00+00:00")
    submission = build_submission(tmp_path, "H-W1", data_cutoff=DATA_CUTOFF,
                                  window_end="2026-05-01", cycle_db=cycle_db)
    verdict = run_claim(tmp_path, submission, lifecycle_db, _three_runs_independent())
    assert verdict.status == "CLAIMED"


def test_two_cycles_overlapping_windows_not_clamed(tmp_path) -> None:
    cycle_db = make_cycle_db(tmp_path, boundaries=_boundaries_for_independent(),
                             data_cutoff=DATA_CUTOFF)
    lifecycle_db = make_lifecycle(tmp_path, "H-W2", "2025-12-01T00:00:00+00:00")
    submission = build_submission(tmp_path, "H-W2", data_cutoff=DATA_CUTOFF,
                                  window_end="2026-05-01", cycle_db=cycle_db)
    runs = [
        (ts_at(209), positive_ics()),
        (ts_at(300), positive_ics()),
        (ts_at(629), positive_ics()),
    ]
    verdict = run_claim(tmp_path, submission, lifecycle_db, runs)
    assert verdict.status == "NOT_CLAIMED"
    assert verdict.reason == "overlapping_measurement_windows"


def test_identical_windows_rejected(tmp_path) -> None:
    cycle_db = make_cycle_db(
        tmp_path,
        boundaries=("2026-01-15", "2026-01-25", "2026-02-05"),
        data_cutoff=DATA_CUTOFF,
    )
    lifecycle_db = make_lifecycle(tmp_path, "H-W3", "2025-12-01T00:00:00+00:00")
    submission = build_submission(tmp_path, "H-W3", data_cutoff=DATA_CUTOFF,
                                  window_end="2026-02-10", cycle_db=cycle_db)
    runs = [
        (ts_at(10), positive_ics()),
        (ts_at(90), positive_ics()),
        (ts_at(150), positive_ics()),
    ]
    verdict = run_claim(tmp_path, submission, lifecycle_db, runs)
    assert verdict.status == "NOT_CLAIMED"
    assert verdict.reason == "overlapping_measurement_windows"


def test_adjacent_half_open_windows_pass(tmp_path) -> None:
    cycle_db = make_cycle_db(tmp_path, boundaries=_boundaries_for_independent(),
                             data_cutoff=DATA_CUTOFF)
    lifecycle_db = make_lifecycle(tmp_path, "H-W4", "2025-12-01T00:00:00+00:00")
    submission = build_submission(tmp_path, "H-W4", data_cutoff=DATA_CUTOFF,
                                  window_end="2026-05-01", cycle_db=cycle_db)
    verdict = run_claim(tmp_path, submission, lifecycle_db, _three_runs_independent())
    assert verdict.status == "CLAIMED"


def test_only_run_timestamp_differs_same_window_rejected(tmp_path) -> None:
    # Panel only covers 210 ts: any run <= ts_209 measures the same window.
    cycle_db = make_cycle_db(
        tmp_path,
        boundaries=("2026-01-15", "2026-01-25", "2026-02-05"),
        data_cutoff=DATA_CUTOFF,
    )
    lifecycle_db = make_lifecycle(tmp_path, "H-W5", "2025-12-01T00:00:00+00:00")
    submission = build_submission(tmp_path, "H-W5", data_cutoff=DATA_CUTOFF,
                                  window_end="2026-02-10", cycle_db=cycle_db)
    panel = tmp_path / "panel.db"
    make_panel(panel, n_ts=210)
    submission = ClaimSubmission(
        hypothesis_id="H-W5", claim_type="all", data_cutoff=DATA_CUTOFF,
        window_end="2026-02-10", universe_version=UNIVERSE_VERSION,
        fingerprint=FINGERPRINT, panel_db=str(panel),
        universe_dir=make_universe(tmp_path), cycle_db=cycle_db,
    )
    runs = [
        (ts_at(10), positive_ics()),
        (ts_at(90), positive_ics()),
        (ts_at(150), positive_ics()),
    ]
    verdict = run_claim(tmp_path, submission, lifecycle_db, runs)
    assert verdict.status == "NOT_CLAIMED"
    assert verdict.reason == "overlapping_measurement_windows"


def test_same_cycle_duplicate_run_still_duplicate(tmp_path) -> None:
    cycle_db = make_cycle_db(tmp_path, boundaries=_boundaries_for_independent(),
                             data_cutoff=DATA_CUTOFF)
    lifecycle_db = make_lifecycle(tmp_path, "H-W6", "2025-12-01T00:00:00+00:00")
    submission = build_submission(tmp_path, "H-W6", data_cutoff=DATA_CUTOFF,
                                  window_end="2026-05-01", cycle_db=cycle_db)
    runs = [
        (ts_at(209), positive_ics()),
        (ts_at(209), positive_ics()),
        (ts_at(419), positive_ics()),
        (ts_at(629), positive_ics()),
    ]
    verdict = run_claim(tmp_path, submission, lifecycle_db, runs)
    assert verdict.status == "NOT_CLAIMED"
    assert verdict.reason == "duplicate_runs_in_window"


def test_no_cross_cycle_pooling_150_60(tmp_path) -> None:
    cycle_db = make_cycle_db(tmp_path, boundaries=_boundaries_for_independent(),
                             data_cutoff=DATA_CUTOFF)
    lifecycle_db = make_lifecycle(tmp_path, "H-W7", "2025-12-01T00:00:00+00:00")
    submission = build_submission(tmp_path, "H-W7", data_cutoff=DATA_CUTOFF,
                                  window_end="2026-05-01", cycle_db=cycle_db)
    runs = [
        (ts_at(209), positive_ics()),
        (ts_at(419), positive_ics(150)),
        (ts_at(629), positive_ics()),
    ]
    verdict = run_claim(tmp_path, submission, lifecycle_db, runs)
    assert verdict.status == "INSUFFICIENT"
    assert verdict.reason == "insufficient_oos_cycles"


def test_three_cycles_two_windows_overlap_not_clamed(tmp_path) -> None:
    cycle_db = make_cycle_db(tmp_path, boundaries=_boundaries_for_independent(),
                             data_cutoff=DATA_CUTOFF)
    lifecycle_db = make_lifecycle(tmp_path, "H-W8", "2025-12-01T00:00:00+00:00")
    submission = build_submission(tmp_path, "H-W8", data_cutoff=DATA_CUTOFF,
                                  window_end="2026-05-01", cycle_db=cycle_db)
    runs = [
        (ts_at(209), positive_ics()),
        (ts_at(300), positive_ics()),
        (ts_at(629), positive_ics()),
    ]
    verdict = run_claim(tmp_path, submission, lifecycle_db, runs)
    assert verdict.status == "NOT_CLAIMED"
    assert verdict.reason == "overlapping_measurement_windows"


# ---------------------------------------------------------------------------
# Regressions
# ---------------------------------------------------------------------------

REAL_ARTIFACTS = (
    Path("data/factor_panel_phase10.db").is_file()
    and Path("data/phase10_r1/sigforge_evaluation.db").is_file()
)


@pytest.mark.skipif(not REAL_ARTIFACTS, reason="real Phase 10 artifacts absent")
def test_phase10_dry_run_still_insufficient(tmp_path) -> None:
    ledger = EvaluationLedger("data/phase10_r1/sigforge_evaluation.db")
    submission = ClaimSubmission(
        hypothesis_id="H-R1", claim_type="all", data_cutoff="2026-07-01",
        window_end="2026-08-05", universe_version=UNIVERSE_VERSION,
        fingerprint=FINGERPRINT, panel_db="data/factor_panel_phase10.db",
    )
    verdict = evaluate_claim(
        submission,
        ledger,
        expected_direction="long",
        falsifiable_ic_range=(-0.02, 0.02),
        lifecycle_db="data/phase10_r1/alpha_lifecycle.db",
    )
    assert verdict.status == "INSUFFICIENT"
    assert verdict.reason == "insufficient_oos_cycles"


@pytest.mark.skipif(not REAL_ARTIFACTS, reason="real Phase 10 artifacts absent")
def test_phase10_files_byte_identical(tmp_path) -> None:
    eval_copy = tmp_path / "eval.db"
    shutil.copy2("data/phase10_r1/sigforge_evaluation.db", eval_copy)
    before = hashlib.sha256(eval_copy.read_bytes()).hexdigest()
    from sigforge.layer7_evolution.alpha.cycle_boundary import (
        read_lifecycle_events_readonly,
    )

    read_lifecycle_events_readonly(str(eval_copy), "H-X")
    assert hashlib.sha256(eval_copy.read_bytes()).hexdigest() == before
