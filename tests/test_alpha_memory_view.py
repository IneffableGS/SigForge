"""Tests for M2-b Evidence Memory View (A2 v0.1 · ADR-EP1 AD-5)."""
from __future__ import annotations

from pathlib import Path

import pytest

from sigforge.layer7_evolution.alpha.governance import GateVerdict
from sigforge.layer7_evolution.alpha.hypothesis_registry import HypothesisRegistry
from sigforge.layer7_evolution.alpha.lifecycle import LifecycleLedger
from sigforge.layer7_evolution.alpha.memory import (
    DeathCause,
    HypothesisMemory,
    ValidationEvidence,
    build_memory_view,
    cycle_digest,
    death_ledger,
    death_ledger_by_reason,
    death_ledger_by_regime,
    death_ledger_by_source,
    load_validation_evidence,
    record_validation_evidence,
)
from sigforge.layer7_evolution.alpha.pruning import PruningConfig
from sigforge.layer7_evolution.alpha.scorecard import AlphaScorecard, build_scorecard
from sigforge.layer7_evolution.alpha.spec import SourceSpec, ValidationSpec
from sigforge.layer7_evolution.ledger import EvaluationLedger


def _evidence(
    hypothesis_id: str,
    *,
    ic_mean: float,
    verdict_status: str,
    judgment: str | None,
    normalized_ic_mean: float | None = None,
    ic_series: list[float] | None = None,
    timestamp: str = "2026-08-03T00:00:00+00:00",
) -> ValidationEvidence:
    return ValidationEvidence(
        hypothesis_id=hypothesis_id,
        ic_mean=ic_mean,
        ic_ir=0.5,
        sample_n=210,
        verdict_status=verdict_status,
        judgment=judgment,
        ic_method="cross_sectional_pearson",
        factor_id="probe",
        normalized_ic_mean=ic_mean if normalized_ic_mean is None else normalized_ic_mean,
        normalized_ic_ir=0.5,
        falsifiable_ic_range=(-0.02, 0.02),
        ic_series=ic_series,
        timestamp=timestamp,
    )


def _seed_registry(tmp_path: Path) -> tuple[HypothesisRegistry, LifecycleLedger, EvaluationLedger]:
    lifecycle = LifecycleLedger(tmp_path / "lifecycle.db")
    registry = HypothesisRegistry(ledger=lifecycle)

    h01 = registry.get("H01")
    h02 = registry.get("H02")
    h05 = registry.get("H05")
    assert h01 and h02 and h05

    registry.update_status("H01", "validating", reason_primary="SAMPLE_INSUFFICIENT",
                           evidence="n=50 < 200")
    registry.update_status("H01", "passed", reason_primary="GATE_PASSED",
                           evidence="gate verdict=passed")
    registry.update_status("H02", "validating", reason_primary="SAMPLE_INSUFFICIENT",
                           evidence="n=100 < 200")
    registry.update_status("H02", "killed", reason_primary="IC_BELOW_RANGE",
                           evidence="gate verdict=killed; failed_checks=[falsifiable_ic_range]")
    registry.update_status("H05", "killed", reason_primary="REGIME_MISMATCH",
                           evidence="IC positive (wrong direction) in event_risk")

    evaluation = EvaluationLedger(tmp_path / "eval.db")
    record_validation_evidence(
        evaluation,
        _evidence("H01", ic_mean=0.1848, verdict_status="passed", judgment="validated",
                  ic_series=[0.1, 0.2, 0.3]),
        trace_id="val-h01",
    )
    record_validation_evidence(
        evaluation,
        _evidence("H02", ic_mean=0.0062, verdict_status="killed", judgment="falsified",
                  ic_series=[0.0, 0.01, -0.005]),
        trace_id="val-h02",
    )
    record_validation_evidence(
        evaluation,
        _evidence("H05", ic_mean=0.05, verdict_status="killed", judgment="falsified",
                  normalized_ic_mean=-0.05, ic_series=[0.04, 0.06, 0.05]),
        trace_id="val-h05",
    )
    # gate snapshots: H02 kill-heavy window -> pruning downgrade proposal
    for seq in range(10):
        evaluation.append(
            trace_id=f"snap-h02-{seq}",
            symbol="BTCUSDT",
            kind="alpha_gate_snapshot",
            payload={"hypothesis_id": "H02", "status": "killed" if seq < 7 else "passed"},
        )
    return registry, lifecycle, evaluation


class TestValidationEvidence:
    def test_from_validation_preserves_raw_and_normalized(self):
        hypothesis = HypothesisRegistry().get("H05")
        spec = ValidationSpec(
            hypothesis=hypothesis,
            source_spec=SourceSpec.for_signal("news_sentiment"),
            policy=__import__("sigforge.layer7_evolution.alpha.policy", fromlist=["ValidationPolicy"]).ValidationPolicy(),
        )
        card = build_scorecard(
            hypothesis_id="H05",
            ics=[-0.03, -0.04, -0.02],
            window_returns=[0.01, 0.02, 0.015],
            is_oos="OOS",
        )
        verdict = GateVerdict(status="passed", judgment="validated")
        evidence = ValidationEvidence.from_validation(
            hypothesis=hypothesis, card=card, verdict=verdict, spec=spec
        )
        assert evidence.ic_mean == pytest.approx(-0.03)  # raw preserved
        assert evidence.normalized_ic_mean == pytest.approx(0.03)  # SHORT negated in canonical domain
        assert evidence.ic_series == [-0.03, -0.04, -0.02]
        assert evidence.verdict_status == "passed"

    def test_record_load_roundtrip(self, tmp_path):
        ledger = EvaluationLedger(tmp_path / "eval.db")
        original = _evidence("H01", ic_mean=0.18, verdict_status="passed", judgment="validated",
                             ic_series=[0.1, 0.2])
        record_validation_evidence(ledger, original, trace_id="rt-1")
        loaded = load_validation_evidence(ledger)
        assert list(loaded.keys()) == ["H01"]
        restored = loaded["H01"][0]
        assert restored.ic_mean == 0.18
        assert restored.ic_series == [0.1, 0.2]
        assert restored.judgment == "validated"
        assert restored.factor_id == "probe"


class TestMemoryView:
    def test_assembles_evidence_chain(self, tmp_path):
        registry, lifecycle, evaluation = _seed_registry(tmp_path)
        view = build_memory_view(registry, evaluation_ledger=evaluation)

        by_id = {m.hypothesis_id: m for m in view}
        assert set(by_id) == {"H01", "H02", "H03", "H04", "H05"}

        h01 = by_id["H01"]
        assert h01.current_status == "passed"
        assert [e.to_status for e in h01.lifecycle] == ["backlog", "validating", "passed"]
        assert len(h01.validation) == 1
        assert h01.validation[0].judgment == "validated"
        assert h01.validation[0].ic_series == [0.1, 0.2, 0.3]
        assert h01.death_cause is None

        h02 = by_id["H02"]
        assert h02.current_status == "killed"
        assert h02.death_cause is not None
        assert h02.death_cause.reason_primary == "IC_BELOW_RANGE"
        assert h02.death_cause.ic_mean == 0.0062
        assert h02.pruning is not None
        assert h02.pruning.should_downgrade is True
        assert h02.pruning.kill_count == 7

    def test_validation_evidence_ordered(self, tmp_path):
        registry, lifecycle, evaluation = _seed_registry(tmp_path)
        record_validation_evidence(
            evaluation,
            _evidence("H01", ic_mean=0.10, verdict_status="backlog", judgment="insufficient_evidence",
                      timestamp="2026-08-01T00:00:00+00:00"),
            trace_id="val-h01-early",
        )
        view = build_memory_view(registry, evaluation_ledger=evaluation)
        h01 = next(m for m in view if m.hypothesis_id == "H01")
        assert [v.ic_mean for v in h01.validation] == [0.1848, 0.10]  # ledger append order

    def test_decay_provider_attached(self, tmp_path):
        registry, lifecycle, evaluation = _seed_registry(tmp_path)
        view = build_memory_view(
            registry,
            evaluation_ledger=evaluation,
            decay_provider=lambda hyp: {"symbol": "BTC/USDT", "decay": 0.12}
            if hyp.hypothesis_id == "H01" else None,
        )
        h01 = next(m for m in view if m.hypothesis_id == "H01")
        assert h01.decay == {"symbol": "BTC/USDT", "decay": 0.12}
        h02 = next(m for m in view if m.hypothesis_id == "H02")
        assert h02.decay is None

    def test_view_is_read_only(self, tmp_path):
        registry, lifecycle, evaluation = _seed_registry(tmp_path)
        lifecycle_count = lifecycle.count()
        # evaluation ledger row count
        with __import__("sqlite3").connect(evaluation.db_path) as conn:
            eval_count = conn.execute("SELECT COUNT(*) FROM evaluation_entries").fetchone()[0]

        build_memory_view(registry, evaluation_ledger=evaluation)
        build_memory_view(registry, evaluation_ledger=evaluation)

        assert lifecycle.count() == lifecycle_count
        with __import__("sqlite3").connect(evaluation.db_path) as conn:
            assert conn.execute("SELECT COUNT(*) FROM evaluation_entries").fetchone()[0] == eval_count


class TestDeathLedger:
    def test_death_ledger_by_reason_source_regime(self, tmp_path):
        registry, lifecycle, evaluation = _seed_registry(tmp_path)
        view = build_memory_view(registry, evaluation_ledger=evaluation)

        by_reason = death_ledger_by_reason(view)
        assert set(by_reason.keys()) == {"IC_BELOW_RANGE", "REGIME_MISMATCH"}
        assert sorted(c.hypothesis_id for c in by_reason["IC_BELOW_RANGE"]) == ["H02"]
        assert sorted(c.hypothesis_id for c in by_reason["REGIME_MISMATCH"]) == ["H05"]

        by_source = death_ledger_by_source(view)
        assert sorted(c.hypothesis_id for c in by_source["ob_imbalance"]) == ["H02"]
        assert sorted(c.hypothesis_id for c in by_source["news_sentiment"]) == ["H05"]

        by_regime = death_ledger_by_regime(view)
        assert sorted(c.hypothesis_id for c in by_regime["all"]) == ["H02"]
        assert sorted(c.hypothesis_id for c in by_regime["event_risk"]) == ["H05"]

        causes = death_ledger(view)
        assert len(causes) == 2
        assert all(isinstance(c, DeathCause) for c in causes)

    def test_death_cause_carries_original_ic_evidence(self, tmp_path):
        registry, lifecycle, evaluation = _seed_registry(tmp_path)
        view = build_memory_view(registry, evaluation_ledger=evaluation)
        h05 = next(m for m in view if m.hypothesis_id == "H05")
        assert h05.death_cause is not None
        assert h05.death_cause.ic_mean == 0.05          # raw evidence
        assert h05.death_cause.normalized_ic_mean == -0.05  # SHORT canonical (wrong direction)


class TestCycleDigest:
    def test_digest_counts(self, tmp_path):
        registry, lifecycle, evaluation = _seed_registry(tmp_path)
        view = build_memory_view(registry, evaluation_ledger=evaluation)
        digest = cycle_digest(view)
        assert digest["total"] == 5
        assert digest["passed"] == ["H01"]
        assert digest["killed"] == ["H02", "H05"]
        assert digest["backlog"] == ["H03", "H04"]
        assert digest["death_reasons"] == {
            "IC_BELOW_RANGE": ["H02"],
            "REGIME_MISMATCH": ["H05"],
        }

    def test_digest_cycle_start_filters_by_terminal_event(self, tmp_path):
        registry, lifecycle, evaluation = _seed_registry(tmp_path)
        view = build_memory_view(registry, evaluation_ledger=evaluation)
        # nothing happened after cycle_start -> no cycle members
        digest = cycle_digest(view, cycle_start="2099-01-01T00:00:00+00:00")
        assert digest["total"] == 5
        assert digest["passed"] == []
        assert digest["killed"] == []
        assert digest["backlog"] == []