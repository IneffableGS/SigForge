"""D031 batch - P0-A measured edge -> alpha-produce -> P0-H full chain."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import pytest

from sigforge.application.alpha_preflight import run_alpha_preflight
from sigforge.cli.admin import cmd_alpha_produce
from sigforge.layer2_factor.store import FactorPanelStore
from sigforge.layer7_evolution.alpha.lifecycle_governance.registry import (
    AlphaLifecycleRegistry,
)
from sigforge.layer7_evolution.alpha.runtime_factory import (
    evaluate_authority_from_resolved,
)
from sigforge.layer7_evolution.ledger import EvaluationLedger
from sigforge.persistence.decision_ledger import DecisionLedger
from tests.alpha_test_clock import freeze_alpha_clock, iso_before


ROOT = Path(__file__).resolve().parents[1]
CONFIG_DIR = ROOT / "config" / "small_live"
HYP = "ob_alpha_v1"


@pytest.fixture(autouse=True)
def _freeze_alpha_freshness_clock(monkeypatch) -> None:
    """Stamp freshness fixtures relative to the fixed TEST_NOW clock."""
    freeze_alpha_clock(monkeypatch)


def _seed_panel(store) -> None:
    symbols = ["BTC/USDT", "ETH/USDT", "SOL/USDT"]
    for i in range(10):
        ts = f"2026-08-{i + 1:02d}T00:00:00Z"
        for idx, symbol in enumerate(symbols):
            store.upsert_factors(
                ts=ts,
                exchange="binance_futures",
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
                exchange="binance_futures",
                symbol=symbol,
                returns={"12": 0.01 * (i % 3) - 0.005 + 0.02 * (idx - 1)},
            )


def _seed_hypothesis(tmp_path: Path) -> Path:
    import json as _json

    from sigforge.layer7_evolution.alpha.hypothesis_registry import (
        AlphaHypothesis,
        HypothesisRegistry,
    )
    from sigforge.layer7_evolution.alpha.lifecycle import LifecycleLedger

    hypothesis_db = tmp_path / "model_governance" / "hypotheses.db"
    registry = HypothesisRegistry(
        hypotheses=[],
        ledger=LifecycleLedger(hypothesis_db),
    )
    registry.register(
        AlphaHypothesis(
            hypothesis_id=HYP,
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
        creation_evidence=_json.dumps(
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
        ),
    )
    return hypothesis_db


def _seed_measured_validation(
    data_dir: Path,
    *,
    mean_return: float = 0.0045,
    sample_n: int = 60,
    hypothesis_id: str = HYP,
    measurement_source: str = "measured",
    timestamp: str = iso_before(days=5),
) -> None:
    ledger = EvaluationLedger(data_dir / "sigforge_evaluation.db")
    ledger.append(
        trace_id="oos-1",
        symbol="BTC/USDT",
        kind="alpha_validation",
        payload={
            "hypothesis_id": hypothesis_id,
            "measurement_source": measurement_source,
            "ic_mean": 0.08,
            "ic_ir": 0.9,
            "stability": 0.8,
            "walk_forward_passed": True,
            "sample_n": sample_n,
            "window_returns": [mean_return] * sample_n,
            "window_returns_source": "signal_bucket_mean_v0.1",
            "timestamp": timestamp,
            "horizon": "12",
        },
    )


def _args(tmp_path: Path, store_path: Path, **overrides) -> argparse.Namespace:
    base = dict(
        data_dir=str(tmp_path),
        store_path=str(store_path),
        symbol="BTC/USDT",
        horizon=12,
        exchange="binance_futures",
        config_fingerprint="cfp_test",
        hypothesis_id=HYP,
        hypothesis_db=str(tmp_path / "model_governance" / "hypotheses.db"),
        model_id="",
        operator="test",
        window_days=10,
        min_windows=10,
        evidence_dir=str(tmp_path / "promotion" / "evidence"),
        edge_from_evidence=False,
        min_edge_bps=22.0,
        json=True,
    )
    base.update(overrides)
    return argparse.Namespace(**base)


def _produce(tmp_path: Path, capsys, **overrides) -> tuple[int, dict]:
    store = FactorPanelStore(tmp_path / "factor_panel.db")
    _seed_panel(store)
    _seed_hypothesis(tmp_path)
    rc = cmd_alpha_produce(
        _args(tmp_path, store_path=store.path, **overrides)
    )
    return rc, json.loads(capsys.readouterr().out)


def test_edge_from_evidence_produces_signal_with_edge(tmp_path, capsys) -> None:
    _seed_measured_validation(tmp_path)
    rc, payload = _produce(tmp_path, capsys, edge_from_evidence=True)
    assert rc == 0
    assert payload["signal"]["expected_edge_bps"] == 28.0
    assert payload["measured_edge"]["edge_bps"] == 28.0
    assert payload["measured_edge"]["hypothesis_id"] == HYP
    assert payload["measured_edge"]["derivation"] == "oos_aligned_forward_returns_ci_v1.0"
    assert payload["measured_edge"]["provenance"]["measurement_source"] == "measured"
    assert payload["measured_edge"]["provenance"]["window_returns_count"] == 60


def test_default_path_edge_stays_none(tmp_path, capsys) -> None:
    """Legacy alpha-produce (no flag) keeps expected_edge_bps=None."""
    _seed_measured_validation(tmp_path)
    rc, payload = _produce(tmp_path, capsys)
    assert rc == 0
    assert payload["signal"]["expected_edge_bps"] is None
    assert payload["measured_edge"] is None


def test_edge_from_evidence_fails_closed_missing_evidence(
    tmp_path, capsys
) -> None:
    rc, payload = _produce(tmp_path, capsys, edge_from_evidence=True)
    assert rc == 1
    assert payload["signal"] is None
    assert any("FAIL-CLOSED" in r for r in payload["reasons"])


def test_edge_from_evidence_fails_closed_below_threshold(
    tmp_path, capsys
) -> None:
    _seed_measured_validation(tmp_path, mean_return=0.0005)
    rc, payload = _produce(tmp_path, capsys, edge_from_evidence=True)
    assert rc == 1
    assert payload["signal"] is None


def test_edge_from_evidence_fails_closed_hypothesis_mismatch(
    tmp_path, capsys
) -> None:
    _seed_measured_validation(tmp_path, hypothesis_id="other_hyp")
    rc, payload = _produce(tmp_path, capsys, edge_from_evidence=True)
    assert rc == 1
    assert payload["signal"] is None


def test_edge_from_evidence_fails_closed_gross_edge_below_22_after_tca(
    tmp_path, capsys
) -> None:
    _seed_measured_validation(tmp_path, mean_return=0.0025)
    rc, payload = _produce(tmp_path, capsys, edge_from_evidence=True)
    assert rc == 1
    assert payload["signal"] is None


def _seed_live_registry(data_dir: Path, alpha_ref: str) -> None:
    registry = AlphaLifecycleRegistry(
        data_dir / "model_governance" / "alpha_registry.db"
    )
    record = registry.register(
        alpha_ref=alpha_ref,
        hypothesis_id=HYP,
        model_id="",
        source="alpha-produce",
        evidence_fingerprints={"ic_envelope": "fp_abc"},
        generation_run_id="gen_x",
        closure_receipt="fc_y",
    )
    for to_state in ("shadow", "live"):
        registry.append_event(
            alpha_ref=record.alpha_ref,
            from_state="research" if to_state == "shadow" else "shadow",
            to_state=to_state,
            reason="P0-A chain fixture",
            operator="test",
            human_approved=True,
            evidence_refs={"ic_envelope": "fp_abc"},
        )


def _seed_outcomes(data_dir: Path, alpha_ref: str) -> None:
    ledger = EvaluationLedger(data_dir / "sigforge_evaluation.db")
    for i in range(2):
        ledger.append(
            trace_id=f"live-{i}",
            symbol="BTC/USDT",
            kind="live_alpha",
            payload={"alpha_ref": alpha_ref, "pnl_pct": 0.01 if i % 2 == 0 else -0.002},
        )


def test_full_chain_measured_edge_to_preflight_passes(tmp_path, capsys) -> None:
    """Real measured edge -> signal -> authority -> evidence -> P0-H PASS."""
    _seed_measured_validation(tmp_path)
    rc, payload = _produce(tmp_path, capsys, edge_from_evidence=True)
    assert rc == 0
    signal = payload["signal"]
    alpha_ref = signal["alpha_ref"]

    _seed_live_registry(tmp_path, alpha_ref)
    _seed_outcomes(tmp_path, alpha_ref)

    authority = evaluate_authority_from_resolved(
        type("App", (), {"data_dir": tmp_path})(),
        {
            "symbol": "BTC/USDT",
            "regime": "trending",
            "mode": "shadow",
            "eligible": ({"alpha_ref": alpha_ref, "signal": signal},),
            "rejected": (),
        },
        symbol="BTC/USDT",
        regime="trending",
        integration_mode="enhance",
        human_approved=None,
    )
    assert authority.state.value == "enhance_active"
    assert authority.edge_bps == 28.0
    assert authority.approval_source == "persisted_registry"

    ledger = DecisionLedger(tmp_path / "sigforge_decision_ledger.db")
    ledger.append(
        correlation_id="trace-1",
        stage="ALPHA_AUTHORITY",
        ref_id=alpha_ref,
        payload=authority.to_dict(),
    )
    ledger.append(
        correlation_id="trace-1",
        stage="ALPHA_SHADOW_RUNTIME",
        ref_id=alpha_ref,
        payload={
            "symbol": "BTC/USDT",
            "regime": "trending",
            "mode": "shadow",
            "eligible_count": 1,
            "eligible_refs": [alpha_ref],
            "rejected_count": 0,
            "rejected_refs": [],
            "rejected_reasons": {},
        },
    )
    ledger.append(
        correlation_id="trace-1",
        stage="TRADE_INTENT",
        ref_id=alpha_ref,
        payload={
            "alpha_ref": alpha_ref,
            "symbol": "BTC/USDT",
            "strategy_source": {
                "decision_id": "analyze-t1-momentum",
                "strategy_id": "momentum",
                "hypothesis_id": HYP,
                "candidate_rank": 1,
                "selection_reason": "top_k",
                "universe_provenance": {
                    "universe_version": "v1",
                    "fingerprint": "fp",
                    "exchange": "binance",
                    "market_type": "spot",
                    "quote": "USDT",
                    "symbols_scanned": 19,
                    "filters_applied": [],
                    "fresh": True,
                },
                "direction_reason": "alpha + forecast agree",
                "confidence": 0.7,
                "sizing_rationale": {"method": "risk_budget", "edge_bps": 25.0},
                "data_provenance": {"source": "factor_panel"},
                "alpha_authority": authority.to_dict(),
            },
        },
    )

    result = run_alpha_preflight(config_dir=CONFIG_DIR, data_dir=tmp_path)
    assert result.passed is True, [
        (c.name, c.detail) for c in result.checks if not c.ok
    ]
