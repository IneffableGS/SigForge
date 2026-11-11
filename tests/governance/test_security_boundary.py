from __future__ import annotations

from pathlib import Path

from sigforge.governance.checks.security_boundary import SecurityBoundaryCheck
from sigforge.governance.config import GovernanceConfig
from sigforge.governance.context import RepoContext
from sigforge.governance.model import Verdict
from tests.governance.conftest import write_file


CFG = """
version: 1
checks_enabled:
  security_boundary: true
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


def test_clean_repo_passes(git_repo: Path, tmp_path: Path) -> None:
    res = SecurityBoundaryCheck().run(RepoContext.create(git_repo), _cfg(tmp_path))
    assert res.verdict is Verdict.PASS


def test_order_call_in_cognition_fails(git_repo: Path, tmp_path: Path) -> None:
    write_file(
        git_repo,
        "src/sigforge/layer4_decision/bad.py",
        "self.exchange.create_entry_order(symbol='X')\n",
    )
    res = SecurityBoundaryCheck().run(RepoContext.create(git_repo), _cfg(tmp_path))
    assert res.verdict is Verdict.FAIL
    assert any("layer4_decision/bad.py" in f.message for f in res.findings)


def test_order_call_in_layer5_allowed(git_repo: Path, tmp_path: Path) -> None:
    write_file(
        git_repo,
        "src/sigforge/layer5_execution/oms.py",
        "self.exchange.create_entry_order(symbol='X')\n",
    )
    res = SecurityBoundaryCheck().run(RepoContext.create(git_repo), _cfg(tmp_path))
    assert res.verdict is Verdict.PASS


def test_regex_string_is_not_a_call(git_repo: Path, tmp_path: Path) -> None:
    write_file(
        git_repo,
        "src/sigforge/layer4_decision/runtime/negative_paths.py",
        'BAD = r"create_entry_order\\s*\\("\n',
    )
    res = SecurityBoundaryCheck().run(RepoContext.create(git_repo), _cfg(tmp_path))
    assert res.verdict is Verdict.PASS


def test_live_profile_force_open_true_fails(git_repo: Path, tmp_path: Path) -> None:
    write_file(
        git_repo,
        "config/small_live/sigforge.yaml",
        "safety:\n  force_open: true\n  auto_confirm_modes: []\n",
    )
    res = SecurityBoundaryCheck().run(RepoContext.create(git_repo), _cfg(tmp_path))
    assert res.verdict is Verdict.FAIL


def test_live_profile_auto_confirm_live_fails(git_repo: Path, tmp_path: Path) -> None:
    write_file(
        git_repo,
        "config/small_live/sigforge.yaml",
        "safety:\n  force_open: false\n  auto_confirm_modes: [live]\n",
    )
    res = SecurityBoundaryCheck().run(RepoContext.create(git_repo), _cfg(tmp_path))
    assert res.verdict is Verdict.FAIL


def test_settings_v0_flag_default_true_fails(git_repo: Path, tmp_path: Path) -> None:
    write_file(
        git_repo,
        "src/sigforge/core/config/settings.py",
        "class ExecutionSettings:\n    kill_switch_v0: bool = True\n",
    )
    res = SecurityBoundaryCheck().run(RepoContext.create(git_repo), _cfg(tmp_path))
    assert res.verdict is Verdict.FAIL


# owner exception EXPERIMENTAL-LIVE-2026-11-04 (option A): one file, only while the signed scope is active

_XL = "src/sigforge/application/experimental_live.py"
_SCOPE = "docs/governance/2026-11-05-experimental-live-unattended-scope.json"  # HG-UNATTENDED-1105


_XL_SOURCE = ("def go(client, scope):\n"
              "    if read_kill_switch(scope.kill_switch).blocks_new_risk:\n"
              "        raise RuntimeError('KILL_SWITCH')\n"
              "    return client.create_order(symbol='X')\n")
_KILL_SWITCH = ', "kill_switch": {"store": "data/soak_demo/sigforge.db", "on_unreadable": "no_new_risk"}'


def _xl_repo(git_repo: Path, *, expires: str | None, approved_by: str = "IneffableGS", source: str = _XL_SOURCE,
             kill_switch: str = _KILL_SWITCH) -> None:
    write_file(git_repo, _XL, source)
    if expires is not None:
        write_file(git_repo, _SCOPE, '{"approved_by": "%s", "expires_at": "%s"%s}' % (approved_by, expires,
                                                                                         kill_switch))


def test_experimental_trader_allowed_only_while_its_scope_is_active(git_repo: Path, tmp_path: Path) -> None:
    _xl_repo(git_repo, expires="2099-01-01T00:00:00+00:00")
    assert SecurityBoundaryCheck().run(RepoContext.create(git_repo), _cfg(tmp_path)).verdict is Verdict.PASS


def test_experimental_trader_blocked_when_the_scope_expired_or_is_missing(git_repo: Path, tmp_path: Path) -> None:
    _xl_repo(git_repo, expires="2000-01-01T00:00:00+00:00")
    assert SecurityBoundaryCheck().run(RepoContext.create(git_repo), _cfg(tmp_path)).verdict is Verdict.FAIL


def test_experimental_trader_blocked_without_a_scope_or_an_approver(git_repo: Path, tmp_path: Path) -> None:
    _xl_repo(git_repo, expires=None)
    assert SecurityBoundaryCheck().run(RepoContext.create(git_repo), _cfg(tmp_path)).verdict is Verdict.FAIL


def test_the_exception_covers_no_other_file(git_repo: Path, tmp_path: Path) -> None:
    _xl_repo(git_repo, expires="2099-01-01T00:00:00+00:00")
    write_file(git_repo, "src/sigforge/application/other.py", "def go(c):\n    return c.create_order()\n")
    assert SecurityBoundaryCheck().run(RepoContext.create(git_repo), _cfg(tmp_path)).verdict is Verdict.FAIL


# HG-EXP-KILL-1110 decision 8 (CHG-2026-11-064): the exception holds only while the trader obeys the backend Kill
# Switch: the signed scope names its store and the exception file calls the check.


def test_the_exception_needs_the_kill_switch_in_the_signed_scope(git_repo: Path, tmp_path: Path) -> None:
    _xl_repo(git_repo, expires="2099-01-01T00:00:00+00:00", kill_switch="")
    res = SecurityBoundaryCheck().run(RepoContext.create(git_repo), _cfg(tmp_path))
    assert res.verdict is Verdict.FAIL
    assert any("kill switch" in f.message.lower() and "scope" in f.message.lower() for f in res.findings)


def test_the_exception_needs_the_kill_switch_check_in_the_code(git_repo: Path, tmp_path: Path) -> None:
    _xl_repo(git_repo, expires="2099-01-01T00:00:00+00:00",
             source="# read_kill_switch is gone\ndef go(client):\n    return client.create_order(symbol='X')\n")
    res = SecurityBoundaryCheck().run(RepoContext.create(git_repo), _cfg(tmp_path))
    assert res.verdict is Verdict.FAIL
    assert any("read_kill_switch" in f.message for f in res.findings)
