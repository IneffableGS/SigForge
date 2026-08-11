"""Phase A - Production Alpha Signal Pipeline: CLI end-to-end (A2).

Covers ``alpha-produce`` production path: real factor panel -> S26 generation
run -> S28 realtime IC/OOS evidence -> S27 closure receipt (only with real
evidence). Fail-closed: missing store or no usable data -> no run recorded.
"""

from __future__ import annotations

import argparse
from pathlib import Path

from sigforge.cli.admin import cmd_alpha_produce


def _seed_panel_store(store, *, exchange: str = "binance_futures") -> None:
    """Seed 10 real windows x 3 symbols so cross-sectional IC can be computed."""
    symbols = ["BTC/USDT", "ETH/USDT", "SOL/USDT"]
    for i in range(10):
        ts = f"2026-08-{i + 1:02d}T00:00:00Z"
        for idx, symbol in enumerate(symbols):
            store.upsert_factors(
                ts=ts,
                exchange=exchange,
                symbol=symbol,
                factors={
                    "ob_imbalance": 0.1 + i * 0.02 + 0.3 * idx,
                    "ob_microprice_dev": float(i) + 5.0 * idx,
                    "ob_spread_bps": -1.0 - idx,
                    "ob_depth_slope": 0.5 + 0.1 * idx,
                    "ob_tob_concentration": 0.2 + 0.1 * idx,
                },
            )
            store.upsert_forward_returns(
                ts=ts,
                exchange=exchange,
                symbol=symbol,
                returns={"12": 0.01 * (i % 3) - 0.005 + 0.02 * (idx - 1)},
            )


def _args(
    tmp_path: Path,
    *,
    store_path: Path,
    with_hypothesis: bool = True,
) -> argparse.Namespace:
    gov = tmp_path / "model_governance"
    hypothesis_db = gov / "hypotheses.db"
    if with_hypothesis:
        import json

        from sigforge.layer7_evolution.alpha.hypothesis_registry import (
            AlphaHypothesis,
            HypothesisRegistry,
        )
        from sigforge.layer7_evolution.alpha.lifecycle import LifecycleLedger

        creation_evidence = json.dumps(
            {
                "contract": {
                    "name": "Orderbook Imbalance Momentum",
                    "source": "ob_imbalance",
                    "source_type": "factor",
                    "symbol": "BTC/USDT",
                    "expected_direction": "long",
                    "effective_regime": "all",
                    "falsifiable_ic_range": [-0.02, 0.02],
                    "invalidation_condition": "decay",
                }
            }
        )
        registry = HypothesisRegistry(
            hypotheses=[],
            ledger=LifecycleLedger(hypothesis_db),
        )
        registry.register(
            AlphaHypothesis(
                hypothesis_id="ob_alpha_v1",
                name="Orderbook Imbalance Momentum",
                source="ob_imbalance",
                expected_direction="long",
                effective_regime="all",
                falsifiable_ic_range=(-0.02, 0.02),
                invalidation_condition="decay",
                source_type="factor",
                symbol="BTC/USDT",
                status="validating",
            ),
            creation_evidence=creation_evidence,
        )
    return argparse.Namespace(
        data_dir=str(tmp_path),
        store_path=str(store_path),
        symbol="BTC/USDT",
        horizon=12,
        exchange="binance_futures",
        config_fingerprint="cfp_test",
        hypothesis_id="ob_alpha_v1",
        hypothesis_db=str(hypothesis_db),
        model_id="",
        operator="test",
        window_days=10,
        min_windows=10,
        evidence_dir=str(tmp_path / "promotion" / "evidence"),
        json=True,
    )


def test_alpha_produce_fail_closed_missing_store(tmp_path: Path, capsys) -> None:
    rc = cmd_alpha_produce(_args(tmp_path, store_path=tmp_path / "missing.db"))
    assert rc == 1
    out = capsys.readouterr().out
    payload = __import__("json").loads(out)
    assert payload["signal"] is None
    assert any("missing" in r for r in payload["reasons"])
    assert not (tmp_path / "model_governance" / "alpha_generation.db").exists()


def test_alpha_produce_end_to_end(tmp_path: Path, capsys) -> None:
    from sigforge.layer2_factor.store import FactorPanelStore
    from sigforge.layer7_evolution.alpha.factor_closure import (
        FactorHypothesisSignalClosureRegistry,
    )
    from sigforge.layer7_evolution.alpha.generation import AlphaGenerationRegistry

    store = FactorPanelStore(tmp_path / "factor_panel.db")
    _seed_panel_store(store)
    rc = cmd_alpha_produce(_args(tmp_path, store_path=store.path))
    assert rc == 0
    out = capsys.readouterr().out
    payload = __import__("json").loads(out)
    assert payload["signal"] is not None
    assert payload["signal"]["expected_edge_bps"] is None
    assert payload["generation_run_id"]
    assert payload["evidence_fingerprint"]
    assert payload["closure_id"]

    gen = AlphaGenerationRegistry(tmp_path / "model_governance" / "alpha_generation.db")
    runs = gen.history()
    assert len(runs) == 1
    assert runs[0].signal_count == 1
    assert runs[0].drafts == (payload["signal"]["alpha_ref"],)

    closure = FactorHypothesisSignalClosureRegistry(
        tmp_path / "model_governance" / "factor_closure.db"
    )
    assert len(closure.history("ob_alpha_v1")) == 1
    assert closure.history("ob_alpha_v1")[0].ic_envelope_fp == payload["evidence_fingerprint"]


def test_alpha_produce_no_evidence_no_closure(tmp_path: Path, capsys) -> None:
    """Single-window store: signal produced + run recorded, no S27 closure."""
    from sigforge.layer2_factor.store import FactorPanelStore
    from sigforge.layer7_evolution.alpha.factor_closure import (
        FactorHypothesisSignalClosureRegistry,
    )
    from sigforge.layer7_evolution.alpha.generation import AlphaGenerationRegistry

    store = FactorPanelStore(tmp_path / "factor_panel.db")
    store.upsert_factors(
        ts="2026-08-10T00:00:00Z",
        exchange="binance_futures",
        symbol="BTC/USDT",
        factors={
            "ob_imbalance": 0.5,
            "ob_microprice_dev": 20.0,
            "ob_spread_bps": -2.0,
            "ob_depth_slope": 0.6,
            "ob_tob_concentration": 0.3,
        },
    )
    rc = cmd_alpha_produce(_args(tmp_path, store_path=store.path))
    assert rc == 0
    out = capsys.readouterr().out
    payload = __import__("json").loads(out)
    assert payload["signal"] is not None
    assert payload["evidence_fingerprint"] is None
    assert payload["closure_id"] is None
    gen = AlphaGenerationRegistry(tmp_path / "model_governance" / "alpha_generation.db")
    assert len(gen.history()) == 1
    closure = FactorHypothesisSignalClosureRegistry(
        tmp_path / "model_governance" / "factor_closure.db"
    )
    assert closure.history("ob_alpha_v1") == []
