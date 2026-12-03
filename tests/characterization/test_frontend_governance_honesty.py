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
            # openapi.d.ts is generated from the backend schema (lists every route, incl. the 403 order stub).
            if "generated" in path.relative_to(FRONTEND_SRC).parts:
                continue
            out[path] = path.read_text(encoding="utf-8")
    return out


def _read(rel: str) -> str:
    return (FRONTEND_SRC / rel).read_text(encoding="utf-8")


# SigForgeContext composes these hooks; the kill-switch code lives in them.
SNAPSHOT_HOOK = "hooks/useBackendSnapshot.ts"
DESK_HOOK = "hooks/useExecutionDesk.ts"


def test_context_composes_safety_hooks() -> None:
    ctx = _read("context/SigForgeContext.tsx")
    assert "useBackendSnapshot()" in ctx
    assert "useExecutionDesk(" in ctx


def test_kill_switch_uses_backend_endpoints() -> None:
    snapshot = _read(SNAPSHOT_HOOK)
    desk = _read(DESK_HOOK)
    assert "/api/governance/kill-switch/status" in snapshot
    assert "/api/governance/kill-switch/reset" in desk
    # bare trigger endpoint (not followed by /status or /reset)
    assert re.search(r"/api/governance/kill-switch(?![/\w-])", desk)


def test_safety_state_never_set_by_literal() -> None:
    pattern = re.compile(r"setSafetyState\(\s*'(NORMAL|HALTED|DEGRADED)'")
    offenders = [
        str(path.relative_to(REPO_ROOT))
        for path, text in _frontend_sources().items()
        if pattern.search(text)
    ]
    assert offenders == []


MAINNET_EXTERNAL_ONLY = (
    "主网下单只能经后端 POST /trade（API key + 生产执行授权 + HITL；"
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


def test_mainnet_empty_positions_do_not_claim_ledger_check_unauthenticated() -> None:
    # The copy lives in the message catalogue since the UI language switch (8a0f0996); since the desk's
    # positions became their own section (2026-11-10) it is components/execution/PositionsSection.tsx with the
    # execSections namespace. Unauthenticated, the section must say the positions cannot be read (not "none"),
    # and the "no positions" claim must stay guarded by the account being authenticated.
    messages = _read("i18n/messages/execSections.ts")
    assert "unauthed: '主网只读账户未认证，读不到持仓（不代表没有持仓）。'" in messages
    section = _read("components/execution/PositionsSection.tsx")
    assert "t('execSections.pos.unauthed')" in section
    idx = section.index("t('execSections.pos.emptyMainnet')")
    assert "binanceAccount?.authenticated" in section[max(0, idx - 300) : idx]


def test_kill_switch_response_body_is_interpreted() -> None:
    assert "interpretKillSwitchResponse(" in _read(DESK_HOOK)


def test_refusal_copy_present() -> None:
    # The refusal copy is in the message catalogue (8a0f0996) and utils/safety.ts exports it from there.
    assert MAINNET_EXTERNAL_ONLY in _read("i18n/messages/safety.ts")
    assert "MAINNET_EXTERNAL_ONLY = safetyMessages.zh.mainnetExternalOnly" in _read("utils/safety.ts")


def test_backend_heartbeat_resets_on_unhealthy_response() -> None:
    snapshot = _read(SNAPSHOT_HOOK)
    assert "setBackendConnected(isHealthResponseOk(" in snapshot


def test_settings_surfaces_unapplied_alert_rules_flag() -> None:
    settings_view = _read("components/SettingsChannelCenter.tsx")
    assert "parseRulesApplied(" in settings_view
    assert "shouldShowUnappliedRulesNotice(" in settings_view
