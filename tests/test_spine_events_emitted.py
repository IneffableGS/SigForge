"""WP9 — paper path emits spine event types when event_envelope_v2 is on."""

from decimal import Decimal

import pytest

from sigforge.application.factory import build_paper_app
from sigforge.application.trade_service import TradeService
from sigforge.core.config.settings import EventSettings, SigForgeSettings


REQUIRED_WHEN_FLAGS_ON = {
    "trade_intent",  # and/or trade_intent_submitted
}


def _uptrend_bars() -> list[dict]:
    bars = []
    price = 100.0
    for i in range(60):
        price += 1.2
        bars.append(
            {
                "timestamp": 1_700_000_000_000 + i * 3_600_000,
                "open": price - 0.5,
                "high": price + 1.0,
                "low": price - 1.0,
                "close": price,
                "volume": 50.0,
            }
        )
    return bars


def _settings_with_spine_flags() -> SigForgeSettings:
    return SigForgeSettings(
        event=EventSettings(
            event_envelope_v2=True,
            ledger_projector_v1=True,
        )
    )


@pytest.mark.asyncio
async def test_paper_path_emits_spine_events(tmp_path):
    bars = _uptrend_bars()
    app = build_paper_app(
        data_dir=tmp_path / "data",
        ohlcv_bars=bars,
        balance_usdt=Decimal("5000"),
        prices={"BTC/USDT": Decimal(str(bars[-1]["close"]))},
        with_execution=True,
        static_data=True,
        settings=_settings_with_spine_flags(),
    )
    result = await TradeService(app).trade("BTC/USDT", auto_confirm=True)

    assert result.intent is not None
    assert result.order is not None
    assert result.order.success is True

    replayed = await app.bus.replay(result.trace_id)
    types = {e.event_type for e in replayed}

    intent_ok = "trade_intent" in types or "trade_intent_submitted" in types
    assert intent_ok, f"missing intent spine type in {sorted(types)}"
    assert REQUIRED_WHEN_FLAGS_ON & types or "trade_intent_submitted" in types

    outcome_ok = "outcome" in types or "outcome_recorded" in types
    assert outcome_ok, f"missing outcome spine type in {sorted(types)}"

    # With event_envelope_v2, past-tense dual-publish must appear.
    assert "trade_intent_submitted" in types
    assert "outcome_recorded" in types

    # ledger_projector_v1 wires projector — chain should record intent stage.
    assert app.decision_ledger is not None
    chain = app.decision_ledger.get_chain(result.trace_id)
    stages = {row["stage"] for row in chain}
    assert "TRADE_INTENT" in stages


@pytest.mark.asyncio
async def test_event_flags_default_off():
    settings = SigForgeSettings()
    assert settings.event.event_envelope_v2 is False
    assert settings.event.command_bus_v1 is False
    assert settings.event.ledger_projector_v1 is False
    assert settings.event.schema_registry_strict is False
