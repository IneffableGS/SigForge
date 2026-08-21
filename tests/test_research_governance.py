"""Research governance + data-completion infrastructure tests."""

from __future__ import annotations

from decimal import Decimal

from sigforge.layer7_evolution.research.governance import (
    MultiplicityStatus,
    dataset_fingerprint,
    evidence_identity,
)
from sigforge.layer7_evolution.research.microstructure import (
    MicrostructureStore,
    StoreSpreadProvider,
)


def test_multiplicity_adds_reason_without_touching_base_gate() -> None:
    status = MultiplicityStatus(tests_conducted=10, primary_hypothesis_id="PRIMARY")
    # Primary hypothesis: only the base CI gate applies.
    reasons = status.reasons_for(hypothesis_id="PRIMARY", net_ci_low_bps=10.0, min_ci_bps=22.0)
    assert reasons == ["CI_BELOW_THRESHOLD:10.00"]
    # Secondary hypothesis with passing CI still requires multiplicity correction.
    reasons2 = status.reasons_for(hypothesis_id="H02", net_ci_low_bps=30.0, min_ci_bps=22.0)
    assert reasons2 == ["MULTIPLICITY_CORRECTION_REQUIRED"]


def test_evidence_identity_is_deterministic_and_sensitive() -> None:
    a = evidence_identity(hypothesis_id="H1", dataset="sol-1h", horizon=12, direction="long", parameters={"k": 3})
    b = evidence_identity(hypothesis_id="H1", dataset="sol-1h", horizon=12, direction="long", parameters={"k": 3})
    c = evidence_identity(hypothesis_id="H1", dataset="sol-1h", horizon=24, direction="long", parameters={"k": 3})
    assert a == b
    assert a != c


def test_dataset_fingerprint_pins_manifest() -> None:
    m1 = {"symbol": "SOL/USDT", "rows": 51892, "first": "2020-09-14", "last": "2026-08-16"}
    m2 = dict(m1, rows=51893)
    assert dataset_fingerprint(m1) != dataset_fingerprint(m2)
    assert dataset_fingerprint(m1) == dataset_fingerprint(dict(m1))


def test_microstructure_store_validates_and_provider_unknown_when_empty(tmp_path) -> None:
    store = MicrostructureStore(tmp_path / "l1.db")
    inserted, rejected = store.ingest(
        [
            {"symbol": "BTC/USDT", "ts_ms": 1, "best_bid": "100", "best_ask": "100.02", "source": "test"},
            {"symbol": "BTC/USDT", "ts_ms": 2, "best_bid": "200", "best_ask": "100", "source": "test"},  # invalid
        ]
    )
    assert inserted == 1
    assert rejected == ["INVALID_BID_ASK"]
    provider = StoreSpreadProvider(store)
    assert provider.spread_bps(symbol="ETH/USDT", ts_ms=10) is None  # UNKNOWN
    assert provider.spread_bps(symbol="BTC/USDT", ts_ms=1) == Decimal("2.0000000000000000")
