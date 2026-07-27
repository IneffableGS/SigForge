from __future__ import annotations
import json
import os
from dataclasses import dataclass, replace
from typing import Any


@dataclass
class LiveComparisonReport:
    backtest_win_rate: float
    live_win_rate: float | None
    backtest_avg_return: float
    live_avg_return: float | None
    live_sample_count: int
    gap_win_rate: float | None
    gap_avg_return: float | None
    comparable: bool


class LiveComparisonService:
    def __init__(self, *, live_comparison_v0: bool = False, min_samples: int = 20):
        self._enabled = bool(live_comparison_v0)
        self._min_samples = min_samples

    def compare(self, audit_log_dir: str, backtest_win_rate: float,
                backtest_avg_return: float,
                disclosure: Any | None = None) -> LiveComparisonReport:
        if not self._enabled:
            rep = LiveComparisonReport(
                backtest_win_rate=backtest_win_rate, live_win_rate=None,
                backtest_avg_return=backtest_avg_return, live_avg_return=None,
                live_sample_count=0, gap_win_rate=None, gap_avg_return=None,
                comparable=False)
        else:
            fills = self._load_fills(audit_log_dir)
            if not fills:
                rep = LiveComparisonReport(
                    backtest_win_rate=backtest_win_rate, live_win_rate=None,
                    backtest_avg_return=backtest_avg_return, live_avg_return=None,
                    live_sample_count=0, gap_win_rate=None, gap_avg_return=None,
                    comparable=False)
            else:
                wins = sum(1 for f in fills if f.get('pnl_pct', 0) > 0)
                lwr = wins / len(fills)
                lavg = sum(f.get('pnl_pct', 0) for f in fills) / len(fills)
                comp = len(fills) >= self._min_samples
                rep = LiveComparisonReport(
                    backtest_win_rate=backtest_win_rate, live_win_rate=lwr,
                    backtest_avg_return=backtest_avg_return, live_avg_return=lavg,
                    live_sample_count=len(fills),
                    gap_win_rate=lwr - backtest_win_rate if comp else None,
                    gap_avg_return=lavg - backtest_avg_return if comp else None,
                    comparable=comp)
        if disclosure is not None:
            disclosure = replace(disclosure, live_comparison_available=rep.comparable)
        return rep

    def _load_fills(self, audit_log_dir: str) -> list[dict]:
        fills: list[dict] = []
        log = os.path.join(audit_log_dir, 'fills.jsonl')
        if not os.path.exists(log):
            return fills
        with open(log, encoding='utf-8') as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                try:
                    fills.append(json.loads(line))
                except (json.JSONDecodeError, ValueError):
                    pass
        return fills
