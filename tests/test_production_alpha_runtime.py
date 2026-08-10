"""Wave G-A: production alpha runtime wiring - shadow trigger + attribution/readiness CLI."""

from __future__ import annotations

import json
from pathlib import Path

from sigforge.layer7_evolution.alpha.attribution import (
    build_alpha_attribution,
)
from sigforge.layer7_evolution.alpha.runtime_bridge import AlphaSignalInput
from sigforge.layer7_evolution.alpha.shadow_comparison import attach_alpha_shadow


def _signal(alpha_ref: str = "ob_1") -> AlphaSignalInput:
    return AlphaSignalInput(
        alpha_ref=alpha_ref,
        symbol="BTC/USDT",
        horizon=6,
        expected_edge_bps=2.5,
        composite_factor_score=1.2,
        regime="trending",
        source="orderbook",
        evidence_fingerprints={},
        model_id="model_a",
        hypothesis_id="H01",
    )


def test_attach_alpha_shadow_additive() -> None:
    state = {"symbol": "BTC/USDT", "regime": "trending", "alpha_signals": []}
    attach_alpha_shadow(state, [_signal()])
    assert "alpha_shadow" in state
    shadow = state["alpha_shadow"]
    assert shadow["no_effect"] is False
    assert shadow["would_apply"] == ["ob_1"]


def test_attach_alpha_shadow_fail_closed_without_symbol() -> None:
    state = {"regime": "trending"}
    attach_alpha_shadow(state, [_signal()])
    assert state["alpha_shadow"]["no_effect"] is True
    assert any("symbol" in r for r in state["alpha_shadow"]["reasons"])


def test_attribution_auto_collects_refs() -> None:
    records = [
        {"trace_id": "t1", "payload": {"pnl_pct": 0.02, "alpha_ref": "ob_1"}},
        {"trace_id": "t2", "payload": {"pnl_pct": -0.01, "alpha_ref": "ob_2"}},
    ]
    report = build_alpha_attribution(records, alpha_refs=None)
    assert set(report.per_alpha) == {"ob_1", "ob_2"}
    assert report.total_trades == 2


def _populate(tmp_path: Path) -> tuple[Path, Path]:
    from sigforge.layer7_evolution.ledger import EvaluationLedger
    from sigforge.persistence.decision_ledger import DecisionLedger

    eval_db = tmp_path / "data" / "sigforge_evaluation.db"
    dec_db = tmp_path / "data" / "sigforge_decision_ledger.db"
    eval_ledger = EvaluationLedger(eval_db)
    dec_ledger = DecisionLedger(dec_db)
    dec_ledger.append(
        correlation_id="t1",
        stage="TRADE_INTENT",
        ref_id="intent_x",
        payload={"intent_id": "intent_x", "alpha_ref": "ob_1"},
    )
    eval_ledger.append(
        trace_id="t1",
        symbol="BTC/USDT",
        kind="live_alpha",
        payload={"pnl_pct": 0.02, "correlation_id": "t1"},
    )
    eval_ledger.append(
        trace_id="t2",
        symbol="BTC/USDT",
        kind="live_alpha",
        payload={"pnl_pct": 0.01, "alpha_ref": "ob_2"},
    )
    return eval_db, dec_db


def test_cli_alpha_attribution_resolves_via_decision_ledger(tmp_path, capsys) -> None:
    from sigforge.cli.main import main as cli_main

    _populate(tmp_path)
    data_dir = tmp_path / "data"
    rc = cli_main(
        [
            "admin",
            "alpha-attribution",
            "--data-dir",
            str(data_dir),
            "--json",
        ]
    )
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["per_alpha"]["ob_1"]["trades"] == 1  # resolved via t1 -> intent
    assert payload["per_alpha"]["ob_2"]["trades"] == 1  # direct payload ref
    assert payload["resolved_count"] == 2


def test_cli_alpha_readiness_requires_eligibility(tmp_path, capsys) -> None:
    from sigforge.cli.main import main as cli_main

    _populate(tmp_path)
    data_dir = tmp_path / "data"
    rc = cli_main(
        [
            "admin",
            "alpha-readiness",
            "--data-dir",
            str(data_dir),
            "--json",
        ]
    )
    assert rc == 1  # fail-closed: eligibility flags absent
    payload = json.loads(capsys.readouterr().out)
    assert payload["ready"] is False
    assert payload["enabled"] is False
    assert any("eligibility" in r for r in payload["reasons"])


def test_cli_alpha_readiness_ready_with_all_flags(tmp_path, capsys) -> None:
    from sigforge.cli.main import main as cli_main

    _populate(tmp_path)
    data_dir = tmp_path / "data"
    rc = cli_main(
        [
            "admin",
            "alpha-readiness",
            "--data-dir",
            str(data_dir),
            "--generation-closed",
            "--scorecard-stable",
            "--drift-monitored",
            "--model-versioning",
            "--policy-dry-run",
            "--json",
        ]
    )
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["ready"] is True
    assert payload["enabled"] is False
