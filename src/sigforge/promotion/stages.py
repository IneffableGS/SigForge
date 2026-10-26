"""Sprint 7 Commit 1: promotion stages + required validation evidence."""

from __future__ import annotations

PROMOTION_STAGES: tuple[str, ...] = (
    "research",
    "backtest",
    "paper",
    "dry_run",
    "demo",
    "small_live",
)

STAGE_INDEX: dict[str, int] = {
    stage: i for i, stage in enumerate(PROMOTION_STAGES)
}

# Stages that require explicit human approval to enter.
HUMAN_APPROVAL_STAGES: frozenset[str] = frozenset({"small_live"})

# Per-target-stage required evidence names (governance/orchestration only;
# does NOT re-implement Safety Gate / live_preflight / evidence judgment).
REQUIRED_EVIDENCE: dict[str, tuple[str, ...]] = {
    "research": ("manifest",),
    "backtest": ("manifest", "backtest_disclosure"),
    "paper": ("manifest", "backtest_disclosure", "oos_ic"),
    "dry_run": (
        "manifest",
        "backtest_disclosure",
        "oos_ic",
        "governance_pass",
    ),
    "demo": (
        "manifest",
        "backtest_disclosure",
        "oos_ic",
        "governance_pass",
        "risk_evidence",
        "tca",
    ),
    "small_live": (
        "manifest",
        "backtest_disclosure",
        "oos_ic",
        "governance_pass",
        "risk_evidence",
        "tca",
        "live_preflight",
        "human_approval",
    ),
}


def stage_index(stage: str) -> int:
    if stage not in STAGE_INDEX:
        raise ValueError(f"unknown promotion stage: {stage}")
    return STAGE_INDEX[stage]


def stage_requires_human(stage: str) -> bool:
    return stage in HUMAN_APPROVAL_STAGES


def required_evidence(stage: str) -> tuple[str, ...]:
    if stage not in REQUIRED_EVIDENCE:
        raise ValueError(f"unknown promotion stage: {stage}")
    return REQUIRED_EVIDENCE[stage]
