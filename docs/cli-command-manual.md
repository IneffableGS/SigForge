# SigForge CLI 命令使用手册

> 基于源码分析生成（截止仓库当前 HEAD 工作区）  
> 入口：`pyproject.toml` → `sf = sigforge.cli:main`、`sf = sigforge.cli.sf:main`  
> 主解析器：`src/sigforge/cli/main.py`  
> 分析依据：`argparse` 注册 + `dispatch*` 路由 + handler 调用链（非 README 臆测）

---

## 0. 入口与全局约定

### 0.1 可执行入口

| 入口 | 模块 | 说明 |
|------|------|------|
| `sf` | `sigforge.cli:main` → `cli/main.py` | 完整 argparse CLI |
| `sf` | `sigforge.cli.sf:main` | 运维短命令 + 透传至 `sf` |

### 0.2 启动流程（所有 `sf` 命令共用）

```
用户输入
  ↓
sf / sf
  ↓
bootstrap_env()          # core.config.bootstrap
  ↓
ensure_utf8_stdio()      # cli.helpers
  ↓
argparse 解析
  ↓
command == "admin" ? → admin.dispatch_admin
  : 依次调用各模块 dispatch / dispatch_legacy，首个非 None 返回
  ↓
handler（同步或 asyncio.run）
  ↓
application 服务 / layer* / infrastructure
```

### 0.3 全局依赖

| 类型 | 路径 / 名称 |
|------|-------------|
| 配置 | `config/sigforge.yaml` 及同目录相关 yaml |
| SQLite | `data/sigforge.db`、`data/sigforge_signals.db`、`data/sigforge_forecasts.db`、`data/sigforge_evaluation.db`、`data/sigforge_market_cache.db`、`data/sigforge_events.db`；SignalBridge 常为 `data/sigforge_signals.db`（配置 `execution.signal_bridge`） |
| 行情 | ccxt / Hub → 交易所 API（分析数据注释为 mainnet Option A） |
| 通知 | 飞书 webhook / App（`FeishuNotifier`） |
| 外部进程 | Freqtrade、uvicorn、PowerShell 运维脚本 |

### 0.4 命令统计（已注册）

| 类别 | 数量 | 说明 |
|------|------|------|
| 顶层主命令（非 admin、非 legacy） | 28 | analyze…agent + factor/scan/… 父命令算入 |
| `factor` 子命令 | 11 | |
| `universe` 子命令 | 3 | |
| `workflow` 子命令 | 3 + `compare analyze` | |
| `paper` 子命令 | 3 | |
| `tools` / `agent` 子命令 | 1 + 1 | |
| `admin` 子命令 | 26 | |
| 顶层 legacy 别名 | 25 | `forecast-retrain` 因主命令已存在被 skip |
| `sf` ops 短命令 | 8 | status/serve/start/stop/ingest/daily/cron-on/cron-off |

**无 `argparse.SUPPRESS` 隐藏 parser。** “隐藏/半废弃”主要指：legacy 顶层别名在 `--help` 可见，但部分未在 `dispatch_legacy` 中接线。

---

# 命令详解

---

## A. 分析与告警（`cli/analysis.py`）

### A1. `analyze`

**完整调用：**
```bash
sf analyze [SYMBOL] [--pick] [--paper] [--json] [--brief] [--show-tools] [--push] [-t TIMEFRAME] [--profile NAME]
sf analyze [SYMBOL] ...
```

**功能描述：**
- 问题：对单币跑 L1→L4 分析仪表盘，**不执行下单**
- 场景：盘前研判、推送飞书报告、调试 profile / tool_trace
- 业务能力：AnalyzeService 全链路认知决策输出

**参数说明：**

| 参数 | 类型 | 必填 | 默认值 | 说明 |
|------|------|------|--------|------|
| `symbol` | str | 否 | `None`（交互选币） | 交易对 |
| `--pick` | flag | 否 | False | 强制交互选币 |
| `--paper` | flag | 否 | False | **已注册但 handler 未使用**（路径固定 paper 分析栈） |
| `--json` | flag | 否 | False | JSON 输出 |
| `--brief` | flag | 否 | False | 仅一行结论 |
| `--show-tools` | flag | 否 | False | 打印 JSON seat `tool_trace_summary` |
| `--push` | flag | 否 | False | 推送 Markdown 到飞书 |
| `--timeframe` / `-t` | str | 否 | `None` | 1m/5m/15m/1h/4h/1d |
| `--profile` | str | 否 | `None` | analysis profile |

**执行流程：**
```
CLI analyze
  ↓
cmd_analyze → _resolve_analyze_symbol (± symbol_picker)
  ↓
AnalyzeService.analyze
  ↓
ReportRenderer / print_analyze_* / FeishuNotifier
```

**代码位置：**
- 定义/Handler：`src/sigforge/cli/analysis.py`
- 选币：`src/sigforge/cli/symbol_picker.py`
- 核心：`src/sigforge/application/factory.py`（AnalyzeService）
- 报告：`src/sigforge/layer4_decision/reports/`

**依赖：** Hub/交易所 OHLCV；L2–L4；可选 LLM；可选飞书；`config/`

**示例：**
```bash
sf analyze BTC/USDT -t 1h --profile live_credible
sf analyze --pick --brief
```

---

### A2. `watch`

**完整调用：**
```bash
sf watch [--symbols S1,S2] [--pick] [-t TF] [--push|--no-push] [--once] [--quiet] [--trace] [--volume-ping-filter] [--force] [--profile NAME]
```

**功能描述：**
- 问题：长期轮询 watchlist，触发开仓提醒
- 场景：守护进程 / 单轮扫描；与 `serve` 后台 watch 互补
- 业务能力：AlertEngine + WatchService

**参数说明：**

| 参数 | 类型 | 必填 | 默认值 | 说明 |
|------|------|------|--------|------|
| `--symbols` | str | 否 | `""` | 逗号分隔；空则交互选 |
| `--pick` | flag | 否 | False | 强制交互选币 |
| `--timeframe` / `-t` | str | 否 | `None` | 默认 settings.default_timeframe |
| `--push` / `--no-push` | bool\|None | 否 | `None` | 默认跟随 `alerts.push_channel` |
| `--once` | flag | 否 | False | 只扫一轮 |
| `--quiet` | flag | 否 | False | 仅 summary |
| `--trace` | flag | 否 | False | L1→L4 逐步日志 |
| `--volume-ping-filter` | flag | 否 | False | 仅 volume_ping 命中 |
| `--force` | flag | 否 | False | 忽略冷却/门禁 |
| `--profile` | str | 否 | `None` | 默认 `alerts.watch_profile` |

**执行流程：**
```
cmd_watch
  ↓
--once ? WatchService.run_once : run_alert_watch_loop
  ↓
AnalyzeService + AlertEngine + FeishuNotifier
  ↓
data/alert_state.json
```

**代码位置：** `cli/analysis.py`；`application/alerts/*`

**依赖：** 行情 API；飞书；alert state 文件

**示例：**
```bash
sf watch --symbols BTC/USDT,ETH/USDT --once --no-push
```

---

### A3. `symbols`

```bash
sf symbols [--search TEXT] [--limit N]
```

| 参数 | 类型 | 必填 | 默认值 | 说明 |
|------|------|------|--------|------|
| `--search` | str | 否 | `""` | 过滤 markets |
| `--limit` | int | 否 | 20 | 条数上限 |

**功能：** 列出 watchlist 或搜索交易所币种。  
**链：** `SymbolRegistry.fetch_markets` / `list_symbols`  
**位置：** `cli/analysis.py`；`application/symbols/registry.py`  
**示例：** `sf symbols --search SOL --limit 10`

---

### A4. `alert-test`

```bash
sf alert-test [SYMBOL] [-t TF] [--push] [--action open_long|open_short]
```

| 参数 | 类型 | 必填 | 默认值 | 说明 |
|------|------|------|--------|------|
| `symbol` | str | 否 | `BTC/USDT` | |
| `--timeframe` / `-t` | str | 否 | `1h` | |
| `--push` | flag | 否 | False | 真推飞书 |
| `--action` | choice | 否 | `open_long` | 卡片动作类型 |

**功能：** 用真实 analyze 结果测开仓提醒卡片格式。  
**链：** `AnalyzeService.analyze` → `build_alert_markdown` → 可选 Feishu  
**示例：** `sf alert-test BTC/USDT --action open_short`

---

### A5. `serve`

```bash
sf serve [--host HOST] [--port PORT] [--no-watch]
```

| 参数 | 类型 | 必填 | 默认值 | 说明 |
|------|------|------|--------|------|
| `--host` | str | 否 | `127.0.0.1` | |
| `--port` | int | 否 | `8000` | |
| `--no-watch` | flag | 否 | False | 不启后台提醒 |

**功能：** 启动 Web API + UI；默认同启 watch 循环。  
**链：** `build_app` → `create_app` → `uvicorn.run`  
**依赖：** `sigforge[api]`（fastapi/uvicorn）  
**示例：** `sf serve --port 8000 --no-watch`

---

### A6. `dashboard`

```bash
sf dashboard [--paper]
```

| 参数 | 类型 | 必填 | 默认值 | 说明 |
|------|------|------|--------|------|
| `--paper` | flag | 否 | False | **已注册但 handler 未使用** |

**功能：** 终端 TUI 仪表盘。  
**链：** `analysis_app()` → `run_dashboard(app)`  
**依赖：** `sigforge[dashboard]`（textual）  
**示例：** `sf dashboard`

---

### A7. `brief`

```bash
sf brief [SYMBOL ...] [--paper] [--push]
```

| 参数 | 类型 | 必填 | 默认值 | 说明 |
|------|------|------|--------|------|
| `symbols` | list | 否 | BTC/USDT ETH/USDT | 多币 |
| `--paper` | flag | 否 | False | **handler 未使用** |
| `--push` | flag | 否 | False | 推飞书文本 |

**功能：** 多币市场简报（仅分析）。  
**链：** `BriefService.brief_with_stats`  
**示例：** `sf brief BTC/USDT ETH/USDT SOL/USDT`

---

### A8. `ask`

```bash
sf ask "QUERY" [--symbol PAIR]
```

| 参数 | 类型 | 必填 | 默认值 | 说明 |
|------|------|------|--------|------|
| `query` | str | **是** | — | 自然语言问题 |
| `--symbol` | str | 否 | `None` | 显式交易对 |

**功能：** 轻量只读问答（不满血 L2–L4，不交易）。  
**链：** `AskService.ask`  
**示例：** `sf ask "BTC funding 怎样" --symbol BTC/USDT`

---

### A9. `news`

```bash
sf news [SYMBOL] [--push] [--json]
```

| 参数 | 类型 | 必填 | 默认值 | 说明 |
|------|------|------|--------|------|
| `symbol` | str | 否 | `BTC/USDT` | |
| `--push` | flag | 否 | False | 推飞书 |
| `--json` | flag | 否 | False | JSON |

**功能：** Gemini grounding 实时搜网；与 RSS `news-digest` 分离。  
**链：** `search_symbol_news`（需 `news_search.enabled` + `provider=gemini_grounding`）  
**依赖：** `GOOGLE_API_KEY`、`sigforge[news-search]`  
**示例：** `sf news BTC/USDT --json`

---

## B. 交易（`cli/trade.py`）

### B1. `trade`

```bash
sf trade [SYMBOL] [--paper|--testnet|--live] [--confirm] [--dry-run] [--json] [--profile NAME]   # --testnet: DEPRECATED/FAIL-CLOSED（classic testnet 已退役）
```

| 参数 | 类型 | 必填 | 默认值 | 说明 |
|------|------|------|--------|------|
| `symbol` | str | 否 | `BTC/USDT` | |
| `--paper` | flag | 否 | False | paper（默认模式） |
| `--testnet` | flag | 否 | False | DEPRECATED/FAIL-CLOSED（classic testnet 已退役；测试环境用 `serve-trading --env demo`） |
| `--live` | flag | 否 | False | mainnet 执行 |
| `--confirm` | flag | 否 | False | 自动确认待审批 |
| `--dry-run` | flag | 否 | False | 仅风控预检 |
| `--json` | flag | 否 | False | |
| `--profile` | str | 否 | `live_credible` | |

**功能：** L1→L4 后提交 TradeIntent 到 L5。  
**链：** `mode_from_args` → `build_app(..., with_execution=True)` → `TradeService.trade` → pipeline confirm/reject  
**依赖：** `sigforge.db`；SignalBridge；testnet/live 需 API keys  
**示例：**
```bash
sf trade BTC/USDT --dry-run --json
sf trade BTC/USDT --testnet --confirm   # DEPRECATED：classic testnet 已退役（fail-closed）
```

---

### B2. `trade-confirm`

```bash
sf trade-confirm APPROVAL_ID [--testnet|--live] [--json]   # --testnet DEPRECATED/FAIL-CLOSED
```

| 参数 | 类型 | 必填 | 默认值 | 说明 |
|------|------|------|--------|------|
| `approval_id` | str | **是** | — | |
| `--testnet` / `--live` | flag | 否 | False | 模式（默认 paper；`--testnet` 已退役/fail-closed） |
| `--json` | flag | 否 | False | |

**功能：** 确认待审批交易。  
**链：** `pipeline.confirm_and_execute`  
**注意：** 成功路径**未**调用 `publish_outcome`（与 `trade` HITL 不同）  
**示例：** `sf trade-confirm <approval_id> --testnet`（DEPRECATED；demo 走 `serve-trading --env demo` 的 approval 流）

---

### B3. `positions`

```bash
sf positions [--json]
```

**功能：** 列出当前持仓与待确认信号（硬编码 `build_app("paper", with_execution=True)`）。  
**示例：** `sf positions --json`

---

## C. 预测与回测主命令（`cli/forecast.py`）

### C1. `forecast-walkforward`

```bash
sf forecast-walkforward [SYMBOL] [--horizon N] [--min-bars N] [--step N] [--bars N] [--paper] [--json]
```

| 参数 | 类型 | 必填 | 默认值 | 说明 |
|------|------|------|--------|------|
| `symbol` | str | 否 | `BTC/USDT` | |
| `--horizon` | int | 否 | 12 | |
| `--min-bars` | int | 否 | 40 | |
| `--step` | int | 否 | 6 | |
| `--bars` | int | 否 | 200 | |
| `--paper` | flag | 否 | False | **handler 未使用** |
| `--json` | flag | 否 | False | |

**功能：** 历史 OHLCV 滚动评估 L2 预测准确率。  
**链：** `tradeable_snapshot` → `ForecastWalkForward.run`  
**缺陷：** 调用 `_backtest_derivative_series`，但定义名为 `backtest_derivative_series` → extended feature 路径会 NameError（源码已确认）。  
**示例：** `sf forecast-walkforward BTC/USDT --bars 200 --json`

---

### C2. `forecast-compare-heuristic`

```bash
sf forecast-compare-heuristic [SYMBOL] [--horizon N] [--min-bars N] [--step N] [--bars N] [--json]
```

参数同 walkforward（无 `--paper`）。对比 `heuristic` vs `ml-direction`。  
**示例：** `sf forecast-compare-heuristic BTC/USDT --json`

---

### C3. `forecast-train-bootstrap`

```bash
sf forecast-train-bootstrap [SYMBOL] [--horizon N] [--min-bars N] [--min-train-samples N] [--bars N] [--force] [--synthetic-only] [--json]
```

| 参数 | 类型 | 必填 | 默认值 | 说明 |
|------|------|------|--------|------|
| `symbol` | str | 否 | `BTC/USDT` | |
| `--horizon` | int | 否 | 12 | |
| `--min-bars` | int | 否 | 40 | |
| `--min-train-samples` | int | 否 | 40 | |
| `--bars` | int | 否 | 300 | |
| `--force` | flag | 否 | False | 已有 artifact 也重训 |
| `--synthetic-only` | flag | 否 | False | 仅合成 OHLCV |
| `--json` | flag | 否 | False | |

**功能：** 无 artifact 时引导训练 ml-direction。  
**链：** `ml_artifacts_present` / `ensure_ml_artifacts` / 回退 `cmd_forecast_train`  
**示例：** `sf forecast-train-bootstrap BTC/USDT --force`

---

### C4. `forecast-train`

```bash
sf forecast-train [SYMBOL] [--horizon N] [--min-bars N] [--min-train-samples N] [--step N] [--bars N] [--backend sklearn|lightgbm] [--feature-set ohlcv|extended] [--calibrate|--no-calibrate] [--tune] [--with-funding|--no-with-funding] [--artifact-dir DIR] [--joint] [--all-horizons] [--paper] [--json]
```

| 参数 | 类型 | 必填 | 默认值 | 说明 |
|------|------|------|--------|------|
| `symbol` | str | 否 | `BTC/USDT` | |
| `--horizon` | int | 否 | 12 | |
| `--min-bars` | int | 否 | 40 | |
| `--min-train-samples` | int | 否 | 60 | |
| `--step` | int | 否 | 6 | |
| `--bars` | int | 否 | 300 | |
| `--backend` | choice | 否 | `None`→settings | sklearn\|lightgbm |
| `--feature-set` | choice | 否 | `None` | ohlcv\|extended |
| `--calibrate` | BoolOpt | 否 | `None` | |
| `--tune` | flag | 否 | False | LightGBM grid |
| `--with-funding` | BoolOpt | 否 | `None` | Binance funding+OI |
| `--artifact-dir` | str | 否 | `None` | |
| `--joint` | flag | 否 | False | 多 horizon 联合 |
| `--all-horizons` | flag | 否 | False | 全部 multi_horizon |
| `--paper` | flag | 否 | False | **未使用** |
| `--json` | flag | 否 | False | |

**依赖：** `sigforge[prediction]`（sklearn/lightgbm）；写 `data/models`（或配置目录）  
**示例：** `sf forecast-train BTC/USDT --backend lightgbm --bars 300`

---

### C5. `forecast-retrain`

```bash
sf forecast-retrain [SYMBOL] [--bars N] [--min-evaluated N] [--accuracy-threshold F] [--artifact-dir DIR] [--paper] [--json]
# 亦可用：sf admin forecast-retrain ...
```

| 参数 | 类型 | 必填 | 默认值 | 说明 |
|------|------|------|--------|------|
| `symbol` | str | 否 | `BTC/USDT` | |
| `--bars` | int | 否 | 300 | |
| `--min-evaluated` | int | 否 | 50 | |
| `--accuracy-threshold` | float | 否 | 0.52 | |
| `--artifact-dir` | str | 否 | `None` | |
| `--paper` | flag | 否 | False | **顶层 handler 未使用** |
| `--json` | flag | 否 | False | |

**功能：** 检查质量并按需重训。  
**链：** `run_auto_retrain_all_horizons`  
**依赖：** `sigforge_forecasts.db`；OHLCV；ML  
**示例：** `sf forecast-retrain BTC/USDT --json`

---

### C6. `replay-backtest`

```bash
sf replay-backtest [SYMBOL] [--horizon N] [--min-bars N] [--step N] [--bars N] [--paper] [--full] [--json]
```

| 参数 | 类型 | 必填 | 默认值 | 说明 |
|------|------|------|--------|------|
| `symbol` | str | 否 | `BTC/USDT` | |
| `--horizon` | int | 否 | 6 | |
| `--min-bars` | int | 否 | 40 | |
| `--step` | int | 否 | 10 | |
| `--bars` | int | 否 | 200 | |
| `--paper` | flag | 否 | False | **未使用** |
| `--full` | flag | 否 | False | 含 L3 + scenario |
| `--json` | flag | 否 | False | |

**功能：** 历史滚动回放 L2+L4（不执行 L5）。  
**示例：** `sf replay-backtest BTC/USDT --full --json`

---

### C7. `pnl-backtest`

```bash
sf pnl-backtest [SYMBOL] [--horizon N] [--min-bars N] [--step N] [--bars N] [--fee-bps F] [--slippage-bps F] [--capital F] [--full] [--with-execution] [--paper] [--json]
```

| 参数 | 类型 | 必填 | 默认值 | 说明 |
|------|------|------|--------|------|
| `symbol` | str | 否 | `BTC/USDT` | |
| `--horizon` | int | 否 | 6 | |
| `--min-bars` | int | 否 | 40 | |
| `--step` | int | 否 | 10 | |
| `--bars` | int | 否 | 200 | |
| `--fee-bps` | float | 否 | 4.0 | |
| `--slippage-bps` | float | 否 | 2.0 | |
| `--capital` | float | 否 | 10000.0 | |
| `--full` | flag | 否 | False | L3+scenario |
| `--with-execution` | flag | 否 | False | L5 + FakeExchange |
| `--paper` | flag | 否 | False | with-execution 时静态数据标志 |
| `--json` | flag | 否 | False | |

**示例：** `sf pnl-backtest BTC/USDT --fee-bps 4 --with-execution --json`

---

## D. 因子实验室（`cli/factor.py`）

父命令：`sf factor <sub>`

### D1. `factor compute`

```bash
sf factor compute [--profile NAME] [-t TF] [--limit N] [--with-daily] [--json]
```

| 参数 | 类型 | 必填 | 默认值 | 说明 |
|------|------|------|--------|------|
| `--profile` | str | 否 | `None` | |
| `--timeframe` / `-t` | str | 否 | `None` | |
| `--limit` | int | 否 | `None` | 最多币种 |
| `--with-daily` | flag | 否 | False | 链上/新闻日频 |
| `--json` | flag | 否 | False | |

**链：** `FactorEngine.compute`  
**示例：** `sf factor compute --profile factor_research --limit 80 --with-daily`

---

### D2. `factor daily`

```bash
sf factor daily [--profile NAME] [-t TF] [--limit N] [--json]
```

默认 `--profile=factor_research`。链：`FactorEngine.compute_daily`。  
**示例：** `sf factor daily --limit 50`

---

### D3. `factor ic`

```bash
sf factor ic [--horizon 4h] [--window 30d] [--factor ID] [--json]
```

**功能：** IC/IR 汇总。链：`compute_ic_from_store`。  
**示例：** `sf factor ic --factor return_7d --window 30d`

---

### D4. `factor report`

```bash
sf factor report [--factor ID] [--horizon 4h] [--window 30d] [--ic-series] [--json]
```

默认 `--factor=return_7d`。链：`build_factor_report`。  
**示例：** `sf factor report --factor return_7d --json`

---

### D5. `factor correlate`

```bash
sf factor correlate [--profile factor_research] [--factors id1,id2] [--window 30d] [--threshold 0.7] [--json]
```

**链：** `factor_correlation_matrix`  
**示例：** `sf factor correlate --threshold 0.7 --json`

---

### D6. `factor leaderboard`

```bash
sf factor leaderboard [--profile factor_research] [--horizon 4h] [--window 30d] [--top N] [--sort ic_ir|spread] [--threshold 0.7] [--save] [--json]
```

`--save` → `data/factor_leaderboard.json`。  
**示例：** `sf factor leaderboard --save --json`

---

### D7. `factor portfolio-backtest`

```bash
sf factor portfolio-backtest [--profile universe_momentum] [--horizon 4h] [--window 30d] [--top N] [--turnover-bps 5.0] [-t TF] [--json]
```

**功能：** Top-K 因子组合历史回测。  
**缺陷：** 调用 `run_portfolio_backtest` 但文件**未 import** → 运行必 NameError（源码已确认）。  
**实现预期位置：** `layer2_factor/portfolio_backtest.py`（若存在）。

---

### D8. `factor rank`

```bash
sf factor rank [--profile NAME] [-t TF] [--top 30] [--limit N] [--with-daily] [--json]
```

**链：** `engine.compute` → `engine.rank`  
**示例：** `sf factor rank --profile universe_momentum --top 20 --json`

---

### D9. `factor mine`

```bash
sf factor mine [--profile factor_research] [--horizon 4h] [--window 30d] [--factors IDS] [--method gp] [--min-ic F] [--population 300] [--generations 8] [--max-candidates 5] [--no-ingest] [--json]
```

**依赖：** `sigforge[factor-mining]`（gplearn）  
**示例：** `sf factor mine --population 100 --generations 4 --no-ingest`

---

### D10. `factor neutralize`

```bash
sf factor neutralize --factor ID [--benchmark return_7d] [--json]
```

| 参数 | 类型 | 必填 | 默认值 | 说明 |
|------|------|------|--------|------|
| `--factor` | str | **是** | — | |
| `--benchmark` | str | 否 | `return_7d` | |
| `--json` | flag | 否 | False | |

**示例：** `sf factor neutralize --factor mom_20 --benchmark return_7d`

---

### D11. `factor hypothesis`

```bash
sf factor hypothesis [SYMBOL] [--horizon 4h] [--window 30d] [--no-llm] [--json]
```

**链：** snapshot → `generate_factor_hypothesis` → `evaluate_hypothesis`  
**示例：** `sf factor hypothesis BTC/USDT --no-llm --json`

---

## E. 扫描 / Universe / Workflow / Paper / Tools / Agent

### E1. `scan`（`cli/scan.py`，顶层）

```bash
sf scan [--profile NAME] [-t TF] [--top N] [--dry-run] [--no-daily] [--sync-whitelist] [--apply-ft-config] [--json]
```

| 参数 | 类型 | 必填 | 默认值 | 说明 |
|------|------|------|--------|------|
| `--profile` | str | 否 | `None`→default_profile | |
| `--timeframe` / `-t` | str | 否 | `None` | |
| `--top` | int | 否 | `None` | |
| `--dry-run` | flag | 否 | False | 不跑深分析 |
| `--no-daily` | flag | 否 | False | 跳过日频 |
| `--sync-whitelist` | flag | 否 | False | 写 FT whitelist |
| `--apply-ft-config` | flag | 否 | False | patch FT pairs |
| `--json` | flag | 否 | False | |

**链：** `FactorEngine.scan` → 可选 `AnalyzeService` / FT sync  
**注意：** `sf` 帮助文案写成 `sf factor scan`，实际是**顶层** `scan`。  
**示例：** `sf scan --profile live_alpha --dry-run --top 5 --json`

---

### E2. `universe`（`cli/universe.py`）

#### `universe list`
```bash
sf universe list [--search TEXT] [--limit 50] [--offset 0] [--mode single|universe|watchlist] [--json]
```

#### `universe refresh`
```bash
sf universe refresh [--no-tickers] [--limit 20] [--json]
```

#### `universe stats`
```bash
sf universe stats [--json]
```

**链：** `UniverseService.*`  
**示例：** `sf universe refresh && sf universe stats --json`

---

### E3. `workflow`（`cli/workflow.py`）

#### `workflow list`
```bash
sf workflow list [--json]
```

#### `workflow validate`
```bash
sf workflow validate NAME [--json]
```

#### `workflow run`
```bash
sf workflow run NAME [--symbol S] [-t TF] [--dry-run] [--json]
```

#### `workflow compare analyze`
```bash
sf workflow compare analyze --symbol S [-t TF] [--profile NAME] [--tol-confidence 0.05] [--json]
```

| 参数（compare analyze） | 类型 | 必填 | 默认值 | 说明 |
|-------------------------|------|------|--------|------|
| `--symbol` | str | **是** | — | |
| `--timeframe` / `-t` | str | 否 | `None` | |
| `--profile` | str | 否 | `None` | |
| `--tol-confidence` | float | 否 | 0.05 | |
| `--json` | flag | 否 | False | |

**依赖：** `config/workflows/*.yaml`；`WorkflowEngine`  
**示例：**
```bash
sf workflow list
sf workflow validate analyze_parity
sf workflow compare analyze --symbol BTC/USDT --json
```

---

### E4. `paper`（`cli/paper.py`，profile 硬编码 `paper_alpha`）

#### `paper timeline`
```bash
sf paper timeline [--trace-id ID] [--symbol S] [--limit 50] [--json]
```

#### `paper pnl`
```bash
sf paper pnl [--symbol S] [--window 30d] [--json]
```

#### `paper compare-live`
```bash
sf paper compare-live [--symbol S] [--window 30d] [--json]
```

**依赖：** SignalBridge SQLite + EvaluationLedger  
**示例：** `sf paper pnl --window 7d --json`

---

### E5. `tools list`（`cli/tools.py`）

```bash
sf tools list [--json]
```

**功能：** 列出内置只读 tool registry。  
**链：** `build_builtin_registry().list_tools()`  
**示例：** `sf tools list --json`

---

### E6. `agent seats`（`cli/agent_cmd.py`）

```bash
sf agent seats [--json] [--config-dir config]
```

**功能：** 列出配置的 JSON council seats。  
**链：** `load_sigforge_settings` → `load_agent_definition`  
**示例：** `sf agent seats --json`

---

### E7. `trace`（`cli/trace_cmd.py`）— Analysis Trace

State-frozen 研究复现入口。数据根目录来自 `load_sigforge_settings().observability.analysis_trace.data_root`（默认 `data/`）。

#### 三种「replay」勿混用

| 命令 / API | 含义 |
|------------|------|
| `sf trace replay` | **Analysis Trace** state-frozen：只读已落盘 Span/Artifact，**零**外部 LLM/交易所调用 |
| `GET /trace/{id}/replay` / EventStore | 瘦里程碑时间线（层事件索引），不是胖制品复现 |
| `sf replay-backtest` | 历史 OHLCV 滚动重算 L2–L4，与 Analysis Trace 无关 |

#### `trace list`
```bash
sf trace list [--symbol S] [--tier hot|cold] [--json]
```

#### `trace show`
```bash
sf trace show <trace_id> [--full] [--layer NAME] [--json]
```

默认打印缩进 span 树（kind/name/status/duration）；`--full` 附加 artifact 预览（截断 500 字符）。

#### `trace export`
```bash
sf trace export <trace_id> [-o PATH]
```

导出自包含研究包：`manifest.json` + `spans.jsonl` + `artifacts/`。

#### `trace replay`
```bash
sf trace replay <trace_id> [--format json|md]
```

#### `trace gc`
```bash
sf trace gc [--dry-run]
```

按 `hot_retention_days` 将过期 hot trace 打成 cold bundle。

**示例：**
```bash
sf trace list --json
sf trace show <id> --full
sf trace export <id> -o ./out
sf trace replay <id> --format md
sf trace gc --dry-run
```

---

## F. Admin 运维（`cli/admin.py`）

可靠入口一律推荐：`sf admin <cmd>`。  
顶层 legacy 别名见 §问题。以下参数均以 **admin 路径** 为准。

### F1. `admin backtest`（已移除）

2026-10-25 按 HG-AUDIT-1025-08 移除（连同顶层 `sf walk-forward` 与 HTTP `POST /backtest`）：这两个简易趋势规则回测的指标口径与正式研究评估不同，容易被误当作研究证据。请改用 `sf replay-backtest`、`sf pnl-backtest`（决策管线回放）或 `scripts/research/l2_long_history_eval.py`（预测能力的长历史前推评估）。

---

### F2. `admin outcomes`

```bash
sf admin outcomes [--paper] [--json]
```

评估 pending signal outcomes。链：`SignalOutcomeService`。`--paper` 在 handler 中是否生效：**依赖 forecast.cmd_outcomes 实现（多处 paper 旗标未读，标不确定）**。  
**示例：** `sf admin outcomes --json`

---

### F3. `admin forecast-eval`

```bash
sf admin forecast-eval [--paper] [--auto-retrain] [--json]
```

评估 pending L2 forecasts；可选自动重训。  
**示例：** `sf admin forecast-eval --auto-retrain --json`

---

### F4. `admin forecast-retrain-check`

```bash
sf admin forecast-retrain-check [--paper] [--min-evaluated 50] [--accuracy-threshold 0.52] [--json]
```

**示例：** `sf admin forecast-retrain-check --json`

---

### F5. `admin forecast-retrain`

参数同 C5。Admin 与顶层主命令共享 handler。

---

### F6. `admin leaderboard`

```bash
sf admin leaderboard [--regime NAME] [--paper]
```

Agent 胜率榜。链：`AgentLeaderboard.render_markdown`。  
**示例：** `sf admin leaderboard`

---

### F7. `admin alpha-report`

```bash
sf admin alpha-report [--json] [--push-feishu]
```

Alpha OS 指标报告。  
**示例：** `sf admin alpha-report --json`

---

### F8. `admin ops-gate`

```bash
sf admin ops-gate [--json] [--push]
```

Live Alpha Ops Gate Go/No-Go。  
**示例：** `sf admin ops-gate --json`

---

### F9. `admin daily-alpha`

```bash
sf admin daily-alpha [--no-push-feishu] [--quiet]
```

日更入口：alpha-report + JSON + 默认飞书。写入 `data/ops/alpha-report-<date>.json`。  
**示例：** `sf admin daily-alpha --quiet`

---

### F10. `admin execution-gap`

```bash
sf admin execution-gap [--json] [--limit 50]
```

FT vs 预期成交 gap。  
**示例：** `sf admin execution-gap --limit 20 --json`

---

### F11. `admin alpha-optimize`

```bash
sf admin alpha-optimize [--apply] [--json]
```

从 live_alpha 提议/应用 regime 权重（`--apply` 需 `optimizer_dry_run=false`）。  
**示例：** `sf admin alpha-optimize --json`

---

### F12. `admin weights-status`

```bash
sf admin weights-status [--regime NAME] [--json]
```

**示例：** `sf admin weights-status --json`

---

### F13. `admin fill-ingest`

```bash
sf admin fill-ingest [--paper] [--json]
```

SignalBridge fills → evaluation ledger。  
**示例：** `sf admin fill-ingest --json`

---

### F14. `admin offline-sizing-train`

```bash
sf admin offline-sizing-train [--apply] [--json]
```

从 fill-ingest ledger 训练离线仓位乘数。  
**示例：** `sf admin offline-sizing-train --json`

---

### F15. `admin doctor`

```bash
sf admin doctor [SYMBOL] [--env demo|mainnet] [--model-health] [--model-health-runtime] [--model-health-embedding] [--news-feeds] [--market-data] [--secrets] [--layer-health] [--json]
```

| 参数 | 类型 | 必填 | 默认值 | 说明 |
|------|------|------|--------|------|
| `symbol` | str | 否 | `BTC/USDT` | |
| `--env` | choice | 否 | demo | connectivity 探测环境（testnet 已退役；默认 demo） |
| `--model-health` | flag | 否 | False | L2 静态健康 |
| `--model-health-runtime` | flag | 否 | False | 加载 Kronos/TimesFM（OOM 风险） |
| `--model-health-embedding` | flag | 否 | False | embedding smoke |
| `--news-feeds` | flag | 否 | False | RSS 探测 |
| `--market-data` | flag | 否 | False | mainnet OHLCV |
| `--secrets` | flag | 否 | False | 密钥填充状态（不打印值） |
| `--layer-health` | flag | 否 | False | L1–L6 静态层 |
| `--json` | flag | 否 | False | |

**示例：** `sf admin doctor --secrets --market-data --json`

---

### F16. `admin forecast-retrain-scheduler`

```bash
sf admin forecast-retrain-scheduler [SYMBOL] [--interval-hours F] [--once] [--paper] [--json]
```

周期重训循环（`--once` 单 tick）。  
**示例：** `sf admin forecast-retrain-scheduler --once --json`

---

### F17. `admin freqtrade-export`

```bash
sf admin freqtrade-export [SYMBOL] [--paper] [--out PATH]
```

默认 `--out=data/freqtrade_signal.json`。  
**示例：** `sf admin freqtrade-export BTC/USDT`

---

### F18. `admin freqtrade-backtest`

```bash
sf admin freqtrade-backtest [--config PATH] [--timerange RANGE]
```

运行或打印 Freqtrade backtest 命令。依赖外部 `freqtrade` CLI。  
**示例：** `sf admin freqtrade-backtest --timerange 20240101-`

---

### F19. `admin freqtrade-health`

```bash
sf admin freqtrade-health
```

无额外参数。SignalBridge 队列 + process mode。

---

### F20. `admin freqtrade-start`

```bash
sf admin freqtrade-start [--testnet|--live]   # freqtrade 非主执行路径；--testnet 已退役
```

**打印** freqtrade trade 启动命令（本身不启进程——以 `cmd_freqtrade_start` / `format_freqtrade_start_command` 为准）。  
**示例：** `sf admin freqtrade-start --testnet`（DEPRECATED；demo 用 native `serve-trading --env demo`）

---

### F21. `admin ft-sync-whitelist`

```bash
sf admin ft-sync-whitelist [--profile live_alpha] [-t TF] [--top N] [--with-daily] [--apply-config] [--json]
```

因子排名 → FT whitelist。  
**示例：** `sf admin ft-sync-whitelist --profile live_alpha --top 5 --json`

---

### F22. `admin finrl-experiment`

```bash
sf admin finrl-experiment [--paper] [--json]
```

门控 FinRL 仓位实验。依赖 `sigforge[finrl]`。  
**示例：** `sf admin finrl-experiment --json`

---

### F23. `admin live-preflight`

```bash
sf admin live-preflight [SYMBOL] [--profile live_credible] [--json]
```

实盘可信前置检查。  
**示例：** `sf admin live-preflight BTC/USDT --json`

---

### F24. `admin news-digest`

```bash
sf admin news-digest [SYMBOL] [--json]
```

RSS/headline digest（`NewsDigestPlugin`，只读）。与顶层 `news`（Gemini）不同。  
**示例：** `sf admin news-digest BTC/USDT --json`

---

### F25. `admin etf-sync-farside`

```bash
sf admin etf-sync-farside [--asset btc|eth|sol|hype|all] [--json]
```

默认 `--asset=all`。刮 Farside → `data/etf_flow/*.json`。  
**示例：** `sf admin etf-sync-farside --asset btc --json`

---

### F26. `admin santiment-sync`

```bash
sf admin santiment-sync [--slug bitcoin] [--json]
```

依赖 `SANTIMENT_API_KEY`。→ `data/santiment` 缓存。  
**示例：** `sf admin santiment-sync --slug bitcoin --json`

---

## G. `sf` 短 CLI 与脚本（`cli/sf.py` + `scripts/`）

### G1. Ops 短命令

| 命令 | 完整调用 | 功能 | Windows | Unix |
|------|----------|------|---------|------|
| status | `sf status` | Gate/bridge/进度检查清单 | `scripts/sf.ps1` → `p0_status.ps1` | fill-ingest + alpha-report 或 ps1 |
| serve | `sf serve [...]` | 启 Web UI | ps1 / 透传 | 透传 `sf serve` |
| start | `sf start` | serve + FT testnet | `p0_start.ps1` | 打印提示 exit 1 |
| stop | `sf stop` | 停 8000 + FT | ps1 | Windows-only 提示 |
| ingest | `sf ingest` | fill-ingest | → `admin fill-ingest` | 同左 |
| daily | `sf daily` | daily-alpha | → `admin daily-alpha` | 同左 |
| cron-on | `sf cron-on` | 注册计划任务 | Task Scheduler | Windows-only |
| cron-off | `sf cron-off` | 禁用计划任务 | Task Scheduler | Windows-only |
| help | `sf help` | 短帮助 | | |

**透传示例：** `sf analyze BTC/USDT` ≡ `sf analyze BTC/USDT`

### G2. PowerShell 别名（`scripts/sf-aliases.ps1`）

| 别名 | 展开 |
|------|------|
| `sfs` | `sf serve` |
| `sfw` | `sf watch` |
| `sfa` | `sf analyze` |
| `sfb` | `sf brief` |
| `sft` | `sf trade` |
| `sfp` | `sf paper` |
| `sfi` | `sf ingest` |
| `sfd` | `sf admin doctor` |
| `sfg` | `sf admin ops-gate` |
| `sfr` | `sf admin alpha-report` |
| `sfh` | `sf admin freqtrade-health` |
| `sfst` | `sf status` |
| `sfon` / `sfoff` | `sf start` / `sf stop` |

### G3. 非独立入口的辅助模块

| 模块 | 角色 |
|------|------|
| `cli/symbol_picker.py` | 被 analyze/watch 交互选币调用，**无独立命令** |
| `cli/helpers.py` | UTF-8、mode、analysis_app、snapshot 等共享 |

---

## 一、CLI 整体架构图

```
用户输入（终端 / 计划任务 / sf.ps1）
        │
        ▼
┌───────────────────┐
│  Entry Points     │  sf | sf
└─────────┬─────────┘
          ▼
┌───────────────────┐
│  bootstrap_env +  │
│  UTF-8 stdio      │
└─────────┬─────────┘
          ▼
┌───────────────────┐
│  argparse Router  │  main.py subparsers
│  (Command Router) │  admin | legacy | primary
└─────────┬─────────┘
          ▼
┌───────────────────┐
│  Module dispatch  │  analysis / trade / forecast /
│  Command Handler  │  factor / scan / universe /
│                   │  workflow / paper / tools /
│                   │  agent_cmd / admin
└─────────┬─────────┘
          ▼
┌───────────────────┐
│  Service 层       │  AnalyzeService, TradeService,
│                   │  FactorEngine, WatchService,
│                   │  WorkflowEngine, FillIngest, ...
└─────────┬─────────┘
          ▼
┌───────────────────┐
│  Domain Layers    │  L1 Data → L2 Forecast/Factor →
│                   │  L3 Research → L4 Decision →
│                   │  L5 Execution → L7 Evolution
└─────────┬─────────┘
          ▼
┌───────────────────┐
│  Infrastructure   │  SQLite / ccxt / Feishu /
│                   │  Freqtrade / uvicorn / LLM /
│                   │  Gemini / Santiment / Farside
└───────────────────┘
```

---

## 二、命令树结构

```
sf
├── analyze
├── watch
├── symbols
├── alert-test
├── serve
├── dashboard
├── brief
├── ask
├── news
├── trade
├── trade-confirm
├── positions
├── forecast-walkforward
├── forecast-compare-heuristic
├── forecast-train-bootstrap
├── forecast-train
├── forecast-retrain
├── replay-backtest
├── pnl-backtest
├── factor
│   ├── compute
│   ├── daily
│   ├── ic
│   ├── report
│   ├── correlate
│   ├── leaderboard
│   ├── portfolio-backtest
│   ├── rank
│   ├── mine
│   ├── neutralize
│   └── hypothesis
├── scan
├── universe
│   ├── list
│   ├── refresh
│   └── stats
├── workflow
│   ├── list
│   ├── validate
│   ├── run
│   └── compare
│       └── analyze
├── paper
│   ├── timeline
│   ├── pnl
│   └── compare-live
├── tools
│   └── list
├── agent
│   └── seats
├── trace
│   ├── list
│   ├── show
│   ├── export
│   ├── replay
│   └── gc
├── admin
│   ├── backtest
│   ├── outcomes
│   ├── forecast-eval
│   ├── forecast-retrain-check
│   ├── forecast-retrain
│   ├── leaderboard
│   ├── alpha-report
│   ├── ops-gate
│   ├── daily-alpha
│   ├── execution-gap
│   ├── alpha-optimize
│   ├── weights-status
│   ├── fill-ingest
│   ├── offline-sizing-train
│   ├── doctor
│   ├── forecast-retrain-scheduler
│   ├── freqtrade-export
│   ├── freqtrade-backtest
│   ├── freqtrade-health
│   ├── freqtrade-start
│   ├── ft-sync-whitelist
│   ├── finrl-experiment
│   ├── live-preflight
│   ├── news-digest
│   ├── etf-sync-farside
│   └── santiment-sync
└── (legacy top-level aliases → 见下表)
    ├── backtest, outcomes, forecast-eval, forecast-retrain-check
    ├── leaderboard, alpha-report, doctor, freqtrade-export, finrl-experiment
    ├── forecast-retrain-scheduler
    └── [parser 有、dispatch 缺失] ops-gate, daily-alpha, ...（共 15）

sf
├── status | serve | start | stop | ingest | daily | cron-on | cron-off | help
└── * → 透传 sf
```

---

## 三、功能矩阵

| 命令 | 功能领域 | 核心能力 | 使用频率（推断） | 状态 |
|------|----------|----------|------------------|------|
| analyze | 分析 | L1–L4 决策仪表盘 | 高 | 主命令 |
| watch | 告警 | 开仓提醒守护 | 高 | 主命令 |
| serve | 运维/UI | Web API + 后台 watch | 高 | 主命令 |
| trade | 交易 | Intent → L5 | 高 | 主命令 |
| trade-confirm | 交易 | HITL 确认 | 中 | 主命令 |
| positions | 交易 | 持仓/待确认 | 中 | 主命令 |
| forecast-train* | 预测训练 | ml-direction 训练/评估 | 中 | 主命令 |
| replay/pnl-backtest | 回测 | L2–L4(L5) 回放 | 中 | 主命令 |
| factor.* | 因子研究 | 计算/IC/挖掘 | 中–高 | 主命令组 |
| scan | 选币扫描 | 因子+深分析+FT | 高 | 主命令 |
| universe.* | 标的宇宙 | list/refresh/stats | 中 | 主命令组 |
| workflow.* | DAG 编排 | 双轨工作流 | 低–中 | 主命令组 |
| paper.* | 纸面交易 | timeline/PnL/对照 | 中 | 主命令组 |
| tools/agent | 开发者 | 工具与 seats 自省 | 低 | 开发者 |
| admin doctor | 运维诊断 | 连通性/密钥/层健康 | 高 | 管理 |
| admin daily-alpha / ops-gate / fill-ingest | 运维日课 | Alpha OS 闭环 | 高 | 管理 |
| admin freqtrade-* | FT 集成 | 导出/健康/启动命令 | 中 | 管理 |
| admin *-sync | 数据同步 | ETF/Santiment | 中 | 管理 |
| admin finrl-experiment | 实验 | FinRL 仓位 | 低 | 实验 |
| symbols/alert-test/brief/ask/news | 辅助分析 | 轻量能力 | 低–中 | 主命令 |
| dashboard | UI | TUI | 低 | 可选依赖 |
| legacy 顶层 admin 别名 | 兼容 | 部分可执行 | 低 | 半废弃 |
| sf ops | 本地运维快捷 | Windows 栈 | 高（Win） | 快捷入口 |
| factor portfolio-backtest | 因子回测 | 组合回测 | — | **损坏** |
| forecast extended path | 预测 | funding/OI 对齐 | — | **损坏**（NameError） |

频率列为基于命令设计意图的工程推断，非遥测数据。

---

## 四、发现的问题

### 4.1 重复 / 双入口

1. **Admin 命令双重注册**：`admin <x>` + 顶层 legacy 别名，help 注明 `(legacy)`。
2. **`forecast-retrain` 双路径**：顶层主命令 + `admin forecast-retrain`（legacy 跳过顶层二次注册）。
3. **`news` vs `admin news-digest`**：同是“新闻”，前者 Gemini grounding，后者 RSS plugin —— 易混淆。
4. **`leaderboard` vs `factor leaderboard`**：前者 Agent 胜率，后者因子 IC 榜 —— **同名主干不同**。
5. **`scan` vs `admin ft-sync-whitelist` / `scan --sync-whitelist`**：白名单同步能力重叠。
6. **`sf serve` vs `sf serve`**：功能透传/脚本双路径。

### 4.2 命名不一致

| 现象 | 证据 |
|------|------|
| kebab-case 顶层（`forecast-train`）vs 分组子命令（`factor compute`） | 两套风格并存 |
| `ft-sync-whitelist` 缩写 vs 其它 `freqtrade-*` 前缀 | admin 内不一致 |
| `sf` 帮助写 `sf factor scan` | 实际无执行命令是 `sf scan` / `sf scan` |
| `backtest`（趋势规则）vs `replay-backtest` / `pnl-backtest` / `freqtrade-backtest` | “backtest”含义过多 |

### 4.3 无文档 / 文档落后

- 本仓库此前无集中 CLI 手册（本文件为补齐）。
- README 覆盖主流，但未覆盖 tools/agent/workflow/paper 全量子命令与 legacy 坑。
- 大量 admin 子命令 help 文本较短，参数缺 help（如 `--json`）。

### 4.4 废弃 / 半废弃 / 隐藏

- **无** `SUPPRESS` 隐藏命令。
- **半废弃：** 以下顶层别名 **parser 注册成功**，但 `admin.dispatch_legacy` **未处理**，顶层调用会落入 `main` 返回 **1**（argparse 认命令，执行失败）：
  - `ops-gate`, `daily-alpha`, `execution-gap`, `alpha-optimize`, `weights-status`, `fill-ingest`, `offline-sizing-train`
  - `freqtrade-backtest`, `freqtrade-health`, `freqtrade-start`, `ft-sync-whitelist`
  - `live-preflight`, `news-digest`, `etf-sync-farside`, `santiment-sync`
- **顶层可工作的 legacy**（经 `forecast.dispatch` 或 `admin.dispatch_legacy`）：
  - forecast 侧：`backtest`, `outcomes`, `forecast-eval`, `forecast-retrain-check`, `forecast-retrain-scheduler`
  - admin 侧：`leaderboard`, `alpha-report`, `doctor`, `freqtrade-export`, `finrl-experiment`

### 4.5 架构耦合

1. **CLI 模块互相跳转**：`admin.dispatch_admin` 直接调用 `forecast_cli.cmd_*`；forecast.dispatch 又承载 admin legacy。
2. **分析栈写死 paper**：`analysis_app()` 固定 `build_app("paper", with_execution=False)`，多个 `--paper` 旗标无效。
3. **positions 硬编码 paper**：无法用 `--live` 查其它模式仓位（`--testnet` 已退役）。
4. **Windows 运维逻辑**（cron/start/stop）与 Python CLI 分裂（ps1）。

### 4.6 可合并模块建议

| 建议 | 理由 |
|------|------|
| 废止未接线的顶层 legacy，或补全 `dispatch_legacy` | 消除 help 可见但 exit 1 的陷阱 |
| 将全部 forecast 评测/重训收拢为 `sf forecast <sub>` | 现分散在顶层 kebab 与 admin |
| `news` 与 `news-digest` 统一到 `sf news ...` 子命令 | 降低同义词冲突 |
| `leaderboard` 重命名为 `agent-leaderboard` | 避免与 factor leaderboard 冲突 |
| 合并 FT 白名单路径：仅保留 `scan --sync-whitelist` 或 `admin ft-sync-*` 之一 | 减少重复 |
| `cli/helpers` 抽出 `--paper` 实际语义或删除死旗标 | 减少伪选项 |

### 4.7 确定性缺陷（源码）

| 缺陷 | 位置 | 现象 |
|------|------|------|
| `_backtest_derivative_series` 未定义 | `forecast.py` 多处调用 vs `backtest_derivative_series` 定义 | extended funding/OI 路径 NameError |
| `run_portfolio_backtest` 未 import | `factor.py` `cmd_factor_portfolio_backtest` | 一运行即 NameError |
| `analyze` 读 `args.quiet` | 无对应 argparse | quiet 恒为假（若引用存在） |
| 多处 `--paper` 未读 | analyze/dashboard/brief/若干 forecast | 死选项 |

### 4.8 非 argparse、但用户可触达

- `scripts/daily_factor_pipeline.{ps1,sh}`：编排已有命令，不新增入口名。
- `scripts/p0_*.ps1`：本地 P0 运维。
- FastAPI `uvicorn sigforge.api.app:app`：API 入口，非本 CLI 树，但与 `serve` 同源。

---

## 附录 A：推荐日常命令集

```bash
# 诊断
sf admin doctor --secrets --market-data --json

# 分析
sf analyze BTC/USDT -t 1h --profile live_credible

# 交易预检
sf trade BTC/USDT --dry-run --json

# 因子日课（节选）
sf universe refresh
sf factor compute --profile factor_research --limit 80 --with-daily
sf scan --profile live_alpha --dry-run --top 5 --json

# Alpha 运维（务必走 admin）
sf admin fill-ingest --json
sf admin ops-gate --json
sf admin daily-alpha

# Windows 快捷
sf status
sf daily
```

---

## 附录 B：注册文件索引

| 文件 | 职责 |
|------|------|
| `src/sigforge/cli/main.py` | 总入口、admin 挂载、dispatch 循环 |
| `src/sigforge/cli/sf.py` | 短 CLI |
| `src/sigforge/cli/analysis.py` | 分析/告警/serve |
| `src/sigforge/cli/trade.py` | 交易 |
| `src/sigforge/cli/forecast.py` | 预测/回测主命令 + 部分 admin handler |
| `src/sigforge/cli/factor.py` | 因子实验室 |
| `src/sigforge/cli/scan.py` | 全市场扫描 |
| `src/sigforge/cli/universe.py` | universe |
| `src/sigforge/cli/workflow.py` | YAML DAG |
| `src/sigforge/cli/paper.py` | 纸面 |
| `src/sigforge/cli/tools.py` | tools list |
| `src/sigforge/cli/agent_cmd.py` | agent seats |
| `src/sigforge/cli/admin.py` | 运维命令 |
| `src/sigforge/cli/helpers.py` | 共享辅助 |
| `src/sigforge/cli/symbol_picker.py` | 交互选币 |
| `pyproject.toml` `[project.scripts]` | 入口声明 |

---

*本文档由代码静态分析生成；标注「不确定」处未在运行时验证副作用。*
`)
