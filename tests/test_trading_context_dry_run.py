import pytest
from decimal import Decimal
from sigforge.contracts.trading_context import (
    CapitalLimit,
    TradingContext,
    TradingMode,
)

def test_trading_mode_has_dry_run():
    assert TradingMode.DRY_RUN == "dry_run"

def test_dry_run_context_rejects_allow_real_order_true():
    with pytest.raises(ValueError, match="allow_real_order"):
        TradingContext(
            mode=TradingMode.DRY_RUN,
            venue="binance_testnet",
            risk_profile="dry",
            approval_policy="hitl",
            capital_limit=CapitalLimit(max_usdt=Decimal("200")),
            allow_real_order=True,
        )
