from __future__ import annotations

import ast
import json
from pathlib import Path

from sigforge.governance.config import GovernanceConfig
from sigforge.governance.context import RepoContext
from sigforge.governance.model import (
    CheckResult,
    Finding,
    MissingInputError,
    Severity,
    Verdict,
)


class ConfigInvariantCheck:
    check_id = "config_invariant"
    severity = Severity.BLOCK
    pending_allowed = False

    def run(self, ctx: RepoContext, cfg: GovernanceConfig) -> CheckResult:
        src_root = ctx.root / cfg.inputs["source_root"]
        edge_path = src_root / "layer7_evolution" / "alpha" / "production_contract.py"
        samples_path = (
            src_root / "layer7_evolution" / "alpha" / "research_evaluation.py"
        )
        if not edge_path.is_file():
            raise MissingInputError(f"production_contract.py missing: {edge_path}")
        if not samples_path.is_file():
            raise MissingInputError(f"research_evaluation.py missing: {samples_path}")
        clock_path = (
            src_root / "layer1_data" / "sources" / "bookticker" / "utc_drift.py"
        )
        if not clock_path.is_file():
            raise MissingInputError(f"utc_drift.py missing: {clock_path}")
        findings: list[Finding] = []
        expected_edge = float(cfg.thresholds["production_min_edge_bps"])
        expected_samples = float(cfg.thresholds["certification_min_samples"])
        actual_edge = _read_assigned_constant(edge_path, "PRODUCTION_MIN_EDGE_BPS")
        actual_samples = _read_func_default(
            samples_path, "has_sufficient_evidence", "min_samples"
        )
        if actual_edge is None or actual_edge != expected_edge:
            findings.append(
                Finding(
                    "PRODUCTION_MIN_EDGE_BPS mismatch",
                    {"expected": expected_edge, "actual": actual_edge},
                )
            )
        if actual_samples is None or actual_samples != expected_samples:
            findings.append(
                Finding(
                    "has_sufficient_evidence min_samples mismatch",
                    {"expected": expected_samples, "actual": actual_samples},
                )
            )
        # Gate 2 clock threshold: one governance value, verified against the code
        # constant and against the unit's recorded research config.
        expected_clock = cfg.thresholds.get("utc_drift_threshold_s")
        actual_clock = _read_assigned_constant(clock_path, "DRIFT_THRESHOLD_S")
        unit_clock = _read_unit_threshold(ctx.root)
        if expected_clock is None:
            findings.append(
                Finding("utc_drift_threshold_s missing from governance thresholds")
            )
        else:
            expected_clock = float(expected_clock)
            if actual_clock is None or actual_clock != expected_clock:
                findings.append(
                    Finding(
                        "DRIFT_THRESHOLD_S mismatch",
                        {"expected": expected_clock, "actual": actual_clock},
                    )
                )
            if unit_clock is not None and unit_clock != expected_clock:
                findings.append(
                    Finding(
                        "research config utc_drift_threshold_s mismatch",
                        {"expected": expected_clock, "actual": unit_clock},
                    )
                )
        if not cfg.checks_enabled:
            findings.append(Finding("checks_enabled must not be empty"))
        return CheckResult(
            check_id=self.check_id,
            severity=self.severity,
            verdict=Verdict.FAIL if findings else Verdict.PASS,
            findings=findings,
            meta={
                "production_min_edge_bps": actual_edge,
                "certification_min_samples": actual_samples,
                "utc_drift_threshold_s": actual_clock,
            },
        )


def _read_assigned_constant(path: Path, name: str) -> float | None:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign) and any(
            isinstance(t, ast.Name) and t.id == name for t in node.targets
        ):
            value = node.value
            if isinstance(value, ast.Constant) and isinstance(value.value, (int, float)):
                return float(value.value)
    return None


def _read_func_default(path: Path, func: str, arg: str) -> float | None:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef) and node.name == func:
            defaults = node.args.defaults
            args = node.args.args
            offset = len(args) - len(defaults)
            for i, default in enumerate(defaults):
                if args[offset + i].arg == arg:
                    if isinstance(default, ast.Constant) and isinstance(
                        default.value, (int, float)
                    ):
                        return float(default.value)
    return None


def _read_unit_threshold(root: Path) -> float | None:
    """The unit's recorded clock threshold, or ``None`` when not present."""
    path = root / "config" / "research" / "bbo_cd_collector.json"
    if not path.is_file():
        return None
    try:
        body = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    value = body.get("utc_drift_threshold_s")
    return float(value) if isinstance(value, (int, float)) else None
