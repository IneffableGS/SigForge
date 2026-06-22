from __future__ import annotations

from typing import Any

from fastapi import FastAPI
from fastapi.responses import PlainTextResponse, Response
from pydantic import BaseModel, Field

from sigforge.application.factory import AnalyzeService, SigForgeApp, build_app


class AnalyzeRequest(BaseModel):
    symbol: str = "BTC/USDT"
    mode: str = Field(default="paper", pattern="^(paper|testnet)$")
    execute: bool = False
    auto_confirm: bool = False
    horizon: int = Field(default=6, ge=1, le=48)


def create_app(app_state: SigForgeApp | None = None, *, mode: str = "paper") -> FastAPI:
    app = FastAPI(title="SigForge API", version="0.3.0")
    app.state.sf = app_state or build_app(mode, with_execution=False)

    @app.get("/health")
    async def health() -> dict[str, str]:
        return {"status": "ok", "service": "sigforge", "mode": app.state.sf.mode}

    @app.get("/metrics")
    async def metrics() -> Response:
        body = app.state.sf.metrics.render()
        return PlainTextResponse(body.decode("utf-8"), media_type="text/plain; version=0.0.4")

    @app.post("/analyze")
    async def analyze(body: AnalyzeRequest) -> dict[str, Any]:
        if body.mode == "testnet" and app.state.sf.mode != "testnet":
            app.state.sf = build_app("testnet", with_execution=body.execute)
        elif body.mode == "paper" and app.state.sf.mode != "paper":
            app.state.sf = build_app("paper", with_execution=body.execute)
        service = AnalyzeService(app.state.sf)
        result = await service.analyze(
            body.symbol,
            execute=body.execute,
            auto_confirm=body.auto_confirm,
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
            "evolution_evaluations": len(app.state.sf.evolution.evaluations)
            if app.state.sf.evolution
            else 0,
        }

    return app


app = create_app()
