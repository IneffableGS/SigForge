from __future__ import annotations

import hashlib
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

from sigforge.contracts.certification_decision import CertificationDecision
from sigforge.governance.config import GovernanceConfig
from sigforge.governance.context import RepoContext
from sigforge.governance.model import (
    CheckResult,
    Finding,
    MissingInputError,
    Severity,
    Verdict,
)


class GovernanceStateCheck:
    check_id = "governance_state"
    severity = Severity.BLOCK
    pending_allowed = True

    def run(self, ctx: RepoContext, cfg: GovernanceConfig) -> CheckResult:
        findings: list[Finding] = []
        pending: list[str] = []
        p5_path = ctx.root / cfg.inputs["p5_state_path"]
        readiness_path = ctx.root / cfg.inputs["readiness_audit_path"]
        if not p5_path.is_file():
            raise MissingInputError(f"p5 state missing: {p5_path}")
        if not readiness_path.is_file():
            raise MissingInputError(f"readiness audit missing: {readiness_path}")

        p5 = json.loads(p5_path.read_text(encoding="utf-8"))
        findings.extend(_validate_p5(p5, ctx))
        if p5.get("status") == "P5_IN_PROGRESS":
            pending.append("p5 continuity in progress (time-gated)")
        elif p5.get("status") == "P5_FAIL_CLOSED":
            missing = ", ".join(p5.get("missing_days") or []) or "none recorded"
            pending.append(
                "p5 chain FAIL_CLOSED (missing days: "
                f"{missing}); a new human-approved day-0 chain is required"
            )

        audit = json.loads(readiness_path.read_text(encoding="utf-8"))
        readiness_findings, readiness_pending = _validate_readiness(audit)
        findings.extend(readiness_findings)
        pending.extend(readiness_pending)

        cert_files = sorted(ctx.root.glob(cfg.inputs["certification_glob"]))
        cert_findings, certified_count = _validate_cert_artifacts(cert_files)
        findings.extend(cert_findings)
        return CheckResult(
            check_id=self.check_id,
            severity=self.severity,
            verdict=(
                Verdict.FAIL
                if findings
                else Verdict.PENDING if pending else Verdict.PASS
            ),
            findings=findings,
            meta={
                "p5_status": p5.get("status"),
                "readiness_verdict": audit.get("verdict"),
                "certified_candidates": certified_count,
            },
            pending_reasons=pending,
        )


def _validate_p5(state: dict, ctx: RepoContext) -> list[Finding]:
    findings: list[Finding] = []
    try:
        anchor = datetime.fromisoformat(
            str(state["day0_anchor_ts_utc"]).replace("Z", "+00:00")
        )
    except (KeyError, ValueError):
        return [Finding("p5 state missing/invalid day0_anchor_ts_utc")]
    expected_target = anchor + timedelta(hours=168)
    expected_days = [
        (anchor + timedelta(days=i)).strftime("%Y-%m-%d") for i in range(7)
    ]
    try:
        actual_target = datetime.fromisoformat(
            str(state.get("completion_target_utc")).replace("Z", "+00:00")
        )
    except ValueError:
        actual_target = None
    if actual_target != expected_target:
        findings.append(
            Finding(
                "p5 completion_target mismatch",
                {"expected": expected_target.isoformat(), "actual": state.get("completion_target_utc")},
            )
        )
    if state.get("chain_days_utc") != expected_days:
        findings.append(Finding("p5 chain_days mismatch", {"expected": expected_days}))
    qualifying = set(state.get("qualifying_days") or [])
    pending_days = set(state.get("pending_days") or [])
    if not qualifying.issubset(set(expected_days)):
        findings.append(Finding("p5 qualifying_days outside chain"))
    if state.get("status") == "P5_PASS":
        if len(qualifying) != 7 or pending_days:
            findings.append(
                Finding("p5 status PASS but qualifying != 7 or pending non-empty")
            )
    else:
        if state.get("status") not in ("P5_IN_PROGRESS", "P5_FAIL_CLOSED"):
            findings.append(Finding(f"unknown p5 status: {state.get('status')}"))
        # A chain that is still declared in progress must not silently stall:
        # any past-due UTC day without qualifying evidence is a failure. This
        # is the machine check for the 2026-08-30..09-03 silent stall.
        today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        past_due_missing = [
            day for day in expected_days if day < today and day not in qualifying
        ]
        if past_due_missing and state.get("status") == "P5_IN_PROGRESS":
            findings.append(
                Finding(
                    "p5 chain stalled: past-due days without evidence",
                    {"missing_days": past_due_missing},
                )
            )
        declared_missing = set(state.get("missing_days") or [])
        if declared_missing and not declared_missing.issubset(set(expected_days)):
            findings.append(Finding("p5 missing_days outside chain"))
        if state.get("status") == "P5_FAIL_CLOSED" and not (
            declared_missing or state.get("failed_days")
        ):
            findings.append(
                Finding("p5 FAIL_CLOSED without recorded missing/failed days")
            )
        if len(qualifying) >= 7 and not pending_days:
            findings.append(Finding("p5 in progress but all days qualifying"))
    _check_anchor_baseline(state, ctx, findings)
    return findings


def _check_anchor_baseline(
    state: dict, ctx: RepoContext, findings: list[Finding]
) -> None:
    baseline_dir = ctx.evidence_dir
    baseline_dir.mkdir(parents=True, exist_ok=True)
    baseline_path = baseline_dir / "p5_anchor_baseline.json"
    snapshot = {
        "day0_utc": state.get("day0_utc"),
        "day0_anchor_ts_utc": state.get("day0_anchor_ts_utc"),
        "completion_target_utc": state.get("completion_target_utc"),
    }
    if baseline_path.is_file():
        prior = json.loads(baseline_path.read_text(encoding="utf-8"))
        for key in snapshot:
            if prior.get(key) != snapshot[key]:
                findings.append(
                    Finding(
                        f"p5 anchor baseline mutated: {key}",
                        {"prior": prior.get(key), "now": snapshot[key]},
                    )
                )
    else:
        baseline_path.write_text(
            json.dumps(snapshot, sort_keys=True, indent=2), encoding="utf-8"
        )


def _validate_readiness(audit: dict) -> tuple[list[Finding], list[str]]:
    findings: list[Finding] = []
    pending: list[str] = []
    try:
        count = int(audit["qualifying_count"])
        required = int(audit["required_qualifying_days"])
    except (KeyError, TypeError, ValueError):
        return [Finding("readiness audit missing qualifying fields")], []
    failed = audit.get("failed_days") or []
    missing = audit.get("missing_days") or []
    if failed or missing:
        derived = "FAIL_CLOSED"
    else:
        derived = "PASS" if count >= required else "INCOMPLETE"
    if audit.get("verdict") != derived:
        findings.append(Finding("readiness verdict mismatch", {"derived": derived}))
    if derived == "INCOMPLETE":
        pending.append(f"post-p5 readiness audit incomplete ({count}/{required})")
    elif derived == "FAIL_CLOSED":
        pending.append(
            "post-p5 readiness audit FAIL_CLOSED (p5 chain has no continuity)"
        )
    return findings, pending


def _validate_cert_artifacts(files: list[Path]) -> tuple[list[Finding], int]:
    """Validate certification artifacts (DEC-CERTAUTH-2026-09-16 migration).

    * canonical ``CertificationDecision`` artifacts: strict schema validation
      plus integrity (decision_fingerprint recomputed from fields); only a
      canonical ``decision == CERTIFIED`` counts as a certified candidate.
    * legacy private decision-tree reports: reclassified as audit records.
      They are never counted as canonical certified candidates, but the
      historical fail-closed contradiction guards are retained.
    """
    findings: list[Finding] = []
    certified = 0
    for path in files:
        try:
            doc = json.loads(path.read_text(encoding="utf-8"))
        except Exception as exc:  # noqa: BLE001 - unreadable artifact fails closed
            findings.append(Finding(f"{path.name}: unreadable ({exc})"))
            continue
        canonical: CertificationDecision | None = None
        try:
            canonical = CertificationDecision.model_validate(doc)
        except Exception:
            canonical = None
        if canonical is not None:
            recomputed = hashlib.sha256(
                (
                    f"{canonical.decision_id}|{canonical.decision}|"
                    + json.dumps(canonical.criteria_results, sort_keys=True, separators=(",", ":"))
                ).encode("utf-8")
            ).hexdigest()
            if recomputed != canonical.decision_fingerprint:
                findings.append(Finding(f"{path.name}: canonical decision artifact tampered"))
            if canonical.decision == "CERTIFIED":
                certified += 1
            continue
        # -- legacy private decision-tree report (audit-only) -----------------
        certified_candidate = bool(doc.get("certified_candidate"))
        final_state = doc.get("final_state")
        tree_results = [
            str(r.get("result", "")) for r in (doc.get("decision_tree") or [])
        ]
        any_fail = any("FAIL" in r for r in tree_results)
        if any_fail and final_state in {"CERTIFIED", "CERTIFIED_CANDIDATE"}:
            findings.append(
                Finding(
                    f"{path.name}: final_state certified despite decision FAIL"
                )
            )
        recheck = doc.get("evidence_chain_recheck") or {}
        all_true = all(value is True for value in recheck.values())
        if certified_candidate and (not all_true or final_state != "CERTIFIED"):
            findings.append(
                Finding(
                    f"{path.name}: certified_candidate contradicts evidence/final_state"
                )
            )
        if doc.get("execution_blocked") is False and final_state != "CERTIFIED":
            findings.append(
                Finding(f"{path.name}: not certified but execution not blocked")
            )
        if doc.get("real_trading_eligible") is True and not certified_candidate:
            findings.append(
                Finding(
                    f"{path.name}: real_trading_eligible without certified candidate"
                )
            )
    return findings, certified
