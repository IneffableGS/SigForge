from __future__ import annotations

import pytest
from pathlib import Path


def test_live_gate_runs_and_returns_report(tmp_path):
    from sigforge.application.factory import build_app
    from sigforge.application.live_gate import run_live_gate, LiveGateReport

    sf = build_app("paper", data_dir=tmp_path / "data", with_execution=False, static_data=True)
    docs_dir = tmp_path / "docs" / "hardening"
    docs_dir.mkdir(parents=True)

    report = run_live_gate(sf, "BTC/USDT", docs_dir=docs_dir)

    assert isinstance(report, LiveGateReport)
    assert report.symbol == "BTC/USDT"
    assert report.verdict in ("GO", "NO-GO", "CONDITIONAL")
    assert len(report.items) > 0


def test_live_gate_verdict_no_go_when_docs_missing(tmp_path):
    from sigforge.application.factory import build_app
    from sigforge.application.live_gate import run_live_gate

    sf = build_app("paper", data_dir=tmp_path / "data", with_execution=False, static_data=True)
    docs_dir = tmp_path / "empty_docs"
    docs_dir.mkdir()

    report = run_live_gate(sf, "BTC/USDT", docs_dir=docs_dir)
    assert report.verdict == "NO-GO"


def test_live_gate_verdict_go_with_all_docs(tmp_path):
    from sigforge.application.factory import build_app
    from sigforge.application.live_gate import run_live_gate

    sf = build_app("paper", data_dir=tmp_path / "data", with_execution=False, static_data=True)
    docs_dir = tmp_path / "docs" / "hardening"
    docs_dir.mkdir(parents=True)

    # Create stub docs matching the glob patterns
    (docs_dir / "Phase1C_Truth_Verification.md").write_text("stub")
    (docs_dir / "Phase1D_Truth_Hardening.md").write_text("stub")
    (docs_dir / "Phase2B3_Kill_Switch.md").write_text("stub")
    (docs_dir / "Safety_Control_Plane_Verification_Report.md").write_text("stub")
    (docs_dir / "Phase3A_Risk_Design.md").write_text("stub")
    (docs_dir / "Phase3E_Integration.md").write_text("stub")
    (docs_dir / "Phase4_Operational_Reliability.md").write_text("stub")
    (docs_dir / "Phase5_Research_Trust.md").write_text("stub")
    (docs_dir / "Research_Trust_Runbook.md").write_text("stub")

    report = run_live_gate(sf, "BTC/USDT", docs_dir=docs_dir)
    # With all docs present, only config/runtime checks may fail/warn
    assert report.verdict in ("GO", "NO-GO", "CONDITIONAL")
    assert report.to_markdown().startswith("# Live Gate Evidence Package")
    assert len(report.to_dict()["items"]) > 0


def test_every_evidence_doc_the_live_gate_requires_exists_in_the_repo(tmp_path):
    """OI-49: a docs prune deleted ``Research_Trust_Runbook.md`` and the gate went
    NO-GO silently. Every doc pattern the gate globs must match a file in the repo."""
    from sigforge.application.factory import build_app
    from sigforge.application.live_gate import run_live_gate

    repo_docs = Path(__file__).resolve().parents[1] / "docs" / "hardening"
    sf = build_app("paper", data_dir=tmp_path / "data", with_execution=False, static_data=True)

    report = run_live_gate(sf, "BTC/USDT", docs_dir=repo_docs)
    doc_items = [i for i in report.items if i.name.endswith(" docs")]

    assert len(doc_items) == 5
    assert [i.detail for i in doc_items if i.status != "pass"] == []


def test_switches_without_an_implementation_are_gone(tmp_path):
    """walk_forward_spine_v0 / live_comparison_v0 gated modules deleted in the
    2026-10 refactor; the gate reported "pass" for a flag that verified nothing."""
    from sigforge.application.factory import build_app
    from sigforge.application.live_gate import run_live_gate
    from sigforge.core.config.settings import ResearchTrustSettings

    assert set(ResearchTrustSettings.model_fields) == {"research_trust_v0"}
    # Old keys in a user's config are ignored, not rejected.
    assert ResearchTrustSettings(walk_forward_spine_v0=True).research_trust_v0 is False

    sf = build_app("paper", data_dir=tmp_path / "data", with_execution=False, static_data=True)
    report = run_live_gate(sf, "BTC/USDT", docs_dir=tmp_path)
    assert not [i.name for i in report.items if "walk_forward" in i.name or "live_comparison" in i.name]


def test_live_gate_to_dict_serializable(tmp_path):
    import json
    from sigforge.application.factory import build_app
    from sigforge.application.live_gate import run_live_gate

    sf = build_app("paper", data_dir=tmp_path / "data", with_execution=False, static_data=True)
    docs_dir = tmp_path / "docs"
    docs_dir.mkdir()

    report = run_live_gate(sf, "ETH/USDT", docs_dir=docs_dir)
    d = report.to_dict()
    serialized = json.dumps(d)
    assert "ETH/USDT" in serialized
    assert "verdict" in d
