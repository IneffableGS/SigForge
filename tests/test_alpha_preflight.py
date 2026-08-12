"""D031 batch - P0-H mainnet alpha preflight tests (fail/pass matrix)."""

from __future__ import annotations

from pathlib import Path

import pytest

from sigforge.application.alpha_preflight import (
    AlphaPreflightResult,
    run_alpha_preflight,
)
from sigforge.core.config.settings import (
    AlphaSettings,
    OpsGateSettings,
    SigForgeSettings,
)
from sigforge.layer7_evolution.alpha.lifecycle_governance.registry import (
    AlphaLifecycleRegistry,
)
from sigforge.layer7_evolution.ledger import EvaluationLedger
from sigforge.persistence.decision_ledger import DecisionLedger


ROOT = Path(__file__).resolve().parents[1]
CONFIG_DIR = ROOT / "config" / "small_live"
ALPHA_REF = "ob_ob_alpha_v1_BTC_USDT_12_9352399f"
HYPOTHESIS_ID = "ob_alpha_v1"


def _seed_live_registry(data_dir: Path) -> None:
    registry = AlphaLifecycleRegistry(
        data_dir / "model_governance" / "alpha_registry.db"
    )
    record = registry.register(
        alpha_ref=ALPHA_REF,
        hypothesis_id=HYPOTHESIS_ID,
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
            reason="P0-H fixture",
            operator="test",
            human_approved=True,
            evidence_refs={"ic_envelope": "fp_abc"},
        )


def _seed_eval_ledger(data_dir: Path) -> None:
    ledger = EvaluationLedger(data_dir / "sigforge_evaluation.db")
    ledger.append(
        trace_id="v1",
        symbol="BTC/USDT",
        kind="alpha_validation",
        payload={
            "measurement_source": "measured",
            "hypothesis_id": HYPOTHESIS_ID,
            "ic_mean": 0.08,
            "ic_ir": 0.9,
            "stability": 0.8,
            "walk_forward_passed": True,
            "decay": 0.1,
            "sample_n": 60,
            "timestamp": "2026-08-10T00:00:00Z",
        },
    )
    for i in range(2):
        ledger.append(
            trace_id=f"live-{i}",
            symbol="BTC/USDT",
            kind="live_alpha",
            payload={
                "alpha_ref": ALPHA_REF,
                "pnl_pct": 0.01 if i % 2 == 0 else -0.002,
            },
        )


def _intent_payload(*, edge: float | None = 12.5) -> dict:
    return {
        "alpha_ref": ALPHA_REF,
        "symbol": "BTC/USDT",
        "strategy_source": {
            "decision_id": "analyze-t1-momentum",
            "strategy_id": "momentum",
            "hypothesis_id": HYPOTHESIS_ID,
            "candidate_rank": 1,
            "selection_reason": "top_k",
            "universe_provenance": {
                "universe_version": "v1",
                "fingerprint": "fp",
                "exchange": "binance",
                "market_type": "spot",
                "quote": "USDT",
                "cached_at": "2026-08-10T00:00:00Z",
                "symbols_scanned": 19,
                "filters_applied": [],
                "fresh": True,
            },
            "direction_reason": "alpha + forecast agree",
            "confidence": 0.7,
            "sizing_rationale": {"method": "risk_budget", "edge_bps": edge},
            "data_provenance": {"source": "factor_panel"},
            "alpha_authority": {
                "state": "enhance_active",
                "alpha_ref": ALPHA_REF,
                "edge_bps": edge,
                "integration_mode": "enhance",
                "approved": True,
                "reasons": [],
            },
        },
    }


def _seed_decision_ledger(
    data_dir: Path,
    *,
    authority_state: str = "enhance_active",
    edge: float | None = 12.5,
    with_intent: bool = True,
) -> None:
    ledger = DecisionLedger(data_dir / "sigforge_decision_ledger.db")
    ledger.append(
        correlation_id="trace-1",
        stage="ALPHA_AUTHORITY",
        ref_id=ALPHA_REF,
        payload={
            "state": authority_state,
            "allowed": authority_state == "enhance_active",
            "alpha_ref": ALPHA_REF,
            "mode": "enhance",
            "edge_bps": edge,
            "reasons": [],
        },
    )
    ledger.append(
        correlation_id="trace-1",
        stage="ALPHA_SHADOW_RUNTIME",
        ref_id=ALPHA_REF,
        payload={
            "symbol": "BTC/USDT",
            "regime": "trending",
            "mode": "shadow",
            "eligible_count": 1,
            "eligible_refs": [ALPHA_REF],
            "rejected_count": 0,
            "rejected_refs": [],
            "rejected_reasons": {},
        },
    )
    if with_intent:
        ledger.append(
            correlation_id="trace-1",
            stage="TRADE_INTENT",
            ref_id=ALPHA_REF,
            payload=_intent_payload(edge=edge),
        )


def _green_data(tmp_path: Path) -> Path:
    data_dir = tmp_path / "data"
    _seed_live_registry(data_dir)
    _seed_eval_ledger(data_dir)
    _seed_decision_ledger(data_dir)
    return data_dir


def _run(data_dir: Path, **kwargs) -> AlphaPreflightResult:
    return run_alpha_preflight(
        config_dir=CONFIG_DIR,
        data_dir=data_dir,
        **kwargs,
    )


def _by_name(result: AlphaPreflightResult) -> dict[str, bool]:
    return {c.name: c.ok for c in result.checks}


def test_all_green_passes(tmp_path) -> None:
    result = _run(_green_data(tmp_path))
    assert result.passed is True, [
        (c.name, c.detail) for c in result.checks if not c.ok
    ]
    assert all(_by_name(result).values())


def test_empty_profile_fails_closed(tmp_path) -> None:
    result = _run(tmp_path / "data")
    assert result.passed is False
    names = _by_name(result)
    assert names["alpha_registry_ready"] is False
    assert names["authority_enhance_active"] is False
    assert names["measured_edge_present"] is False


def test_authority_pending_fails_closed(tmp_path) -> None:
    data_dir = tmp_path / "data"
    _seed_live_registry(data_dir)
    _seed_eval_ledger(data_dir)
    _seed_decision_ledger(data_dir, authority_state="enhance_pending_approval")
    result = _run(data_dir)
    assert result.passed is False
    assert _by_name(result)["authority_enhance_active"] is False


def test_missing_measured_edge_fails_closed(tmp_path) -> None:
    data_dir = tmp_path / "data"
    _seed_live_registry(data_dir)
    _seed_eval_ledger(data_dir)
    _seed_decision_ledger(data_dir, edge=None)
    result = _run(data_dir)
    assert result.passed is False
    assert _by_name(result)["measured_edge_present"] is False
    assert _by_name(result)["sizing_provenance_completed"] is False


def test_no_trade_intent_fails_closed(tmp_path) -> None:
    data_dir = tmp_path / "data"
    _seed_live_registry(data_dir)
    _seed_eval_ledger(data_dir)
    _seed_decision_ledger(data_dir, with_intent=False)
    result = _run(data_dir)
    assert result.passed is False
    assert _by_name(result)["alpha_ref_present"] is False
    assert _by_name(result)["decision_id_present"] is False
    assert _by_name(result)["universe_scan_completed"] is False


def test_force_open_true_fails_closed(tmp_path) -> None:
    settings = SigForgeSettings(
        alpha=AlphaSettings(
            enabled=True,
            ops_gate=OpsGateSettings(force_open=True),
        )
    )
    result = _run(_green_data(tmp_path), settings=settings)
    assert result.passed is False
    assert _by_name(result)["force_open_false"] is False


def test_cli_live_preflight_alpha_gate_json(tmp_path, capsys) -> None:
    """admin live-preflight --alpha surfaces the alpha gate in JSON."""
    from sigforge.cli.admin import cmd_live_preflight
    from types import SimpleNamespace

    data_dir = _green_data(tmp_path)
    args = SimpleNamespace(
        symbol="BTC/USDT",
        config_dir=str(CONFIG_DIR),
        data_dir=str(data_dir),
        probe=False,
        profile="live_credible",
        json=True,
        alpha=True,
    )
    rc = cmd_live_preflight(args)
    import json

    payload = json.loads(capsys.readouterr().out)
    assert payload["alpha_gate"] is not None
    assert payload["alpha_gate"]["passed"] is True
    # rc also folds in the environment/profile production gate, which needs
    # real credentials; the alpha decision-chain gate itself is verified above.
    assert rc in (0, 1)
