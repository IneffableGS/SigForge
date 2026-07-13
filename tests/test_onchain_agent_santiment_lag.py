"""OnChainAgent should downweight confidence when Santiment onchain data is lagged."""

import pytest

from sigforge.layer1_data.models import MarketSnapshot
from sigforge.layer1_data.sources.santiment.lag import lag_confidence_multiplier
from sigforge.layer4_decision.agents.analysts import OnChainAgent


def _onchain_payload(*, lag_days: int) -> dict:
    return {
        "status": "available",
        "source": "santiment",
        "lag_days": lag_days,
        "exchange_netflow_proxy": 1_000.0,
        "whale_activity": "accumulating",
        "active_addresses_24h": 50_000,
        "exchange_inflow": 5.0,
        "exchange_outflow": 8.0,
    }


def _snapshot(*, lag_days: int) -> MarketSnapshot:
    return MarketSnapshot(
        symbol="BTC/USDT",
        timeframe="1h",
        onchain=_onchain_payload(lag_days=lag_days),
    )


def test_onchain_agent_lower_confidence_when_santiment_lagged():
    agent = OnChainAgent()
    fresh = agent.analyze(_snapshot(lag_days=0))
    lagged = agent.analyze(_snapshot(lag_days=30))

    assert fresh.bias == lagged.bias
    assert lagged.confidence < fresh.confidence
    expected_mult = lag_confidence_multiplier(30, floor=0.25)
    assert expected_mult == 0.5
    assert lagged.confidence == pytest.approx(fresh.confidence * expected_mult)
