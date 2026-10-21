"""Guard tests: the React UI must not fake governance state locally."""

from __future__ import annotations

import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
FRONTEND_SRC = REPO_ROOT / "frontend" / "src"


def _frontend_sources() -> dict[Path, str]:
    out: dict[Path, str] = {}
    for pattern in ("*.ts", "*.tsx"):
        for path in FRONTEND_SRC.rglob(pattern):
            out[path] = path.read_text(encoding="utf-8")
    return out


def test_kill_switch_uses_backend_endpoints() -> None:
    ctx = (FRONTEND_SRC / "context" / "SigForgeContext.tsx").read_text(encoding="utf-8")
    assert "/api/governance/kill-switch/status" in ctx
    assert "/api/governance/kill-switch/reset" in ctx
    # bare trigger endpoint (not followed by /status or /reset)
    assert re.search(r"/api/governance/kill-switch(?![/\w-])", ctx)


def test_safety_state_never_set_by_literal() -> None:
    pattern = re.compile(r"setSafetyState\(\s*'(NORMAL|HALTED|DEGRADED)'")
    offenders = [
        str(path.relative_to(REPO_ROOT))
        for path, text in _frontend_sources().items()
        if pattern.search(text)
    ]
    assert offenders == []
