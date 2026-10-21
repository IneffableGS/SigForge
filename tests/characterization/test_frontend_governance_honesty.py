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


MAINNET_EXTERNAL_ONLY = (
    "主网下单只能经后端 POST /trade（API key + D7 授权 + HITL；"
    "CLI：sf trade / sf trade-confirm）执行，前端不派发主网订单。"
)


def test_no_browser_order_dispatch() -> None:
    offenders = [
        str(path.relative_to(REPO_ROOT))
        for path, text in _frontend_sources().items()
        if "/api/binance/order" in text
    ]
    assert offenders == []


def test_no_fabricated_approval_token() -> None:
    pattern = re.compile(r"appr-\$\{Math\.random")
    offenders = [
        str(path.relative_to(REPO_ROOT))
        for path, text in _frontend_sources().items()
        if pattern.search(text)
    ]
    assert offenders == []


def test_no_fabricated_status_text() -> None:
    forbidden = (
        "HITL token verified",
        "Verified against sealed audit evidence",
        "Outcome routed to L7 Evolution ledger",
        "Reconciled with OMS truth",
        "[PASS / GO]",
        "Sharpe 2.45",
        "H-VOLX-01",
    )
    offenders = [
        (str(path.relative_to(REPO_ROOT)), phrase)
        for path, text in _frontend_sources().items()
        for phrase in forbidden
        if phrase in text
    ]
    assert offenders == []


def test_refusal_copy_present() -> None:
    safety = (FRONTEND_SRC / "utils" / "safety.ts").read_text(encoding="utf-8")
    assert MAINNET_EXTERNAL_ONLY in safety
