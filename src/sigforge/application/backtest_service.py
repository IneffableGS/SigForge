from __future__ import annotations

from dataclasses import dataclass

from sigforge.layer4_decision.indicators import compute_indicators, ohlcv_bars_to_dicts
from sigforge.layer1_data.models import OHLCVBar


@dataclass
class BacktestResult:
    symbol: str
    bars: int
    signals: int
    wins: int
    win_rate: float
    avg_return_pct: float
    notes: str
    disclosure: object | None = None


class BacktestService:
    """Trend-rule backtest on OHLCV (finance-agent style, simplified)."""

    def run(
        self,
        bars: list[OHLCVBar] | list[dict],
        *,
        symbol: str = "BTC/USDT",
        forward_bars: int = 6,
        min_bars: int = 30,
        disclosure: object | None = None,
    ) -> BacktestResult:
        dicts = ohlcv_bars_to_dicts(bars)
        if len(dicts) < min_bars + forward_bars:
            return BacktestResult(
                symbol=symbol,
                bars=len(dicts),
                signals=0,
                wins=0,
                win_rate=0.0,
                avg_return_pct=0.0,
                notes="insufficient bars",
            )

        returns: list[float] = []
        wins = 0
        signals = 0

        for i in range(min_bars, len(dicts) - forward_bars):
            window = dicts[: i + 1]
            ind = compute_indicators(window)
            price = ind.get("price") or 0.0
            ma20 = ind.get("ma20")
            rsi = ind.get("rsi")
            if ma20 is None or rsi is None:
                continue

            if price > ma20 and rsi < 70:
                bias = "long"
            elif price < ma20 and rsi > 30:
                bias = "short"
            else:
                continue

            entry = dicts[i]["close"]
            exit_price = dicts[i + forward_bars]["close"]
            ret = (exit_price - entry) / entry if entry else 0.0
            signals += 1
            returns.append(ret * 100)

            if bias == "long" and ret > 0:
                wins += 1
            elif bias == "short" and ret < 0:
                wins += 1

        avg = sum(returns) / len(returns) if returns else 0.0
        wr = wins / signals if signals else 0.0
        return BacktestResult(
            symbol=symbol,
            bars=len(dicts),
            signals=signals,
            wins=wins,
            win_rate=wr,
            avg_return_pct=avg,
            notes=f"MA20+RSI trend rule, forward={forward_bars} bars",
            disclosure=disclosure,
        )
