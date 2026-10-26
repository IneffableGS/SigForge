"""PnL backtest performance metrics: Sharpe per decision step, annualized on a 365-day calendar."""

import math
from types import SimpleNamespace

import pytest

from sigforge.application.pnl_backtest import PnlBacktestService
from sigforge.layer1_data.models import OHLCVBar

_HOUR_MS = 3_600_000


def _bars(n: int) -> list[OHLCVBar]:
    out: list[OHLCVBar] = []
    for i in range(n):
        price = 100.0 + i * 0.5 + (i % 7) * 0.3
        out.append(
            OHLCVBar(
                timestamp=1_700_000_000_000 + i * _HOUR_MS,
                open=price, high=price + 1, low=price - 1, close=price, volume=10.0,
            )
        )
    return out


class _StubForecast:
    async def forecast(self, symbol, snapshot, *, horizon, publish):
        return None


class _AlternatingDecision:
    """Long on even decision steps, flat on odd ones (deterministic, no forecast layer/decision layer models)."""

    def __init__(self) -> None:
        self.calls = 0

    async def analyze(self, symbol, snapshot, forecast, *args, publish):
        long_step = self.calls % 2 == 0
        self.calls += 1
        bias = "long" if long_step else "neutral"
        action = "open_long" if long_step else "hold"
        return {"debate": SimpleNamespace(bias=bias), "decision": SimpleNamespace(action=action)}, None


@pytest.mark.asyncio
async def test_sharpe_is_per_step_and_annualized_on_crypto_calendar():
    bars = _bars(120)
    horizon, step, min_bars = 6, 10, 30
    svc = PnlBacktestService(_StubForecast(), _AlternatingDecision())
    result = await svc.run(
        "BTC/USDT", bars, horizon=horizon, min_bars=min_bars, step=step,
        fee_bps=0.0, slippage_bps=0.0,
    )

    step_returns = []
    for k, i in enumerate(range(min_bars, len(bars) - horizon, step)):
        move = (bars[i + horizon].close - bars[i].close) / bars[i].close
        step_returns.append(move if k % 2 == 0 else 0.0)  # flat steps earn 0
    mean = sum(step_returns) / len(step_returns)
    std = math.sqrt(sum((r - mean) ** 2 for r in step_returns) / (len(step_returns) - 1))
    periods_per_year = 365 * 24 / step  # one decision every `step` hourly bars
    assert result.trades == sum(1 for k in range(len(step_returns)) if k % 2 == 0)
    assert result.sharpe_ratio == pytest.approx(mean / std * math.sqrt(periods_per_year))


@pytest.mark.asyncio
async def test_overlapping_windows_fail_closed():
    svc = PnlBacktestService(_StubForecast(), _AlternatingDecision())
    with pytest.raises(ValueError, match="PNL_BACKTEST_OVERLAPPING_WINDOWS"):
        await svc.run("BTC/USDT", _bars(80), horizon=6, min_bars=30, step=3)


@pytest.mark.asyncio
async def test_cli_rejects_overlapping_windows_before_fetching_data(capsys):
    from sigforge.cli.forecast import cmd_pnl_backtest

    args = SimpleNamespace(step=3, horizon=6, with_execution=False)
    assert await cmd_pnl_backtest(args) == 1
    assert "--step (3) must be >= --horizon (6)" in capsys.readouterr().out
