from __future__ import annotations

import ast
import re

import yaml

from sigforge.governance.config import GovernanceConfig
from sigforge.governance.context import RepoContext
from sigforge.governance.model import CheckResult, Finding, Severity, Verdict


_ORDER_CALL_PATTERNS = (
    r"\.create_entry_order\s*\(",
    r"\.create_order\s*\(",
    r"\.execute_intent\s*\(",
)
_ALLOWED_PREFIX = ("src/sigforge/layer5_execution",)
# Owner-approved, time-boxed exceptions: file -> signed scope (approved_by, expires_at). The file
# may call the order API only while its scope is approved and unexpired; an expired or missing
# scope blocks again. EXPERIMENTAL-LIVE-2026-11-04: the H-LOWVOL-1W experimental trader (owner
# 2026-11-04: option A, and "安全边界检查选甲").
_SCOPED_EXCEPTIONS = {
    # HG-UNATTENDED-1105 (CHG-2026-11-022): the 2026-11-05 scope supersedes the 2026-11-04 one.
    "src/sigforge/application/experimental_live.py": "docs/governance/2026-11-05-experimental-live-unattended-scope.json",
}
# HG-EXP-KILL-1110 decision 8 (CHG-2026-11-064): the exception holds only while the trader obeys the backend Kill
# Switch: its signed scope names the store, and the file calls this check (looked up in the AST, so a comment or a
# string never counts). Without either, deleting the check or the field would switch the Kill Switch off silently.
_KILL_SWITCH_CHECK = "read_kill_switch"


def _scope_kill_switch(root, scope_rel: str) -> bool:
    import json

    try:
        raw = json.loads((root / scope_rel).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    ks = raw.get("kill_switch") if isinstance(raw, dict) else None
    return isinstance(ks, dict) and bool(str(ks.get("store") or "").strip())


def _calls(text: str, name: str) -> bool:
    try:
        tree = ast.parse(text)
    except SyntaxError:
        return False
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            func = node.func
            if (isinstance(func, ast.Name) and func.id == name) or (
                    isinstance(func, ast.Attribute) and func.attr == name):
                return True
    return False


def _kill_switch_findings(root, rel: str, scope_rel: str, text: str) -> list[Finding]:
    out = []
    if not _scope_kill_switch(root, scope_rel):
        out.append(Finding(f"experimental exception without the backend kill switch in its signed scope: {scope_rel}",
                           {"file": rel, "scope": scope_rel}))
    if not _calls(text, _KILL_SWITCH_CHECK):
        out.append(Finding(f"experimental exception never calls the kill switch check {_KILL_SWITCH_CHECK}(): {rel}",
                           {"file": rel, "function": _KILL_SWITCH_CHECK}))
    return out


def _scope_active(root, scope_rel: str) -> bool:
    import json
    from datetime import datetime, timezone

    try:
        raw = json.loads((root / scope_rel).read_text(encoding="utf-8"))
        expires = datetime.fromisoformat(str(raw["expires_at"]))
    except (OSError, ValueError, KeyError, TypeError):
        return False
    return bool(str(raw.get("approved_by", "")).strip()) and datetime.now(timezone.utc) < expires


def _find_key(doc: object, key: str) -> object | None:
    if isinstance(doc, dict):
        if key in doc:
            return doc[key]
        for value in doc.values():
            found = _find_key(value, key)
            if found is not None:
                return found
    return None


class SecurityBoundaryCheck:
    check_id = "security_boundary"
    severity = Severity.BLOCK
    pending_allowed = False

    def run(self, ctx: RepoContext, cfg: GovernanceConfig) -> CheckResult:
        findings: list[Finding] = []
        src_root = ctx.root / cfg.inputs["source_root"]
        for f in src_root.rglob("*.py"):
            rel = f.relative_to(ctx.root).as_posix()
            if rel.startswith(_ALLOWED_PREFIX):
                continue
            text = f.read_text(encoding="utf-8", errors="replace")
            if rel in _SCOPED_EXCEPTIONS and _scope_active(ctx.root, _SCOPED_EXCEPTIONS[rel]):
                missing = _kill_switch_findings(ctx.root, rel, _SCOPED_EXCEPTIONS[rel], text)
                if not missing:
                    continue
                findings.extend(missing)  # the exception does not hold: its order calls are reported too
            for pattern in _ORDER_CALL_PATTERNS:
                for match in re.finditer(pattern, text):
                    line = text.count("\n", 0, match.start()) + 1
                    findings.append(
                        Finding(
                            f"order API call outside L5: {rel}:{line}",
                            {"file": rel, "line": line, "pattern": pattern},
                        )
                    )

        for profile in cfg.live_profiles:
            profile_path = ctx.root / "config" / profile / "sigforge.yaml"
            if not profile_path.is_file():
                findings.append(Finding(f"live profile missing: {profile_path}"))
                continue
            doc = yaml.safe_load(profile_path.read_text(encoding="utf-8")) or {}
            force_open = _find_key(doc, "force_open")
            auto_confirm = _find_key(doc, "auto_confirm_modes")
            if force_open is not False:
                findings.append(
                    Finding(
                        f"live profile {profile} force_open must be false",
                        {"value": force_open},
                    )
                )
            if auto_confirm is not None and "live" in [
                str(m).lower() for m in auto_confirm
            ]:
                findings.append(
                    Finding(
                        f"live profile {profile} auto_confirm_modes contains live"
                    )
                )

        settings_file = src_root / "core" / "config" / "settings.py"
        if settings_file.is_file():
            findings.extend(
                _flag_default_off_findings(settings_file.read_text(encoding="utf-8"))
            )
        return CheckResult(
            check_id=self.check_id,
            severity=self.severity,
            verdict=Verdict.FAIL if findings else Verdict.PASS,
            findings=findings,
            meta={"call_findings": len(findings)},
        )


def _flag_default_off_findings(source: str) -> list[Finding]:
    tree = ast.parse(source)
    findings: list[Finding] = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.ClassDef) or node.name != "ExecutionSettings":
            continue
        for stmt in node.body:
            if not isinstance(stmt, ast.AnnAssign) or stmt.value is None:
                continue
            name = stmt.target.id if isinstance(stmt.target, ast.Name) else ""
            if not (name.endswith("_v0") or name.endswith("_v1")):
                continue
            if isinstance(stmt.value, ast.Constant) and stmt.value.value is True:
                findings.append(
                    Finding(f"execution flag {name} defaults to True (must be False)")
                )
    return findings
