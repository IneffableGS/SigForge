"""D031 batch - P0-A measured edge resolution tests (fail/pass matrix)."""

from __future__ import annotations

from pathlib import Path

import pytest

from sigforge.layer7_evolution.alpha.measured_edge import (
    load_latest_measured_validation,
    resolve_measured_edge,
)
from sigforge.layer7_evolution.alpha.memory import (
    ValidationEvidence,
    load_validation_evidence,
    record_validation_evidence,
)
from sigforge.layer7_evolution.ledger import EvaluationLedger
from tests.alpha_test_clock import freeze_alpha_clock, iso_before


HYP = "ob_alpha_v1"


@pytest.fixture(autouse=True)
def _freeze_alpha_freshness_clock(monkeypatch) -> None:
    """Stamp freshness fixtures relative to the fixed TEST_NOW clock."""
    freeze_alpha_clock(monkeypatch)


def _record(
    *,
    hypothesis_id: str = HYP,
    measurement_source: str = "measured",
    window_returns: tuple[float, ...] | None = (0.0025,) * 20,
    sample_n: int = 20,
    timestamp: str = iso_before(days=5),
    window_returns_source: str = "signal_bucket_mean_v0.1",
) -> dict:
    return {
        "hypothesis_id": hypothesis_id,
        "measurement_source": measurement_source,
        "sample_n": sample_n,
        "window_returns": list(window_returns) if window_returns is not None else None,
        "window_returns_source": window_returns_source,
        "timestamp": timestamp,
    }


def test_valid_measured_edge_resolves() -> None:
    edge = resolve_measured_edge(_record(), hypothesis_id=HYP)
    assert edge is not None
    assert edge.edge_bps == pytest.approx(25.0)
    assert edge.hypothesis_id == HYP
    assert edge.source == "alpha_validation"
    assert edge.derivation == "oos_window_returns_mean_v0.1"
    assert edge.sample_n == 20
    assert edge.mean_return_pct == pytest.approx(0.25)
    assert edge.provenance["measurement_source"] == "measured"
    assert edge.provenance["window_returns_count"] == 20


def test_no_record_fails_closed() -> None:
    assert resolve_measured_edge(None, hypothesis_id=HYP) is None


def test_injected_evidence_fails_closed() -> None:
    assert (
        resolve_measured_edge(
            _record(measurement_source="injected"),
            hypothesis_id=HYP,
        )
        is None
    )


def test_hypothesis_mismatch_fails_closed() -> None:
    assert (
        resolve_measured_edge(_record(hypothesis_id="other"), hypothesis_id=HYP)
        is None
    )


def test_missing_window_returns_fails_closed() -> None:
    assert (
        resolve_measured_edge(
            _record(window_returns=None, window_returns_source=""),
            hypothesis_id=HYP,
        )
        is None
    )


def test_non_finite_window_returns_fails_closed() -> None:
    assert (
        resolve_measured_edge(
            _record(window_returns=(0.001, float("nan"))),
            hypothesis_id=HYP,
        )
        is None
    )


def test_insufficient_samples_fails_closed() -> None:
    assert (
        resolve_measured_edge(
            _record(sample_n=5, window_returns=(0.00125,) * 5),
            hypothesis_id=HYP,
        )
        is None
    )


def test_stale_evidence_fails_closed() -> None:
    stale = iso_before(days=90)
    assert (
        resolve_measured_edge(
            _record(timestamp=stale),
            hypothesis_id=HYP,
            max_age_days=30,
        )
        is None
    )


def test_edge_below_threshold_fails_closed() -> None:
    low = (0.0005,) * 20  # 5 bps < 8 bps
    assert (
        resolve_measured_edge(
            _record(window_returns=low),
            hypothesis_id=HYP,
            min_edge_bps=8.0,
        )
        is None
    )


def test_provenance_incomplete_fails_closed() -> None:
    assert (
        resolve_measured_edge(
            _record(window_returns_source=""),
            hypothesis_id=HYP,
        )
        is None
    )


def test_load_latest_picks_measured_for_hypothesis(tmp_path: Path) -> None:
    ledger = EvaluationLedger(tmp_path / "eval.db")
    ledger.append(
        trace_id="old",
        symbol="BTC/USDT",
        kind="alpha_validation",
        payload=_record(timestamp=iso_before(days=30)),
    )
    ledger.append(
        trace_id="latest",
        symbol="BTC/USDT",
        kind="alpha_validation",
        payload=_record(
            timestamp=iso_before(days=5),
            window_returns=(0.0025,) * 20,
        ),
    )
    ledger.append(
        trace_id="injected",
        symbol="BTC/USDT",
        kind="alpha_validation",
        payload=_record(
            measurement_source="injected",
            timestamp=iso_before(days=4),
        ),
    )
    ledger.append(
        trace_id="other",
        symbol="BTC/USDT",
        kind="alpha_validation",
        payload=_record(
            hypothesis_id="other_hyp",
            timestamp=iso_before(days=4),
        ),
    )
    loaded = load_latest_measured_validation(ledger, HYP)
    assert loaded is not None
    assert loaded["_evidence_trace_id"] == "latest"
    edge = resolve_measured_edge(loaded, hypothesis_id=HYP)
    assert edge is not None
    assert edge.edge_bps == pytest.approx(25.0)


def test_load_latest_missing_ledger_fails_closed(tmp_path: Path) -> None:
    ledger = EvaluationLedger(tmp_path / "empty.db")
    assert load_latest_measured_validation(ledger, HYP) is None


def test_validation_evidence_window_returns_roundtrip(tmp_path: Path) -> None:
    """The evidence producer persists real window returns for later reuse."""
    ledger = EvaluationLedger(tmp_path / "eval.db")
    evidence = ValidationEvidence(
        hypothesis_id=HYP,
        ic_mean=0.05,
        ic_ir=0.1,
        sample_n=20,
        verdict_status="passed",
        judgment="validated",
        measurement_source="measured",
        window_returns_source="signal_bucket_mean_v0.1",
        window_returns=[0.001, 0.002, 0.0015],
    )
    record_validation_evidence(ledger, evidence, trace_id="rt-1")
    loaded = load_validation_evidence(ledger)
    restored = loaded[HYP][0]
    assert restored.window_returns == [0.001, 0.002, 0.0015]
    assert restored.window_returns_source == "signal_bucket_mean_v0.1"
    assert restored.measurement_source == "measured"
