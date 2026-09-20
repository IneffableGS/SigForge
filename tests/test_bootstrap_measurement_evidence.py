"""HG-BM evidence producers, isolation and governance check."""

from __future__ import annotations

from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace

import pytest

from sigforge.application.bootstrap_evidence import (
    evaluate_measurement_sample,
    publish_directional_trade_edge,
    validate_sample_arithmetic,
)
from sigforge.application.bootstrap_measurement_store import (
    NAMESPACE_DIR,
    BootstrapMeasurementStore,
    BootstrapMeasurementStoreError,
)
from sigforge.application.economic_lifecycle import RealFill, SampleBinding
from sigforge.contracts.bootstrap_measurement import (
    EXIT_AUTHORITY_NORMAL_MEASUREMENT,
    EXIT_AUTHORITY_PROTECTOR_SAFETY,
    REASON_SAFETY_EXIT_EXCLUDED,
)
from sigforge.contracts.economic_execution_event import EconomicExecutionEvent
from sigforge.contracts.economic_sample import EconomicSample
from sigforge.contracts.lifecycle_identity import LifecycleIdentity
_HEX64 = "a" * 64


def _binding() -> SampleBinding:
    return SampleBinding(
        research_unit_ref="RU-BOOTSTRAP-1",
        lock_sha256=_HEX64,
        dataset_identity_fingerprint=_HEX64,
        hypothesis_identity_fingerprint=_HEX64,
    )


def _fill(fill_id: str, side: str, price: str, ts: str) -> RealFill:
    return RealFill(
        fill_id=fill_id,
        symbol="BTC/USDT",
        side=side,
        amount=Decimal("0.01"),
        price=Decimal(price),
        filled_at=ts,
        fee_usdt=Decimal("1"),
        fee_source="EXECUTION_TRUTH",
    )


def _lifecycle_fills() -> tuple[RealFill, ...]:
    return (
        _fill("f1", "buy", "66000", "2026-09-20T01:00:00.000000Z"),
        _fill("f2", "sell", "66500", "2026-09-20T05:00:00.000000Z"),
    )


def _event(role: str, ts: str) -> EconomicExecutionEvent:
    return EconomicExecutionEvent(
        event_role=role,
        provenance="REAL_EXCHANGE_FILL",
        event_ts=ts,
        price_vwap=Decimal("1000"),
        qty=Decimal("1"),
        components=("c1",),
        source_ref={"fill_id": "c1", "source_kind": "execution_fills"},
    )


def test_safety_exit_is_excluded_never_invalid_and_never_counts() -> None:
    fills = _lifecycle_fills()
    verdict = evaluate_measurement_sample(
        measurement_id="bm-001-abc",
        exit_authority=EXIT_AUTHORITY_PROTECTOR_SAFETY,
        fills=fills,
        binding=_binding(),
        entry_fill_ids=("f1",),
        exit_fill_ids=("f2",),
    )
    assert verdict.state == "EXCLUDE"
    assert verdict.state != "INVALID"
    assert REASON_SAFETY_EXIT_EXCLUDED in verdict.reasons
    assert verdict.certification_sample is None
    assert verdict.counts_toward_valid_n is False


def test_normal_exit_with_incomplete_cost_is_not_complete() -> None:
    fills = _lifecycle_fills()
    verdict = evaluate_measurement_sample(
        measurement_id="bm-002-abc",
        exit_authority=EXIT_AUTHORITY_NORMAL_MEASUREMENT,
        fills=fills,
        binding=_binding(),
        entry_fill_ids=("f1",),
        exit_fill_ids=("f2",),
    )
    # funding / slippage / account scope are unavailable today -> fail closed
    assert verdict.state != "COMPLETE"
    assert verdict.certification_sample is None
    assert verdict.counts_toward_valid_n is False


def test_unclosed_lifecycle_is_exclude_for_normal_exit() -> None:
    fills = _lifecycle_fills()[:1]
    verdict = evaluate_measurement_sample(
        measurement_id="bm-003-abc",
        exit_authority=EXIT_AUTHORITY_NORMAL_MEASUREMENT,
        fills=fills,
        binding=_binding(),
        entry_fill_ids=("f1",),
    )
    assert verdict.state == "EXCLUDE"
    assert verdict.certification_sample is None


def test_sample_arithmetic_matches_frozen_formula() -> None:
    sample = EconomicSample(
        research_unit_ref="RU-BOOTSTRAP-1",
        lock_sha256=_HEX64,
        dataset_identity_fingerprint=_HEX64,
        hypothesis_identity_fingerprint=_HEX64,
        lifecycle_identity=LifecycleIdentity(
            lifecycle_grouping_rule_ref="runtime-fill-pairing-v1",
            symbol="BTC/USDT",
            side="long",
            entry_components=("f1",),
            exit_components=("f2",),
        ),
        entry_event=_event("ENTRY", "2026-09-20T01:00:00.000000Z"),
        exit_event=_event("EXIT", "2026-09-20T05:00:00.000000Z"),
        entry_notional=Decimal("1000"),
        gross_pnl=Decimal("30"),
        fee=Decimal("5"),
        slippage=Decimal("2"),
        funding=Decimal("1"),
        net_pnl=Decimal("22"),
        net_bps=Decimal("220.000000"),
        state="COMPLETE",
    )
    ok, reasons = validate_sample_arithmetic(sample)
    assert ok is True, reasons


def test_publish_denies_when_edge_is_not_derivable(monkeypatch) -> None:
    import sigforge.application.bootstrap_evidence as module

    monkeypatch.setattr(module, "build_directional_trade_edge_evidence", lambda **_: None)
    publication = publish_directional_trade_edge(
        run=SimpleNamespace(),
        sequence=SimpleNamespace(),
        ledger=SimpleNamespace(),
        symbol="BTC/USDT",
        horizon="4h",
        timestamp_utc="2026-09-20T06:00:00Z",
        evidence_trace_id="trace-1",
    )
    assert publication.published is False


def test_store_namespace_is_isolated_from_pilot(tmp_path: Path) -> None:
    store = BootstrapMeasurementStore(tmp_path)
    store.assert_isolation()
    assert store.directory.name == NAMESPACE_DIR
    assert "pilot" not in store.directory.as_posix()


def test_pilot_evidence_store_rejects_bootstrap_namespace(tmp_path: Path) -> None:
    from sigforge.pilot.evidence import PilotEvidenceError, PilotEvidenceStore

    pilot = PilotEvidenceStore(tmp_path)
    with pytest.raises(PilotEvidenceError):
        pilot.append(
            "run-1",
            {
                "namespace": "bootstrap_measurement",
                "candidate_id": None,
                "evidence_id": None,
                "dataset_fingerprint": None,
                "snapshot_manifest_id": None,
                "certification_status": None,
            },
        )


def test_bootstrap_store_rejects_records_outside_its_namespace(tmp_path: Path) -> None:
    store = BootstrapMeasurementStore(tmp_path)
    store._dir = tmp_path / "pilot" / "evidence"  # noqa: SLF001 - adversarial probe
    with pytest.raises(BootstrapMeasurementStoreError):
        store.assert_isolation()

