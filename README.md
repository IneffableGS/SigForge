# SigForge

**Crypto Alpha OS** — 分析 + alpha 闭环 + Freqtrade live 执行；左脑时序预测、右脑叙事研究、多 Agent 合议决策。

**Data policy (Option A):** `analyze` / `brief` / `forecast-walkforward` 始终使用 **mainnet** 行情；测试执行使用 **Binance Demo Trading**（`--env demo`），classic testnet 已退役（fail-closed）。

> **Risk notice:** For research and education only. Live trading carries risk of loss.

## 交易仪表盘与开仓提醒

```powershell
sig-forge serve                         # API/observation runtime（/health、/metrics、心跳、可选 alert watch、freqtrade fill-ingest）；不启动 trading loop，不自动下单
sig-forge serve --no-watch              # 仅 Web runtime（不启动 alert watch）
sig-forge serve-trading --env demo       # Trading runtime (DEMO profile, demo-fapi.binance.com, demo credentials)
sig-forge serve-trading --env testnet    # DEPRECATED / FAIL-CLOSED（classic testnet 已退役；请用 --env demo）
sig-forge serve-trading --env mainnet --confirm-live   # LIVE runtime (fapi.binance.com, mainnet credentials + live gate)
sig-forge watch                         # 独立告警守护进程（30 分钟轮询）
sig-forge watch --once --push           # 手动跑一轮并推送飞书
sig-forge analyze BTC/USDT -t 15m       # 指定 K 线周期
sig-forge dashboard                     # 终端 TUI（需 pip install sigforge[dashboard]）
```

> `sig-forge serve` 是 **API / observation runtime**，不是自动策略循环：
> 它启动 FastAPI（`/health`、`/metrics`、`/ui` 等）、心跳文件写入，并可选启动
> alert watch（信号扫描，只发分析/告警消息，不产生订单）与 freqtrade fill-ingest
> （当 profile 启用 freqtrade backend 时）。**不会自动产生 TradeIntent、不会自动下单、
> 不启动 trading loop、不自动执行 Startup Recovery。** 交易触发只能通过显式 API
> 入口（如 `POST /trade`）或显式 CLI 命令完成。

浏览器打开 `http://127.0.0.1:8000/ui/` 查看 Lightweight Charts 仪表盘。

`config/sigforge.yaml` → `alerts.scan_mode: lite|full`：`lite` 先用 MA20+RSI 预筛再跑完整 analyze，节省 API 调用。

## 三个主命令

```powershell
sig-forge ask "BTC funding 怎样"   # 轻量只读摘要（不跑满血 L2–L4，不交易）
sig-forge news BTC/USDT             # 按币实时搜网（Gemini grounding；需 GOOGLE_API_KEY）
sig-forge analyze BTC/USDT              # 决策仪表盘（L1→L4，含 RSS 新闻权重，不执行）
sig-forge forecast-walkforward BTC/USDT # L2 预测历史滚动评估
sig-forge trade BTC/USDT --confirm      # 分析 + L5 门控执行
```

`ask` vs `analyze --brief` vs `brief`：`ask` 省算力只读；`analyze --brief` 仍满血分析只压缩输出；`brief` 多币简报。

`news` 与 analyze 内新闻分离：analyze 用 RSS/`news_digest` 进 sentiment 权重；`sig-forge news` 才调 Gemini grounding。安装：`pip install -e ".[news-search]"`。

终端人类模式下 `analyze`/`trade` 会打印 L1→L4 阶段进度；`--json` 时进度走 stderr。`trade` 在 TTY 且非 `--confirm`/非 auto_confirm 时可交互 `y/N`（权威仍是 L5 `approval_id`）。Web `/ui` 以看图与 Alpha 面板为主。

实验性 YAML DAG 双轨（不替代 `analyze`/`trade`）：`sig-forge workflow list|validate|run`，默认图 `config/workflows/analyze.yaml`；`run --dry-run` 只校验拓扑。`sig-forge workflow compare analyze --symbol BTC/USDT` 共享 snapshot 后对照决策段与 analyze 关键字段（容差内 match 则 exit 0）。`bridge_paper` 仅 shadow/paper，禁止 live。

L3 插件由 `config/sigforge.yaml` 的 `research.plugins` 控制（默认 `hybrid`）。示范：`sig-forge admin news-digest BTC/USDT`。

## Alpha OS & Live Execution

研究 → 纸面 → testnet/live 的 alpha 闭环：

| 阶段 | 做什么 | 命令 |
|------|--------|------|
| **research** | 策略与预测质量评估 | `sig-forge pnl-backtest BTC/USDT` · `sig-forge forecast-walkforward BTC/USDT` |
| **paper** | 信号与 outcome 闭环 | `sig-forge analyze BTC/USDT` · `sig-forge admin outcomes` |
| **testnet/live** | Freqtrade 执行 + fill 回灌 | 见下方 |

纸面路径与 live 共用 SignalBridge 契约，但执行来源不同：`trade --paper` 的 OMS 路径经 FakeExchange 成交后写入 paper fill 并自动回灌 ledger `paper_alpha`；`workflow bridge_paper`（`mode=paper`）使用 snapshot mark-to-market `fill_price` 写入 paper fill，app 带 evaluation ledger 时自动回灌，必要时也可用 `admin fill-ingest` 手动补摄取；`mode=shadow` 仅记 intent + artifact。复盘用 `sig-forge paper timeline` / `sig-forge paper pnl` / `sig-forge paper compare-live`，`admin alpha-report` 亦含 `paper_alpha` 分层。

Testnet / live 流程：

```powershell
# 1. config/sigforge.yaml → execution.backend: freqtrade
# 2. 安装 Freqtrade（见 config/integrations.yaml）
pip install freqtrade

# 3. 启动 FT worker（CLI 打印命令，在项目根执行）
sig-forge admin freqtrade-start --testnet   # 或 --live

# 4. 回灌成交到 Evolution ledger
sig-forge admin fill-ingest

# 5. 查看 alpha 分层指标
sig-forge admin alpha-report
sig-forge admin alpha-report --json
```

相关 admin 命令：

```powershell
sig-forge admin alpha-report              # research / signal / paper / live alpha 汇总
sig-forge admin ops-gate                  # Live Alpha Go/No-Go 门禁；no_go 会软拦 testnet/live 新开仓
sig-forge admin execution-gap             # FT vs expected fill 明细（p50/p95）
sig-forge admin alpha-optimize            # 预览 regime 权重调整（需 live_alpha 样本）
sig-forge admin alpha-optimize --apply    # 写入权重（需 optimizer_auto_apply: true）
sig-forge admin weights-status            # 当前 council 席位权重 + 最近 patch
sig-forge admin fill-ingest               # SignalBridge fill → ledger
sig-forge admin freqtrade-backtest        # 包装 freqtrade backtesting
sig-forge admin freqtrade-health          # bridge 队列深度 + 进程模式
sig-forge admin freqtrade-start --testnet # 打印 FT 启动命令
sig-forge admin freqtrade-export BTC/USDT # 导出单次信号 JSON（调试）
```

**紧急 native fallback：** 当 `execution.backend=freqtrade` 且 FT 心跳超时、信号积压或 15 分钟内连续失败时，L5 自动切到 native CCXT 执行。默认 `native_fallback.allow_open=false`，**仅允许平仓类 intent**（close / stop_loss / take_profit 等），新开仓会被拒绝并写入 audit。详见 `config/sigforge.yaml` → `execution.native_fallback`。

Freqtrade 集成细节：`docs/freqtrade/setup.md`  
P0 testnet 运营 runbook（cron / 验收清单）：`docs/ops/p0-live-alpha-runbook.md`  
L1 crypto 数据源 / degraded（Coinglass · ETF · CryptoQuant）：`docs/ops/l1-crypto-data-providers.md`

## Prediction Engine（L2）

```powershell
# 训练 ml-direction（单 horizon）
sig-forge forecast-train BTC/USDT --horizon 12 --bars 300
sig-forge forecast-train-bootstrap BTC/USDT   # 无 artifact 时从 Hub OHLCV 引导训练
sig-forge forecast-compare-heuristic BTC/USDT # heuristic vs ml-direction 同窗对照

# 批量训练 multi_horizon 配置的全部 horizon
sig-forge forecast-train BTC/USDT --all-horizons

# 联合多 horizon 单模型（horizon_norm 特征，产出 *_joint.joblib）
sig-forge forecast-train BTC/USDT --joint --all-horizons

# 质量检查 + 自动重训
sig-forge forecast-retrain BTC/USDT
sig-forge admin forecast-eval --auto-retrain
sig-forge admin doctor BTC/USDT --model-health
sig-forge admin doctor --model-health-embedding          # 加载 BGE-M3 并 smoke encode
sig-forge admin doctor --model-health-runtime            # Kronos/TimesFM 真推理探针（较重，单独跑）

# 历史回放
sig-forge replay-backtest BTC/USDT --full
sig-forge pnl-backtest BTC/USDT
sig-forge pnl-backtest BTC/USDT --with-execution   # 含 L5 风控 + FakeExchange

# 定时重训（单次 tick 或阻塞循环）
sig-forge admin forecast-retrain-scheduler BTC/USDT --once
```

安装 ML 依赖：`pip install -e ".[dev,api,prediction,memory,timegpt,finrl,news]"`

**LLM 多后端：** `config/sigforge.yaml` → `llm.provider: openai|anthropic|ollama`；Ollama 默认 `http://127.0.0.1:11434/v1`（也可用 `OPENAI_BASE_URL`）。

## 新闻 RSS

`config/sigforge.yaml` 已预置 **12 条**精选 RSS（加密快讯 + 监管/宏观）。CPI 等宏观序列用 FRED API。启用采集：

```powershell
pip install -e ".[news]"    # feedparser
sig-forge admin doctor --news-feeds
sig-forge analyze BTC/USDT  # L2/L3 将使用真实标题
```

HTTP API 扩展：`POST /forecast/train` · `POST /forecast/walkforward` · `GET /forecast/quality` · `POST /forecast/retrain` · `POST /ledger/sync`

设计文档：`docs/superpowers/specs/2026-06-23-l2-prediction-engine-design.md`

## 运维工具

`sig-forge admin doctor` · `admin doctor --secrets` · `admin doctor --news-feeds` · `admin forecast-eval` · `admin backtest` · `admin leaderboard` · `admin alpha-report` · `admin fill-ingest` · `admin freqtrade-health` · …

## Install

```powershell
cd SigForge
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -e ".[dev,api,prediction,memory,news]"

copy .env.example .env
```

## Docker

```powershell
# 仅 SigForge
docker compose up sigforge --build

# SigForge + Freqtrade testnet（共享 ./data SignalBridge）
docker compose --profile freqtrade up --build
```

API 默认 `http://localhost:8000/ui/`，Web 仪表盘含 **Alpha OS** 面板（live α / excess vs BTC / execution gap）。

## 更多 CLI

```powershell
sig-forge brief BTC/USDT ETH/USDT
sig-forge tools list                 # 内部只读工具注册表
sig-forge agent seats                # council.json_seats + agent JSON
sig-forge analyze BTC/USDT --show-tools  # 打印 JSON 席位 tool_trace 摘要
sig-forge admin outcomes
sig-forge admin leaderboard
sig-forge admin freqtrade-export BTC/USDT --out data/freqtrade_signal.json
sig-forge admin finrl-experiment --json
```

## Universe（全币种选择）

```powershell
sig-forge universe refresh              # 从交易所拉全市场并过滤
sig-forge universe list --mode universe --limit 50
sig-forge universe stats
sig-forge universe list --search SOL --mode universe
```

`config/sigforge.yaml` → `universe.mode`: `single` | `universe` | `watchlist`  
Web UI：`/ui/` 顶栏可切换 **自选 / 全市场** 币种列表。

## Factor Lab（因子 MVP）

```powershell
sig-forge factor compute --profile factor_research --limit 50
sig-forge factor rank --profile universe_momentum --top 20
sig-forge factor ic --horizon 4h --window 30d
sig-forge factor report --factor return_7d --horizon 4h --window 30d
sig-forge factor correlate --profile factor_research --window 30d
sig-forge factor leaderboard --profile factor_research --save
sig-forge factor mine --profile factor_research   # GP 挖掘；默认 ingest 写入 panel + IC
sig-forge factor portfolio-backtest --profile universe_momentum --top 5 --horizon 4h
sig-forge scan --profile universe_momentum --dry-run
```

自动化流水线见 `scripts/daily_factor_pipeline.ps1` 与 `docs/ops/factor-pipeline-cron.md`。

数据落盘：`data/factor_panel.db`（因子值、forward return、IC 汇总）；`data/factor_leaderboard.json`（因子榜单缓存）。

`admin alpha-report` 现含 **样本进度**（距离 50 笔 live_alpha + soak 天数）；`--push-feishu` 推送进度卡片。

顶层 `backtest` / `doctor` 等仍可用（legacy 别名）。

## HTTP API

```powershell
sig-forge serve                         # 推荐：内置 uvicorn + 可选后台 alert watch（API/observation runtime，不自动交易）
# 或
uvicorn sigforge.api.app:app --reload
```

可选鉴权：在 `.env` 设置 `SIGFORGE_API_KEY` 后，除 `/health`、`/metrics`、`/ui/*` 外需 `Authorization: Bearer <key>` 或 `X-API-Key` 头。

常用端点：`POST /analyze` · `GET /ohlcv` · `GET /symbols` · `POST /watch/once` · `GET /alerts/history` · `GET /signals/summary`

## Binance Trading Environments

SigForge keeps three independent Binance environments. Environment is a
first-class selector (never guessed from an endpoint or a testnet flag):

| Env | CLI | Endpoint | Credential env vars |
| --- | --- | --- | --- |
| MAINNET / LIVE | `serve-trading --env mainnet --confirm-live` | `fapi.binance.com` | `BINANCE_MAINNET_API_KEY` / `BINANCE_MAINNET_API_SECRET` (legacy: `BINANCE_API_KEY` / `BINANCE_API_SECRET`) |
| DEMO | `serve-trading --env demo` | `demo-fapi.binance.com` | `BINANCE_DEMO_API_KEY` / `BINANCE_DEMO_API_SECRET` |
| CLASSIC TESTNET (RETIRED / FAIL-CLOSED) | `serve-trading --env testnet` → deprecation error (rc=3) | `testnet.binancefuture.com`（不再可达） | `BINANCE_TESTNET_API_KEY` / `BINANCE_TESTNET_API_SECRET`（无需配置） |

Fail-closed rules:

- No default environment: `serve-trading` without `--env` (and without legacy
  `--mode`) refuses to start.
- Demo/Testnet never read `BINANCE_API_KEY` (no cross-environment shadowing).
- Mainnet requires `--confirm-live`; detecting a mainnet key is not confirmation.
- `--mode live|testnet` remains as a legacy alias and must agree with `--env`.

See `docs/superpowers/specs/2026-08-07-binance-multi-env-credential-isolation-audit.md`.

## Configuration

| File | Purpose |
|------|---------|
| `config/sigforge.yaml` | Exchange, forecast models, prediction, memory, **universe** |
| `config/integrations.yaml` | External services registry (no secrets) |
| `config/README.md` | Which file to edit for keys vs toggles vs paths |
| `config/sigforge_risk.yaml` | Hard risk limits |
| `config/sigforge_regime_weights.yaml` | Per-regime agent weights |

关键配置块：

```yaml
forecast:
  models: [heuristic, structural, ml-direction, macro-timesfm, kronos-small]
  prediction:
    feature_set: extended
    feature_store_enabled: true
    retrain:
      min_evaluated: 50
      accuracy_threshold: 0.52
  multi_horizon:
    enabled: true
    horizons: [6, 12, 24]

memory:
  backend: chroma   # memory | chroma
  chroma_path: sigforge_chroma

evolution:
  schools_enabled: false   # true → L4 技术分析师切换为 Livermore 学派

alpha:
  enabled: true
  min_edge_bps: 8          # signal gate 最小 edge

execution:
  backend: paper           # paper | native | freqtrade
  freqtrade:
    signal_bridge: data/sigforge_signals.db
    strategy: SigForgeSignalStrategy
  native_fallback:
    enabled: true
    allow_open: false      # fallback 时禁止新开仓
```

## Architecture

```
L1 Data → L2 Forecast (左脑, Regime Router) → L3 Research → L4 Council → L5 Execution
              ↑ L3.5 Scenario (MiroFish-lite)
         Feature Store · L6 Chroma Memory · L7 Evolution / Retrain
```

详见 `docs/superpowers/specs/2026-06-22-sigforge-strategy-v2.md`。

## Tests

```powershell
pytest -q
```

## License

MIT
