from __future__ import annotations

from pathlib import Path

from sigforge.governance.checks.config_invariant import ConfigInvariantCheck
from sigforge.governance.config import GovernanceConfig
from sigforge.governance.context import RepoContext
from sigforge.governance.model import Verdict
from tests.governance.conftest import write_file


CFG = """
version: 1
checks_enabled:
  config_invariant: true
frozen_paths: ["src/sigforge/layer5_execution"]
exceptions: []
live_profiles: ["small_live"]
thresholds:
  production_min_edge_bps: 22.0
  certification_min_samples: 50
  utc_drift_threshold_s: 1.0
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


def _seed(git_repo: Path) -> None:
    write_file(
        git_repo,
        "src/sigforge/layer7_evolution/alpha/production_contract.py",
        "PRODUCTION_MIN_EDGE_BPS = 22.0\n",
    )
    write_file(
        git_repo,
        "src/sigforge/layer7_evolution/alpha/research_evaluation.py",
        "def has_sufficient_evidence(self, min_samples: int = 50) -> bool:\n    return True\n",
    )
    write_file(
        git_repo,
        "src/sigforge/layer1_data/sources/bookticker/utc_drift.py",
        "DRIFT_THRESHOLD_S = 1.0\n",
    )


def _cfg(tmp_path: Path) -> GovernanceConfig:
    p = tmp_path / "cfg.yaml"
    p.write_text(CFG, encoding="utf-8")
    return GovernanceConfig.load(p)


def test_matching_thresholds_pass(git_repo: Path, tmp_path: Path) -> None:
    _seed(git_repo)
    res = ConfigInvariantCheck().run(RepoContext.create(git_repo), _cfg(tmp_path))
    assert res.verdict is Verdict.PASS


def test_edge_threshold_change_fails(git_repo: Path, tmp_path: Path) -> None:
    _seed(git_repo)
    write_file(
        git_repo,
        "src/sigforge/layer7_evolution/alpha/production_contract.py",
        "PRODUCTION_MIN_EDGE_BPS = 15.0\n",
    )
    res = ConfigInvariantCheck().run(RepoContext.create(git_repo), _cfg(tmp_path))
    assert res.verdict is Verdict.FAIL, [f.message for f in res.findings]
    assert any("PRODUCTION_MIN_EDGE_BPS" in f.message for f in res.findings)


def test_min_samples_change_fails(git_repo: Path, tmp_path: Path) -> None:
    _seed(git_repo)
    write_file(
        git_repo,
        "src/sigforge/layer7_evolution/alpha/research_evaluation.py",
        "def has_sufficient_evidence(self, min_samples: int = 30) -> bool:\n    return True\n",
    )
    res = ConfigInvariantCheck().run(RepoContext.create(git_repo), _cfg(tmp_path))
    assert res.verdict is Verdict.FAIL, [f.message for f in res.findings]


def test_clock_threshold_change_fails(git_repo: Path, tmp_path: Path) -> None:
    _seed(git_repo)
    write_file(
        git_repo,
        "src/sigforge/layer1_data/sources/bookticker/utc_drift.py",
        "DRIFT_THRESHOLD_S = 5.0\n",
    )
    res = ConfigInvariantCheck().run(RepoContext.create(git_repo), _cfg(tmp_path))
    assert res.verdict is Verdict.FAIL, [f.message for f in res.findings]
    assert any("DRIFT_THRESHOLD_S" in f.message for f in res.findings)


def test_clock_threshold_missing_from_governance_fails(
    git_repo: Path, tmp_path: Path
) -> None:
    _seed(git_repo)
    cfg_text = CFG.replace("  utc_drift_threshold_s: 1.0\n", "")
    p = tmp_path / "cfg_no_clock.yaml"
    p.write_text(cfg_text, encoding="utf-8")
    res = ConfigInvariantCheck().run(
        RepoContext.create(git_repo), GovernanceConfig.load(p)
    )
    assert res.verdict is Verdict.FAIL, [f.message for f in res.findings]
    assert any("utc_drift_threshold_s missing" in f.message for f in res.findings)


def test_unit_clock_threshold_mismatch_fails(git_repo: Path, tmp_path: Path) -> None:
    _seed(git_repo)
    write_file(
        git_repo,
        "config/research/bbo_cd_collector.json",
        '{"utc_drift_threshold_s": 3.0}\n',
    )
    res = ConfigInvariantCheck().run(RepoContext.create(git_repo), _cfg(tmp_path))
    assert res.verdict is Verdict.FAIL, [f.message for f in res.findings]
    assert any("research config" in f.message for f in res.findings)
