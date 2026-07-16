from __future__ import annotations

from collections.abc import Callable

from sigforge.application.factory import AnalyzeService, SigForgeApp
from sigforge.application.outcome import publish_outcome
from sigforge.application.schema import AnalyzeResult, TradeResult
from sigforge.layer5_execution.risk.routing import requires_approval


def _as_trade_result(
    result: AnalyzeResult,
    *,
    proposal=None,
    order=None,
    message: str = "",
) -> TradeResult:
    return TradeResult(
        trace_id=result.trace_id,
        symbol=result.symbol,
        snapshot=result.snapshot,
        forecast=result.forecast,
        research=result.research,
        decision=result.decision,
        intent=result.intent,
        regime=result.regime,
        reasoning_steps=result.reasoning_steps,
        event_count=result.event_count,
        proposal=proposal,
        order=order,
        message=message,
    )


class TradeService:
    """L1→L4 cognition, then L5 gated execution — separate from analyze-only flow."""

    def __init__(self, app: SigForgeApp) -> None:
        if app.intent_handler is None or app.pipeline is None:
            raise RuntimeError("TradeService requires an app built with with_execution=True")
        self._app = app
        self._analyze = AnalyzeService(app)

    async def trade(
        self,
        symbol: str,
        *,
        trace_id: str | None = None,
        has_position: bool = False,
        auto_confirm: bool = False,
        dry_run: bool = False,
        horizon: int = 6,
        profile: str = "live_credible",
        progress: Callable[[str], None] | None = None,
    ) -> TradeResult:
        self._app.metrics.inc("trade_requests", {"symbol": symbol.replace("/", "_")})
        open_pos = self._app.pipeline.repo.get_open_position_for_symbol(symbol)
        resolved_has_position = (open_pos is not None) or has_position
        position_side = open_pos.side if open_pos else ("long" if has_position else None)
        settings = self._app.settings
        if settings and not dry_run and not auto_confirm:
            auto_confirm = self._app.mode in list(settings.execution.auto_confirm_modes)
        result = await self._analyze.analyze(
            symbol,
            trace_id=trace_id,
            has_position=resolved_has_position,
            position_side=position_side,
            horizon=horizon,
            profile=profile,
            progress=progress,
            data_gate_path="trade_open",
        )
        intent = result.intent
        proposal = None
        order = None
        message = ""

        if intent is None:
            rationale = ""
            if result.decision is not None:
                rationale = (result.decision.rationale or "").strip()
            dg = None
            if result.snapshot is not None and isinstance(result.snapshot.metadata, dict):
                dg = result.snapshot.metadata.get("data_gate")
            parts = ["无交易意图，未提交 L5"]
            if result.decision is not None:
                parts.append(f"decision={result.decision.action}")
            if rationale:
                parts.append(f"reason={rationale}")
            if isinstance(dg, dict) and dg.get("verdict") and dg.get("verdict") != "allow":
                parts.append(
                    f"data_gate={dg.get('verdict')} reasons={dg.get('reasons') or []}"
                )
            message = " | ".join(parts)
            return _as_trade_result(result, message=message)

        if dry_run:
            context = self._app.pipeline._context(intent)
            pre = self._app.pipeline.risk_engine.pre_check(intent, context)
            if pre.passed:
                approval = requires_approval(intent.intent_type)
                message = f"dry-run: 风控通过; requires_approval={approval}"
            else:
                message = f"dry-run: 风控未通过 — {', '.join(pre.reasons)}"
            return _as_trade_result(result, message=message)

        proposal = self._app.intent_handler.last_proposal
        if proposal is None and result.state.get("ops_gate_block"):
            message = str(result.state["ops_gate_block"])
        elif proposal is None and result.state.get("data_gate_block"):
            message = str(result.state["data_gate_block"])
        elif proposal is None:
            message = "未收到 TRADE_INTENT 执行提案"
        elif not proposal.risk_passed:
            message = proposal.message or "风控拒绝"
        elif proposal.approval and auto_confirm:
            order = self._app.pipeline.confirm_and_execute(
                proposal.approval.approval_id,
                trace_id=result.trace_id,
            )
            message = order.message
            if order.success:
                await publish_outcome(
                    self._app.bus,
                    result.trace_id,
                    intent,
                    order,
                    regime=result.regime,
                )
        elif proposal.approval:
            aid = proposal.approval.approval_id
            message = f"{proposal.message or '等待人工确认'} (approval_id={aid})"
        elif proposal.auto_result:
            order = proposal.auto_result
            message = proposal.message

        return _as_trade_result(result, proposal=proposal, order=order, message=message)
