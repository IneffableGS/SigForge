"""HG-BM governance check + IntentSource boundary."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

from sigforge.governance.checks.bootstrap_measurement import (
    BootstrapMeasurementCheck,
)
from sigforge.governance.model import Severity, Verdict


def test_governance_check_passes_and_declares_block_severity() -> None:
    check = BootstrapMeasurementCheck()
    assert check.check_id == "bootstrap_measurement"
    assert check.severity is Severity.BLOCK
    assert check.pending_allowed is False
    ctx = SimpleNamespace(root=Path.cwd())
    result = check.run(ctx, cfg=None)
    assert result.verdict is Verdict.PASS, [f.message for f in result.findings]


def test_governance_check_is_registered() -> None:
    from sigforge.governance import checks  # noqa: F401 - registration side effect
    from sigforge.governance.runner import REGISTRY

    assert "bootstrap_measurement" in REGISTRY


def test_no_bootstrap_intent_source_member_exists() -> None:
    from sigforge.contracts.intent_source import IntentSource

    assert not hasattr(IntentSource, "BOOTSTRAP_MEASUREMENT")
    assert {member.value for member in IntentSource} == {
        "SIGNAL",
        "AI",
        "HUMAN",
        "EXTERNAL",
        "RESEARCH_ADVISORY",
        "EXPERIMENTAL",
        "STRATEGY_DECISION",
    }


def test_governance_check_detects_a_raised_constant(monkeypatch) -> None:
    import sigforge.contracts.bootstrap_measurement as contract

    monkeypatch.setattr(contract, "VALID_SAMPLE_TARGET", 100)
    findings = BootstrapMeasurementCheck().run(
        SimpleNamespace(root=Path.cwd()), cfg=None
    ).findings
    assert findings
