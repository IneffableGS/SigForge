from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path


CLI_CFG = """
version: 1
checks_enabled: {}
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


def _write_config(git_repo: Path) -> None:
    p = git_repo / "config" / "governance.yaml"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(CLI_CFG, encoding="utf-8")


def _run_cli(root: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", "sigforge.governance", *args],
        cwd=root,
        capture_output=True,
        text=True,
        timeout=120,
    )


def test_cli_runs_check_exit_0(git_repo: Path) -> None:
    _write_config(git_repo)
    proc = _run_cli(git_repo, "check", "--check", "frozen_zone_integrity")
    assert proc.returncode == 0


def test_cli_unknown_check_exit_2(git_repo: Path) -> None:
    _write_config(git_repo)
    proc = _run_cli(git_repo, "check", "--check", "nope")
    assert proc.returncode == 2


def test_cli_missing_input_exit_3(git_repo: Path) -> None:
    _write_config(git_repo)
    proc = _run_cli(git_repo, "check", "--check", "governance_state")
    assert proc.returncode == 3


def test_cli_json_output_and_evidence(git_repo: Path, tmp_path: Path) -> None:
    _write_config(git_repo)
    out = tmp_path / "ev"
    proc = _run_cli(
        git_repo,
        "check",
        "--check",
        "frozen_zone_integrity",
        "--format",
        "json",
        "--output",
        str(out),
    )
    assert proc.returncode == 0
    data = json.loads(proc.stdout)
    assert data["verdict"] in {"PASS", "PENDING", "FAIL"}
    assert (out / "summary.json").is_file()
