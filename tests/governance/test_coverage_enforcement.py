from __future__ import annotations

from pathlib import Path

from sigforge.governance.checks.coverage_enforcement import CoverageEnforcementCheck
from sigforge.governance.config import GovernanceConfig
from sigforge.governance.context import RepoContext
from sigforge.governance.model import Verdict
from tests.governance.conftest import write_file


CFG = """
version: 1
checks_enabled:
  coverage_enforcement: true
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
  ci_workflow_path: ".github/workflows/ci.yml"
  pyproject_path: "pyproject.toml"
  source_root: "src/sigforge"
architecture_baseline:
  generated_at: null
  approved_at: null
  edges: []
"""


def _cfg(tmp_path: Path) -> GovernanceConfig:
    p = tmp_path / "cfg.yaml"
    p.write_text(CFG, encoding="utf-8")
    return GovernanceConfig.load(p)


def _seed(git_repo: Path) -> None:
    write_file(
        git_repo,
        "pyproject.toml",
        "[tool.coverage.report]\nfail_under = 75\n",
    )
    write_file(
        git_repo,
        ".github/workflows/ci.yml",
        (
            "jobs:\n"
            "  test:\n"
            "    steps:\n"
            "      - run: pytest --cov=sigforge --cov-report=term-missing "
            "--cov-fail-under=75\n"
        ),
    )


def test_matching_contract_passes(git_repo: Path, tmp_path: Path) -> None:
    _seed(git_repo)
    res = CoverageEnforcementCheck().run(RepoContext.create(git_repo), _cfg(tmp_path))
    assert res.verdict is Verdict.PASS, [f.message for f in res.findings]


def test_missing_fail_under_flag_fails(git_repo: Path, tmp_path: Path) -> None:
    _seed(git_repo)
    write_file(
        git_repo,
        ".github/workflows/ci.yml",
        "jobs:\n  test:\n    steps:\n      - run: pytest --cov=sigforge\n",
    )
    res = CoverageEnforcementCheck().run(RepoContext.create(git_repo), _cfg(tmp_path))
    assert res.verdict is Verdict.FAIL, [f.message for f in res.findings]


def test_pyproject_fail_under_mismatch_fails(git_repo: Path, tmp_path: Path) -> None:
    _seed(git_repo)
    write_file(
        git_repo,
        "pyproject.toml",
        "[tool.coverage.report]\nfail_under = 80\n",
    )
    res = CoverageEnforcementCheck().run(RepoContext.create(git_repo), _cfg(tmp_path))
    assert res.verdict is Verdict.FAIL, [f.message for f in res.findings]
