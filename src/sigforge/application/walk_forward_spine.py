from __future__ import annotations
import math
from dataclasses import replace
from typing import Any
from sigforge.application.walk_forward import WalkForwardReport, WalkForwardWindow


class WalkForwardSpineRunner:
    def __init__(self, *, spine_runner_factory: Any, walk_forward_spine_v0: bool = False):
        self._factory = spine_runner_factory
        self._enabled = bool(walk_forward_spine_v0)

    def run(self, bars: list[dict], *, symbol: str = 'BTC/USDT',
            train_size: int = 100, test_size: int = 50, step: int = 25,
            min_win_rate: float = 0.5, max_std: float = 0.2,
            disclosure: Any | None = None) -> WalkForwardReport:
        if not self._enabled:
            return WalkForwardReport(symbol=symbol, windows=[], mean_win_rate=0.0,
                std_win_rate=0.0, mean_avg_return=0.0, passed=False, disclosure=disclosure)
        windows: list[WalkForwardWindow] = []; wid = 0; i = 0
        while i + train_size + test_size <= len(bars):
            test_slice = bars[i + train_size: i + train_size + test_size]
            runner = self._factory()
            results = [runner.run_bar(b) for b in test_slice]
            filled = [r for r in results if r.get('filled')]
            sigs = len(filled)
            wins = sum(1 for r in filled if r.get('pnl', 0) > 0)
            wr = wins / sigs if sigs else 0.0
            avg = sum(r.get('pnl', 0) for r in filled) / sigs if sigs else 0.0
            windows.append(WalkForwardWindow(window_id=wid, train_bars=train_size,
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
