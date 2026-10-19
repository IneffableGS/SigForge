"""GAP-A: canonical certification-freshness / registry status contract.

The registry record is the ONLY freshness authority; every rule below pins the
fail-closed semantics required by Production Governance Hardening.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from sigforge.application.production_strategy_registry import (
    ProductionStrategyRegistry,
    ProductionStrategyRegistryError,
    ProductionStrategyRecord,
    evaluate_record_status,
)


def _now() -> datetime:
    return datetime(2026, 9, 18, 12, 0, 0, tzinfo=timezone.utc)


def _record(**overrides) -> ProductionStrategyRecord:
    base = dict(
        strategy_id="cand-1",
        strategy_version="m1",
        candidate_id="cand-1",
        certification_decision_ref="cert-dec-1",
        certification_decision_fingerprint="a" * 64,
        evidence_fingerprint="b" * 64,
        effective_from="2026-09-18T00:00:00+00:00",
        expires_at="2026-10-18T00:00:00+00:00",
    )
    base.update(overrides)
    record = ProductionStrategyRecord(**base)
    # Stamp the integrity fingerprint the way the durable store does.
    from dataclasses import replace

    return replace(record, record_fingerprint=record.compute_fingerprint())


def test_active_record_within_window_is_active() -> None:
    assert evaluate_record_status(_record(), now=_now()) == "ACTIVE"


def test_expired_record_is_expired_and_never_active() -> None:
    late = _now() + timedelta(days=31)
    assert evaluate_record_status(_record(), now=late) == "EXPIRED"


def test_not_yet_effective_record_is_rejected() -> None:
    early = _now() - timedelta(days=1)
    assert evaluate_record_status(_record(), now=early) == "NOT_YET_EFFECTIVE"


def test_missing_window_fails_closed() -> None:
    with pytest.raises(ProductionStrategyRegistryError):
        evaluate_record_status(_record(effective_from="", expires_at=""))


def test_naive_timestamps_fail_closed() -> None:
    with pytest.raises(ProductionStrategyRegistryError):
        evaluate_record_status(
            _record(effective_from="2026-09-18T00:00:00"),  # naive
        )


def test_future_dated_inverted_window_fails_closed() -> None:
    with pytest.raises(ProductionStrategyRegistryError):
        evaluate_record_status(
            _record(
                effective_from="2026-10-18T00:00:00+00:00",
                expires_at="2026-09-18T00:00:00+00:00",
            )
        )


def test_unparseable_timestamp_fails_closed() -> None:
    with pytest.raises(ProductionStrategyRegistryError):
        evaluate_record_status(_record(expires_at="not-a-date"))


def test_superseded_record_is_rejected_even_if_fresh() -> None:
    record = _record(status="SUPERSEDED", superseded_by="cert-dec-2")
    assert evaluate_record_status(record, now=_now()) == "SUPERSEDED"


def test_revoked_record_is_rejected_even_if_fresh() -> None:
    assert evaluate_record_status(_record(status="REVOKED"), now=_now()) == "REVOKED"


def test_unknown_status_fails_closed() -> None:
    with pytest.raises(ProductionStrategyRegistryError):
        evaluate_record_status(_record(status="EXPIRED"), now=_now())


def test_tampered_record_fails_closed() -> None:
    record = _record()
    tampered = ProductionStrategyRecord(
        **{**record.__dict__, "evidence_fingerprint": "c" * 64}
    )
    with pytest.raises(ProductionStrategyRegistryError):
        evaluate_record_status(tampered, now=_now())


def test_utc_now_comparison_rejects_naive_now() -> None:
    with pytest.raises(Exception):
        evaluate_record_status(_record(), now=datetime(2026, 9, 18, 12, 0, 0))


def test_store_roundtrip_and_exact_active_lookup(tmp_path) -> None:
    path = tmp_path / "registry.json"
    registry = ProductionStrategyRegistry(path)
    assert registry.records() == ()  # missing store -> no authorization
    registry.upsert(_record())
    found = registry.find_active(
        strategy_id="cand-1",
        strategy_version="m1",
        candidate_id="cand-1",
        certification_decision_ref="cert-dec-1",
        certification_decision_fingerprint="a" * 64,
        evidence_fingerprint="b" * 64,
        now=_now(),
    )
    assert found is not None and found.status == "ACTIVE"


def test_find_active_rejects_wrong_identity(tmp_path) -> None:
    registry = ProductionStrategyRegistry(tmp_path / "registry.json")
    registry.upsert(_record())
    common = dict(
        candidate_id="cand-1",
        certification_decision_ref="cert-dec-1",
        certification_decision_fingerprint="a" * 64,
        evidence_fingerprint="b" * 64,
        now=_now(),
    )
    assert (
        registry.find_active(strategy_id="other", strategy_version="m1", **common)
        is None
    )
    assert (
        registry.find_active(strategy_id="cand-1", strategy_version="m2", **common)
        is None
    )
    assert (
        registry.find_active(
            strategy_id="cand-1",
            strategy_version="m1",
            certification_decision_ref="cert-dec-1",
            certification_decision_fingerprint="a" * 64,
            evidence_fingerprint="zz" + "b" * 62,
            candidate_id="cand-1",
            now=_now(),
        )
        is None
    )


def test_find_active_returns_none_for_expired_or_superseded(tmp_path) -> None:
    path = tmp_path / "registry.json"
    registry = ProductionStrategyRegistry(path)
    registry.upsert(_record())
    late = _now() + timedelta(days=40)
    assert (
        registry.find_active(
            strategy_id="cand-1",
            strategy_version="m1",
            candidate_id="cand-1",
            certification_decision_ref="cert-dec-1",
            certification_decision_fingerprint="a" * 64,
            evidence_fingerprint="b" * 64,
            now=late,
        )
        is None
    )
    registry.upsert(_record(status="SUPERSEDED", superseded_by="cert-dec-2"))
    assert (
        registry.find_active(
            strategy_id="cand-1",
            strategy_version="m1",
            candidate_id="cand-1",
            certification_decision_ref="cert-dec-1",
            certification_decision_fingerprint="a" * 64,
            evidence_fingerprint="b" * 64,
            now=_now(),
        )
        is None
    )


def test_corrupt_store_fails_closed(tmp_path) -> None:
    path = tmp_path / "registry.json"
    path.write_text("{ not json", encoding="utf-8")
    with pytest.raises(ProductionStrategyRegistryError):
        ProductionStrategyRegistry(path).records()


def test_find_active_rejects_ambiguous_active_binding(tmp_path) -> None:
    registry = ProductionStrategyRegistry(tmp_path / "registry.json")
    registry.upsert(_record())
    registry.upsert(_record(expires_at="2026-10-25T00:00:00+00:00"))
    with pytest.raises(ProductionStrategyRegistryError, match="AMBIGUOUS"):
        registry.find_active(
            strategy_id="cand-1",
            strategy_version="m1",
            candidate_id="cand-1",
            certification_decision_ref="cert-dec-1",
            certification_decision_fingerprint="a" * 64,
            evidence_fingerprint="b" * 64,
            now=_now(),
        )


def test_authority_id_must_match_its_binding_payload() -> None:
    from dataclasses import replace

    record = replace(_record(), authority_id="f" * 64)
    record = replace(record, record_fingerprint=record.compute_fingerprint())
    with pytest.raises(ProductionStrategyRegistryError, match="AUTHORITY_ID_TAMPERED"):
        evaluate_record_status(record, now=_now())
