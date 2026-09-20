"""``sig-forge bootstrap-measurement`` - Bootstrap Measurement capability surface.

This CLI is an EXPLICIT, human-invoked capability surface. It contains:

* no scheduler, no worker, no campaign loop, no retry, no auto entry/exit
* no flag that raises the governance constants (50 samples / 60 attempts)
* no permissive default for the authorization scope

Real (non-paper) submission is refused in this phase:
``REAL_MEASUREMENT_NOT_AUTHORIZED``.
"""

from __future__ import annotations

import argparse
import json
from decimal import Decimal
from pathlib import Path
from typing import Any

from sigforge.application.bootstrap_measurement_service import (
    PAPER_PROFILE,
    BootstrapMeasurementService,
    BootstrapMeasurementServiceError,
    fill_reader_from_mapping,
)
from sigforge.application.economic_lifecycle import SampleBinding
from sigforge.contracts.bootstrap_measurement import (
    EXIT_AUTHORITIES,
    EXIT_AUTHORITY_NORMAL_MEASUREMENT,
)

_COMMAND = "bootstrap-measurement"


def _service(args: argparse.Namespace) -> BootstrapMeasurementService:
    return BootstrapMeasurementService.for_data_dir(Path(args.data_dir))


def _emit(payload: dict[str, Any], args: argparse.Namespace) -> int:
    if getattr(args, "json", False):
        print(json.dumps(payload, ensure_ascii=False, sort_keys=True))
    else:
        for key, value in sorted(payload.items()):
            print(f"{key}: {value}")
    return 0 if payload.get("ok", True) else 1


def register_parsers(sub) -> None:
    root = sub.add_parser(
        _COMMAND,
        help="Bootstrap Measurement capability（人工显式调用；无自动循环）",
    )
    root.add_argument("--data-dir", default="data", help="数据根目录（默认 data）")
    root.add_argument("--json", action="store_true", help="输出 JSON")
    actions = root.add_subparsers(dest="bm_command", required=True)

    create = actions.add_parser("create-authorization", help="创建一次测量授权")
    create.add_argument("--authorization-id", required=True)
    create.add_argument("--human", required=True, dest="authorizing_human")
    create.add_argument("--issued-at", required=True)
    create.add_argument("--expires-at", required=True)
    create.add_argument("--procedure-id", required=True)
    create.add_argument("--maximum-notional", required=True)
    create.add_argument("--maximum-capital", required=True)
    create.add_argument("--window-start", required=True)
    create.add_argument("--window-end", required=True)
    create.add_argument(
        "--symbols", required=True, help="逗号分隔的 allowlist，例如 BTC/USDT,SOL/USDT"
    )

    status = actions.add_parser("status", help="查看授权 / 尝试 / 有效样本状态")
    status.add_argument("--authorization-id", required=True)

    guards = actions.add_parser("guards", help="只读评估一次提交的 guard 结果")
    guards.add_argument("--authorization-id", required=True)
    guards.add_argument("--symbol", required=True)
    guards.add_argument("--notional", required=True)

    binds = actions.add_parser("bind-fills", help="把一个 measurement 绑定到真实 fills")
    binds.add_argument("--measurement-id", required=True)
    binds.add_argument("--entry-fill-ids", required=True, help="逗号分隔")
    binds.add_argument("--exit-fill-ids", default="", help="逗号分隔")

    sample = actions.add_parser("evaluate-sample", help="装配并评估一次 EconomicSample")
    sample.add_argument("--measurement-id", required=True)
    sample.add_argument("--research-unit-ref", required=True)
    sample.add_argument("--lock-sha256", required=True)
    sample.add_argument("--dataset-fingerprint", required=True)
    sample.add_argument("--hypothesis-fingerprint", required=True)
    sample.add_argument(
        "--exit-authority", default=EXIT_AUTHORITY_NORMAL_MEASUREMENT,
        choices=list(EXIT_AUTHORITIES),
    )
    sample.add_argument(
        "--fills-file",
        required=True,
        help="只读 JSON 文件：{fill_id: execution_fills row}",
    )

    publish = actions.add_parser(
        "publish-edge", help="把 COMPLETE 样本集发布为 DIRECTIONAL_TRADE_EDGE 证据"
    )
    publish.add_argument("--research-run-id", required=True)
    publish.add_argument("--symbol", required=True)
    publish.add_argument("--horizon", required=True)
    publish.add_argument("--timestamp-utc", required=True)
    publish.add_argument("--trace-id", required=True)
    publish.add_argument("--ledger-path", required=True)

    safety = actions.add_parser("safety-exit", help="记录一次 Safety / Protector 退出")
    safety.add_argument("--measurement-id", required=True)
    safety.add_argument("--exit-reason", required=True)
    safety.add_argument("--safety-event", required=True)

    for name, help_text in (
        ("submit-entry", "提交一次 measurement entry（仅 paper）"),
        ("submit-normal-exit", "提交一次 measurement 正常退出（仅 paper）"),
    ):
        parser = actions.add_parser(name, help=help_text)
        parser.add_argument("--profile", default=PAPER_PROFILE)
        if name == "submit-entry":
            parser.add_argument("--authorization-id", required=True)
            parser.add_argument("--symbol", required=True)
            parser.add_argument("--side", required=True, choices=("long", "short"))
            parser.add_argument("--notional", required=True)
            parser.add_argument("--stop-loss-pct", required=True)
            parser.add_argument("--take-profit-pct", required=True)
        else:
            parser.add_argument("--measurement-id", required=True)
            parser.add_argument("--exit-reason", required=True)

    for name in ("confirm-entry", "confirm-normal-exit"):
        parser = actions.add_parser(name, help="人工确认一次待批（HITL）")
        parser.add_argument("--profile", default=PAPER_PROFILE)
        parser.add_argument("--approval-id", required=True)
        parser.add_argument("--measurement-id", required=True)
        if name == "confirm-normal-exit":
            parser.add_argument("--exit-reason", required=True)


def dispatch(command: str, args: argparse.Namespace) -> int | None:
    if command != _COMMAND:
        return None
    handler = getattr(args, "bm_command", None)
    if handler is None:  # pragma: no cover - argparse enforces required subcommand
        return 1
    try:
        return _HANDLERS[handler](args)
    except BootstrapMeasurementServiceError as exc:
        return _emit({"ok": False, "reason": str(exc)}, args)


def _handle_create_authorization(args) -> int:
    service = _service(args)
    authorization = service.create_authorization(
        authorization_id=args.authorization_id,
        authorizing_human=args.authorizing_human,
        issued_at=args.issued_at,
        expires_at=args.expires_at,
        measurement_procedure_identity=args.procedure_id,
        maximum_notional=Decimal(args.maximum_notional),
        maximum_capital=Decimal(args.maximum_capital),
        window_start=args.window_start,
        window_end=args.window_end,
        symbol_allowlist=[item.strip() for item in args.symbols.split(",") if item.strip()],
    )
    return _emit(
        {
            "ok": True,
            "authorization_id": authorization.authorization_id,
            "authorization_fingerprint": authorization.authorization_fingerprint,
            "valid_sample_target": authorization.valid_sample_target,
            "attempt_cap": authorization.attempt_cap,
        },
        args,
    )


def _handle_status(args) -> int:
    payload = dict(_service(args).status(args.authorization_id))
    payload["ok"] = True
    return _emit(payload, args)


def _handle_guards(args) -> int:
    verdict = _service(args).guards(
        authorization_id=args.authorization_id,
        symbol=args.symbol,
        notional=Decimal(args.notional),
    )
    return _emit({"ok": verdict.ok, **verdict.to_payload()}, args)


def _handle_bind_fills(args) -> int:
    record = _service(args).bind_fills(
        measurement_id=args.measurement_id,
        entry_fill_ids=_split(args.entry_fill_ids),
        exit_fill_ids=_split(args.exit_fill_ids),
    )
    return _emit({"ok": True, "binding": record}, args)


def _handle_evaluate_sample(args) -> int:
    service = _service(args)
    rows = json.loads(Path(args.fills_file).read_text(encoding="utf-8"))
    binding = SampleBinding(
        research_unit_ref=args.research_unit_ref,
        lock_sha256=args.lock_sha256,
        dataset_identity_fingerprint=args.dataset_fingerprint,
        hypothesis_identity_fingerprint=args.hypothesis_fingerprint,
    )
    verdict = service.evaluate_sample(
        measurement_id=args.measurement_id,
        fill_reader=fill_reader_from_mapping(rows),
        binding=binding,
        exit_authority=args.exit_authority,
    )
    return _emit({"ok": True, **verdict.to_payload()}, args)


def _handle_publish_edge(args) -> int:
    ledger_path = Path(args.ledger_path)
    if not ledger_path.is_file():
        # never create an evidence ledger as a side effect of a CLI call
        return _emit(
            {"ok": False, "reason": f"LEDGER_NOT_FOUND:{ledger_path}"}, args
        )
    from sigforge.layer7_evolution.ledger import EvaluationLedger
    from sigforge.application.research_run_store import ResearchRunStore

    publication = _service(args).publish_edge(
        research_run_id=args.research_run_id,
        ledger=EvaluationLedger(ledger_path),
        symbol=args.symbol,
        horizon=args.horizon,
        timestamp_utc=args.timestamp_utc,
        evidence_trace_id=args.trace_id,
        run_store=ResearchRunStore.default(),
    )
    return _emit(
        {
            "ok": publication.published,
            "published": publication.published,
            "ledger_row_id": publication.ledger_row_id,
            "reasons": list(publication.reasons),
        },
        args,
    )


def _handle_safety_exit(args) -> int:
    record = _service(args).record_safety_exit(
        measurement_id=args.measurement_id,
        exit_reason=args.exit_reason,
        safety_event_reference=args.safety_event,
    )
    return _emit({"ok": True, "record_id": record.get("record_id")}, args)


def _handle_submit_entry(args) -> int:
    service = _service(args)
    service.assert_submission_profile(args.profile)
    runtime, intent = _paper_runtime(service, args)
    outcome = service.submit_entry(
        profile=args.profile,
        authorization_id=args.authorization_id,
        intent=intent,
        notional=Decimal(args.notional),
    )
    del runtime
    return _emit(outcome.payload | {"ok": outcome.ok}, args)


def _handle_submit_normal_exit(args) -> int:
    service = _service(args)
    service.assert_submission_profile(args.profile)
    runtime, intent = _paper_runtime(service, args)
    outcome = service.submit_normal_exit(
        profile=args.profile,
        measurement_id=args.measurement_id,
        intent=intent,
        exit_reason=args.exit_reason,
    )
    del runtime
    return _emit(outcome.payload | {"ok": outcome.ok}, args)


def _handle_confirm_entry(args) -> int:
    payload = _service(args).confirm_entry(
        profile=args.profile,
        measurement_id=args.measurement_id,
        approval_id=args.approval_id,
    )
    return _emit(payload | {"ok": True}, args)


def _handle_confirm_normal_exit(args) -> int:
    payload = _service(args).confirm_normal_exit(
        profile=args.profile,
        measurement_id=args.measurement_id,
        approval_id=args.approval_id,
        exit_reason=args.exit_reason,
    )
    return _emit(payload | {"ok": True}, args)


def _paper_runtime(service: BootstrapMeasurementService, args):
    """Build the PAPER app pipeline (never live/testnet) and the measurement runtime."""
    from sigforge.application.bootstrap_measurement import BootstrapMeasurementRuntime
    from sigforge.application.factory import build_paper_app

    app = build_paper_app()
    runtime = BootstrapMeasurementRuntime(
        store=service.store, pipeline=app.pipeline, settings=app.settings
    )
    service.bind_runtime(runtime)
    return runtime, _measurement_intent(args, service)


def _measurement_intent(args, service: BootstrapMeasurementService):
    from datetime import datetime, timedelta, timezone

    from sigforge.contracts.intent import EntrySpec, ExitSpec, IntentType, TradeIntent
    from sigforge.contracts.intent_source import IntentSource

    notional = Decimal(getattr(args, "notional", "0") or "0")
    is_entry = hasattr(args, "side")
    if is_entry:
        side = args.side
        intent_type = IntentType.OPEN_LONG if side == "long" else IntentType.OPEN_SHORT
        symbol = args.symbol
    else:
        intent_type = IntentType.CLOSE
        record = service.store.find_measurement(
            str(getattr(args, "measurement_id", ""))
        ) or {}
        symbol = str(record.get("symbol") or "")
    return TradeIntent(
        intent_id=f"bootstrap-{getattr(args, 'measurement_id', 'entry')}",
        symbol=symbol,
        intent_type=intent_type,
        intent_source=IntentSource.HUMAN,
        confidence=0.5,
        entry=(
            EntrySpec(
                type="market",
                size_pct_equity=Decimal("0.01"),
                notional_usdt=notional,
                risk_budget_pct=Decimal("0.005"),
            )
            if is_entry
            else None
        ),
        exit=ExitSpec(
            stop_loss_pct=Decimal(getattr(args, "stop_loss_pct", "0.01")),
            take_profit_pct=Decimal(getattr(args, "take_profit_pct", "0.02")),
        ),
        valid_until=datetime.now(timezone.utc) + timedelta(minutes=10),
        agent_votes={},
        dissent=[],
        thesis_summary="BOOTSTRAP_MEASUREMENT capability submission",
        strategy_source={"bootstrap_measurement": True, "procedure": "measurement"},
    )


def _split(value: str) -> list[str]:
    return [item.strip() for item in (value or "").split(",") if item.strip()]


_HANDLERS = {
    "create-authorization": _handle_create_authorization,
    "status": _handle_status,
    "guards": _handle_guards,
    "bind-fills": _handle_bind_fills,
    "evaluate-sample": _handle_evaluate_sample,
    "publish-edge": _handle_publish_edge,
    "safety-exit": _handle_safety_exit,
    "submit-entry": _handle_submit_entry,
    "submit-normal-exit": _handle_submit_normal_exit,
    "confirm-entry": _handle_confirm_entry,
    "confirm-normal-exit": _handle_confirm_normal_exit,
}
