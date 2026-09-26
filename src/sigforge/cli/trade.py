from __future__ import annotations

import argparse
import asyncio
import sys

from sigforge.cli.helpers import (
    mode_from_args,
    print_trade_result,
)


def _trade_progress(args):
    if args.json:
        def progress(msg: str) -> None:
            print(msg, file=sys.stderr, flush=True)

        return progress
    from sigforge.application.watch_progress import make_progress

    return make_progress(enabled=True)


def _should_interactive_confirm(args, app, *, auto_confirm: bool) -> bool:
    if args.confirm or args.json or args.dry_run or auto_confirm:
        return False
    if not sys.stdin.isatty():
        return False
    return True


def _prompt_approval(approval_id: str, message: str) -> bool | None:
    """Return True=confirm, False=reject, None=skip (user declined prompt UX)."""
    print(console_safe_line(f"{message}"))
    print(f"approval_id={approval_id}")
    try:
        raw = input("确认执行此交易? [y/N] ").strip().lower()
    except EOFError:
        return None
    if raw in ("y", "yes"):
        return True
    if raw in ("n", "no", ""):
        return False
    print("未识别输入，跳过交互确认。请手动: "
          f"sig-forge trade-confirm {approval_id}")
    return None


def console_safe_line(text: str) -> str:
    from sigforge.cli.helpers import console_safe

    return console_safe(text)


async def cmd_trade(args) -> int:
    from sigforge.application.factory import build_app
    from sigforge.application.trade_service import TradeService
    from sigforge.application.production_evidence import build_production_evidence_provider

    from sigforge.application.execution_admin import should_auto_confirm

    mode = mode_from_args(args)
    app = build_app(
        mode,
        with_execution=True,
        config_dir=getattr(args, "config_dir", "config"),
        data_dir=getattr(args, "data_dir", "data"),
    )
    if mode == "live":
        # First Order Blocker B: single-shot live CLI must force MAINNET
        # Truth/Reconciliation + Risk refresh before any TradeIntent /
        # approval / order can be created (fail-closed). Mirrors the
        # serve-trading runtime startup; paper/testnet/demo/dry-run and the
        # runtime/API paths are untouched.
        from sigforge.application.trading_runtime import (
            LiveStartupTruthError,
            ensure_live_startup_truth_and_risk,
        )

        try:
            await ensure_live_startup_truth_and_risk(app)
        except LiveStartupTruthError as exc:
            print(f"FAIL: live startup truth/risk hardening blocked: {exc}")
            return 1
        from sigforge.application.trading_runtime import (
            ensure_live_venue_readiness,
        )

        try:
            readiness = await ensure_live_venue_readiness(app)
            print(
                f"OK: live venue readiness {readiness.get('rounds')}/3 "
                f"rounds PASS"
            )
        except LiveStartupTruthError as exc:
            print(f"FAIL: live venue readiness blocked: {exc}")
            return 1
    service = TradeService(app)
    progress = _trade_progress(args)
    evidence_provider = build_production_evidence_provider(app, horizon=6)
    settings = app.settings

    try:
        result = await service.trade(
            args.symbol,
            auto_confirm=args.confirm,
            dry_run=args.dry_run,
            profile=getattr(args, "profile", None) or "live_credible",
            progress=progress,
            evidence_provider=evidence_provider,
            strategy_decision_id=args.strategy_decision_id,
            # When we plan interactive HITL, prevent service from leaving only a message —
            # we still get pending; auto_confirm stays False unless --confirm / auto modes.
        )
    except Exception as exc:
        from sigforge.layer1_data.snapshot_guard import InsufficientMarketDataError

        if isinstance(exc, InsufficientMarketDataError):
            print(f"FAIL: {exc}")
            return 1
        raise

    # Same policy as TradeService: settings auto-confirm cannot skip must-HITL.
    will_auto = bool(args.confirm)
    if settings and not args.dry_run and not args.confirm:
        intent_type = result.intent.intent_type if result.intent is not None else None
        will_auto = should_auto_confirm(
            intent_type,
            mode=app.mode,
            auto_confirm_modes=settings.execution.auto_confirm_modes,
            approval_expired_v0=settings.execution.approval_expired_v0,
        )

    # Interactive HITL: pending approval, no order yet
    proposal = result.proposal
    if (
        proposal
        and proposal.approval
        and result.order is None
        and _should_interactive_confirm(args, app, auto_confirm=will_auto)
    ):
        aid = proposal.approval.approval_id
        decision = _prompt_approval(aid, result.message or "等待人工确认")
        if decision is True:
            try:
                from sigforge.application.confirm_outcome import confirm_and_ensure_outcome

                order = await confirm_and_ensure_outcome(
                    app, aid, trace_id=result.trace_id, regime=result.regime
                )
            except (KeyError, ValueError) as exc:
                print(f"FAIL: {exc}")
                return 1
            result.order = order
            result.message = order.message
            if (
                order.success
                and result.intent
                and not (
                    app.settings and app.settings.event.production_event_wiring_v1
                )
            ):
                # pew_v1 OFF: preserve legacy interactive Outcome publish
                from sigforge.application.outcome import ensure_outcome_published

                await ensure_outcome_published(
                    app.bus,
                    result.trace_id,
                    result.intent,
                    order,
                    regime=result.regime,
                    event_envelope_v2=bool(
                        app.settings and app.settings.event.event_envelope_v2
                    ),
                )
        elif decision is False:
            try:
                app.pipeline.reject(aid)
                result.message = f"已拒绝 approval_id={aid}"
            except Exception as exc:
                # reject API may vary — fall back to message
                result.message = f"拒绝失败 ({exc}); approval_id={aid} 仍 pending"
        else:
            print(f"提示: sig-forge trade-confirm {aid}")
    elif (
        proposal
        and proposal.approval
        and result.order is None
        and not will_auto
        and not args.json
    ):
        aid = proposal.approval.approval_id
        print(f"提示: 使用 sig-forge trade-confirm {aid} 确认（或下次在 TTY 下交互 y/N）")

    print_trade_result(result, args.json, mode)
    return 0


def cmd_trade_confirm(args) -> int:
    from sigforge.application.confirm_outcome import confirm_and_ensure_outcome
    from sigforge.application.factory import build_app

    mode = mode_from_args(args)
    app = build_app(
        mode,
        with_execution=True,
        config_dir=getattr(args, "config_dir", "config"),
        data_dir=getattr(args, "data_dir", "data"),
    )
    if app.pipeline is None:
        print("FAIL: execution pipeline not configured")
        return 1
    try:
        order = asyncio.run(confirm_and_ensure_outcome(app, args.approval_id))
    except (KeyError, ValueError) as exc:
        print(f"FAIL: {exc}")
        return 1
    if args.json:
        import json

        print(json.dumps({"success": order.success, "message": order.message, "order_id": order.order_id}, ensure_ascii=False))
    else:
        print(f"{'OK' if order.success else 'FAIL'}: {order.message}")
    return 0 if order.success else 1


def cmd_positions(args) -> int:
    from sigforge.application.factory import build_app

    app = build_app("paper", with_execution=True)
    if app.pipeline is None:
        print("FAIL: execution pipeline not configured")
        return 1
    positions = app.pipeline.repo.list_open_positions()
    pending = app.pipeline.list_pending()
    if args.json:
        import json

        payload = {
            "positions": [
                {
                    "position_id": p.position_id,
                    "symbol": p.symbol,
                    "side": p.side,
                    "size": str(p.size),
                    "entry_price": str(p.entry_price),
                }
                for p in positions
            ],
            "pending": [
                {
                    "approval_id": a.approval_id,
                    "symbol": a.intent.symbol,
                    "intent_type": a.intent.intent_type.value,
                    "status": a.status,
                }
                for a in pending
            ],
        }
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        print("=== 持仓 ===")
        if not positions:
            print("(无)")
        for p in positions:
            print(f"  {p.symbol} {p.side} size={p.size} entry={p.entry_price}")
        print("=== 待确认 ===")
        if not pending:
            print("(无)")
        for a in pending:
            print(f"  {a.approval_id} {a.intent.symbol} {a.intent.intent_type.value}")
    return 0


def cmd_mode_promote(args) -> int:
    """Promote paper→testnet→live via ModeRuntime (requires mode_runtime_v0).

    Updates TradingContext/mode only — does **not** hot-swap Fake↔Binance.
    For real testnet/live orders use ``build_testnet_app`` / ``build_live_app``
    or CLI ``--testnet`` / ``--live``.
    """
    from sigforge.application.factory import build_app
    from sigforge.application.mode_runtime import (
        ModeTransitionError,
        PromoteRejected,
        confirm_token_for,
    )
    from sigforge.contracts.trading_context import TradingMode

    mode = mode_from_args(args)
    app = build_app(mode, with_execution=True)
    if app.mode_runtime is None:
        print("FAIL: mode_runtime_v0 is OFF — enable execution.mode_runtime_v0")
        return 1
    target = TradingMode(str(args.to).strip().lower())
    confirm = args.confirm or ""
    if not confirm:
        try:
            expected = confirm_token_for(target)
        except ModeTransitionError as exc:
            print(f"FAIL: {exc}")
            return 1
        print(f"显式确认升档到 {target.value}，请输入: {expected}")
        try:
            confirm = input("confirm> ").strip()
        except EOFError:
            print("FAIL: confirm required")
            return 1
    if target == TradingMode.LIVE:
        # T2 Wave D (ADR-0515): I5 — promote->LIVE requires I1^I2^I3^I4.
        from sigforge.application.cross_state_invariant import (
            evaluate_live_promotion,
            snapshot_from_app,
        )

        verdict = evaluate_live_promotion(snapshot_from_app(app))
        if not verdict.ok:
            print(f"FAIL: live promote blocked by cross-state invariants: {verdict.reasons}")
            return 1
    try:
        ctx = app.mode_runtime.promote(target, confirm=confirm)
    except (PromoteRejected, ModeTransitionError) as exc:
        print(f"FAIL: {exc}")
        return 1
    print(
        f"OK: mode={ctx.mode.value} venue={ctx.venue} "
        f"allow_real_order={ctx.allow_real_order}"
    )
    print(
        "NOTE: ModeRuntime promote updates TradingContext/mode only; "
        "it does not hot-swap Fake↔Binance. "
        "Real testnet/live requires build_testnet_app/build_live_app "
        "or CLI --testnet/--live."
    )
    return 0


def cmd_mode_demote(args) -> int:
    """Demote to a lower mode — Context/mode only; never deletes fills/ledger/events.

    Does **not** hot-swap exchange adapters (same boundary as promote).
    """
    from sigforge.application.factory import build_app
    from sigforge.application.mode_runtime import ModeTransitionError
    from sigforge.contracts.trading_context import TradingMode

    mode = mode_from_args(args)
    app = build_app(mode, with_execution=True)
    if app.mode_runtime is None:
        print("FAIL: mode_runtime_v0 is OFF — enable execution.mode_runtime_v0")
        return 1
    target = TradingMode(str(args.to).strip().lower())
    try:
        ctx = app.mode_runtime.demote(target)
    except ModeTransitionError as exc:
        print(f"FAIL: {exc}")
        return 1
    print(
        f"OK: demoted to mode={ctx.mode.value} venue={ctx.venue} "
        f"(ledger/fills retained; adapter not swapped)"
    )
    return 0


def register_parsers(sub: argparse._SubParsersAction) -> None:
    trade = sub.add_parser("trade", help="[主] L1→L4 后提交 TradeIntent 到 L5")
    trade.add_argument("symbol", default="BTC/USDT", nargs="?", help="Trading pair")
    trade.add_argument("--paper", action="store_true", help="Paper mode (default)")
    trade.add_argument(
        "--shadow-dry-run",
        action="store_true",
        help="Native Dry Run (process mode): full spine, no venue orders — NOT the same as --dry-run precheck",
    )
    trade.add_argument("--testnet", action="store_true", help="Execute on Binance testnet (analysis data stays mainnet)")
    trade.add_argument("--live", action="store_true", help="Execute on Binance mainnet (requires API keys)")
    trade.add_argument("--confirm", action="store_true", help="Auto-confirm pending approval")
    trade.add_argument("--dry-run", action="store_true", help="Single-shot risk pre-check only; no orders or approvals")
    trade.add_argument(
        "--strategy-decision-id",
        default=None,
        help=(
            "Canonical persisted StrategyDecision id. Required by the live/testnet "
            "production path; no default and never inferred."
        ),
    )
    trade.add_argument("--json", action="store_true", help="JSON output")
    trade.add_argument(
        "--profile",
        default="live_credible",
        help="分析 profile（默认 live_credible：全层门禁 + preflight）",
    )
    trade.add_argument(
        "--config-dir",
        default="config",
        help="配置目录（small_live: config/small_live）",
    )
    trade.add_argument(
        "--data-dir",
        default="data",
        help="运行时数据目录（small_live: data/small_live，隔离不变量）",
    )

    trade_confirm = sub.add_parser("trade-confirm", help="确认待审批交易信号")
    trade_confirm.add_argument("approval_id", help="待确认 approval_id")
    trade_confirm.add_argument("--shadow-dry-run", action="store_true")
    trade_confirm.add_argument("--testnet", action="store_true")
    trade_confirm.add_argument("--live", action="store_true")
    trade_confirm.add_argument("--json", action="store_true")
    trade_confirm.add_argument(
        "--config-dir",
        default="config",
        help="配置目录（small_live: config/small_live）",
    )
    trade_confirm.add_argument(
        "--data-dir",
        default="data",
        help="运行时数据目录（small_live: data/small_live，隔离不变量）",
    )

    positions_cmd = sub.add_parser("positions", help="列出当前持仓与待确认信号")
    positions_cmd.add_argument("--json", action="store_true")

    mode_promote = sub.add_parser(
        "mode-promote",
        help=(
            "升档 paper→testnet→live：只更新 TradingContext/mode，"
            "不热切换 Fake↔Binance（真实下单用 --testnet/--live 重建；"
            "需 mode_runtime_v0 + 显式 confirm）"
        ),
    )
    mode_promote.add_argument("--to", required=True, choices=["testnet", "live"])
    mode_promote.add_argument(
        "--confirm",
        default="",
        help="显式确认串：PROMOTE_TO_TESTNET / PROMOTE_TO_LIVE",
    )
    mode_promote.add_argument("--paper", action="store_true")
    mode_promote.add_argument("--testnet", action="store_true")
    mode_promote.add_argument("--live", action="store_true")

    mode_demote = sub.add_parser(
        "mode-demote",
        help=(
            "降档：只改 mode/TradingContext，不热切换适配器，"
            "不删 Fill/Ledger/Events"
        ),
    )
    mode_demote.add_argument("--to", required=True, choices=["paper", "testnet"])
    mode_demote.add_argument("--paper", action="store_true")
    mode_demote.add_argument("--testnet", action="store_true")
    mode_demote.add_argument("--live", action="store_true")


def dispatch(command: str, args) -> int | None:
    if command == "trade":
        return asyncio.run(cmd_trade(args))
    if command == "trade-confirm":
        return cmd_trade_confirm(args)
    if command == "positions":
        return cmd_positions(args)
    if command == "mode-promote":
        return cmd_mode_promote(args)
    if command == "mode-demote":
        return cmd_mode_demote(args)
    return None
