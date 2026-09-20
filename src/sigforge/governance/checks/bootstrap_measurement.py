"""Governance check: Bootstrap Measurement invariants (HG-BM-01 .. HG-BM-06A).

Read-only. It verifies that the Bootstrap Measurement plane stays inside its
approved boundaries:

* frozen governance constants (50 / 60 / 1 / 1 / automatic loop prohibited)
* no ``IntentSource.BOOTSTRAP_MEASUREMENT`` anywhere in the source tree
* the bootstrap modules never import or construct the candidate / certification
  / production-strategy planes
* no scheduling or background-loop construct exists in the bootstrap plane
* the persistence namespace is the dedicated bootstrap namespace (never pilot)

The check is NOT a runtime protection: the runtime guards, the append-only
store and the application submission path carry the actual enforcement.
"""

from __future__ import annotations

import ast
from pathlib import Path

from sigforge.governance.context import RepoContext
from sigforge.governance.model import (
    CheckResult,
    Finding,
    MissingInputError,
    Severity,
    Verdict,
)

_BOOTSTRAP_MODULES = (
    Path("contracts") / "bootstrap_measurement.py",
    Path("application") / "bootstrap_measurement.py",
    Path("application") / "bootstrap_measurement_store.py",
    Path("application") / "bootstrap_evidence.py",
)

_FORBIDDEN_IMPORT_TOKENS = (
    "strategy_engine",
    "certified_candidate",
    "production_strategy_registry",
    "research_certification",
    "qualification_result",
    "strategy_authority",
)

_FORBIDDEN_NAME_TOKENS = (
    "StrategyDecision",
    "ProductionStrategyRecord",
    "CertifiedCandidate",
    "CertificationDecision",
)

_LOOP_IMPORT_TOKENS = (
    "sched",
    "schedule",
    "apscheduler",
    "croniter",
    "threading",
    "multiprocessing",
)

_NAMESPACE_DIR_EXPECTED = "bootstrap_measurement"


class BootstrapMeasurementCheck:
    check_id = "bootstrap_measurement"
    severity = Severity.BLOCK
    pending_allowed = False

    def run(self, ctx: RepoContext, cfg: object) -> CheckResult:
        src_root = ctx.root / "src" / "sigforge"
        findings: list[Finding] = []

        for relative in _BOOTSTRAP_MODULES:
            path = src_root / relative
            if not path.is_file():
                raise MissingInputError(f"bootstrap module missing: {path}")

        findings.extend(_contract_constants())
        findings.extend(_intent_source_scan(ctx.root))
        findings.extend(_module_boundary_scan(src_root))
        findings.extend(_namespace_scan(src_root))

        return CheckResult(
            check_id=self.check_id,
            severity=self.severity,
            verdict=Verdict.FAIL if findings else Verdict.PASS,
            findings=findings,
            meta={
                "valid_sample_target": 50,
                "attempt_cap": 60,
                "maximum_open_measurement": 1,
                "automatic_loop": "permanently prohibited",
            },
        )


def _contract_constants() -> list[Finding]:
    from sigforge.contracts import bootstrap_measurement as contract

    findings: list[Finding] = []
    expected = {
        "VALID_SAMPLE_TARGET": 50,
        "ATTEMPT_CAP": 60,
        "MAXIMUM_CONCURRENT_MEASUREMENT": 1,
        "MAXIMUM_OPEN_MEASUREMENT": 1,
    }
    for name, value in expected.items():
        actual = getattr(contract, name, None)
        if actual != value:
            findings.append(
                Finding(
                    f"bootstrap governance constant changed: {name}",
                    {"expected": value, "actual": actual},
                )
            )
    if getattr(contract, "AUTOMATIC_LOOP_PERMITTED", True) is not False:
        findings.append(
            Finding("automatic loop must stay permanently prohibited")
        )
    return findings


def _intent_source_scan(root: Path) -> list[Finding]:
    findings: list[Finding] = []
    token = "BOOTSTRAP_MEASUREMENT"
    for path in (root / "src").rglob("*.py"):
        if "intent_source" not in path.name:
            continue
        text = path.read_text(encoding="utf-8", errors="ignore")
        if token in text:
            findings.append(
                Finding(
                    "IntentSource must not gain a bootstrap measurement member",
                    {"path": str(path.relative_to(root))},
                )
            )
    return findings


def _module_boundary_scan(src_root: Path) -> list[Finding]:
    findings: list[Finding] = []
    for relative in _BOOTSTRAP_MODULES:
        path = src_root / relative
        source = path.read_text(encoding="utf-8")
        rel = path.relative_to(src_root.parent.parent).as_posix()
        tree = ast.parse(source)
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    findings.extend(
                        _forbidden_hit(rel, alias.name, node.lineno, "import")
                    )
                    findings.extend(_loop_hit(rel, alias.name, node.lineno))
            elif isinstance(node, ast.ImportFrom):
                module = node.module or ""
                findings.extend(_forbidden_hit(rel, module, node.lineno, "from"))
                findings.extend(_loop_hit(rel, module, node.lineno))
            elif isinstance(node, ast.Name):
                for token in _FORBIDDEN_NAME_TOKENS:
                    if node.id == token:
                        findings.append(
                            Finding(
                                "bootstrap plane must not reference a strategy/"
                                "candidate/certification identity",
                                {"path": rel, "line": node.lineno, "name": token},
                            )
                        )
            elif isinstance(node, ast.While):
                if isinstance(node.test, ast.Constant) and node.test.value is True:
                    findings.append(
                        Finding(
                            "bootstrap plane must not contain an unbounded loop",
                            {"path": rel, "line": node.lineno},
                        )
                    )
    return findings


def _forbidden_hit(rel: str, module: str, line: int, kind: str) -> list[Finding]:
    for token in _FORBIDDEN_IMPORT_TOKENS:
        if token in module:
            return [
                Finding(
                    "bootstrap plane must not import the strategy/candidate/"
                    "certification plane",
                    {"path": rel, "line": line, "kind": kind, "module": module},
                )
            ]
    return []


def _loop_hit(rel: str, module: str, line: int) -> list[Finding]:
    head = module.split(".")[0]
    if head in _LOOP_IMPORT_TOKENS:
        return [
            Finding(
                "bootstrap plane must not schedule or run background work",
                {"path": rel, "line": line, "module": module},
            )
        ]
    return []


def _namespace_scan(src_root: Path) -> list[Finding]:
    from sigforge.application import bootstrap_measurement_store as store

    findings: list[Finding] = []
    if store.NAMESPACE_DIR != _NAMESPACE_DIR_EXPECTED:
        findings.append(
            Finding(
                "bootstrap store namespace changed",
                {"expected": _NAMESPACE_DIR_EXPECTED, "actual": store.NAMESPACE_DIR},
            )
        )
    if "pilot" in store.NAMESPACE_DIR:
        findings.append(
            Finding("bootstrap records must never live in the pilot namespace")
        )
    return findings
