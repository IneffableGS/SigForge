from __future__ import annotations

from pathlib import Path

from sigforge.governance.checks.dead_code_report import DeadCodeReportCheck
from sigforge.governance.checks.trend_report import TrendReportCheck
from sigforge.governance.config import GovernanceConfig
from sigforge.governance.context import RepoContext
from sigforge.governance.model import Severity, Verdict
from tests.governance.conftest import write_file


CFG = """
version: 1
checks_enabled:
  dead_code_report: true
  trend_report: true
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


def _cfg(tmp_path: Path) -> GovernanceConfig:
    p = tmp_path / "cfg.yaml"
    p.write_text(CFG, encoding="utf-8")
    return GovernanceConfig.load(p)


def _seed(git_repo: Path) -> None:
    write_file(git_repo, "src/sigforge/layer2_forecast/m.py", "X = 1\n")


def test_warn_checks_never_fail_aggregate(git_repo: Path, tmp_path: Path) -> None:
    _seed(git_repo)
    ctx = RepoContext.create(git_repo)
    cfg = _cfg(tmp_path)
    for check in (DeadCodeReportCheck(), TrendReportCheck()):
        res = check.run(ctx, cfg)
        assert res.severity is Severity.WARN
        assert res.verdict is Verdict.PASS
        assert isinstance(res.meta, dict)


def test_dead_code_reports_counts(git_repo: Path, tmp_path: Path) -> None:
    _seed(git_repo)
    res = DeadCodeReportCheck().run(RepoContext.create(git_repo), _cfg(tmp_path))
    assert "vulture_findings" in res.meta


def test_trend_report_has_metrics(git_repo: Path, tmp_path: Path) -> None:
    _seed(git_repo)
    res = TrendReportCheck().run(RepoContext.create(git_repo), _cfg(tmp_path))
    assert "scc_count" in res.meta
    assert "file_count" in res.meta
    assert res.meta["scc_count"] >= 0
