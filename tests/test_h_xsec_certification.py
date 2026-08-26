"""Tests for the H-XSEC-4H-k24-h24 certification decision (Phase 4)."""

from __future__ import annotations

import importlib.util
import json
import sys
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path

import pytest

from sigforge.application.candidate_lifecycle import (
    candidate_mainline_blocks_execution,
)
from sigforge.layer7_evolution.alpha.evidence_validation import (
    validate_alpha_evidence,
)
from sigforge.layer7_evolution.alpha.trade_attribution import (
    TradeAttributionInputs,
    compute_trade_attribution,
)


def _load(name: str):
    path = Path(f"scripts/{name}.py")
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


dec = _load("h_xsec_certification_decision")
mult = _load("h_xsec_multiplicity")


def test_case_c_robustness_fail_means_not_certified():
    level, reasons = mult.evidence_level(
        cell_id="H-XSEC-4H-k24-h24",
        family_id="H-XSEC-4H",
        mechanical_eligible=True,
        pre_registered_cells=9,
        reported_cells=9,
        tests_conducted=9,
        multiplicity_review_complete=True,
        replication_pass=True,
        robustness_ok=False,
    )
    assert level == "not_eligible"
    assert "ROBUSTNESS_FAIL" in reasons
    assert mult.final_state(level) == "NOT_CERTIFIED"


def test_formal_path_rejects_research_evidence_fail_closed():
    record = {
        "measurement_source": "research:real-ohlcv+funding, purged-oos, one-shot",
        "hypothesis_id": "H-XSEC-4H-k24-h24",
        "sample_n": 132,
        "window_returns": [0.01] * 132,
        "window_returns_source": "scripts/h_xsec_4h_discovery.py",
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "_evidence_trace_id": "research-trace-id",
    }
    assert (
        validate_alpha_evidence(record, hypothesis_id="H-XSEC-4H-k24-h24")
        is None
    )


def test_formal_path_rejects_missing_record():
    assert validate_alpha_evidence(None, hypothesis_id="H-XSEC-4H-k24-h24") is None


def test_execution_is_blocked_without_certified_candidate():
    assert candidate_mainline_blocks_execution(authorization_verdict="NO_CANDIDATE") is True
    assert candidate_mainline_blocks_execution(authorization_verdict="BLOCKED") is True


def test_pilot_human_isolation_is_real_code():
    """Pilot/HUMAN operational outcomes must NOT be strategy alpha."""
    human = TradeAttributionInputs(
        strategy_id="pilot",
        candidate_id=None,
        evidence_id=None,
        model_version=None,
        feature_version=None,
        regime=None,
        horizon=None,
        direction="long",
        entry_price=Decimal("100"),
        exit_price=Decimal("101"),
        quantity=Decimal("1"),
        is_operational=True,
    )
    attribution = compute_trade_attribution(human)
    assert attribution.is_strategy_alpha is False


def test_real_decision_is_not_certified_and_fail_closed():
    ev = dec.load_evidence()
    out = dec.decision(ev)
    assert out["final_state"] == "NOT_CERTIFIED"
    assert out["certified_candidate"] is False
    assert out["real_trading_eligible"] is False
    assert out["execution_blocked"] is True
    assert "ROBUSTNESS_FAIL" in out["ladder_reasons"]


def test_evidence_chain_recheck_records_all_16_items():
    ev = dec.load_evidence()
    recheck = dec.evidence_chain_recheck(ev)
    assert len(recheck["items"]) == 16
    assert recheck["items"]["1_dataset_fingerprint"] is True
    assert recheck["items"]["5_oos_sample_count_ge_50"] is True
    assert recheck["items"]["6_positive_net_edge"] is True
    assert recheck["items"]["7_ci_lower_ge_22"] is True
    assert recheck["items"]["15_no_gate_modification"] is True


def test_decision_json_consistent():
    out = json.loads(
        Path(
            "docs/audits/2026-08-27-h-xsec-official-evidence/certification_decision.json"
        ).read_text(encoding="utf-8")
    )
    assert out["certified_candidate"] is False
    assert out["final_state"] == "NOT_CERTIFIED"
    assert out["real_trading_eligible"] is False
    assert out["execution_blocked"] is True
    assert any(c["case"] == "C robustness" and c["result"] == "FAIL" for c in out["decision_tree"])
