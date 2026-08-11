"""Phase A - Production Alpha Signal Pipeline: signal production core.

Covers the real factor panel -> ProductionAlphaSignal conversion with
fail-closed semantics (no data -> no signal; no verifiable edge ->
``expected_edge_bps=None``) and S26 generation / S27 closure recording.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from sigforge.layer7_evolution.alpha.signal_production import (
    ProductionSignalProducer,
    build_alpha_ref,
    maybe_record_closure,
    produce_alpha_signal,
    record_generation_run,
)


def _static_factors() -> dict[str, float]:
    return {
        "ob_imbalance": 0.5,
        "ob_microprice_dev": 20.0,
        "ob_spread_bps": -2.0,
        "ob_depth_slope": 0.6,
        "ob_tob_concentration": 0.3,
    }


def _registries(tmp_path: Path):
    from sigforge.layer2_factor.store import FactorPanelStore
    from sigforge.layer7_evolution.alpha.factor_closure import (
        FactorHypothesisSignalClosureRegistry,
    )
    from sigforge.layer7_evolution.alpha.generation import AlphaGenerationRegistry

    gov = tmp_path / "model_governance"
    return (
        FactorPanelStore(tmp_path / "factor_panel.db"),
        AlphaGenerationRegistry(gov / "alpha_generation.db"),
        FactorHypothesisSignalClosureRegistry(gov / "factor_closure.db"),
    )


def test_build_alpha_ref_deterministic() -> None:
    ref1 = build_alpha_ref(
        hypothesis_id="ob_alpha_v1",
        symbol="BTC/USDT",
        horizon=12,
        config_fingerprint="cfp",
    )
    ref2 = build_alpha_ref(
        hypothesis_id="ob_alpha_v1",
        symbol="BTC/USDT",
        horizon=12,
        config_fingerprint="cfp",
    )
    assert ref1 == ref2
    assert "/" not in ref1


def test_build_alpha_ref_changes_with_horizon() -> None:
    ref12 = build_alpha_ref(
        hypothesis_id="ob_alpha_v1",
        symbol="BTC/USDT",
        horizon=12,
        config_fingerprint="cfp",
    )
    ref6 = build_alpha_ref(
        hypothesis_id="ob_alpha_v1",
        symbol="BTC/USDT",
        horizon=6,
        config_fingerprint="cfp",
    )
    assert ref12 != ref6


def test_produce_fail_closed_empty_factors() -> None:
    signal, reasons = produce_alpha_signal(
        {},
        symbol="BTC/USDT",
        horizon=12,
        config_fingerprint="cfp",
        hypothesis_id="ob_alpha_v1",
    )
    assert signal is None
    assert reasons


def test_produce_fail_closed_min_factors() -> None:
    signal, _ = produce_alpha_signal(
        {"ob_imbalance": 0.5},
        symbol="BTC/USDT",
        horizon=12,
        config_fingerprint="cfp",
        hypothesis_id="ob_alpha_v1",
        min_factors=3,
    )
    assert signal is None


def test_produce_edge_never_invented() -> None:
    signal, reasons = produce_alpha_signal(
        _static_factors(),
        symbol="BTC/USDT",
        horizon=12,
        config_fingerprint="cfp",
        hypothesis_id="ob_alpha_v1",
    )
    assert signal is not None
    assert not reasons
    assert signal.expected_edge_bps is None


def test_produce_real_static_factors() -> None:
    signal, _ = produce_alpha_signal(
        _static_factors(),
        symbol="BTC/USDT",
        horizon=12,
        config_fingerprint="cfp",
        hypothesis_id="ob_alpha_v1",
    )
    assert signal is not None
    assert signal.symbol == "BTC/USDT"
    assert signal.horizon == 12
    assert signal.config_fingerprint == "cfp"
    assert signal.bias == "long"
    assert signal.confidence == pytest.approx(0.9016, abs=1e-4)
    assert signal.composite_score == pytest.approx(4.985, abs=1e-9)
    assert signal.alpha_ref == build_alpha_ref(
        hypothesis_id="ob_alpha_v1",
        symbol="BTC/USDT",
        horizon=12,
        config_fingerprint="cfp",
    )


def test_produce_preserves_provenance_and_factor_ids() -> None:
    provenance = {"exchange": "binance_futures", "as_of_ts": "2026-08-10T00:00:00Z"}
    signal, _ = produce_alpha_signal(
        _static_factors(),
        symbol="BTC/USDT",
        horizon=12,
        config_fingerprint="cfp",
        hypothesis_id="ob_alpha_v1",
        data_provenance=provenance,
    )
    assert signal is not None
    assert signal.data_provenance["exchange"] == "binance_futures"
    assert signal.data_provenance["as_of_ts"] == "2026-08-10T00:00:00Z"
    assert "ob_imbalance" in signal.factor_ids
    assert set(signal.factors) == set(_static_factors())


def test_record_generation_run_real_counts(tmp_path: Path) -> None:
    _, gen_registry, _ = _registries(tmp_path)
    signal, _ = produce_alpha_signal(
        _static_factors(),
        symbol="BTC/USDT",
        horizon=12,
        config_fingerprint="cfp",
        hypothesis_id="ob_alpha_v1",
        data_provenance={"exchange": "binance_futures"},
    )
    assert signal is not None
    run = record_generation_run(
        gen_registry,
        signal,
        generator="orderbook_v1",
        operator="test",
    )
    assert run.signal_count == 1
    assert run.drafts == (signal.alpha_ref,)
    assert run.factor_ids == signal.factor_ids
    history = gen_registry.history()
    assert len(history) == 1
    assert history[0].run_id == run.run_id


def test_maybe_record_closure_without_evidence(tmp_path: Path) -> None:
    _, _, closure_registry = _registries(tmp_path)
    signal, _ = produce_alpha_signal(
        _static_factors(),
        symbol="BTC/USDT",
        horizon=12,
        config_fingerprint="cfp",
        hypothesis_id="ob_alpha_v1",
    )
    assert signal is not None
    closure = maybe_record_closure(
        closure_registry,
        signal,
        ic_envelope_fp="",
        hypothesis_exists=lambda _hid: True,
        operator="test",
    )
    assert closure is None
    assert closure_registry.history(signal.hypothesis_id) == []


def test_maybe_record_closure_with_evidence(tmp_path: Path) -> None:
    _, _, closure_registry = _registries(tmp_path)
    signal, _ = produce_alpha_signal(
        _static_factors(),
        symbol="BTC/USDT",
        horizon=12,
        config_fingerprint="cfp",
        hypothesis_id="ob_alpha_v1",
    )
    assert signal is not None
    closure = maybe_record_closure(
        closure_registry,
        signal,
        ic_envelope_fp="fp_abc",
        hypothesis_exists=lambda _hid: True,
        operator="test",
    )
    assert closure is not None
    assert closure.ic_envelope_fp == "fp_abc"
    assert closure.signal_spec == signal.alpha_ref
    assert len(closure_registry.history(signal.hypothesis_id)) == 1


def test_producer_no_panel_fail_closed(tmp_path: Path) -> None:
    factor_store, gen_registry, closure_registry = _registries(tmp_path)
    producer = ProductionSignalProducer(
        factor_store=factor_store,
        generation_registry=gen_registry,
        closure_registry=closure_registry,
    )
    result = producer.produce(
        symbol="BTC/USDT",
        horizon=12,
        exchange="binance_futures",
        config_fingerprint="cfp",
    )
    assert result.signal is None
    assert result.reasons
    assert gen_registry.history() == []


def test_producer_records_generation_run(tmp_path: Path) -> None:
    factor_store, gen_registry, closure_registry = _registries(tmp_path)
    factor_store.upsert_factors(
        ts="2026-08-10T00:00:00Z",
        exchange="binance_futures",
        symbol="BTC/USDT",
        factors=_static_factors(),
    )
    producer = ProductionSignalProducer(
        factor_store=factor_store,
        generation_registry=gen_registry,
        closure_registry=closure_registry,
    )
    result = producer.produce(
        symbol="BTC/USDT",
        horizon=12,
        exchange="binance_futures",
        config_fingerprint="cfp",
        operator="test",
    )
    assert result.signal is not None
    assert result.generation_run is not None
    assert result.signal.data_provenance["as_of_ts"] == "2026-08-10T00:00:00Z"
    history = gen_registry.history()
    assert len(history) == 1
