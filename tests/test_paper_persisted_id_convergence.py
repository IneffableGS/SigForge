"""DEV-11 paper-branch convergence tests (approved A direction).

A paper/candidate trade carrying a persisted ``strategy_decision_id`` must
consume the same canonical persisted-ID seam as live/testnet; the legacy
candidate/resolver path only serves trades without one.  No venue, no
production caller activation."""

from __future__ import annotations

import asyncio
from types import SimpleNamespace

import pytest

import sigforge.application.trade_service as trade_service_module
from sigforge.application.trade_service import TradeService


class _Sentinel(Exception):
    pass


def _service() -> TradeService:
    app = SimpleNamespace(
        mode="paper",
        metrics=SimpleNamespace(inc=lambda *a, **k: None),
        pipeline=SimpleNamespace(
            repo=SimpleNamespace(get_open_position_for_symbol=lambda _s: None),
            oms=None,
        ),
        intent_handler=object(),
        settings=None,
        strategy_decision_adapter=None,
    )
    return TradeService(app)


def test_paper_trade_with_decision_id_routes_to_canonical_seam(
    monkeypatch,
) -> None:
    service = _service()
    calls: list[dict] = []

    async def recorder(self, symbol, **kwargs):
        calls.append({"symbol": symbol, **kwargs})
        return SimpleNamespace(message="canonical-seam")

    monkeypatch.setattr(
        TradeService, "_trade_from_canonical_production_decision", recorder
    )
    result = asyncio.run(
        service.trade("BTC/USDT", strategy_decision_id="d" * 64)
    )
    assert result.message == "canonical-seam"
    assert len(calls) == 1
    assert calls[0]["strategy_decision_id"] == "d" * 64


def test_paper_trade_without_decision_id_keeps_legacy_path(monkeypatch) -> None:
    service = _service()

    async def forbidden(self, *a, **k):
        raise AssertionError("canonical seam must not run without an id")

    monkeypatch.setattr(
        TradeService, "_trade_from_canonical_production_decision", forbidden
    )

    async def legacy_analyze(*a, **k):
        raise _Sentinel("legacy-path-entered")

    monkeypatch.setattr(service._analyze, "analyze", legacy_analyze)
    with pytest.raises(_Sentinel, match="legacy-path-entered"):
        asyncio.run(service.trade("BTC/USDT"))


def test_live_mode_still_routes_to_canonical_seam(monkeypatch) -> None:
    service = _service()
    service._app.mode = "live"
    calls: list[dict] = []

    async def recorder(self, symbol, **kwargs):
        calls.append(kwargs)
        return SimpleNamespace(message="canonical-seam")

    monkeypatch.setattr(
        TradeService, "_trade_from_canonical_production_decision", recorder
    )
    asyncio.run(service.trade("BTC/USDT"))
    assert len(calls) == 1
