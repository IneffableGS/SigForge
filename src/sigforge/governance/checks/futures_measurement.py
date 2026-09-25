"""Governance check: Futures measurement plane stays outside every Gate.

Read-only. The Futures measurement plane is allowed to exist *before* its Human
Gates; what it may never do is decide anything itself:

* the measurement authorization chain stays bound to its approved artifacts;
  ``REAL_MEASUREMENT_AUTHORIZED`` (the production bootstrap constant) stays
  closed, while the Sample #1 gates (account scope, bounded BBO capture) are
  open exactly as their Human Gate recorded;
* no strategy / candidate / certification / production-authority import and no
  ``TradeIntent`` / ``StrategyDecision`` identity in the plane;
* no Frozen Zone import (``layer5_execution``) and no scheduling/background
  work - a measurement is one explicit human-initiated step;
* the immutable Spot research line is never referenced by the plane.

This is defence in depth: the runtime guards, the fail-closed resolvers and the
application lifecycle carry the actual enforcement.
"""

from __future__ import annotations

import ast
from pathlib import Path

from sigforge.governance.model import (
    CheckResult,
    Finding,
    MissingInputError,
    Severity,
    Verdict,
)

FUTURES_MODULES = (
    Path("application") / "futures_measurement_runtime.py",
    Path("application") / "futures_provenance.py",
    Path("application") / "futures_account_scope.py",
    Path("application") / "futures_measurement_lifecycle.py",
    Path("application") / "futures_bbo_deployment.py",
    Path("application") / "futures_research_identity.py",
    Path("application") / "futures_preflight.py",
    Path("application") / "futures_measurement_order_client.py",
    Path("contracts") / "futures_measurement.py",
    Path("cli") / "futures_measurement.py",
)

#: The Gate 1 decision artifacts; the identity gate may only be open while
#: these exist (fingerprint-level verification lives in the deterministic tests).
_GATE1_ARTIFACTS = (
    "docs/research/BM-EDGE-FUTURES-ROUNDTRIP-1/admission.json",
    "docs/research/BM-EDGE-FUTURES-ROUNDTRIP-1/identity.json",
    "docs/research/BM-EDGE-FUTURES-ROUNDTRIP-1/lock.json",
    "docs/research/BM-EDGE-FUTURES-ROUNDTRIP-1/authorization.json",
    "docs/research/BM-EDGE-FUTURES-ROUNDTRIP-1/dataset_declaration.json",
    "docs/research/BM-EDGE-FUTURES-ROUNDTRIP-1/identity_binding.json",
    "docs/research/BM-EDGE-FUTURES-ROUNDTRIP-1/account_scope_rule.json",
    "docs/research/BM-EDGE-FUTURES-ROUNDTRIP-1/account_scope_facts.json",
    "docs/research/BM-EDGE-FUTURES-ROUNDTRIP-1/account_scope_binding.json",
    "docs/research/BM-EDGE-FUTURES-ROUNDTRIP-1/bbo_policy.json",
)

_FORBIDDEN_IMPORT_TOKENS = (
    "layer5_execution",
    "strategy_engine",
    "production_strategy_authority",
    "production_strategy_registry",
    "production_canonical_gate",
    "production_provenance_assembly",
    "candidate_formation",
    "certification_provenance",
    "research_certification",
    "qualification_result",
)

_FORBIDDEN_NAME_TOKENS = (
    "StrategyDecision",
    "TradeIntent",
    "ProductionStrategyRecord",
    "CertificationDecision",
    "CertifiedCandidate",
)

_LOOP_IMPORT_TOKENS = (
    "sched",
    "schedule",
    "apscheduler",
    "croniter",
    "threading",
    "multiprocessing",
)

#: The immutable Spot measurement line; the Futures plane inherits nothing.
_IMMUTABLE_SPOT_LINE = "BM-EDGE-ROUNDTRIP-1"


class FuturesMeasurementCheck:
    check_id = "futures_measurement"
    severity = Severity.BLOCK
    pending_allowed = False

    def run(self, ctx: object, cfg: object) -> CheckResult:
        root = Path(getattr(ctx, "root", Path.cwd()))
        src_root = root / "src" / "sigforge"
        findings: list[Finding] = []

        for relative in FUTURES_MODULES:
            if not (src_root / relative).is_file():
                raise MissingInputError(f"futures measurement module missing: {relative}")

        findings.extend(_closed_gates())
        findings.extend(_module_boundary_scan(src_root))
        findings.extend(_spot_line_scan(src_root))
        findings.extend(_gate1_artifacts(root))

        return CheckResult(
            check_id=self.check_id,
            severity=self.severity,
            verdict=Verdict.FAIL if findings else Verdict.PASS,
            findings=findings,
            meta={
                "authorization_gate": "OPEN_BM-AUTH-2",
                "account_scope_gate": "OPEN_ACCOUNT_SCOPE_GATE",
                "identity_gate": "OPEN_GATE_1",
                "bbo_capture_gate": "OPEN_BOUNDED_SAMPLE_1",
                "canonical_account_scope_approved": True,
                "real_measurement_authorized": False,
                "real_trading_eligible": "NOT_TOUCHED_BY_FUTURES_MEASUREMENT",
            },
        )


def _closed_gates() -> list[Finding]:
    findings: list[Finding] = []
    from sigforge.application import (
        futures_account_scope,
        futures_bbo_deployment,
        futures_measurement_lifecycle,
        futures_measurement_runtime,
        futures_research_identity,
    )

    expected = {
        "futures_measurement_lifecycle.FUTURES_MEASUREMENT_AUTHORIZATION_APPROVED": (
            futures_measurement_lifecycle.FUTURES_MEASUREMENT_AUTHORIZATION_APPROVED,
            True,
        ),
        "futures_account_scope.CANONICAL_ACCOUNT_SCOPE_APPROVED": (
            futures_account_scope.CANONICAL_ACCOUNT_SCOPE_APPROVED,
            True,
        ),
        "futures_research_identity.FINAL_IDENTITY_APPROVED": (
            futures_research_identity.FINAL_IDENTITY_APPROVED,
            True,
        ),
        "futures_bbo_deployment.BBO_CAPTURE_AUTHORIZED": (
            futures_bbo_deployment.BBO_CAPTURE_AUTHORIZED,
            True,
        ),
        "futures_measurement_runtime.ARRIVAL_BBO_EXECUTION_PATH": (
            futures_measurement_runtime.ARRIVAL_BBO_EXECUTION_PATH,
            "BLOCKED_BY_FROZEN_ZONE",
        ),
    }
    for name, (actual, want) in expected.items():
        if actual != want:
            findings.append(
                Finding(
                    f"futures measurement gate constant changed: {name}",
                    {"expected": want, "actual": actual},
                )
            )
    from sigforge.application import bootstrap_measurement_service

    if getattr(bootstrap_measurement_service, "REAL_MEASUREMENT_AUTHORIZED", True) is not False:
        findings.append(
            Finding("REAL_MEASUREMENT_AUTHORIZED must stay False")
        )
    return findings


def _gate1_artifacts(root: Path) -> list[Finding]:
    findings: list[Finding] = []
    for relative in _GATE1_ARTIFACTS:
        if not (root / relative).is_file():
            findings.append(
                Finding(
                    "Gate 1 Futures measurement artifact missing",
                    {"path": relative},
                )
            )
    return findings


def _module_boundary_scan(src_root: Path) -> list[Finding]:
    findings: list[Finding] = []
    for relative in FUTURES_MODULES:
        path = src_root / relative
        rel = path.relative_to(src_root.parent.parent).as_posix()
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    findings.extend(_boundary_hits(rel, alias.name, node.lineno))
            elif isinstance(node, ast.ImportFrom):
                findings.extend(
                    _boundary_hits(rel, node.module or "", node.lineno)
                )
            elif isinstance(node, ast.Name):
                for token in _FORBIDDEN_NAME_TOKENS:
                    if node.id == token:
                        findings.append(
                            Finding(
                                "futures measurement plane must not touch the"
                                " strategy/candidate/certification identity",
                                {"path": rel, "line": node.lineno, "name": token},
                            )
                        )
            elif isinstance(node, ast.While):
                if isinstance(node.test, ast.Constant) and node.test.value is True:
                    findings.append(
                        Finding(
                            "futures measurement plane must not contain an"
                            " unbounded loop",
                            {"path": rel, "line": node.lineno},
                        )
                    )
    return findings


def _boundary_hits(rel: str, module: str, line: int) -> list[Finding]:
    findings: list[Finding] = []
    for token in _FORBIDDEN_IMPORT_TOKENS:
        if token in module:
            findings.append(
                Finding(
                    "futures measurement plane must not import a"
                    " production/strategy/frozen-zone module",
                    {"path": rel, "line": line, "module": module},
                )
            )
    head = module.split(".")[0]
    if head in _LOOP_IMPORT_TOKENS:
        findings.append(
            Finding(
                "futures measurement plane must not schedule or run background work",
                {"path": rel, "line": line, "module": module},
            )
        )
    return findings


def _spot_line_scan(src_root: Path) -> list[Finding]:
    findings: list[Finding] = []
    for relative in FUTURES_MODULES:
        path = src_root / relative
        rel = path.relative_to(src_root.parent.parent).as_posix()
        text = path.read_text(encoding="utf-8")
        if _IMMUTABLE_SPOT_LINE not in text:
            continue
        # The identity builder may only name the line in its refusal list; any
        # other reference would be inheritance from the Spot measurement line.
        if rel.endswith("futures_research_identity.py"):
            continue
        findings.append(
            Finding(
                "futures measurement plane must not reference the immutable"
                " Spot research line",
                {"path": rel},
            )
        )
    return findings
