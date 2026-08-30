from __future__ import annotations

from pathlib import Path

import pytest

from sigforge.governance.config import GovernanceConfig, GovernanceConfigError


VALID = """
version: 1
checks_enabled:
  frozen_zone_integrity: true
frozen_paths:
  - "src/sigforge/layer5_execution"
exceptions: []
live_profiles: ["small_live"]
thresholds:
  production_min_edge_bps: 22.0
  certification_min_samples: 50
coverage:
  fail_under: 75
inputs:
  p5_state_path: "x.json"
  readiness_audit_path: "y.json"
  certification_glob: "docs/audits/**/certification_decision.json"
  ci_workflow_path: "ci.yml"
  pyproject_path: "pyproject.toml"
  source_root: "src/sigforge"
architecture_baseline:
  generated_at: null
  approved_at: null
  edges: []
"""


def write_cfg(tmp_path: Path, text: str) -> Path:
    p = tmp_path / "governance.yaml"
    p.write_text(text, encoding="utf-8")
    return p


def test_loads_valid_config(tmp_path: Path) -> None:
    cfg = GovernanceConfig.load(write_cfg(tmp_path, VALID))
    assert cfg.frozen_paths == ("src/sigforge/layer5_execution",)
    assert cfg.checks_enabled["frozen_zone_integrity"] is True
    assert cfg.architecture_baseline.edges == ()


def test_exception_missing_approved_id_rejected(tmp_path: Path) -> None:
    text = VALID.replace(
        "exceptions: []",
        """
exceptions:
  - check_id: frozen_zone_integrity
    reason: "no approved_id"
    approved_at: "2026-08-30T00:00:00Z"
    approver: "alice"
""",
    )
    with pytest.raises(GovernanceConfigError):
        GovernanceConfig.load(write_cfg(tmp_path, text))


def test_exception_bad_timestamp_rejected(tmp_path: Path) -> None:
    text = VALID.replace(
        "exceptions: []",
        """
exceptions:
  - check_id: frozen_zone_integrity
    approved_id: "APP-1"
    reason: "ok"
    approved_at: "not-a-date"
    approver: "alice"
""",
    )
    with pytest.raises(GovernanceConfigError):
        GovernanceConfig.load(write_cfg(tmp_path, text))


def test_baseline_edges_without_approval_rejected(tmp_path: Path) -> None:
    text = VALID.replace(
        "architecture_baseline:\n  generated_at: null\n  approved_at: null\n  edges: []",
        """
architecture_baseline:
  generated_at: "2026-08-30T00:00:00Z"
  approved_at: null
  edges:
    - src: contracts
      dst: layer1_data
      reason: "existing debt"
      owner: "team"
      approved_id: "APP-2"
""",
    )
    with pytest.raises(GovernanceConfigError):
        GovernanceConfig.load(write_cfg(tmp_path, text))


def test_valid_exception_and_baseline_load(tmp_path: Path) -> None:
    text = (
        VALID.replace(
            "exceptions: []",
            """
exceptions:
  - check_id: frozen_zone_integrity
    approved_id: "APP-1"
    reason: "approved change"
    approved_at: "2026-08-30T00:00:00Z"
    approver: "alice"
""",
        )
        .replace(
            "architecture_baseline:\n  generated_at: null\n  approved_at: null\n  edges: []",
            """
architecture_baseline:
  generated_at: "2026-08-30T00:00:00Z"
  approved_at: "2026-08-30T01:00:00Z"
  edges:
    - src: contracts
      dst: layer1_data
      reason: "existing debt"
      owner: "team"
      approved_id: "APP-2"
""",
        )
    )
    cfg = GovernanceConfig.load(write_cfg(tmp_path, text))
    assert len(cfg.exceptions) == 1
    assert cfg.exceptions[0].approved_id == "APP-1"
    assert cfg.architecture_baseline.edges[0].approved_id == "APP-2"
