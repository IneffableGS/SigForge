"""Research governance + data-completion infrastructure tests."""

from __future__ import annotations

import json
from decimal import Decimal

from sigforge.layer7_evolution.research.governance import (
    MultiplicityStatus,
    dataset_fingerprint,
    evidence_identity,
    governance_meta,
    venue_cost_verified_from_provider,
)
from sigforge.layer7_evolution.research.microstructure import (
    MicrostructureStore,
    StoreSpreadProvider,
    extend_funding_history,
)
from sigforge.layer7_evolution.research.validation import (
    _dataset_manifest,
    run_hypothesis_validation,
)
from sigforge.layer7_evolution.research.hypotheses import builtin_hypotheses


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
    d = evidence_identity(
        hypothesis_id="H1", dataset="sol-1h", horizon=12, direction="long",
        parameters={"k": 3}, dataset_fingerprint="fp-1",
    )
    e = evidence_identity(
        hypothesis_id="H1", dataset="sol-1h", horizon=12, direction="long",
        parameters={"k": 3}, dataset_fingerprint="fp-2",
    )
    assert d != e  # different snapshot -> different evidence_id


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


def test_validation_evidence_carries_governance_block() -> None:
    from sigforge.layer1_data.models import OHLCVBar

    bars = [
        OHLCVBar(timestamp=1780000000000 + i * 3600_000, open=100.0, high=100.1, low=99.9, close=100.0, volume=1.0)
        for i in range(200)
    ]
    hypothesis, signal_fn = builtin_hypotheses()[0]
    evidence = run_hypothesis_validation(
        hypothesis=hypothesis,
        signal_fn=signal_fn,
        bars=bars,
        aux={"funding": [0.0001] * 200},
        cost_bps=18.1,
        tests_conducted=10,
        primary_hypothesis_id="PRIMARY",
    )
    assert evidence.evidence_id
    assert evidence.evidence_version == "v1"
    assert evidence.dataset_fingerprint
    assert evidence.governance["venue_verified"] is False
    assert evidence.governance["cost_complete"] is False
    assert evidence.governance["leakage_status"] == "none"
    assert "MULTIPLICITY_CORRECTION_REQUIRED" in evidence.certification_reasons
    manifest = _dataset_manifest(bars, [0.0001] * 200, "sol-1h")
    assert manifest["bars"] == 200


def test_extend_funding_history_writes_csv_and_manifest(tmp_path, monkeypatch) -> None:
    rows = [
        {"funding_time_ms": 1, "timestamp_utc": "2025-01-01T00:00:00+00:00", "funding_rate": 0.0001},
        {"funding_time_ms": 2, "timestamp_utc": "2025-01-01T08:00:00+00:00", "funding_rate": 0.0002},
    ]

    def _fake_fetch(symbol, *, start_ms, end_ms):
        return rows

    monkeypatch.setattr(
        "sigforge.layer7_evolution.alpha.acquisition.fetch_binance_funding",
        _fake_fetch,
    )
    report = extend_funding_history("BTC/USDT", start_ms=1, end_ms=2, cache_dir=tmp_path)
    assert report["rows"] == 2
    manifest = json.loads((tmp_path / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["BTCUSDT"]["rows"] == 2
    assert (tmp_path / "BTCUSDT.csv").exists()


def test_venue_cost_verified_only_with_real_provider_data() -> None:
    class _NoneProvider:
        def spread_bps(self, *, symbol, ts_ms):
            return None

    class _RealProvider:
        def spread_bps(self, *, symbol, ts_ms):
            return Decimal("2")

    assert venue_cost_verified_from_provider(None, symbol="BTC/USDT", probe_ts_ms=[1]) is False
    assert venue_cost_verified_from_provider(_NoneProvider(), symbol="BTC/USDT", probe_ts_ms=[1]) is False
    assert venue_cost_verified_from_provider(_RealProvider(), symbol="BTC/USDT", probe_ts_ms=[1, 2]) is True


def test_governance_records_snapshot_manifest_id() -> None:
    gov = governance_meta(
        hypothesis_id="H1",
        dataset="sol-1h",
        dataset_manifest={"bars": 100, "fingerprint_x": 1},
        horizon=12,
        direction="long",
        model_version="m1",
        feature_version="f1",
        cost_model_version="c1",
        tests_conducted=1,
        snapshot_manifest_id="snap-123",
    )
    assert gov["snapshot_manifest_id"] == "snap-123"
    assert gov["evidence_id"]
