from __future__ import annotations
import math
from dataclasses import dataclass, replace
from typing import Any


@dataclass
class WalkForwardWindow:
    window_id: int
    train_bars: int
    test_bars: int
    test_signals: int
    test_win_rate: float
    test_avg_return_pct: float


@dataclass
class WalkForwardReport:
    symbol: str
    windows: list[WalkForwardWindow]
    mean_win_rate: float
    std_win_rate: float
    mean_avg_return: float
    passed: bool
    disclosure: Any | None = None

    def to_report(self) -> dict:
        return {
            'symbol': self.symbol,
            'windows': len(self.windows),
            'mean_win_rate': round(self.mean_win_rate, 4),
            'std_win_rate': round(self.std_win_rate, 4),
            'mean_avg_return_pct': round(self.mean_avg_return, 4),
            'passed': self.passed,
            'trust_label': self.disclosure.trust_label() if self.disclosure else None,
        }


class WalkForwardService:
    def _run_on_bars(self, bars: list[dict]) -> tuple[int, float, float]:
        from sigforge.layer4_decision.indicators import compute_indicators
        forward_bars = 6
        min_bars = 20
        if len(bars) < min_bars + forward_bars:
            return 0, 0.0, 0.0
        signals = 0; wins = 0; returns: list[float] = []
        for i in range(min_bars, len(bars) - forward_bars):
            ind = compute_indicators(bars[:i + 1])
            price = ind.get('price') or 0.0
            ma20 = ind.get('ma20'); rsi = ind.get('rsi')
            if ma20 is None or rsi is None:
                continue
            if price > ma20 and rsi < 70:
                bias = 'long'
            elif price < ma20 and rsi > 30:
                bias = 'short'
            else:
                continue
            entry = bars[i]['close']
            exit_p = bars[i + forward_bars]['close']
            ret = (exit_p - entry) / entry if entry else 0.0
            signals += 1; returns.append(ret * 100)
            if (bias == 'long' and ret > 0) or (bias == 'short' and ret < 0):
                wins += 1
        if signals == 0:
            return 0, 0.0, 0.0
        return signals, wins / signals, sum(returns) / len(returns)

    def run(self, bars: list[dict], *, symbol: str = 'BTC/USDT',
            train_size: int = 100, test_size: int = 50, step: int = 25,
            min_win_rate: float = 0.5, max_std: float = 0.2,
            disclosure: Any | None = None) -> WalkForwardReport:
        windows: list[WalkForwardWindow] = []; wid = 0; i = 0
        while i + train_size + test_size <= len(bars):
            test_slice = bars[i + train_size: i + train_size + test_size]
            sigs, wr, avg = self._run_on_bars(test_slice)
            windows.append(WalkForwardWindow(
                window_id=wid, train_bars=train_size,
                test_bars=len(test_slice), test_signals=sigs,
                test_win_rate=wr, test_avg_return_pct=avg))
            i += step; wid += 1
        if not windows:
            return WalkForwardReport(symbol=symbol, windows=[], mean_win_rate=0.0,
                std_win_rate=0.0, mean_avg_return=0.0, passed=False, disclosure=disclosure)
        wrs = [w.test_win_rate for w in windows]
        mean_wr = sum(wrs) / len(wrs)
        std_wr = math.sqrt(sum((x - mean_wr) ** 2 for x in wrs) / len(wrs))
        mean_avg = sum(w.test_avg_return_pct for w in windows) / len(windows)
        passed = mean_wr >= min_win_rate and std_wr <= max_std
        if disclosure is not None:
            disclosure = replace(disclosure, walk_forward_passed=passed)
        return WalkForwardReport(symbol=symbol, windows=windows, mean_win_rate=mean_wr,
            std_win_rate=std_wr, mean_avg_return=mean_avg, passed=passed, disclosure=disclosure)
