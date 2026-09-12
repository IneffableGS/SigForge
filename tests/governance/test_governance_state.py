from __future__ import annotations

import json
from pathlib import Path

import pytest

from sigforge.governance.checks.governance_state import GovernanceStateCheck
from sigforge.governance.config import GovernanceConfig
from sigforge.governance.context import RepoContext
from sigforge.governance.model import MissingInputError, Verdict
from tests.governance.conftest import write_file


CFG = """
version: 1
checks_enabled:
  governance_state: true
frozen_paths: ["src/sigforge/layer5_execution"]
exceptions: []
live_profiles: ["small_live"]
thresholds:
  production_min_edge_bps: 22.0
  certification_min_samples: 50
coverage:
  fail_under: 75
inputs:
  p5_state_path: "docs/audits/p5/p5_continuity_state.json"
  readiness_audit_path: "docs/audits/readiness/audit.json"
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


def _p5_state(
    day0: str = "2026-08-28",
    anchor: str = "2026-08-28T14:43:25Z",
    *,
    status: str = "P5_IN_PROGRESS",
    qualifying: int = 2,
    missing: list[str] | None = None,
) -> dict:
    from datetime import datetime, timedelta

    anchor_dt = datetime.fromisoformat(anchor.replace("Z", "+00:00"))
    chain = [
        (anchor_dt + timedelta(days=i)).strftime("%Y-%m-%d") for i in range(7)
    ]
    return {
        "status": status,
        "day0_utc": day0,
        "day0_anchor_ts_utc": anchor,
        "completion_target_utc": (anchor_dt + timedelta(hours=168)).isoformat(),
        "chain_days_utc": chain,
        "qualifying_days": chain[:qualifying],
        "pending_days": chain[qualifying:],
        "failed_days": [],
        "missing_days": list(missing or []),
    }


def _today_anchor() -> str:
    from datetime import datetime, timezone

    return datetime.now(timezone.utc).strftime("%Y-%m-%dT00:30:00+00:00")


def _seed(git_repo: Path) -> None:
    write_file(
        git_repo,
        "docs/audits/p5/p5_continuity_state.json",
        json.dumps(_p5_state(), sort_keys=True),
    )
    write_file(
        git_repo,
        "docs/audits/readiness/audit.json",
        json.dumps(
            {
                "kind": "post_p5_production_readiness_audit",
                "qualifying_count": 2,
                "required_qualifying_days": 7,
                "verdict": "INCOMPLETE",
            },
            sort_keys=True,
        ),
    )


def _run(root: Path, cfg: GovernanceConfig) -> object:
    return GovernanceStateCheck().run(RepoContext.create(root), cfg)


def test_p5_in_progress_and_readiness_incomplete_is_pending(
    git_repo: Path, tmp_path: Path
) -> None:
    # A fresh chain (day-0 today, nothing past due) is legitimately pending.
    anchor = _today_anchor()
    state = _p5_state(anchor=anchor, day0=anchor[:10], qualifying=1)
    write_file(
        git_repo,
        "docs/audits/p5/p5_continuity_state.json",
        json.dumps(state, sort_keys=True),
    )
    write_file(
        git_repo,
        "docs/audits/readiness/audit.json",
        json.dumps(
            {
                "kind": "post_p5_production_readiness_audit",
                "qualifying_count": 1,
                "required_qualifying_days": 7,
                "verdict": "INCOMPLETE",
            },
            sort_keys=True,
        ),
    )
    res = _run(git_repo, _cfg(tmp_path))
    assert res.verdict is Verdict.PENDING
    assert res.pending_reasons


def test_p5_in_progress_with_past_due_missing_day_fails(
    git_repo: Path, tmp_path: Path
) -> None:
    """Regression for the 2026-08-30..09-03 silent stall."""
    _seed(git_repo)
    res = _run(git_repo, _cfg(tmp_path))
    assert res.verdict is Verdict.FAIL, [f.message for f in res.findings]
    assert any("stalled" in f.message for f in res.findings)


def test_p5_fail_closed_status_is_pending_not_unknown(
    git_repo: Path, tmp_path: Path
) -> None:
    state = _p5_state(
        status="P5_FAIL_CLOSED",
        qualifying=2,
        missing=["2026-08-31", "2026-09-01", "2026-09-02", "2026-09-03"],
    )
    state["pending_days"] = []
    write_file(
        git_repo,
        "docs/audits/p5/p5_continuity_state.json",
        json.dumps(state, sort_keys=True),
    )
    write_file(
        git_repo,
        "docs/audits/readiness/audit.json",
        json.dumps(
            {
                "kind": "post_p5_production_readiness_audit",
                "qualifying_count": 2,
                "required_qualifying_days": 7,
                "verdict": "FAIL_CLOSED",
                "failed_days": [],
                "missing_days": [
                    "2026-08-31",
                    "2026-09-01",
                    "2026-09-02",
                    "2026-09-03",
                ],
            },
            sort_keys=True,
        ),
    )
    res = _run(git_repo, _cfg(tmp_path))
    assert res.verdict is Verdict.PENDING, [f.message for f in res.findings]
    assert any("FAIL_CLOSED" in r for r in res.pending_reasons)


def test_missing_p5_state_is_missing_input(git_repo: Path, tmp_path: Path) -> None:
    with pytest.raises(MissingInputError):
        _run(git_repo, _cfg(tmp_path))


def test_p5_anchor_mutation_fails(git_repo: Path, tmp_path: Path) -> None:
    _seed(git_repo)
    _run(git_repo, _cfg(tmp_path))  # 第一次运行写入 baseline
    write_file(
        git_repo,
        "docs/audits/p5/p5_continuity_state.json",
        json.dumps(_p5_state(day0="2026-08-29"), sort_keys=True),
    )
    res = _run(git_repo, _cfg(tmp_path))
    assert res.verdict is Verdict.FAIL, [f.message for f in res.findings]


def test_p5_status_pass_with_7_days_passes(git_repo: Path, tmp_path: Path) -> None:
    _seed(git_repo)
    state = _p5_state(status="P5_PASS", qualifying=7)
    state["pending_days"] = []
    write_file(
        git_repo,
        "docs/audits/p5/p5_continuity_state.json",
        json.dumps(state, sort_keys=True),
    )
    write_file(
        git_repo,
        "docs/audits/readiness/audit.json",
        json.dumps(
            {
                "kind": "post_p5_production_readiness_audit",
                "qualifying_count": 7,
                "required_qualifying_days": 7,
                "verdict": "PASS",
            },
            sort_keys=True,
        ),
    )
    res = _run(git_repo, _cfg(tmp_path))
    assert res.verdict is Verdict.PASS, [f.message for f in res.findings]


def test_cert_artifact_contradiction_fails(git_repo: Path, tmp_path: Path) -> None:
    _seed(git_repo)
    write_file(
        git_repo,
        "docs/audits/cert/certification_decision.json",
        json.dumps(
            {
                "certified_candidate": True,
                "final_state": "NOT_CERTIFIED",
                "decision_tree": [
                    {"case": "A", "condition": True, "result": "PASS"},
                ],
                "evidence_chain_recheck": {"1_sample_count_ge_50": True},
                "execution_blocked": False,
                "real_trading_eligible": False,
            },
            sort_keys=True,
        ),
    )
    res = _run(git_repo, _cfg(tmp_path))
    assert res.verdict is Verdict.FAIL
    assert any("certification_decision.json" in f.message for f in res.findings)
