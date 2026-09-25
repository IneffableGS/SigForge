"""``sig-forge futures-measurement`` - Futures measurement capability surface.

Read-only surface for the Frozen-Zone-independent Futures measurement plane:

* ``status``               - safety state + every gate that is still closed
* ``account-scope``        - resolve auditable account-scope evidence (never approved here)
* ``bbo-plan`` / ``bbo-dry-run`` / ``bbo-health`` - capture deployment package
* ``identity-requirements`` - what the futures research-unit Gate must decide

There is no command that submits an order, starts the BBO collector, approves
an account scope, materializes an identity or raises a governance constant.
"""

from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from sigforge.application.bbo_truth import DEFAULT_BBO_DB
from sigforge.application.binance_funding_income import (
    resolve_binance_credentials,
)
from sigforge.application.futures_account_scope import (
    CANONICAL_ACCOUNT_SCOPE_APPROVED,
    FuturesAccountScopeError,
    account_scope_evidence,
    canonical_binding_from_record,
)
from sigforge.application.futures_bbo_deployment import (
    BBO_CAPTURE_AUTHORIZED,
    DEFAULT_SYMBOLS,
    REASON_CAPTURE_NOT_AUTHORIZED,
    deployment_plan,
    dry_run,
    store_health,
)
from sigforge.application.futures_measurement_lifecycle import (
    FUTURES_MEASUREMENT_AUTHORIZATION_APPROVED,
)
from sigforge.application.futures_measurement_runtime import (
    ARRIVAL_BBO_EXECUTION_PATH,
    REAL_MEASUREMENT_NOT_AUTHORIZED,
)
from sigforge.application.futures_preflight import (
    FuturesReadOnlyAccountClient,
    PositionRiskReader,
    collect_account_facts,
    run_preflight,
)
from sigforge.application.futures_research_identity import (
    FINAL_IDENTITY_APPROVED,
    approval_requirements,
)
from sigforge.application.lifecycle_consumption import account_scope_declaration

_COMMAND = "futures-measurement"

UNIT_DIR = Path("docs/research/BM-EDGE-FUTURES-ROUNDTRIP-1")


def _emit(payload: dict[str, Any], args: argparse.Namespace) -> int:
    if getattr(args, "json", False):
        print(json.dumps(payload, ensure_ascii=False, sort_keys=True))
    else:
        for key, value in sorted(payload.items()):
            print(f"{key}: {value}")
    return 0 if payload.get("ok", True) else 1


def _symbols(args: argparse.Namespace) -> tuple[str, ...]:
    raw = getattr(args, "symbols", None)
    if not raw:
        return DEFAULT_SYMBOLS
    return tuple(item.strip() for item in str(raw).split(",") if item.strip())


def register_parsers(sub) -> None:
    root = sub.add_parser(
        _COMMAND,
        help="Futures measurement capability（只读；无真实下单 / 无真实 measurement）",
    )
    root.add_argument("--json", action="store_true", help="输出 JSON")
    actions = root.add_subparsers(dest="fm_command", required=True)

    actions.add_parser("status", help="Futures measurement 安全状态与门禁状态")

    scope = actions.add_parser(
        "account-scope", help="从只读 fact 文件解析 account-scope evidence"
    )
    scope.add_argument(
        "--facts-file", required=True, help="只读 JSON：account scope facts"
    )

    plan = actions.add_parser("bbo-plan", help="arrival-BBO 采集部署计划（不连接）")
    plan.add_argument("--symbols", default=",".join(DEFAULT_SYMBOLS))
    plan.add_argument("--store-path", default=str(DEFAULT_BBO_DB))

    dry = actions.add_parser("bbo-dry-run", help="部署包 dry-run（不连接、不启动）")
    dry.add_argument("--symbols", default=",".join(DEFAULT_SYMBOLS))
    dry.add_argument("--store-path", default=str(DEFAULT_BBO_DB))

    health = actions.add_parser("bbo-health", help="只读 BBO 覆盖率 / 观测计数")
    health.add_argument("--symbols", default=",".join(DEFAULT_SYMBOLS))
    health.add_argument("--store-path", default=str(DEFAULT_BBO_DB))

    actions.add_parser(
        "identity-requirements", help="未来 Futures research unit 身份所需的 Gate 决定"
    )

    preflight = actions.add_parser(
        "preflight", help="Gate 2 前只读 preflight（无下单 / 无写入 / 不启动 capture）"
    )
    preflight.add_argument(
        "--facts-file", help="只读 JSON：已采集的 account scope facts（离线模式）"
    )
    preflight.add_argument(
        "--live",
        action="store_true",
        help="执行只读 signed account 查询（GET-only；无凭据时 fail-closed）",
    )
    preflight.add_argument(
        "--store-path", default=str(DEFAULT_BBO_DB), help="arrival-BBO store 路径（只读）"
    )


def dispatch(command: str, args: argparse.Namespace) -> int | None:
    if command != _COMMAND:
        return None
    handler = getattr(args, "fm_command", None)
    if handler is None:  # pragma: no cover - argparse enforces required subcommand
        return 1
    try:
        return _HANDLERS[handler](args)
    except FuturesAccountScopeError as exc:
        return _emit({"ok": False, "reason": str(exc)}, args)


def _handle_status(args) -> int:
    scope = account_scope_declaration()
    symbols = DEFAULT_SYMBOLS
    return _emit(
        {
            "ok": True,
            "real_measurement_authorized": False,
            "real_measurement_not_authorized_token": REAL_MEASUREMENT_NOT_AUTHORIZED,
            "real_trading_eligible": "NOT_TOUCHED_BY_FUTURES_MEASUREMENT",
            "arrival_bbo_execution_path": ARRIVAL_BBO_EXECUTION_PATH,
            "futures_measurement_authorization_approved": (
                FUTURES_MEASUREMENT_AUTHORIZATION_APPROVED
            ),
            "canonical_account_scope_approved": CANONICAL_ACCOUNT_SCOPE_APPROVED,
            "final_identity_approved": FINAL_IDENTITY_APPROVED,
            "bbo_capture_authorized": BBO_CAPTURE_AUTHORIZED,
            "account_scope_status": scope.status,
            "account_scope_reasons": list(scope.reasons),
            "bbo_store_health": store_health(symbols=symbols),
        },
        args,
    )


def _handle_account_scope(args) -> int:
    raw = json.loads(Path(args.facts_file).read_text(encoding="utf-8"))
    evidence = account_scope_evidence(facts=raw)
    return _emit(
        {
            "ok": True,
            "approved": evidence.proven,
            "evidence": evidence.to_payload(),
        },
        args,
    )


def _handle_bbo_plan(args) -> int:
    plan = deployment_plan(symbols=_symbols(args), store_path=args.store_path)
    return _emit(
        {"ok": True, "blocker": REASON_CAPTURE_NOT_AUTHORIZED, **plan.to_payload()},
        args,
    )


def _handle_bbo_dry_run(args) -> int:
    return _emit(dry_run(symbols=_symbols(args), store_path=args.store_path), args)


def _handle_bbo_health(args) -> int:
    health = store_health(symbols=_symbols(args), store_path=args.store_path)
    return _emit({"ok": health["status"] != "UNAVAILABLE", **health}, args)


def _handle_identity_requirements(args) -> int:
    return _emit(
        {
            "ok": True,
            "materialized": FINAL_IDENTITY_APPROVED,
            "final_identity_approved": FINAL_IDENTITY_APPROVED,
            "identity_artifact": (
                "docs/research/BM-EDGE-FUTURES-ROUNDTRIP-1/identity.json"
                if FINAL_IDENTITY_APPROVED
                else ""
            ),
            "requirements": list(approval_requirements()),
        },
        args,
    )


def _handle_preflight(args) -> int:
    facts = None
    reader = None
    observed_at_utc = ""
    canonical = canonical_binding_from_record(
        _load_optional_json(UNIT_DIR / "account_scope_binding.json")
    )
    if getattr(args, "live", False):
        client = FuturesReadOnlyAccountClient(
            credentials=resolve_binance_credentials()
        )
        if not client.available:
            return _emit({"ok": False, "reason": "PREFLIGHT_CREDENTIALS_MISSING"}, args)
        facts, _rows = collect_account_facts(client)
        reader = PositionRiskReader(client)
        observed_at_utc = datetime.now(timezone.utc).isoformat()
    elif getattr(args, "facts_file", None):
        facts = json.loads(Path(args.facts_file).read_text(encoding="utf-8"))
    payload = run_preflight(
        facts=facts,
        canonical=canonical,
        store_path=args.store_path,
        position_reader=reader,
        observed_at_utc=observed_at_utc,
    )
    return _emit({"ok": True, "preflight": payload}, args)


_HANDLERS = {
    "status": _handle_status,
    "account-scope": _handle_account_scope,
    "bbo-plan": _handle_bbo_plan,
    "bbo-dry-run": _handle_bbo_dry_run,
    "bbo-health": _handle_bbo_health,
    "identity-requirements": _handle_identity_requirements,
    "preflight": _handle_preflight,
}


def _load_optional_json(path: Path) -> dict[str, Any] | None:
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return raw if isinstance(raw, dict) else None
