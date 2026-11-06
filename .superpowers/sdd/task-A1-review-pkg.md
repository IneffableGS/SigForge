# Review Package Task A1
BASE: b6df294
HEAD: 4f6303e

## Commits
4f6303e feat: add TradingMode.DRY_RUN with allow_real_order forced false

## Stat
 src/sigforge/contracts/trading_context.py |  9 ++++++++-  tests/test_trading_context_dry_run.py     | 21 +++++++++++++++++++++  2 files changed, 29 insertions(+), 1 deletion(-)

## Diff
```
diff --git a/src/sigforge/contracts/trading_context.py b/src/sigforge/contracts/trading_context.py index e6c8986..d583016 100644 --- a/src/sigforge/contracts/trading_context.py +++ b/src/sigforge/contracts/trading_context.py @@ -1,22 +1,23 @@  from __future__ import annotations    from decimal import Decimal  from enum import StrEnum   -from pydantic import BaseModel, Field +from pydantic import BaseModel, Field, model_validator    from sigforge.contracts.trading_state import TradingState      class TradingMode(StrEnum):      PAPER = "paper" +    DRY_RUN = "dry_run"      TESTNET = "testnet"      LIVE = "live"      class ExecutionBackend(StrEnum):      NATIVE = "native"      class CapitalLimit(BaseModel):      min_usdt: Decimal | None = None @@ -28,10 +29,16 @@ class TradingContext(BaseModel):        mode: TradingMode      venue: str = Field(min_length=1)      execution_backend: ExecutionBackend = ExecutionBackend.NATIVE      risk_profile: str      approval_policy: str      capital_limit: CapitalLimit      allow_real_order: bool = False      kill_switch: bool = False      trading_state: TradingState = TradingState.NORMAL + +    @model_validator(mode="after") +    def _dry_run_forbids_real_orders(self) -> TradingContext: +        if self.mode == TradingMode.DRY_RUN and self.allow_real_order: +            raise ValueError("allow_real_order must be False when mode is DRY_RUN") +        return self diff --git a/tests/test_trading_context_dry_run.py b/tests/test_trading_context_dry_run.py new file mode 100644 index 0000000..7af4945 --- /dev/null +++ b/tests/test_trading_context_dry_run.py @@ -0,0 +1,21 @@ +import pytest +from decimal import Decimal +from sigforge.contracts.trading_context import ( +    CapitalLimit, +    TradingContext, +    TradingMode, +) + +def test_trading_mode_has_dry_run(): +    assert TradingMode.DRY_RUN == "dry_run" + +def test_dry_run_context_rejects_allow_real_order_true(): +    with pytest.raises(ValueError, match="allow_real_order"): +        TradingContext( +            mode=TradingMode.DRY_RUN, +            venue="binance_testnet", +            risk_profile="dry", +            approval_policy="hitl", +            capital_limit=CapitalLimit(max_usdt=Decimal("200")), +            allow_real_order=True, +        )
```
