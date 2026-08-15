"""Tests for ClaimVerdict + claim evaluation orchestration (ADR-0514 / EP1 Phase 11 I5).

Covers: verdict states, zero-write, report artifacts, claim-type
short-circuits, the positive CLAIMED path (3 complete OOS windows), and the
HG-4 Phase 10 real dry-run (INSUFFICIENT(insufficient_oos_cycles), never
CLAIMED, never mutating historical evidence).
"""

from __future__ import annotations

import json
import math
import hashlib
import shutil
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from sigforge.layer7_evolution.alpha.hypothesis_registry import AlphaHypothesis
from sigforge.layer7_evolution.alpha.lifecycle import LifecycleLedger
from sigforge.layer7_evolution.alpha.claim_evidence import ClaimSubmission
from sigforge.layer7_evolution.alpha.claim_verdict import (
    ClaimVerdict,
    HR_C2_STATEMENT,
    evaluate_claim,
    write_report,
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
    hypothesis_id: str,
    ts: str,
    ics: list[float],
    *,
    source: str = "measured",
    verdict_status: str = "passed",
) -> ValidationEvidence:
    return ValidationEvidence(
        hypothesis_id=hypothesis_id,
        ic_mean=sum(ics) / len(ics),
        ic_ir=0.5,
        sample_n=len(ics),
        verdict_status=verdict_status,
        judgment="validated",
        ic_method="cross_sectional_pearson",
        factor_id="ret_4h",
        normalized_ic_mean=sum(ics) / len(ics),
        falsifiable_ic_range=(-0.02, 0.02),
        ic_series=list(ics),
        timestamp=ts,
        declared_regime="all",
        measured_regime="all",
        measurement_source=source,
    )


def submission(**overrides) -> ClaimSubmission:
    kwargs = dict(
        hypothesis_id="H-T",
        claim_type="all",
        data_cutoff="2026-01-01",
        window_end="2026-06-01",
        universe_version=REAL_UNIVERSE,
        fingerprint=REAL_FINGERPRINT,
        panel_db=REAL_PANEL,
    )
    kwargs.update(overrides)
    return ClaimSubmission(**kwargs)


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


def make_panel(db_path: Path, *, symbols: tuple[str, ...] = PANEL_SYMBOLS) -> None:
    import sqlite3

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
        for i in range(700):
            ts = (start + timedelta(hours=i * 4)).isoformat()
            for symbol in symbols:
                conn.execute(
                    "INSERT OR REPLACE INTO factor_values VALUES (?, 'binance', ?, 'ret_4h', ?, 'fast')",
                    (ts, symbol, 0.01),
                )
        conn.commit()
    finally:
        conn.close()


def local_submission(tmp_path, **overrides) -> ClaimSubmission:
    """Self-contained submission: tmp universe contract + tmp factor panel."""
    universe_dir = make_universe(tmp_path)
    panel = Path(tmp_path) / "panel.db"
    make_panel(panel)
    kwargs = dict(
        hypothesis_id="H-T",
        claim_type="all",
        data_cutoff="2026-01-01",
        window_end="2026-06-01",
        universe_version=UNIVERSE_VERSION,
        fingerprint=FINGERPRINT,
        panel_db=str(panel),
        universe_dir=str(universe_dir),
        cycle_db="",
    )
    kwargs.update(overrides)
    return ClaimSubmission(**kwargs)


def make_cycle_db(tmp_path, *, name: str = "alpha_cycle.db") -> str:
    """Three ADVANCED cycles covering (2026-01-02 .. 2026-04-01)."""
    from sigforge.layer7_evolution.alpha.cycle_ledger import (
        CYCLE_STATUS_ADVANCED,
        CycleEvent,
        CycleLedger,
    )

    path = tmp_path / name
    if path.exists():
        path.unlink()
    ledger = CycleLedger(path)
    events = [
        ("B3C-1", None, "2026-02-01"),
        ("B3C-2", "2026-02-01", "2026-03-01"),
        ("B3C-3", "2026-03-01", "2026-04-01"),
    ]
    for index, (cycle_id, cycle_start, boundary) in enumerate(events, start=1):
        ledger.append(
            CycleEvent(
                cycle_id=cycle_id,
                status=CYCLE_STATUS_ADVANCED,
                cycle_start=cycle_start,
                boundary=boundary,
                advanced_at=f"2026-01-01T00:{index:02d}:00+00:00",
            )
        )
    ledger.close()
    return str(tmp_path / name)


def test_verdict_states() -> None:
    for status in ("CLAIMED", "NOT_CLAIMED", "INSUFFICIENT", "FALSIFIED"):
        verdict = ClaimVerdict(hypothesis_id="H", status=status, reason="r")  # type: ignore[arg-type]
        assert verdict.status == status
        payload = verdict.to_dict()
        assert payload["status"] == status
        assert payload["hr_c2"] == HR_C2_STATEMENT


def test_zero_write(tmp_path) -> None:
    ledger = EvaluationLedger(tmp_path / "eval.db")
    record_validation_evidence(
        ledger,
        make_evidence("H-T", "2026-01-02T00:00:00+00:00", [0.05] * 210),
        trace_id="t1",
        regime="all",
    )
    before = ledger.count()
    subs = tmp_path / "subs"
    verdict = evaluate_claim(
        local_submission(tmp_path), ledger, submissions_dir=subs, record=False
    )
    assert ledger.count() == before
    assert not list(subs.glob("*.json"))
    assert verdict.status in ("INSUFFICIENT", "NOT_CLAIMED", "FALSIFIED")


def test_report_json_and_md(tmp_path) -> None:
    verdict = ClaimVerdict(
        hypothesis_id="H-T",
        status="INSUFFICIENT",
        reason="insufficient_oos_cycles",
        generated_at="2026-08-05T00:00:00+00:00",
    )
    json_path, md_path = write_report(verdict, tmp_path)
    assert json_path.is_file()
    assert md_path.is_file()
    payload = json.loads(json_path.read_text(encoding="utf-8"))
    assert payload["status"] == "INSUFFICIENT"
    assert "HR-C2" in md_path.read_text(encoding="utf-8")


def test_insufficient_and_falsified_reports_independent(tmp_path) -> None:
    insufficient = ClaimVerdict(
        hypothesis_id="H1",
        status="INSUFFICIENT",
        reason="x",
        generated_at="2026-08-05T00:00:01+00:00",
    )
    falsified = ClaimVerdict(
        hypothesis_id="H2",
        status="FALSIFIED",
        reason="y",
        generated_at="2026-08-05T00:00:02+00:00",
    )
    first, _ = write_report(insufficient, tmp_path)
    second, _ = write_report(falsified, tmp_path)
    assert first != second
    assert first.name.startswith("H1-")
    assert second.name.startswith("H2-")


def test_short_circuits(tmp_path) -> None:
    ledger = EvaluationLedger(tmp_path / "eval.db")
    per_regime = evaluate_claim(submission(claim_type="per_regime"), ledger)
    assert (per_regime.status, per_regime.reason) == (
        "INSUFFICIENT",
        "regime_slice_evidence_missing",
    )
    cross_regime = evaluate_claim(submission(claim_type="cross_regime"), ledger)
    assert (cross_regime.status, cross_regime.reason) == (
        "INSUFFICIENT",
        "cross_regime_evidence_missing",
    )
    event_risk = evaluate_claim(submission(), ledger, effective_regime="event_risk")
    # Node 4: regime is state-only; event_risk string no longer short-circuits.
    assert event_risk.reason != "news_pit_missing"


@pytest.mark.skipif(
    not REAL_ARTIFACTS,
    reason="real Phase 10 artifacts absent (CI checkout has no data/)",
)
def test_phase10_dry_run_insufficient_oos_cycles() -> None:
    ledger = EvaluationLedger("data/phase10_r1/sigforge_evaluation.db")
    claim = ClaimSubmission(
        hypothesis_id="H-R1",
        claim_type="all",
        data_cutoff="2026-07-01",
        window_end="2026-08-05",
        universe_version=REAL_UNIVERSE,
        fingerprint=REAL_FINGERPRINT,
        panel_db=REAL_PANEL,
    )
    verdict = evaluate_claim(
        claim,
        ledger,
        expected_direction="long",
        falsifiable_ic_range=(-0.02, 0.02),
        lifecycle_db="data/phase10_r1/alpha_lifecycle.db",
    )
    assert verdict.status == "INSUFFICIENT"
    assert verdict.reason == "insufficient_oos_cycles"


def test_clamed_with_three_complete_windows(tmp_path) -> None:
    ledger = EvaluationLedger(tmp_path / "eval.db")
    ics = [0.05 + 0.001 * math.sin(i) for i in range(210)]
    for ts in (
        "2026-01-02T00:00:00+00:00",
        "2026-02-06T00:00:00+00:00",
        "2026-03-13T00:00:00+00:00",
    ):
        record_validation_evidence(
            ledger,
            make_evidence("H-T", ts, ics),
            trace_id=f"t-{ts[:10]}",
            regime="all",
        )
    lifecycle_db = _seed_lifecycle(tmp_path)
    subs = tmp_path / "subs"
    verdict = evaluate_claim(
        local_submission(tmp_path, cycle_db=make_cycle_db(tmp_path)),
        ledger,
        expected_direction="long",
        falsifiable_ic_range=(-0.02, 0.02),
        lifecycle_db=lifecycle_db,
        submissions_dir=subs,
        record=True,
    )
    assert verdict.status == "CLAIMED", verdict.to_dict()
    assert verdict.complete_windows == 3
    assert len(list(subs.glob("*.json"))) == 1


def _seed_lifecycle(tmp_path, *, hypothesis_id: str = "H-T", terminal_reason: str | None = None) -> str:
    """Register H-T (creation <= Phase 12 data_cutoff); optionally kill it."""
    db = tmp_path / "life.db"
    ledger = LifecycleLedger(db)
    from sigforge.layer7_evolution.alpha.lifecycle import (
        HypothesisTransitionEvent,
        TransitionReason,
    )

    ledger.append(
        HypothesisTransitionEvent(
            hypothesis_id=hypothesis_id,
            from_status="",
            to_status="backlog",
            reason=TransitionReason(primary="", evidence="initial registration"),
            timestamp="2025-12-01T00:00:00+00:00",
        )
    )
    if terminal_reason is not None:
        ledger.append(
            HypothesisTransitionEvent(
                hypothesis_id=hypothesis_id,
                from_status="backlog",
                to_status="killed",
                reason=TransitionReason(
                    primary=terminal_reason, evidence="gate verdict=killed"
                ),
                timestamp="2026-01-15T00:00:00+00:00",
            )
        )
    ledger.close()
    return str(db)


def _seed_three_positive_runs(tmp_path) -> EvaluationLedger:
    ledger = EvaluationLedger(tmp_path / "eval.db")
    ics = [0.05 + 0.001 * math.sin(i) for i in range(210)]
    for ts in (
        "2026-01-02T00:00:00+00:00",
        "2026-02-06T00:00:00+00:00",
        "2026-03-13T00:00:00+00:00",
    ):
        record_validation_evidence(
            ledger,
            make_evidence("H-T", ts, ics),
            trace_id=f"t-{ts[:10]}",
            regime="all",
        )
    return ledger


def test_killed_terminal_cannot_be_clamed(tmp_path) -> None:
    lifecycle_db = _seed_lifecycle(tmp_path, terminal_reason="IC_BELOW_RANGE")
    ledger = _seed_three_positive_runs(tmp_path)
    subs = tmp_path / "subs"
    verdict = evaluate_claim(
        local_submission(tmp_path, cycle_db=make_cycle_db(tmp_path)),
        ledger,
        expected_direction="long",
        falsifiable_ic_range=(-0.02, 0.02),
        lifecycle_db=lifecycle_db,
        submissions_dir=subs,
        record=True,
    )
    assert verdict.status == "NOT_CLAIMED", verdict.to_dict()
    assert verdict.reason == "terminal_hypothesis"


def test_decay_terminal_blocks_clamed(tmp_path) -> None:
    lifecycle_db = _seed_lifecycle(tmp_path, terminal_reason="DECAY")
    ledger = _seed_three_positive_runs(tmp_path)
    verdict = evaluate_claim(
        local_submission(tmp_path, cycle_db=make_cycle_db(tmp_path)),
        ledger,
        expected_direction="long",
        falsifiable_ic_range=(-0.02, 0.02),
        lifecycle_db=lifecycle_db,
        submissions_dir=tmp_path / "subs",
        record=True,
    )
    assert verdict.status == "NOT_CLAIMED"
    assert verdict.reason == "terminal_hypothesis"


def test_terminal_evidence_blocks_clamed(tmp_path) -> None:
    ledger = EvaluationLedger(tmp_path / "eval.db")
    ics = [0.05 + 0.001 * math.sin(i) for i in range(210)]
    for ts in (
        "2026-01-02T00:00:00+00:00",
        "2026-02-06T00:00:00+00:00",
        "2026-03-13T00:00:00+00:00",
    ):
        record_validation_evidence(
            ledger,
            make_evidence("H-T", ts, ics, verdict_status="killed"),
            trace_id=f"t-{ts[:10]}",
            regime="all",
        )
    verdict = evaluate_claim(
        local_submission(tmp_path, cycle_db=make_cycle_db(tmp_path)),
        ledger,
        expected_direction="long",
        falsifiable_ic_range=(-0.02, 0.02),
        submissions_dir=tmp_path / "subs",
        record=True,
    )
    assert verdict.status == "NOT_CLAIMED"
    assert verdict.reason == "terminal_evidence"


def test_clamed_requires_lifecycle_and_submission(tmp_path) -> None:
    ledger = _seed_three_positive_runs(tmp_path)
    lifecycle_db = _seed_lifecycle(tmp_path)
    verdict = evaluate_claim(
        local_submission(tmp_path, cycle_db=make_cycle_db(tmp_path)),
        ledger,
        expected_direction="long",
        falsifiable_ic_range=(-0.02, 0.02),
        lifecycle_db=lifecycle_db,
        submissions_dir=tmp_path / "subs",
        record=False,
    )
    assert verdict.status == "NOT_CLAIMED"
    assert verdict.reason == "missing_claim_evidence"

    without_lifecycle = evaluate_claim(
        local_submission(tmp_path, cycle_db=make_cycle_db(tmp_path)),
        ledger,
        expected_direction="long",
        falsifiable_ic_range=(-0.02, 0.02),
        submissions_dir=tmp_path / "subs2",
        record=True,
    )
    assert without_lifecycle.status == "NOT_CLAIMED"
    assert without_lifecycle.reason == "missing_claim_evidence"


def test_duplicate_runs_in_window_not_clamed(tmp_path) -> None:
    ledger = EvaluationLedger(tmp_path / "eval.db")
    ics = [0.05 + 0.001 * math.sin(i) for i in range(210)]
    # Two runs in window 1 + one run in each of windows 2 and 3.
    for index, ts in enumerate((
        "2026-01-02T00:00:00+00:00",
        "2026-01-02T00:00:00+00:00",
        "2026-02-06T00:00:00+00:00",
        "2026-03-13T00:00:00+00:00",
    )):
        record_validation_evidence(
            ledger,
            make_evidence("H-T", ts, ics),
            trace_id=f"t-{ts.replace(':', '')[:14]}-{index}",
            regime="all",
        )
    lifecycle_db = _seed_lifecycle(tmp_path)
    verdict = evaluate_claim(
        local_submission(tmp_path, cycle_db=make_cycle_db(tmp_path)),
        ledger,
        expected_direction="long",
        falsifiable_ic_range=(-0.02, 0.02),
        lifecycle_db=lifecycle_db,
        submissions_dir=tmp_path / "subs",
        record=True,
    )
    assert verdict.status == "NOT_CLAIMED"
    assert verdict.reason == "duplicate_runs_in_window"


def test_phase10_copies_byte_identical_through_claim(tmp_path) -> None:
    """Adversarial: arbitrary existing SQLite (incl. Phase 10 copies) passed as
    cycle_db / lifecycle_db must remain byte-identical (ZERO-WRITE)."""
    if not REAL_ARTIFACTS:
        pytest.skip("real Phase 10 artifacts absent (CI)")

    eval_copy = tmp_path / "eval.db"
    life_copy = tmp_path / "life.db"
    shutil.copy2("data/phase10_r1/sigforge_evaluation.db", eval_copy)
    shutil.copy2("data/phase10_r1/alpha_lifecycle.db", life_copy)

    def digest(path: Path) -> str:
        return hashlib.sha256(path.read_bytes()).hexdigest()

    before_eval = digest(eval_copy)
    before_life = digest(life_copy)
    ledger = EvaluationLedger(str(eval_copy))
    claim = ClaimSubmission(
        hypothesis_id="H-R1",
        claim_type="all",
        data_cutoff="2026-07-01",
        window_end="2026-08-05",
        universe_version=REAL_UNIVERSE,
        fingerprint=REAL_FINGERPRINT,
        panel_db=REAL_PANEL,
        cycle_db=str(eval_copy),
    )
    verdict = evaluate_claim(
        claim,
        ledger,
        expected_direction="long",
        falsifiable_ic_range=(-0.02, 0.02),
        lifecycle_db=str(life_copy),
    )
    assert verdict.status in ("NOT_CLAIMED", "INSUFFICIENT")
    assert digest(eval_copy) == before_eval
    assert digest(life_copy) == before_life
