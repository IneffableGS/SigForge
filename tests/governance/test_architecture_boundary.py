from __future__ import annotations

from pathlib import Path

from sigforge.governance.checks.architecture_boundary import ArchitectureBoundaryCheck
from sigforge.governance.config import GovernanceConfig
from sigforge.governance.context import RepoContext
from sigforge.governance.model import Verdict
from tests.governance.conftest import write_file


CFG = """
version: 1
checks_enabled:
  architecture_boundary: true
frozen_paths: ["src/sigforge/layer5_execution"]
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
  generated_at: "2026-08-30T00:00:00Z"
  approved_at: "2026-08-30T01:00:00Z"
  edges:
    - src: contracts
      dst: layer1_data
      reason: "existing debt"
      owner: "team"
      approved_id: "APP-B1"
"""


CFG_NO_BASELINE = """
version: 1
checks_enabled:
  architecture_boundary: true
frozen_paths: ["src/sigforge/layer5_execution"]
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


def _cfg(tmp_path: Path, *, with_baseline: bool = True) -> GovernanceConfig:
    text = CFG if with_baseline else CFG_NO_BASELINE
    p = tmp_path / "cfg.yaml"
    p.write_text(text, encoding="utf-8")
    return GovernanceConfig.load(p)


def test_new_cognition_to_execution_violation_fails(
    git_repo: Path, tmp_path: Path
) -> None:
    write_file(
        git_repo,
        "src/sigforge/layer4_decision/x.py",
        "from sigforge.layer5_execution import X\n",
    )
    res = ArchitectureBoundaryCheck().run(
        RepoContext.create(git_repo), _cfg(tmp_path, with_baseline=False)
    )
    assert res.verdict is Verdict.FAIL, [f.message for f in res.findings]


def test_baseline_entry_becomes_warn(git_repo: Path, tmp_path: Path) -> None:
    write_file(
        git_repo,
        "src/sigforge/contracts/y.py",
        "from sigforge.layer1_data import Z\n",
    )
    res = ArchitectureBoundaryCheck().run(RepoContext.create(git_repo), _cfg(tmp_path))
    assert res.verdict is Verdict.PASS, [f.message for f in res.findings]
    assert res.meta["baseline_warn"] == [("contracts", "layer1_data")]


def test_stale_baseline_reported_not_fatal(git_repo: Path, tmp_path: Path) -> None:
    res = ArchitectureBoundaryCheck().run(RepoContext.create(git_repo), _cfg(tmp_path))
    assert res.verdict is Verdict.PASS
    assert res.meta["stale_baseline"] == [("contracts", "layer1_data")]
