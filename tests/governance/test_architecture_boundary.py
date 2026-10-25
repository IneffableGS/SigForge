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


# HG-AUDIT-1025-07: the largest import cycle may only shrink.
_CEILING = """
import_cycle_ceiling:
  max_largest_scc_size: {ceiling}
  approved_id: "HG-TEST"
  approved_at: "2026-10-25T00:00:00Z"
"""


def _cfg_with_ceiling(tmp_path: Path, ceiling: int) -> GovernanceConfig:
    path = tmp_path / "gov_ceiling.yaml"
    path.write_text(CFG_NO_BASELINE + _CEILING.format(ceiling=ceiling), encoding="utf-8")
    return GovernanceConfig.load(path)


def _three_package_cycle(root: Path) -> None:
    write_file(root, "src/sigforge/core/a.py", "from sigforge.persistence import B\n")
    write_file(root, "src/sigforge/persistence/b.py", "from sigforge.application import C\n")
    write_file(root, "src/sigforge/application/c.py", "from sigforge.core import A\n")


def test_import_cycle_above_the_ceiling_fails(git_repo: Path, tmp_path: Path) -> None:
    _three_package_cycle(git_repo)
    res = ArchitectureBoundaryCheck().run(RepoContext.create(git_repo), _cfg_with_ceiling(tmp_path, 2))
    assert res.verdict is Verdict.FAIL
    assert res.meta["largest_scc_size"] == 3
    assert any("import cycle grew" in f.message for f in res.findings)


def test_import_cycle_at_the_ceiling_passes_and_below_asks_to_lower_it(git_repo: Path, tmp_path: Path) -> None:
    _three_package_cycle(git_repo)
    ctx = RepoContext.create(git_repo)
    assert ArchitectureBoundaryCheck().run(ctx, _cfg_with_ceiling(tmp_path, 3)).verdict is Verdict.PASS
    res = ArchitectureBoundaryCheck().run(ctx, _cfg_with_ceiling(tmp_path, 5))
    assert res.verdict is Verdict.PASS
    assert any("lower import_cycle_ceiling" in f.message for f in res.findings)


def test_ceiling_without_approval_is_rejected(tmp_path: Path) -> None:
    import pytest

    from sigforge.governance.config import GovernanceConfigError

    path = tmp_path / "gov.yaml"
    path.write_text(CFG_NO_BASELINE + "import_cycle_ceiling:\n  max_largest_scc_size: 26\n", encoding="utf-8")
    with pytest.raises(GovernanceConfigError, match="Human Gate required"):
        GovernanceConfig.load(path)
