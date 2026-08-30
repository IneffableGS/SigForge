from __future__ import annotations

from pathlib import Path

from sigforge.governance.checks.frozen_zone_integrity import FrozenZoneIntegrityCheck
from sigforge.governance.config import GovernanceConfig
from sigforge.governance.context import RepoContext
from sigforge.governance.model import Severity, Verdict
from tests.governance.conftest import write_file


FROZEN_CFG = """
version: 1
checks_enabled:
  frozen_zone_integrity: true
frozen_paths:
  - "src/sigforge/layer5_execution"
  - "config/small_live"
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


def _cfg(tmp_path: Path, *, exceptions: str = "") -> GovernanceConfig:
    text = FROZEN_CFG.replace("exceptions: []", exceptions or "exceptions: []")
    p = tmp_path / "cfg.yaml"
    p.write_text(text, encoding="utf-8")
    return GovernanceConfig.load(p)


def _run(root: Path, cfg: GovernanceConfig) -> object:
    return FrozenZoneIntegrityCheck().run(RepoContext.create(root), cfg)


def test_clean_frozen_tree_passes(git_repo: Path, tmp_path: Path) -> None:
    res = _run(git_repo, _cfg(tmp_path))
    assert res.verdict is Verdict.PASS


def test_staged_modification_fails(git_repo: Path, tmp_path: Path) -> None:
    write_file(
        git_repo,
        "src/sigforge/layer5_execution/oms.py",
        "class OMS: pass  # x\n",
    )
    res = _run(git_repo, _cfg(tmp_path))
    assert res.verdict is Verdict.FAIL
    assert res.severity is Severity.BLOCK
    assert any("layer5_execution/oms.py" in f.message for f in res.findings)


def test_untracked_file_in_frozen_dir_fails(git_repo: Path, tmp_path: Path) -> None:
    write_file(git_repo, "src/sigforge/layer5_execution/new_secret.py", "x = 1\n")
    res = _run(git_repo, _cfg(tmp_path))
    assert res.verdict is Verdict.FAIL


def test_delete_in_frozen_dir_fails(git_repo: Path, tmp_path: Path) -> None:
    (git_repo / "src/sigforge/layer5_execution/oms.py").unlink()
    res = _run(git_repo, _cfg(tmp_path))
    assert res.verdict is Verdict.FAIL


def test_approved_exception_allows_mutation(git_repo: Path, tmp_path: Path) -> None:
    write_file(
        git_repo,
        "src/sigforge/layer5_execution/oms.py",
        "class OMS: pass  # x\n",
    )
    exceptions = """
exceptions:
  - check_id: frozen_zone_integrity
    approved_id: "APP-9"
    reason: "approved frozen change"
    approved_at: "2026-08-30T00:00:00Z"
    approver: "alice"
    paths: ["src/sigforge/layer5_execution/oms.py"]
"""
    res = _run(git_repo, _cfg(tmp_path, exceptions=exceptions))
    assert res.verdict is Verdict.PASS


def test_non_frozen_change_passes(git_repo: Path, tmp_path: Path) -> None:
    write_file(git_repo, "README.md", "changed\n")
    res = _run(git_repo, _cfg(tmp_path))
    assert res.verdict is Verdict.PASS
