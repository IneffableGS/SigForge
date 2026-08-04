"""Tests for ClaimVerdict + claim evaluation orchestration (ADR-0514 / EP1 Phase 11 I5).

Covers: verdict states, zero-write, report artifacts, claim-type
short-circuits, the positive CLAIMED path (3 complete OOS windows), and the
HG-4 Phase 10 real dry-run (INSUFFICIENT(insufficient_oos_cycles), never
CLAIMED, never mutating historical evidence).
"""

from __future__ import annotations

import json
import math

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


def make_evidence(
    hypothesis_id: str,
    ts: str,
    ics: list[float],
    *,
    source: str = "measured",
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
    verdict = evaluate_claim(submission(), ledger, submissions_dir=subs, record=False)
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
    assert (event_risk.status, event_risk.reason) == ("INSUFFICIENT", "news_pit_missing")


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
    verdict = evaluate_claim(
        submission(),
        ledger,
        expected_direction="long",
        falsifiable_ic_range=(-0.02, 0.02),
    )
    assert verdict.status == "CLAIMED", verdict.to_dict()
    assert verdict.complete_windows == 3
