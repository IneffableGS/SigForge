"""D7 operator entry — issue / revoke a ProductionExecutionAuthorization.

Semantic source: ``docs/governance/2026-09-26-production-execution-authorization-decision.md``
(D7 §2 items 2, 3, 24, 27).

This command is the ONLY sanctioned operator path that writes an authorization.
It never runs by itself, never grants anything implicitly and never touches the
Frozen Zone or the execution seam: it validates the canonical foundation graph,
persists one append-only authorization record and prints the resulting identity.
Running it IS the human authorization event, which is why ``--approved-by`` and
``--approval-provenance`` are mandatory and have no defaults.
"""

from __future__ import annotations

import argparse
import json
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

from sigforge.application.production_execution_authorization_producer import (
    ProductionExecutionAuthorizationProducerError,
    produce_production_execution_authorization,
    revoke_production_execution_authorization,
)
from sigforge.application.production_execution_authorization_store import (
    ProductionExecutionAuthorizationStore,
)
from sigforge.application.production_provenance_assembly import (
    build_production_provenance_assembly,
)
from sigforge.contracts.production_execution_authorization import RiskScope


def cmd_issue_production_execution_authorization(args: argparse.Namespace) -> int:
    config_dir = Path(args.config_dir or "config")
    data_dir = Path(args.data_dir or "data")
    assembly = build_production_provenance_assembly(
        config_dir=config_dir, data_dir=data_dir
    )
    now = datetime.now(timezone.utc)
    valid_from = (
        datetime.fromisoformat(args.valid_from.replace("Z", "+00:00"))
        if args.valid_from
        else now
    )
    valid_until = (
        datetime.fromisoformat(args.valid_until.replace("Z", "+00:00"))
        if args.valid_until
        else now + timedelta(minutes=int(args.valid_minutes))
    )
    try:
        record = produce_production_execution_authorization(
            strategy_decision_id=args.strategy_decision_id,
            approved_by=args.approved_by,
            approval_provenance=args.approval_provenance,
            symbol=args.symbol,
            account_scope=args.account_scope,
            maximum_notional=Decimal(str(args.maximum_notional)),
            maximum_capital=Decimal(str(args.maximum_capital)),
            risk_scope=RiskScope(
                maximum_position=Decimal(str(args.maximum_position)),
                maximum_leverage=int(args.maximum_leverage),
                maximum_loss_usdt=Decimal(str(args.maximum_loss_usdt)),
                protection_required=not bool(args.allow_missing_protection),
            ),
            valid_from=valid_from,
            valid_until=valid_until,
            store=assembly.authorization_store,
            strategy_decision_store=assembly.strategy_decision_store,
            canonical_adapter=assembly.strategy_decision_adapter,
            attempt_cap=int(args.attempt_cap),
            now=now,
        )
    except ProductionExecutionAuthorizationProducerError as exc:
        print(f"ERROR: {exc}")
        return 2

    payload = {
        "authorization_id": record.authorization_id,
        "authorization_fingerprint": record.authorization_fingerprint,
        "strategy_decision_id": record.strategy_decision_id,
        "symbol": record.symbol,
        "account_scope": record.account_scope,
        "valid_from": record.valid_from.isoformat(),
        "valid_until": record.valid_until.isoformat(),
        "attempt_cap": record.attempt_cap,
        "status": record.status,
        "store": str(assembly.authorization_store.path),
    }
    if getattr(args, "json", False):
        print(json.dumps(payload, sort_keys=True, indent=2))
    else:
        print("production execution authorization issued")
        for key, value in payload.items():
            print(f"  {key}: {value}")
    print("note: REAL_TRADING_ELIGIBLE is derived and remains unchanged by this command")
    return 0


def cmd_revoke_production_execution_authorization(args: argparse.Namespace) -> int:
    config_dir = Path(args.config_dir or "config")
    data_dir = Path(args.data_dir or "data")
    store = ProductionExecutionAuthorizationStore(
        Path(data_dir)
        / "canonical"
        / "production_execution_authorization"
        / "authorizations.jsonl"
    )
    try:
        record = revoke_production_execution_authorization(
            authorization_id=args.authorization_id,
            revoked_by=args.revoked_by,
            reason=args.reason,
            store=store,
        )
    except ProductionExecutionAuthorizationProducerError as exc:
        print(f"ERROR: {exc}")
        return 2
    print(
        "production execution authorization revoked: "
        f"{record.authorization_id} status={record.status}"
    )
    return 0


def register_parsers(sub: argparse._SubParsersAction) -> None:
    issue = sub.add_parser(
        "production-execution-authorization-issue",
        help="D7: issue ONE human-approved ProductionExecutionAuthorization (append-only)",
    )
    issue.add_argument("--strategy-decision-id", required=True)
    issue.add_argument("--approved-by", required=True)
    issue.add_argument("--approval-provenance", required=True)
    issue.add_argument("--symbol", required=True)
    issue.add_argument("--account-scope", required=True)
    issue.add_argument("--maximum-notional", required=True)
    issue.add_argument("--maximum-capital", required=True)
    issue.add_argument("--maximum-position", required=True)
    issue.add_argument("--maximum-leverage", type=int, required=True)
    issue.add_argument("--maximum-loss-usdt", required=True)
    issue.add_argument("--allow-missing-protection", action="store_true")
    issue.add_argument("--valid-from", default=None)
    issue.add_argument("--valid-until", default=None)
    issue.add_argument("--valid-minutes", type=int, default=30)
    issue.add_argument("--attempt-cap", type=int, default=1)
    issue.add_argument("--config-dir", dest="config_dir", default=None)
    issue.add_argument("--data-dir", dest="data_dir", default=None)
    issue.add_argument("--json", action="store_true")

    revoke = sub.add_parser(
        "production-execution-authorization-revoke",
        help="D7: revoke an authorization (append-only superseding record)",
    )
    revoke.add_argument("--authorization-id", required=True)
    revoke.add_argument("--revoked-by", required=True)
    revoke.add_argument("--reason", required=True)
    revoke.add_argument("--data-dir", dest="data_dir", default=None)


def dispatch(command: str, args: argparse.Namespace) -> int | None:
    if command == "production-execution-authorization-issue":
        return cmd_issue_production_execution_authorization(args)
    if command == "production-execution-authorization-revoke":
        return cmd_revoke_production_execution_authorization(args)
    return None


__all__ = ["dispatch", "register_parsers"]
