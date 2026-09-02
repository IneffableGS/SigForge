"""Certification Machinery E2E Rehearsal — synthetic, isolated, NOT a candidate.

Executes the existing H-XSEC certification decision machinery (same functions
``main()`` runs) against clearly-labeled synthetic OOS evidence. All artifact
materialization happens in OS temp — never under the repo certification glob —
so production governance state / Candidate registry are untouched.
"""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

import pytest


def _load(name: str):
    path = Path(f"scripts/{name}.py")
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


dec = _load("h_xsec_certification_decision")
mult = _load("h_xsec_multiplicity")

_FINGERPRINT = dec.FROZEN_DATASET_FINGERPRINT


def _synthetic_evidence(*, robust: str = "PASS", replication: str = "PASS") -> dict:
    """Maximal research-style synthetic evidence (rehearsal only)."""
    oos = {
        "sample_count": 132,
        "net_edge_bps": 33.0,
        "ci_low_bps": 25.0,
        "base_cost_bps": 18.1,
    }
    cell = {
        "cell_id": dec.CELL_ID,
        "oos": oos,
        "dataset_fingerprint": _FINGERPRINT,
        "provenance": {"venue_cost_semantics": "testnet+demo fees/funding"},
        "measurement_source": "research:real-ohlcv+funding, purged-oos, one-shot",
    }
    return {
        "discovery": {"cells": [cell]},
        "cell": cell,
        "multiplicity": {
            "multiplicity": {"tests_conducted": 9, "correction_required": True}
        },
        "replication": {"reproducibility_verdict": replication},
        "robustness": {"verdict": {"overall": robust}},
    }


def _assert_rehearsal_semantics(out: dict) -> None:
    assert out["real_trading_eligible"] is False
    assert out["execution_blocked"] is True
    assert out["certified_candidate"] is False


def test_synthetic_pass_shaped_still_not_certified_formal_fail_closed() -> None:
    """Even maximal research-style synthetic evidence cannot certify."""
    out = dec.decision(_synthetic_evidence())
    _assert_rehearsal_semantics(out)
    assert out["final_state"] != "CERTIFIED_CANDIDATE"
    assert (
        out["formal_production_path_check"]["formal_path_accepts_research_evidence"]
        is False
    )


def test_robustness_failure_fail_closed() -> None:
    out = dec.decision(_synthetic_evidence(robust="FAIL"))
    _assert_rehearsal_semantics(out)
    assert out["final_state"] in ("NOT_CERTIFIED", "not_eligible")
    reasons = " ".join(out["ladder_reasons"])
    assert "ROBUSTNESS" in reasons.upper()


def test_replication_failure_fail_closed() -> None:
    out = dec.decision(_synthetic_evidence(replication="FAIL"))
    _assert_rehearsal_semantics(out)
    assert out["final_state"] in ("NOT_CERTIFIED", "not_eligible")


def test_threshold_violation_fail_closed() -> None:
    ev = _synthetic_evidence()
    ev["cell"]["oos"]["net_edge_bps"] = -5.0  # positive-net-edge violation
    out = dec.decision(ev)
    _assert_rehearsal_semantics(out)
    assert out["evidence_chain_recheck"]["all_pass"] is False
    # Observation: decision()'s ladder label reflects multiplicity/replication/
    # robustness + formal evidence state; economic thresholds (net_edge/ci) are
    # recorded in the 16-item recheck (informational here). Certification
    # itself stays fail-closed (certified_candidate False, formal research
    # evidence rejected, execution blocked).
    assert out["certified_candidate"] is False
    assert out["formal_production_path_check"]["formal_path_accepts_research_evidence"] is False


def test_ci_threshold_violation_fail_closed() -> None:
    ev = _synthetic_evidence()
    ev["cell"]["oos"]["ci_low_bps"] = 10.0  # below 22bps
    out = dec.decision(ev)
    _assert_rehearsal_semantics(out)
    assert out["evidence_chain_recheck"]["all_pass"] is False
    assert out["certified_candidate"] is False


def test_missing_evidence_fail_closed(tmp_path, monkeypatch) -> None:
    """load_evidence on a missing file raises (fail-closed, no partial output)."""
    monkeypatch.setattr(dec, "EVIDENCE_DIR", tmp_path)
    with pytest.raises(FileNotFoundError):
        dec.load_evidence()


def test_rehearsal_does_not_pollute_repo_certification_glob() -> None:
    import sigforge.governance.checks.governance_state as gs

    glob = "docs/audits/**/certification_decision.json"
    before = sorted(Path(".").glob(glob))
    # materialize a synthetic decision artifact ONLY in OS temp
    import tempfile

    out = dec.decision(_synthetic_evidence())
    with tempfile.TemporaryDirectory() as td:
        p = Path(td) / "certification_decision.json"
        p.write_text(json.dumps(out, indent=2, sort_keys=True), encoding="utf-8")
        assert p.is_file()
    after = sorted(Path(".").glob(glob))
    assert before == after  # repo certification evidence untouched
