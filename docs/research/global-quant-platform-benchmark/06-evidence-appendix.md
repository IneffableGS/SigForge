# 06 证据附录

> 实验在会话临时目录中进行（venv、克隆、下载数据都不在仓库内），这里保留复现所需的全部信息：版本、commit、数据校验和、来源链接、脚本原文与原始输出。脚本以 Markdown 代码块保存，不作为可执行文件放进仓库。

## A. SigForge 只读统计

### A.1 代码规模统计脚本（01 §1）

在 `.venv-arm64` 下以 `python -I metrics.py D:/SigForge` 运行；只读文件，不导入 `sigforge`。

```python
import ast, os, sys, collections, re, pathlib
root = pathlib.Path(sys.argv[1])
src = root/"src"/"sigforge"
loc = collections.Counter(); files = collections.Counter()
for p in src.rglob("*.py"):
    rel = p.relative_to(src).parts
    pkg = rel[0] if len(rel) > 1 else "(top)"
    try: n = sum(1 for l in p.read_text(encoding="utf-8", errors="ignore").splitlines() if l.strip() and not l.strip().startswith("#"))
    except Exception: n = 0
    loc[pkg] += n; files[pkg] += 1
tot = sum(loc.values())
print("TOTAL_SRC_LOC", tot, "files", sum(files.values()))
for k, v in loc.most_common():
    print(f"{k:28s} {v:7d} {files[k]:5d} {100*v/tot:5.1f}%")
tests = list((root/"tests").rglob("test_*.py"))
ntest = 0
for t in tests:
    try: ntest += len(re.findall(r"^\s*(?:async\s+)?def test_", t.read_text(encoding="utf-8", errors="ignore"), re.M))
    except Exception: pass
tloc = sum(sum(1 for l in t.read_text(encoding="utf-8", errors="ignore").splitlines() if l.strip()) for t in (root/"tests").rglob("*.py"))
print("TEST_FILES", len(tests), "TEST_FUNCS(static)", ntest, "TEST_LOC", tloc)
docs = list((root/"docs").rglob("*.md")); print("DOCS_MD", len(docs))
adr = list((root/"docs"/"adr").glob("*.md")); print("ADR", len(adr))
dbs = [p for p in (root/"data").rglob("*.db")] if (root/"data").exists() else []
print("DATA_SQLITE_DB", len(dbs))
fe = [p for p in (root/"frontend"/"src").rglob("*") if p.suffix in (".ts",".tsx")]
print("FRONTEND_TS_FILES", len(fe), "LOC", sum(len(p.read_text(encoding="utf-8",errors="ignore").splitlines()) for p in fe))
```

### A.2 其他只读核实

| 事实 | 方法 |
|---|---|
| 认证候选 0 | 在仓库与 `data/`、`data_runs/`、`artifacts/` 中查找 `certification_decision.json`：只有 `docs/audits/2026-08-27-h-xsec-official-evidence/certification_decision.json`，`certified_candidate = False` |
| 晋级状态 | 以只读 URI（`mode=ro`）打开 `data/promotion/promotion_registry.db`：14 条记录，13 个模型 `None → research`，`model_182d97fc78b49df8` 另有 `research → backtest` |
| universe v2 生成时间 | `data/universe/binance_spot_v2.json`：`generated_at = 2026-10-25T01:06:23Z`，20 个标的，`unavailable = []` |
| 零方差不产生 IC | `src/sigforge/layer2_factor/ic.py` `pearson`：`den_x == 0 or den_y == 0` 时返回 None |
| 逐秒报价只存事件时间 | `src/sigforge/layer1_data/stream_accumulation.py` `parse_stream_message`：`"ms": int(data.get("T") or data["E"])` |
| 研究特征无递归指标 | `src/sigforge` 中 `.ewm(` / Wilder / EMA 只出现在 `api/bridge_pipeline.py`、`api/binance_market_contracts.py`（前端展示）；`layer2_factor/catalog.py` 的 `rsi_14` 为简单求和 |
| `docs/research` 无目录级扫描 | `governance/` 与 `tests/characterization/test_docs_references.py` 只引用具体文件路径；各 store 的根目录在 `data/` 下 |

## B. 参考仓库快照

浅克隆到会话临时目录，只读。Nautilus 因测试数据文件名超长导致 Windows 检出部分失败（docs、crates 与源码可读）；LEAN 用 sparse checkout（`Algorithm.Framework`、`Common/Orders`、`Common/Statistics` 等）。

| 仓库 | commit | 日期 | 许可证 |
|---|---|---|---|
| [Lean](https://github.com/QuantConnect/Lean.git) | `9ecfed9` | 2026-11-02 | Apache-2.0 |
| [nautilus_trader](https://github.com/nautechsystems/nautilus_trader.git) | `bff4449` | 2026-11-03 | LGPL-3.0 |
| [qlib](https://github.com/microsoft/qlib.git) | `5435523` | 2026-10-08 | MIT |
| [RD-Agent](https://github.com/microsoft/RD-Agent.git) | `484776c` | 2026-09-23 | MIT |
| [freqtrade](https://github.com/freqtrade/freqtrade.git) | `0a0ff54` | 2026-11-03 | GPL-3.0 |
| [hummingbot](https://github.com/hummingbot/hummingbot.git) | `9af100d` | 2026-09-22 | Apache-2.0 |
| [vnpy](https://github.com/vnpy/vnpy.git) | `c6e231c` | 2026-10-06 | MIT |
| [vnpy_ctastrategy](https://github.com/vnpy/vnpy_ctastrategy.git) | `7a8768d` | 2026-10-05 | MIT |
| [rqalpha](https://github.com/ricequant/rqalpha.git) | `0bf0494` | 2026-10-27 | 非商业按 Apache-2.0；商业及组织使用需米筐授权 |
| [hftbacktest](https://github.com/nkaz001/hftbacktest.git) | `5f3ec40` | 2025-12-23 | MIT |
| [numerai-tools](https://github.com/numerai/numerai-tools.git) | `195e246` | 2026-09-15 | MIT |
| [jesse](https://github.com/jesse-ai/jesse.git) | `aded4b9` | 2026-10-30 | MIT |

## C. 实验脚本原文

### C.1 NautilusTrader：执行假设敏感性（03 §1）

运行：`python -I -W ignore nautilus_exec_sensitivity.py <data/binance> <out.json>`。

```python
"""Same EMA-cross strategy under different execution assumptions (NautilusTrader).

Scenarios
  A  bars, zero fees, no slippage              (the "ideal" backtest most toy engines produce)
  B  bars, maker/taker fees (10 bps taker)
  C  bars, fees + 100% one-tick slippage       (shows that one tick on BTC is ~0 bps)
  D  trade ticks (1 day), fees, 50 ms latency  (bars aggregated internally from trades)
  E  bars for the same day as D, fees          (bar vs tick on identical day)
"""

from __future__ import annotations

import json
import sys
import time
from decimal import Decimal
from pathlib import Path

import pandas as pd

from nautilus_trader.backtest.engine import BacktestEngine, BacktestEngineConfig
from nautilus_trader.backtest.models import FillModel, LatencyModel, MakerTakerFeeModel
from nautilus_trader.model.instruments import CurrencyPair
from nautilus_trader.config import LoggingConfig
from nautilus_trader.examples.strategies.ema_cross import EMACross, EMACrossConfig
from nautilus_trader.model.currencies import BTC, USDT
from nautilus_trader.model.data import BarType
from nautilus_trader.model.enums import AccountType, OmsType
from nautilus_trader.model.identifiers import Venue
from nautilus_trader.model.objects import Money
from nautilus_trader.persistence.wranglers import BarDataWrangler, TradeTickDataWrangler
from nautilus_trader.test_kit.providers import TestInstrumentProvider

DATA = Path(sys.argv[1])
OUT = Path(sys.argv[2])
KCOLS = ["open_time", "open", "high", "low", "close", "volume", "close_time", "qv", "n", "tbv", "tbqv", "ignore"]


def load_bars(csv: Path) -> pd.DataFrame:
    df = pd.read_csv(csv, header=None, names=KCOLS)
    unit = "us" if df.open_time.iloc[0] > 1e15 else "ms"
    # Nautilus convention: a bar's timestamp is its CLOSE, otherwise the full bar is visible before it formed.
    df.index = pd.to_datetime(df.open_time, unit=unit, utc=True) + pd.Timedelta(minutes=1)
    df.index.name = "timestamp"
    return df[["open", "high", "low", "close", "volume"]].astype(float)


def load_trades(csv: Path) -> pd.DataFrame:
    cols = ["agg_id", "price", "quantity", "first_id", "last_id", "ts", "buyer_maker", "best_match"]
    df = pd.read_csv(csv, header=None, names=cols)
    df.index = pd.to_datetime(df.ts, unit="us", utc=True)
    df.index.name = "timestamp"
    df["trade_id"] = df.agg_id.astype(str)
    df["buyer_maker"] = df.buyer_maker.astype(str).str.lower().eq("true")
    return df[["price", "quantity", "buyer_maker", "trade_id"]]


def run(name: str, *, bars: pd.DataFrame | None, trades: pd.DataFrame | None, fees: bool, prob_slippage: float,
        latency_ms: int) -> dict:
    instrument = TestInstrumentProvider.btcusdt_binance()
    if not fees:
        d = CurrencyPair.to_dict(instrument)
        d["maker_fee"] = "0"; d["taker_fee"] = "0"
        instrument = CurrencyPair.from_dict(d)
    engine = BacktestEngine(BacktestEngineConfig(trader_id="BENCH-001", logging=LoggingConfig(log_level="ERROR")))
    engine.add_venue(
        venue=Venue("BINANCE"),
        oms_type=OmsType.NETTING,
        account_type=AccountType.CASH,
        base_currency=None,
        starting_balances=[Money(1_000_000, USDT), Money(10, BTC)],
        fill_model=FillModel(prob_fill_on_limit=1.0, prob_slippage=prob_slippage, random_seed=42),
        fee_model=MakerTakerFeeModel(),
        latency_model=LatencyModel(base_latency_nanos=latency_ms * 1_000_000) if latency_ms else None,
    )
    engine.add_instrument(instrument)
    if trades is not None:
        bar_type = BarType.from_str("BTCUSDT.BINANCE-1-MINUTE-LAST-INTERNAL")
        engine.add_data(TradeTickDataWrangler(instrument).process(trades))
        n_events = len(trades)
    else:
        bar_type = BarType.from_str("BTCUSDT.BINANCE-1-MINUTE-LAST-EXTERNAL")
        engine.add_data(BarDataWrangler(bar_type, instrument).process(bars))
        n_events = len(bars)
    engine.add_strategy(EMACross(EMACrossConfig(
        instrument_id=instrument.id, bar_type=bar_type, trade_size=Decimal("0.05"),
        fast_ema_period=10, slow_ema_period=20, request_bars=False, subscribe_trade_ticks=False)))
    t0 = time.perf_counter()
    engine.run()
    wall = time.perf_counter() - t0
    fills = engine.trader.generate_order_fills_report()
    positions = engine.trader.generate_positions_report()
    account = engine.trader.generate_account_report(Venue("BINANCE"))
    usdt_end = float(account["total"].iloc[-1]) if "total" in account else None
    stats = engine.portfolio.analyzer.get_performance_stats_pnls(USDT)
    commissions = 0.0
    if len(fills) and "commissions" in fills.columns:
        commissions = float(fills["commissions"].astype(str).str.extract(r"([-\d.]+)")[0].astype(float).sum())
    res = {
        "scenario": name,
        "events": n_events,
        "wall_s": round(wall, 2),
        "events_per_s": round(n_events / wall),
        "orders_filled": int(len(fills)),
        "positions": int(len(positions)),
        "pnl_stats": {k: (float(v) if v is not None else None) for k, v in stats.items()},
        "account_rows": int(len(account)),
        "usdt_total_end": usdt_end,
        "commissions_sum": commissions,
    }
    engine.dispose()
    return res


def main() -> None:
    oct_bars = load_bars(DATA / "BTCUSDT-1m-2026-10.csv")
    day_bars = load_bars(DATA / "BTCUSDT-1m-2026-11-01.csv")
    day_trades = load_trades(DATA / "BTCUSDT-aggTrades-2026-11-01.csv")
    results = [
        run("A_bars_ideal_oct", bars=oct_bars, trades=None, fees=False, prob_slippage=0.0, latency_ms=0),
        run("B_bars_fees_oct", bars=oct_bars, trades=None, fees=True, prob_slippage=0.0, latency_ms=0),
        run("C_bars_fees_1tick_slip_oct", bars=oct_bars, trades=None, fees=True, prob_slippage=1.0, latency_ms=0),
        run("D_trades_fees_50ms_1101", bars=None, trades=day_trades, fees=True, prob_slippage=0.0, latency_ms=50),
        run("E_bars_fees_1101", bars=day_bars, trades=None, fees=True, prob_slippage=0.0, latency_ms=0),
    ]
    OUT.write_text(json.dumps(results, indent=2, default=str), encoding="utf-8")
    for r in results:
        print(json.dumps({k: r[k] for k in ("scenario", "events", "wall_s", "events_per_s", "orders_filled", "commissions_sum")}),
              "PnL:", {k: round(v, 2) for k, v in r["pnl_stats"].items() if v is not None and "PnL" in k})


if __name__ == "__main__":
    main()
```

期末持仓核查脚本（由诊断脚本派生，只跑逐笔 + 50 ms 场景）：

```python
import sys, importlib.util, pandas as pd
from pathlib import Path
spec = importlib.util.spec_from_file_location("x", "nautilus_exec_sensitivity.py"); x = importlib.util.module_from_spec(spec); spec.loader.exec_module(x)
from decimal import Decimal
from nautilus_trader.backtest.engine import BacktestEngine, BacktestEngineConfig
from nautilus_trader.backtest.models import FillModel, LatencyModel, MakerTakerFeeModel
from nautilus_trader.config import LoggingConfig
from nautilus_trader.examples.strategies.ema_cross import EMACross, EMACrossConfig
from nautilus_trader.model.currencies import BTC, USDT
from nautilus_trader.model.data import BarType
from nautilus_trader.model.enums import AccountType, OmsType
from nautilus_trader.model.identifiers import Venue
from nautilus_trader.model.objects import Money
from nautilus_trader.persistence.wranglers import BarDataWrangler, TradeTickDataWrangler
from nautilus_trader.test_kit.providers import TestInstrumentProvider
D = Path(sys.argv[1])
def go(mode, latency_ms):
    inst = TestInstrumentProvider.btcusdt_binance()
    e = BacktestEngine(BacktestEngineConfig(trader_id="DIAG-001", logging=LoggingConfig(log_level="ERROR")))
    e.add_venue(venue=Venue("BINANCE"), oms_type=OmsType.NETTING, account_type=AccountType.CASH, base_currency=None,
                starting_balances=[Money(1_000_000, USDT), Money(10, BTC)], fill_model=FillModel(random_seed=1),
                fee_model=MakerTakerFeeModel(), latency_model=LatencyModel(latency_ms*1_000_000) if latency_ms else None)
    e.add_instrument(inst)
    if mode == "trades":
        bt = BarType.from_str("BTCUSDT.BINANCE-1-MINUTE-LAST-INTERNAL"); e.add_data(TradeTickDataWrangler(inst).process(x.load_trades(D/"BTCUSDT-aggTrades-2026-11-01.csv")))
    else:
        bt = BarType.from_str("BTCUSDT.BINANCE-1-MINUTE-LAST-EXTERNAL"); e.add_data(BarDataWrangler(bt, inst).process(x.load_bars(D/"BTCUSDT-1m-2026-11-01.csv")))
    e.add_strategy(EMACross(EMACrossConfig(instrument_id=inst.id, bar_type=bt, trade_size=Decimal("0.05"), request_bars=False, subscribe_trade_ticks=False)))
    e.run()
    f = e.trader.generate_order_fills_report()
    pos = e.trader.generate_positions_report()
    out = f[["side","avg_px","filled_qty","ts_last"]].copy() if len(f) else f
    rp = pos["realized_pnl"].astype(str).str.extract(r"([-\d.]+)")[0].astype(float)
    print(mode, latency_ms, "fills", len(f), "positions", len(pos), "sum realized_pnl", round(rp.sum(),2), "first positions:")
    print(pos[["side","avg_px_open","avg_px_close","realized_pnl","ts_opened","ts_closed"]].head(4).to_string())
    print("OPEN positions at end:", [(str(p.id)[-8:], str(p.side), float(p.quantity), float(p.avg_px_open)) for p in e.cache.positions_open()]); print("unrealized:", e.portfolio.unrealized_pnls(Venue("BINANCE"))); print("balances:", e.portfolio.account(Venue("BINANCE")).balances_total()); e.dispose(); return out
b = go("trades", 50)
```

### C.2 日线数据抓取（03 §2、§4 共用）

```python
"""Fetch closed daily klines for the SigForge universe v2 from the public Binance REST API (no key)."""

from __future__ import annotations

import csv
import json
import sys
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

SYMBOLS = ["BTC", "ETH", "BNB", "SOL", "XRP", "ADA", "DOGE", "AVAX", "LINK", "DOT", "POL", "UNI", "ATOM", "LTC",
           "BCH", "NEAR", "APT", "ARB", "OP", "SUI"]
OUT = Path(sys.argv[1])
START_MS = int(datetime(2021, 1, 1, tzinfo=timezone.utc).timestamp() * 1000)
END_MS = int(datetime(2026, 11, 1, tzinfo=timezone.utc).timestamp() * 1000)  # exclusive: only closed days


def fetch(symbol: str) -> list[list]:
    rows, start = [], START_MS
    while start < END_MS:
        url = f"https://api.binance.com/api/v3/klines?symbol={symbol}USDT&interval=1d&startTime={start}&endTime={END_MS - 1}&limit=1000"
        for attempt in range(6):
            try:
                with urllib.request.urlopen(url, timeout=30) as resp:
                    batch = json.loads(resp.read())
                break
            except Exception as exc:  # flaky proxy: TLS EOF
                if attempt == 5:
                    raise
                time.sleep(2 + 3 * attempt)
        if not batch:
            break
        rows.extend(batch)
        start = batch[-1][0] + 86_400_000
        time.sleep(0.3)
    return [r for r in rows if r[6] < END_MS]  # close_time inside the window -> closed bar


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    for s in SYMBOLS:
        if (OUT / f"{s}USDT.csv").exists():
            continue
        rows = fetch(s)
        with (OUT / f"{s}USDT.csv").open("w", newline="", encoding="utf-8") as fh:
            w = csv.writer(fh)
            w.writerow(["symbol", "date", "open", "high", "low", "close", "volume", "amount", "vwap", "factor"])
            for r in rows:
                d = datetime.fromtimestamp(r[0] / 1000, tz=timezone.utc).strftime("%Y-%m-%d")
                vol, amt = float(r[5]), float(r[7])
                vwap = amt / vol if vol > 0 else float(r[4])
                w.writerow([f"{s}USDT", d, r[1], r[2], r[3], r[4], r[5], r[7], vwap, 1.0])
        print(s, len(rows), rows[0][0] if rows else None)


if __name__ == "__main__":
    main()
```

转换为 Qlib 格式：`python -I qlib/scripts/dump_bin.py dump_all --data_path <csv> --qlib_dir <qlib_crypto> --freq day --date_field_name date --symbol_field_name symbol --include_fields open,high,low,close,volume,amount,vwap,factor`（Qlib 仓库 `5435523` 的官方脚本）。

### C.3 Qlib 工作流（03 §2）

运行 1：`MLFLOW_ALLOW_FILE_STORE=true python -I -W ignore qlib_crypto_workflow.py <qlib_crypto> <out>`；运行 2 追加第三个参数，即 F.2 中 `model_kwargs` 的 JSON。

```python
"""Qlib's stock Alpha158 + LightGBM workflow, run unchanged on the SigForge universe v2 (20 Binance spot pairs, 1d).

Only data, segments and crypto exchange settings differ from
examples/benchmarks/LightGBM/workflow_config_lightgbm_Alpha158.yaml.
"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

import qlib
from qlib.contrib.evaluate import risk_analysis
from qlib.utils import init_instance_by_config
from qlib.workflow import R
from qlib.workflow.record_temp import PortAnaRecord, SigAnaRecord, SignalRecord

PROVIDER = Path(sys.argv[1])
WORK = Path(sys.argv[2])
WORK.mkdir(parents=True, exist_ok=True)
MODEL_OVERRIDE = json.loads(sys.argv[3]) if len(sys.argv) > 3 else None

MARKET, BENCH = "all", "BTCUSDT"
handler = {
    "start_time": "2021-01-01", "end_time": "2026-10-31",
    "fit_start_time": "2021-01-01", "fit_end_time": "2023-12-31",
    "instruments": MARKET,
}
task = {
    "model": {"class": "LGBModel", "module_path": "qlib.contrib.model.gbdt", "kwargs": {
        "loss": "mse", "colsample_bytree": 0.8879, "learning_rate": 0.2, "subsample": 0.8789,
        "lambda_l1": 205.6999, "lambda_l2": 580.9768, "max_depth": 8, "num_leaves": 210, "num_threads": 4}},
    "dataset": {"class": "DatasetH", "module_path": "qlib.data.dataset", "kwargs": {
        "handler": {"class": "Alpha158", "module_path": "qlib.contrib.data.handler", "kwargs": handler},
        "segments": {"train": ("2021-01-01", "2023-12-31"), "valid": ("2024-01-01", "2024-12-31"),
                     "test": ("2025-01-01", "2026-10-31")}}},
}
port = {
    "strategy": {"class": "TopkDropoutStrategy", "module_path": "qlib.contrib.strategy",
                 "kwargs": {"signal": "<PRED>", "topk": 5, "n_drop": 1}},
    "backtest": {"start_time": "2025-01-01", "end_time": "2026-10-29", "account": 1_000_000, "benchmark": BENCH,
                 "exchange_kwargs": {"freq": "day", "limit_threshold": None, "deal_price": "close",
                                     "open_cost": 0.001, "close_cost": 0.001, "min_cost": 0, "trade_unit": None}},
}


def main() -> None:
    if MODEL_OVERRIDE is not None:
        task["model"]["kwargs"] = MODEL_OVERRIDE
    t0 = time.perf_counter()
    qlib.init(provider_uri=str(PROVIDER), region="us", exp_manager={
        "class": "MLflowExpManager", "module_path": "qlib.workflow.expm",
        "kwargs": {"uri": (WORK / "mlruns").as_uri(), "default_exp_name": "crypto"}})
    model = init_instance_by_config(task["model"])
    dataset = init_instance_by_config(task["dataset"])
    t_data = time.perf_counter() - t0
    out: dict = {"timing_s": {"init_and_features": round(t_data, 1)}}
    with R.start(experiment_name="sigforge_universe_v2_alpha158"):
        t1 = time.perf_counter()
        model.fit(dataset)
        out["timing_s"]["fit"] = round(time.perf_counter() - t1, 1)
        rec = R.get_recorder()
        SignalRecord(model, dataset, rec).generate()
        SigAnaRecord(rec, ana_long_short=True, ann_scaler=365).generate()
        PortAnaRecord(rec, port, "day").generate()
        ic = rec.load_object("sig_analysis/ic.pkl")
        ric = rec.load_object("sig_analysis/ric.pkl")
        report = rec.load_object("portfolio_analysis/report_normal_1day.pkl")
        qlib_risk = rec.load_object("portfolio_analysis/port_analysis_1day.pkl")
        pred = rec.load_object("pred.pkl")
        out["pred_unique"] = int(pred.iloc[:, 0].nunique())
        out["model_kwargs"] = task["model"]["kwargs"]
        out["recorder_id"] = rec.id
        out["artifacts"] = sorted(rec.list_artifacts())
    n = int(ic.notna().sum())
    out["signal"] = {
        "test_days": n, "instruments_per_day_median": int(pred.groupby(level="datetime").size().median()),
        "IC_mean": float(ic.mean()), "ICIR": float(ic.mean() / ic.std()), "IC_t": float(ic.mean() / ic.std() * np.sqrt(n)),
        "RankIC_mean": float(ric.mean()), "RankICIR": float(ric.mean() / ric.std()),
        "RankIC_t": float(ric.mean() / ric.std() * np.sqrt(int(ric.notna().sum()))),
    }
    out["qlib_port_analysis_N238"] = {f"{a}|{b}": float(v) for (a, b), v in qlib_risk["risk"].items()}
    excess_net = report["return"] - report["bench"] - report["cost"]
    strat_net = report["return"] - report["cost"]
    out["recomputed_N365"] = {
        "excess_net": {k: float(v) for k, v in risk_analysis(excess_net, N=365)["risk"].items()},
        "strategy_net_abs": {k: float(v) for k, v in risk_analysis(strat_net, N=365)["risk"].items()},
        "benchmark_btc": {k: float(v) for k, v in risk_analysis(report["bench"], N=365)["risk"].items()},
        "mean_daily_turnover": float(report["turnover"].mean()),
        "total_cost_frac": float(report["cost"].sum()),
        "days": int(len(report)),
    }
    out["timing_s"]["total"] = round(time.perf_counter() - t0, 1)
    (WORK / "result.json").write_text(json.dumps(out, indent=2), encoding="utf-8")
    print(json.dumps(out, indent=2))


if __name__ == "__main__":
    main()
```

### C.4 Freqtrade 探针策略与配置（03 §3）

```python
"""Three probes for Freqtrade's lookahead / recursive analysis: one clean, two leaky."""
from pandas import DataFrame
from freqtrade.strategy import IStrategy, IntParameter
import talib.abstract as ta


class _Base(IStrategy):
    INTERFACE_VERSION = 3
    timeframe = "1h"
    minimal_roi = {"0": 100}
    stoploss = -0.10
    startup_candle_count = 60
    process_only_new_candles = True

    def populate_exit_trend(self, df: DataFrame, metadata: dict) -> DataFrame:
        df.loc[df["exit_sig"], "exit_long"] = 1
        return df


class CleanEMA(_Base):
    fast = IntParameter(5, 30, default=12, space="buy")
    slow = IntParameter(20, 80, default=26, space="buy")

    def populate_indicators(self, df: DataFrame, metadata: dict) -> DataFrame:
        for p in range(5, 81):
            df[f"ema_{p}"] = ta.EMA(df, timeperiod=p)
        return df

    def populate_entry_trend(self, df: DataFrame, metadata: dict) -> DataFrame:
        f, s = df[f"ema_{self.fast.value}"], df[f"ema_{self.slow.value}"]
        df.loc[(f > s) & (f.shift(1) <= s.shift(1)), "enter_long"] = 1
        df["exit_sig"] = (f < s) & (f.shift(1) >= s.shift(1))
        return df


class LeakyShift(_Base):
    def populate_indicators(self, df: DataFrame, metadata: dict) -> DataFrame:
        df["next_ret"] = df["close"].shift(-1) / df["close"] - 1  # future bar
        return df

    def populate_entry_trend(self, df: DataFrame, metadata: dict) -> DataFrame:
        df.loc[df["next_ret"] > 0.003, "enter_long"] = 1
        df["exit_sig"] = df["next_ret"] < -0.003
        return df


class LeakyGlobalNorm(_Base):
    def populate_indicators(self, df: DataFrame, metadata: dict) -> DataFrame:
        df["z"] = (df["close"] - df["close"].mean()) / df["close"].std()  # full-sample stats
        return df

    def populate_entry_trend(self, df: DataFrame, metadata: dict) -> DataFrame:
        df.loc[(df["z"] < -1.0) & (df["z"].shift(1) >= -1.0), "enter_long"] = 1
        df["exit_sig"] = df["z"] > 0.0
        return df


class CleanEMA_Opt(CleanEMA):
    fast = IntParameter(5, 30, default=21, space="buy")
    slow = IntParameter(20, 80, default=51, space="buy")
```

```json
{
  "max_open_trades": 3,
  "stake_currency": "USDT",
  "stake_amount": "unlimited",
  "tradable_balance_ratio": 0.99,
  "dry_run": true,
  "dry_run_wallet": 10000,
  "trading_mode": "spot",
  "timeframe": "1h",
  "fee": 0.001,
  "entry_pricing": {"price_side": "same", "use_order_book": true, "order_book_top": 1},
  "exit_pricing": {"price_side": "same", "use_order_book": true, "order_book_top": 1},
  "exchange": {"name": "binance", "key": "", "secret": "",
    "pair_whitelist": ["BTC/USDT", "ETH/USDT", "SOL/USDT", "XRP/USDT", "BNB/USDT", "DOGE/USDT"]},
  "pairlists": [{"method": "StaticPairList"}],
  "bot_name": "sigforge-benchmark",
  "initial_state": "stopped",
  "internals": {"process_throttle_secs": 5}
}
```

命令（均在独立 userdir 下运行）：

```text
freqtrade download-data -c config.json --timeframes 1h --timerange 20240901-20261101
freqtrade backtesting -c config.json -s <Strategy> --timerange 20250101-20261101 --export none
freqtrade lookahead-analysis -c config.json -s <Strategy> --timerange 20250601-20261101 --minimum-trade-amount 10 --targeted-trade-amount 20
freqtrade recursive-analysis -c config.json -s CleanEMA --timerange 20250601-20261101 --startup-candle 60 120 300
freqtrade hyperopt -c config.json -s CleanEMA --hyperopt-loss SharpeHyperOptLoss --spaces buy --epochs 60 -j 2 --random-state 7 --timerange 20250101-20260101 --disable-param-export
```

### C.5 VeighNa（03 §4）

运行：`POLARS_SKIP_CPU_CHECK=1 python -I -W ignore vnpy_bench.py <data> <out>`；工作目录下预先建好 `.vntrader`，避免写入用户主目录。第一次运行同时跑了 CTA 与 alpha，alpha 的 IC 统计因为没有剔除 NaN 而显示为 NaN（见 03 §4），这次的输出另存为 `result_cta.json`；之后修正统计并以 `--alpha-only` 重跑 alpha 部分，输出为 `result.json`。下面是修正后的脚本。

```python
"""VeighNa 4.x hands-on: CTA bar backtest (DoubleMa) and vnpy.alpha Alpha158+LGB on the SigForge universe v2."""

from __future__ import annotations

import csv
import json
import sys
import time
from datetime import datetime
from functools import partial
from pathlib import Path

import numpy as np
import polars as pl

from vnpy.trader.constant import Exchange, Interval
from vnpy.trader.object import BarData

DATA = Path(sys.argv[1])
WORK = Path(sys.argv[2])
RES_EXTRA = None
WORK.mkdir(parents=True, exist_ok=True)
out: dict = {}


def cta() -> None:
    from vnpy_ctastrategy.backtesting import BacktestingEngine
    from vnpy_ctastrategy.strategies.double_ma_strategy import DoubleMaStrategy

    bars = []
    with (DATA / "binance" / "BTCUSDT-1m-2026-10.csv").open(encoding="utf-8") as fh:
        for r in csv.reader(fh):
            ts = int(r[0]) / (1e6 if int(r[0]) > 1e15 else 1e3)
            bars.append(BarData(symbol="BTCUSDT", exchange=Exchange.GLOBAL, datetime=datetime.utcfromtimestamp(ts),
                                interval=Interval.MINUTE, open_price=float(r[1]), high_price=float(r[2]),
                                low_price=float(r[3]), close_price=float(r[4]), volume=float(r[5]),
                                turnover=float(r[7]), gateway_name="BENCH"))
    res = {}
    for annual_days in (240, 365):
        engine = BacktestingEngine()
        engine.output = lambda msg: None
        engine.set_parameters(vt_symbol="BTCUSDT.GLOBAL", interval=Interval.MINUTE, start=bars[0].datetime,
                              end=bars[-1].datetime, rate=0.001, slippage=0.0, size=1, pricetick=0.01,
                              capital=1_000_000, annual_days=annual_days)
        engine.add_strategy(DoubleMaStrategy, {"fast_window": 10, "slow_window": 20})
        engine.history_data = bars  # bypass the database loader
        engine.load_bar = lambda *a, **k: []  # warm-up from the first bars instead of the database
        t0 = time.perf_counter()
        engine.run_backtesting()
        engine.calculate_result()
        stats = engine.calculate_statistics(output=False)
        wall = time.perf_counter() - t0
        keep = ("total_trade_count", "total_net_pnl", "total_commission", "sharpe_ratio", "annual_return",
                "max_ddpercent", "total_days")
        res[f"annual_days_{annual_days}"] = {k: float(stats[k]) for k in keep if k in stats} | {"wall_s": round(wall, 2)}
    out["cta_doublema_btc_1m_oct"] = res
    print(json.dumps(res, indent=2))


def alpha() -> None:
    from vnpy.alpha import AlphaLab, Segment
    from vnpy.alpha.dataset import process_cs_norm, process_drop_na
    from vnpy.alpha.dataset.datasets.alpha_158 import Alpha158
    from vnpy.alpha.model.models.lgb_model import LgbModel

    lab = AlphaLab(str(WORK / "lab"))
    symbols = []
    for f in sorted((DATA / "crypto_1d_csv").glob("*.csv")):
        rows = list(csv.DictReader(f.open(encoding="utf-8")))
        sym = f.stem
        symbols.append(f"{sym}.GLOBAL")
        lab.save_bar_data([BarData(symbol=sym, exchange=Exchange.GLOBAL, datetime=datetime.strptime(r["date"], "%Y-%m-%d"),
                                   interval=Interval.DAILY, open_price=float(r["open"]), high_price=float(r["high"]),
                                   low_price=float(r["low"]), close_price=float(r["close"]), volume=float(r["volume"]),
                                   turnover=float(r["amount"]), gateway_name="BENCH") for r in rows])
    t0 = time.perf_counter()
    df = lab.load_bar_df(symbols, Interval.DAILY, "2021-01-01", "2026-10-31", 100)
    ds = Alpha158(df, train_period=("2021-01-01", "2023-12-31"), valid_period=("2024-01-01", "2024-12-31"),
                  test_period=("2025-01-01", "2026-10-31"))
    ds.add_processor("learn", partial(process_drop_na, names=["label"]))
    ds.add_processor("learn", partial(process_cs_norm, names=["label"], method="zscore"))
    filters = {s: [(datetime(2021, 1, 1), datetime(2026, 10, 31))] for s in symbols}
    ds.prepare_data(filters, max_workers=2)
    ds.process_data()
    t_feat = time.perf_counter() - t0
    model = LgbModel(seed=42, log_evaluation_period=0)
    t1 = time.perf_counter()
    model.fit(ds)
    t_fit = time.perf_counter() - t1
    pre = model.predict(ds, Segment.TEST)
    test = ds.fetch_infer(Segment.TEST).with_columns(pl.Series(pre).alias("signal"))
    daily = (test.drop_nulls(["label", "signal"]).group_by("datetime")
             .agg(pl.corr("signal", "label").alias("ic"),
                  pl.corr("signal", "label", method="spearman").alias("ric"),
                  pl.len().alias("n")).sort("datetime"))
    ic_all, ric_all = daily["ic"].to_numpy(), daily["ric"].to_numpy()
    ic, ric = ic_all[np.isfinite(ic_all)], ric_all[np.isfinite(ric_all)]
    out["alpha_days_with_constant_signal"] = int((~np.isfinite(ic_all)).sum())
    out["alpha158_lgb_universe_v2_1d"] = {
        "feature_columns": len([c for c in test.columns if c not in ("datetime", "vt_symbol", "label", "signal")]),
        "label_expr": "ts_delay(close, -3) / ts_delay(close, -1) - 1",
        "test_days": int(len(ic)), "pred_unique": int(len(np.unique(pre))),
        "IC_mean": float(ic.mean()), "ICIR": float(ic.mean() / ic.std(ddof=1)),
        "IC_t_naive": float(ic.mean() / ic.std(ddof=1) * np.sqrt(len(ic))),
        "RankIC_mean": float(ric.mean()), "RankICIR": float(ric.mean() / ric.std(ddof=1)),
        "RankIC_t_naive": float(ric.mean() / ric.std(ddof=1) * np.sqrt(len(ric))),
        "note": "label spans 2 days sampled daily -> overlapping; naive t overstates significance",
        "timing_s": {"features": round(t_feat, 1), "fit": round(t_fit, 1)},
        "best_iteration": int(getattr(model.model, "best_iteration", -1)),
    }
    print(json.dumps(out["alpha158_lgb_universe_v2_1d"], indent=2))


if __name__ == "__main__":
    if "--alpha-only" not in sys.argv:
        cta()
    alpha()
    (WORK / "result.json").write_text(json.dumps(out, indent=2), encoding="utf-8")
```

## D. 来源（访问日期 2026-11-03）

官方：

- QuantConnect 定价：https://www.quantconnect.com/pricing.md
- QuantConnect 组织档位：https://www.quantconnect.com/docs/v2/our-platform/organizations/tier-features
- NautilusTrader：https://github.com/nautechsystems/nautilus_trader（文档 `docs/concepts/backtesting`）
- Qlib：https://github.com/microsoft/qlib
- RD-Agent：https://github.com/microsoft/RD-Agent；R&D-Agent-Quant 论文：https://arxiv.org/abs/2505.15155
- Freqtrade：https://github.com/freqtrade/freqtrade
- Hummingbot：https://github.com/hummingbot/hummingbot
- VeighNa：https://github.com/vnpy/vnpy、https://github.com/vnpy/vnpy_ctastrategy
- RQAlpha：https://github.com/ricequant/rqalpha；米筐文档：https://www.ricequant.com/doc/；RQSDK：https://pypi.org/project/rqsdk/
- RQAlpha 数据包：`http://bundle.assets.ricequant.com/bundles_v4/rqbundle_202611.tar.bz2`（HTTP HEAD，`Content-Length: 1051112124`）
- BigQuant：https://bigquant.com/
- WorldQuant BRAIN：https://www.worldquant.com/brain/
- Numerai Crypto：https://docs.numer.ai/numerai-crypto/crypto-overview；numerai-tools：https://github.com/numerai/numerai-tools
- hftbacktest：https://github.com/nkaz001/hftbacktest
- Jesse：https://github.com/jesse-ai/jesse
- Binance Vision：https://data.binance.vision/；Binance REST `/api/v3/klines`

社区 / 第三方（【二手】，只用于描述 WorldQuant BRAIN 的设置与阈值，未经官方核实）：

- https://github.com/QuantML-Research/wq-alpha-research
- https://www.quantt.co.uk/resources/worldquant-brain
- https://arxiv.org/pdf/2608.11250（AgonAlpha 预印本）

## E. 实验环境与数据校验和

主机：Windows 11 Home ARM64，x64 Python 在仿真下运行；实验期间空闲内存约 1.1 GB / 15.6 GB，C 盘余量约 11–14 GB。SigForge 行情采集器（`run_market_streams.py --daemon`）保持运行，未被触碰。

| venv | Python | 关键包 |
|---|---|---|
| nautilus | 3.13.13（x64） | nautilus_trader 1.231.0, pandas 2.3.3, numpy 2.5.4 |
| qlib | 3.11.9（x64） | pyqlib 0.9.7, mlflow 3.17.2, lightgbm 4.7.0, pandas 3.1.0, numpy 2.4.6 |
| freqtrade | 3.13.13（x64） | freqtrade 2026.10, ccxt 4.5.91, optuna 5.0.0, TA-Lib 0.8.3, pandas 3.1.0, numpy 2.5.4 |
| vnpy | 3.13.13（x64） | TA-Lib 0.8.3, vnpy 4.5.0, vnpy_ctastrategy 1.4.1, polars 2.1.0, lightgbm 4.7.0, pandas 3.1.0, numpy 2.5.4 |

Nautilus 的 venv 中 pandas 由 3.1.0 降到 2.3.3（见 03 §1）。

Binance Vision 归档（均已与官方 `.CHECKSUM` 比对通过）：

| 文件 | sha256 |
|---|---|
| `BTCUSDT-1h-2026-10.zip` | `da174c1563c8436f1700be3587800376f6edadfa12e28a142ac8a5dc53f2d1a3` |
| `BTCUSDT-1m-2026-10.zip` | `17168f260306752e39177a6c038bb8952f52bf08ff20e36d8da6068732621f1c` |
| `BTCUSDT-1m-2026-11-01.zip` | `166e586106dda5083a32dbcf68108a80465bea04a60ba05ca3327fab7768a208` |
| `BTCUSDT-aggTrades-2026-11-01.zip` | `e92db8ba1e07e8f4c3323983934a227efe7dd0bed6a1f7725150c881dda69095` |
| `ETHUSDT-1m-2026-10.zip` | `bcbfb8f896ba57167f297e6529ce5bb73761500e3affcd47b9045bb0d5d6c833` |

日线 CSV（20 个文件按文件名排序后拼接）sha256：`44c9932d185e01f28046b1571f47d557d295fbc9e2de427cba1022e4c81c28bc`。每个标的的行数与首根 K 线见 F.3。

## F. 原始输出

### F.1 NautilusTrader（`nautilus_exec_sensitivity.json`）

```json
[
  {
    "scenario": "A_bars_ideal_oct",
    "events": 44640,
    "wall_s": 9.43,
    "events_per_s": 4733,
    "orders_filled": 4036,
    "positions": 2018,
    "pnl_stats": {
      "PnL (total)": -226.7275969,
      "PnL% (total)": -0.02267275968999602,
      "Max Winner": 90.1565,
      "Avg Winner": 8.057131631921083,
      "Min Winner": 0.0005,
      "Min Loser": -0.017,
      "Avg Loser": -3.4337763865481197,
      "Max Loser": -26.9105,
      "Expectancy": -0.11240832766485484,
      "Win Rate": 0.28889990089197226
    },
    "account_rows": 8090,
    "usdt_total_end": 10.0,
    "commissions_sum": 0.0
  },
  {
    "scenario": "B_bars_fees_oct",
    "events": 44640,
    "wall_s": 9.29,
    "events_per_s": 4808,
    "orders_filled": 4036,
    "positions": 2018,
    "pnl_stats": {
      "PnL (total)": -16836.83215516,
      "PnL% (total)": -1.6836832155160024,
      "Max Winner": 82.0131545,
      "Avg Winner": 13.054262098159514,
      "Min Winner": 0.001784,
      "Min Loser": -0.0106335,
      "Avg Loser": -10.223545486339624,
      "Max Loser": -35.5202925,
      "Expectancy": -8.343326142299308,
      "Win Rate": 0.08077304261645193
    },
    "account_rows": 8090,
    "usdt_total_end": 10.0,
    "commissions_sum": 16610.104558259998
  },
  {
    "scenario": "C_bars_fees_1tick_slip_oct",
    "events": 44640,
    "wall_s": 9.28,
    "events_per_s": 4809,
    "orders_filled": 4036,
    "positions": 2018,
    "pnl_stats": {
      "PnL (total)": -16838.85015512,
      "PnL% (total)": -1.6838850155120015,
      "Max Winner": 82.0121545,
      "Avg Winner": 13.053262098159507,
      "Min Winner": 0.000784,
      "Min Loser": -0.0116335,
      "Avg Loser": -10.224545486318057,
      "Max Loser": -35.5212925,
      "Expectancy": -8.344326142279483,
      "Win Rate": 0.08077304261645193
    },
    "account_rows": 8090,
    "usdt_total_end": 10.0,
    "commissions_sum": 16610.104558220002
  },
  {
    "scenario": "D_trades_fees_50ms_1101",
    "events": 408526,
    "wall_s": 3.83,
    "events_per_s": 106725,
    "orders_filled": 125,
    "positions": 63,
    "pnl_stats": {
      "PnL (total)": -4401.54648713,
      "PnL% (total)": -0.4401546487129992,
      "Max Winner": 1.47728072,
      "Avg Winner": 1.47728072,
      "Min Winner": 1.47728072,
      "Min Loser": -1.00469219,
      "Avg Loser": -8.366130705737703,
      "Max Loser": -12.87195148,
      "Expectancy": -8.207366005322578,
      "Win Rate": 0.016129032258064516
    },
    "account_rows": 494,
    "usdt_total_end": 10.05,
    "commissions_sum": 487.03460602999996
  },
  {
    "scenario": "E_bars_fees_1101",
    "events": 1440,
    "wall_s": 0.25,
    "events_per_s": 5759,
    "orders_filled": 126,
    "positions": 63,
    "pnl_stats": {
      "PnL (total)": -487.705309,
      "PnL% (total)": -0.04877053089999827,
      "Max Winner": 21.0929995,
      "Avg Winner": 11.285631,
      "Min Winner": 1.4782625,
      "Min Loser": -1.0042,
      "Avg Loser": -8.36518968852459,
      "Max Loser": -12.870473,
      "Expectancy": -7.741354111111111,
      "Win Rate": 0.031746031746031744
    },
    "account_rows": 254,
    "usdt_total_end": 10.0,
    "commissions_sum": 490.95230899999996
  }
]
```

期末持仓核查输出：

```text
trades 50 fills 125 positions 63 sum realized_pnl -512.75
OPEN positions at end: [('ross-000', '2', 0.05, 77776.019876)]
unrealized: {USDT: Money(28.89900620, USDT)}
balances: {USDT: Money(995598.45351287, USDT), BTC: Money(10.05000000, BTC)}
```

### F.2 Qlib

运行 1（官方参数）：

```json
{
  "timing_s": {
    "init_and_features": 14.0,
    "fit": 0.4,
    "total": 34.1
  },
  "recorder_id": "251fb5bf2c25409691f807ab9654e948",
  "artifacts": [
    "label.pkl",
    "portfolio_analysis",
    "pred.pkl",
    "sig_analysis"
  ],
  "signal": {
    "test_days": 667,
    "instruments_per_day_median": 20,
    "IC_mean": 7.675469581996605e-19,
    "ICIR": 0.010748902315795382,
    "IC_t": 0.27760483958918847,
    "RankIC_mean": NaN,
    "RankICIR": NaN,
    "RankIC_t": NaN
  },
  "qlib_port_analysis_N238": {
    "excess_return_without_cost|mean": -0.0016076430582791464,
    "excess_return_without_cost|std": 0.02318289518798736,
    "excess_return_without_cost|annualized_return": -0.3826190478704369,
    "excess_return_without_cost|information_ratio": -1.0698193194615075,
    "excess_return_without_cost|max_drawdown": -1.2743653958305514,
    "excess_return_with_cost|mean": -0.0016090673461352184,
    "excess_return_with_cost|std": 0.02318438198769739,
    "excess_return_with_cost|annualized_return": -0.382958028380182,
    "excess_return_with_cost|information_ratio": -1.0706984559344876,
    "excess_return_with_cost|max_drawdown": -1.2743653958305514
  },
  "recomputed_N365": {
    "excess_net": {
      "mean": -0.0016090673461352184,
      "std": 0.02318438198769739,
      "annualized_return": -0.5873095813393547,
      "information_ratio": -1.3259438401359456,
      "max_drawdown": -1.2743653958305514
    },
    "strategy_net_abs": {
      "mean": -0.0016289752081279133,
      "std": 0.03560040068262617,
      "annualized_return": -0.5945759509666884,
      "information_ratio": -0.8741903758534688,
      "max_drawdown": -1.4533847271768403
    },
    "benchmark_btc": {
      "mean": -1.9907861992694448e-05,
      "std": 0.022514511185896927,
      "annualized_return": -0.007266369627333473,
      "information_ratio": -0.01689306803921072,
      "max_drawdown": -0.673468828201294
    },
    "mean_daily_turnover": 0.001424287856071964,
    "total_cost_frac": 0.00095,
    "days": 667
  }
}
```

运行 2（小样本参数）：

```json
{
  "timing_s": {
    "init_and_features": 16.7,
    "fit": 0.7,
    "total": 38.1
  },
  "pred_unique": 13369,
  "model_kwargs": {
    "loss": "mse",
    "learning_rate": 0.05,
    "num_leaves": 15,
    "min_data_in_leaf": 100,
    "lambda_l1": 1.0,
    "lambda_l2": 1.0,
    "colsample_bytree": 0.8,
    "subsample": 0.8,
    "subsample_freq": 1,
    "num_threads": 4,
    "early_stopping_rounds": 50,
    "num_boost_round": 1000
  },
  "recorder_id": "7f98ac942eb34be98a481d2c47dc3ef7",
  "artifacts": [
    "label.pkl",
    "portfolio_analysis",
    "pred.pkl",
    "sig_analysis"
  ],
  "signal": {
    "test_days": 667,
    "instruments_per_day_median": 20,
    "IC_mean": 0.02250978471227597,
    "ICIR": 0.07910259685244433,
    "IC_t": 2.0429308095992442,
    "RankIC_mean": 0.0213860050619729,
    "RankICIR": 0.08285708374934038,
    "RankIC_t": 2.1398954765142038
  },
  "qlib_port_analysis_N238": {
    "excess_return_without_cost|mean": -0.0004197394787499077,
    "excess_return_without_cost|std": 0.021352461392845662,
    "excess_return_without_cost|annualized_return": -0.09989799594247803,
    "excess_return_without_cost|information_ratio": -0.30326364606850326,
    "excess_return_without_cost|max_drawdown": -0.5569671472414697,
    "excess_return_with_cost|mean": -0.0008131290157850533,
    "excess_return_with_cost|std": 0.021340948678789672,
    "excess_return_with_cost|annualized_return": -0.1935247057568427,
    "excess_return_with_cost|information_ratio": -0.5878062721532059,
    "excess_return_with_cost|max_drawdown": -0.7667208451036617
  },
  "recomputed_N365": {
    "excess_net": {
      "mean": -0.0008131290157850533,
      "std": 0.021340948678789672,
      "annualized_return": -0.29679209076154445,
      "information_ratio": -0.7279342763921061,
      "max_drawdown": -0.7667208451036617
    },
    "strategy_net_abs": {
      "mean": -0.0008330368777777475,
      "std": 0.03555083684051997,
      "annualized_return": -0.30405846038887785,
      "information_ratio": -0.44767292749657756,
      "max_drawdown": -1.1234050542239795
    },
    "benchmark_btc": {
      "mean": -1.9907861992694448e-05,
      "std": 0.022514511185896927,
      "annualized_return": -0.007266369627333473,
      "information_ratio": -0.01689306803921072,
      "max_drawdown": -0.673468828201294
    },
    "mean_daily_turnover": 0.3933895370351445,
    "total_cost_frac": 0.26239082120244195,
    "days": 667
  }
}
```

运行 1 的预测值检查：`rows 13380 unique preds 1 std 0.0`，`per-day unique (median) 1.0`。

### F.3 日线抓取（标的、行数、首根 K 线开盘时间 ms）

```text
BTC 2130 1609459200000   ETH 2130   BNB 2130   SOL 2130   XRP 2130   ADA 2130   DOGE 2130   AVAX 2130
LINK 2130   DOT 2130   POL 779 1726185600000   UNI 2130   ATOM 2130   LTC 2130   BCH 2130   NEAR 2130
APT 1474 1666137600000   ARB 1319 1679529600000   OP 1614 1654041600000   SUI 1278 1683072000000
```

### F.4 VeighNa

CTA（`result_cta.json`）：

```json
{
  "cta_doublema_btc_1m_oct": {
    "annual_days_240": {
      "total_trade_count": 4945.0,
      "total_net_pnl": -414674.1969200019,
      "total_commission": 406763.13692,
      "sharpe_ratio": -60.56974172795632,
      "annual_return": -321.038087938066,
      "max_ddpercent": -40.674561374406615,
      "total_days": 31.0,
      "wall_s": 0.76
    },
    "annual_days_365": {
      "total_trade_count": 4945.0,
      "total_net_pnl": -414674.1969200019,
      "total_commission": 406763.13692,
      "sharpe_ratio": -74.69586023618925,
      "annual_return": -488.24542540580865,
      "max_ddpercent": -40.674561374406615,
      "total_days": 31.0,
      "wall_s": 0.65
    }
  },
  "alpha158_lgb_universe_v2_1d": {
    "feature_columns": 158,
    "label_expr": "ts_delay(close, -3) / ts_delay(close, -1) - 1",
    "test_days": 669,
    "pred_unique": 403,
    "IC_mean": NaN,
    "ICIR": NaN,
    "IC_t_naive": NaN,
    "RankIC_mean": NaN,
    "RankICIR": NaN,
    "RankIC_t_naive": NaN,
    "note": "label spans 2 days sampled daily -> overlapping; naive t overstates significance",
    "timing_s": {
      "features": 5.2,
      "fit": 0.5
    },
    "best_iteration": 3
  }
}
```

alpha（`--alpha-only` 重跑后的 `result.json`）：

```json
{
  "alpha_days_with_constant_signal": 3,
  "alpha158_lgb_universe_v2_1d": {
    "feature_columns": 158,
    "label_expr": "ts_delay(close, -3) / ts_delay(close, -1) - 1",
    "test_days": 666,
    "pred_unique": 403,
    "IC_mean": 0.035213476014154615,
    "ICIR": 0.13402586140533823,
    "IC_t_naive": 3.458802162012883,
    "RankIC_mean": 0.052907367276694005,
    "RankICIR": 0.2097614002217155,
    "RankIC_t_naive": 5.413307379532512,
    "note": "label spans 2 days sampled daily -> overlapping; naive t overstates significance",
    "timing_s": {
      "features": 4.6,
      "fit": 0.4
    },
    "best_iteration": 3
  }
}
```
