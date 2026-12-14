"""Fixed hourly adapters used only by the research campaign worker."""
from datetime import datetime, timezone
from functools import lru_cache
from math import isfinite, prod
from pathlib import Path

import numpy as np

from sigforge.indicators.bar_integrity import strict_resample_ohlcv
from sigforge.layer7_evolution.research.ai_model_benchmark import evaluate_har_rv_benchmark
from sigforge.layer7_evolution.research.cointegration import engle_granger_test
from sigforge.layer7_evolution.research.exploration_accounting import ExplorationRecord
from sigforge.layer7_evolution.research.intraday_backtest import load_minute_klines_db
from sigforge.layer7_evolution.research.stat_arb_backtest import run_pair_backtest

HOUR = 3_600_000


def _midnight(day):
    return int(datetime.strptime(day, "%Y-%m-%d").replace(tzinfo=timezone.utc).timestamp()) * 1000


@lru_cache(maxsize=40)
def _hourly(data, snapshot, symbol, start, end):
    bars = load_minute_klines_db(data, symbol, start_ts=start, end_ts=end-1)
    checked = strict_resample_ohlcv(bars, 60)
    if checked.dropped_incomplete or not np.array_equal(checked.series.ts, np.arange(start, end, HOUR)):
        raise ValueError("INCOMPLETE_HOUR")
    close = checked.series.close.copy()
    close.setflags(write=False)
    return close


def _pair_metrics(periods, cutoff, cost_bps):
    rows = [p for p in periods if p["ts_ms"] >= cutoff]
    if not rows:
        raise ValueError("NO_HOLDOUT")
    # Native pair path can leave exposure open. Also show exit-at-last-mark cost sensitivity.
    last = rows[-1]
    exit_cost = (abs(last["w_y"]) + abs(last["w_x"])) * cost_bps / 10000
    if any(not isfinite(p["net"]) or min(p["net"], p["net_2x_cost"]) <= -1 for p in rows):
        raise ValueError("INVALID_WEALTH")
    net = prod(1+p["net"] for p in rows)
    return dict(n=len(rows), net_return=net-1,
                double_cost_return=prod(1+p["net_2x_cost"] for p in rows)-1,
                terminal_cost_fraction=exit_cost, exit_sensitivity=net*(1-exit_cost)-1)


def run_model(data_dir: Path, protocol: dict, kind: str, index: int) -> tuple[dict, ExplorationRecord]:
    if kind not in ("har", "screen", "pair_controls") or type(index) is not int or index < 0:
        raise ValueError("UNAUTHORIZED_OPERATION")
    snapshot = protocol["snapshot"]
    lo, hi = map(_midnight, protocol["window_utc_inclusive"])
    hi += 24 * HOUR
    cutoff = _midnight(protocol["first_oos_utc"])
    if not lo < cutoff < hi:
        raise ValueError("INVALID_SPLIT")
    rid = f"RC-{kind}-{index:03d}"
    clock = np.arange(lo+HOUR, hi+1, HOUR)

    def close(symbol):
        # Never load the held-out bars for screening.
        return _hourly(data_dir, snapshot, symbol, lo, cutoff if kind == "screen" else hi)

    if kind == "screen":
        from statsmodels.tsa.adfvalues import mackinnonp

        y, x = protocol["screen"]["candidates"][index]
        if not protocol["screen"]["training_only"] or y >= x:
            raise ValueError("SCREEN_SCOPE")
        eg = engle_granger_test(close(y), close(x), use_log_prices=False)
        result = dict(kind="engle_granger_screen", record_id=rid, symbol_y=y, symbol_x=x,
                      stat_kind="EXPLORATORY", authorizes_orders=False, last_train_close_ms=cutoff,
                      p_value=float(mackinnonp(eg.adf_statistic, regression="c", N=2)),
                      adf_statistic=eg.adf_statistic, lags=eg.lags_used)
    elif kind == "har":
        spec = protocol[kind][index]
        result = evaluate_har_rv_benchmark(
            close(spec["symbol"]), symbol=spec["symbol"], horizon=spec["horizon_hours"],
            refit_every=spec["refit_every_hours"], record_id=rid, close_ts_ms=clock, holdout_start_ms=cutoff)
    else:
        spec = protocol[kind][index]
        result = run_pair_backtest(clock, close(spec["symbol_y"]), close(spec["symbol_x"]), spec, record_id=rid)
        result["holdout_metrics"] = _pair_metrics(result["periods"], cutoff, spec["cost_bps_per_side"])
    now = datetime.now(timezone.utc)
    return result, ExplorationRecord(
        f"campaign:{snapshot[:12]}:{kind}:{index}", rid, now.date().isoformat(),
        f"Campaign hourly {kind}", "SUCCESS", parameters={"kind": result["kind"], "snapshot": snapshot},
        created_at_utc=now.isoformat())
