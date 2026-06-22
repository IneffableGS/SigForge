from __future__ import annotations

from typing import Any

from fastapi import FastAPI
from fastapi.responses import PlainTextResponse, Response
from pydantic import BaseModel, Field

from sigforge.application.backtest_service import BacktestService
from sigforge.application.brief_service import BriefService
from sigforge.application.factory import AnalyzeService, SigForgeApp, build_app
from sigforge.application.trade_service import TradeService
from sigforge.layer4_decision.reports.renderer import ReportRenderer
from sigforge.layer7_evolution.leaderboard import AgentLeaderboard
from sigforge.layer7_evolution.signal_outcome import SignalOutcomeService
from sigforge.layer1_data.models import SnapshotQuery
from sigforge.notifications.feishu import FeishuNotifier


class AnalyzeRequest(BaseModel):
    symbol: str = "BTC/USDT"
    mode: str = Field(default="paper", pattern="^(paper|testnet)$")
    horizon: int = Field(default=6, ge=1, le=48)
    format: str = Field(default="json", pattern="^(json|markdown)$")
    push_feishu: bool = False


class TradeRequest(BaseModel):
    symbol: str = "BTC/USDT"
    mode: str = Field(default="paper", pattern="^(paper|testnet)$")
    auto_confirm: bool = False
    dry_run: bool = False
    horizon: int = Field(default=6, ge=1, le=48)


class BriefRequest(BaseModel):
    symbols: list[str] = Field(default_factory=lambda: ["BTC/USDT", "ETH/USDT"])
    mode: str = Field(default="paper", pattern="^(paper|testnet)$")
    push_feishu: bool = False


def create_app(app_state: SigForgeApp | None = None, *, mode: str = "paper") -> FastAPI:
    app = FastAPI(title="SigForge API", version="0.5.0")
    app.state.sf = app_state or build_app(mode, with_execution=False)

    def _rebuild(mode_name: str, *, execution: bool) -> None:
        if app.state.sf.mode != mode_name or (
            execution and app.state.sf.intent_handler is None
        ):
            app.state.sf = build_app(mode_name, with_execution=execution)

    @app.get("/health")
    async def health() -> dict[str, str]:
        return {"status": "ok", "service": "sigforge", "mode": app.state.sf.mode}

    @app.get("/metrics")
    async def metrics() -> Response:
        body = app.state.sf.metrics.render()
        return PlainTextResponse(body.decode("utf-8"), media_type="text/plain; version=0.0.4")

    @app.post("/analyze")
    async def analyze(body: AnalyzeRequest) -> Any:
        _rebuild(body.mode, execution=False)
        service = AnalyzeService(app.state.sf)
        result = await service.analyze(body.symbol, horizon=body.horizon)
        if body.format == "markdown" and result.report:
            md = ReportRenderer.render_markdown(result.report)
            if body.push_feishu and result.report:
                FeishuNotifier().send_report(result.report, md)
            return PlainTextResponse(md, media_type="text/markdown")
        payload = {
            "mode": app.state.sf.mode,
            "trace_id": result.trace_id,
            "symbol": result.symbol,
            "regime": result.regime,
            "decision_action": result.decision.action if result.decision else None,
            "intent_type": result.intent.intent_type.value if result.intent else None,
            "event_count": result.event_count,
            "reasoning_steps": result.reasoning_steps,
            "report": result.report.model_dump(mode="json") if result.report else None,
        }
        if body.push_feishu and result.report:
            FeishuNotifier().send_report(result.report, ReportRenderer.render_markdown(result.report))
        return payload

    @app.post("/trade")
    async def trade(body: TradeRequest) -> dict[str, Any]:
        _rebuild(body.mode, execution=True)
        service = TradeService(app.state.sf)
        result = await service.trade(
            body.symbol,
            auto_confirm=body.auto_confirm,
            dry_run=body.dry_run,
            horizon=body.horizon,
        )
        return {
            "mode": app.state.sf.mode,
            "trace_id": result.trace_id,
            "symbol": result.symbol,
            "regime": result.regime,
            "decision_action": result.decision.action if result.decision else None,
            "intent_type": result.intent.intent_type.value if result.intent else None,
            "message": result.message,
            "event_count": result.event_count,
            "reasoning_steps": result.reasoning_steps,
            "order_success": result.order.success if result.order else None,
        }

    @app.post("/brief")
    async def brief(body: BriefRequest) -> PlainTextResponse:
        _rebuild(body.mode, execution=False)
        text = await BriefService(app.state.sf).brief(body.symbols)
        if body.push_feishu:
            FeishuNotifier().send_text(text)
        return PlainTextResponse(text, media_type="text/markdown")

    @app.post("/backtest")
    async def backtest(symbol: str = "BTC/USDT") -> dict[str, Any]:
        snap = await app.state.sf.hub.get_snapshot(SnapshotQuery(symbol=symbol), publish=False)
        r = BacktestService().run(snap.ohlcv, symbol=symbol)
        return r.__dict__

    @app.post("/outcomes/evaluate")
    async def evaluate_outcomes() -> dict[str, Any]:
        store = app.state.sf.signal_store
        if store is None:
            return {"error": "no signal store"}
        svc = SignalOutcomeService(store)
        results = await svc.evaluate_pending(app.state.sf.hub)
        return {"results": results, "summary": store.accuracy_summary()}

    @app.get("/leaderboard")
    async def agent_leaderboard(regime: str | None = None) -> dict[str, Any]:
        store = app.state.sf.signal_store
        if store is None:
            return {"entries": []}
        lb = AgentLeaderboard(store.db_path)
        return {"entries": [e.model_dump() for e in lb.compute(regime)]}

    return app


app = create_app()
