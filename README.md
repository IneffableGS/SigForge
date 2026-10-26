# SigForge

**Crypto Alpha OS** — 分析 + alpha 闭环 + Freqtrade live 执行；左脑时序预测、右脑叙事研究、多 Agent 合议决策。

**Data policy (Option A):** `analyze` / `brief` / `forecast-walkforward` 始终使用 **mainnet** 行情；测试执行使用 **Binance Demo Trading**（`--env demo`），classic testnet 已退役（fail-closed）。

> **Risk notice:** For research and education only. Live trading carries risk of loss.

## 交易仪表盘与开仓提醒

```powershell
sf serve                         # API/observation runtime（/health、/metrics、心跳、可选 alert watch、freqtrade fill-ingest）；不启动 trading loop，不自动下单
sf serve --no-watch              # 仅 Web runtime（不启动 alert watch）
sf serve-trading --env demo       # Trading runtime (DEMO profile, demo-fapi.binance.com, demo credentials)
sf serve-trading --env testnet    # DEPRECATED / FAIL-CLOSED（classic testnet 已退役；请用 --env demo）
sf serve-trading --env mainnet --confirm-live   # LIVE runtime (fapi.binance.com, mainnet credentials + live gate)
sf watch                         # 独立告警守护进程（30 分钟轮询）
sf watch --once --push           # 手动跑一轮并推送飞书
sf analyze BTC/USDT -t 15m       # 指定 K 线周期
sf dashboard                     # 终端 TUI（需 pip install sigforge[dashboard]）
```

> `sf serve` 是 **API / observation runtime**，不是自动策略循环：
> 它启动 FastAPI（`/health`、`/metrics`、`/ui` 等）、心跳文件写入，并可选启动
> alert watch（信号扫描，只发分析/告警消息，不产生订单）与 freqtrade fill-ingest
> （当 profile 启用 freqtrade backend 时）。**不会自动产生 TradeIntent、不会自动下单、
> 不启动 trading loop、不自动执行 Startup Recovery。** 交易触发只能通过显式 API
> 入口（如 `POST /trade`）或显式 CLI 命令完成。

浏览器打开 `http://127.0.0.1:8000/ui/` 查看旧版 Lightweight Charts 仪表盘（`src/sigforge/ui/static`）。

### Web 前端（React）

`frontend/` 是主力 Web 前端（React 19 + Vite + Tailwind），通过 `/api/*` bridge 读后端：

```powershell
sf serve                                  # 后端 :8000
cd frontend; npm install; npm run dev     # 前端 :3000，/api 代理到 :8000
```

后端设置了 `SIGFORGE_API_KEY` 时，把同一个 key 写入 `frontend/.env.local` 的
`VITE_SIGFORGE_API_KEY`（参考 `frontend/.env.example`）。`/api/*` 的读请求公开，写操作（kill switch、
生产执行授权签发/撤销等）必须带 key。Vite 会把这个值编进前端包，只适合本机单用户部署。

`config/sigforge.yaml` → `alerts.scan_mode: lite|full`：`lite` 先用 MA20+RSI 预筛再跑完整 analyze，节省 API 调用。

## 三个主命令

```powershell
sf ask "BTC funding 怎样"   # 轻量只读摘要（不跑满血 L2–L4，不交易）
sf news BTC/USDT             # 按币实时搜网（Gemini grounding；需 GOOGLE_API_KEY）
sf analyze BTC/USDT              # 决策仪表盘（分析管线：数据→预测→研究→决策，含 RSS 新闻权重，不执行）
sf forecast-walkforward BTC/USDT # 预测层历史滚动评估
sf trade BTC/USDT --confirm      # 分析 + 执行层门控执行
```

`ask` vs `analyze --brief` vs `brief`：`ask` 省算力只读；`analyze --brief` 仍满血分析只压缩输出；`brief` 多币简报。

`news` 与 analyze 内新闻分离：analyze 用 RSS/`news_digest` 进 sentiment 权重；`sf news` 才调 Gemini grounding。安装：`pip install -e ".[news-search]"`。

终端人类模式下 `analyze`/`trade` 会打印分析管线各阶段进度；`--json` 时进度走 stderr。`trade` 在 TTY 且非 `--confirm`/非 auto_confirm 时可交互 `y/N`（权威仍是 L5 `approval_id`）。Web `/ui` 以看图与 Alpha 面板为主。

实验性 YAML DAG 双轨（不替代 `analyze`/`trade`）：`sf workflow list|validate|run`，默认图 `config/workflows/analyze.yaml`；`run --dry-run` 只校验拓扑。`sf workflow compare analyze --symbol BTC/USDT` 共享 snapshot 后对照决策段与 analyze 关键字段（容差内 match 则 exit 0）。`bridge_paper` 仅 shadow/paper，禁止 live。

研究层插件由 `config/sigforge.yaml` 的 `research.plugins` 控制（默认 `hybrid`）。示范：`sf admin news-digest BTC/USDT`。

## Alpha OS & Live Execution

研究 → 纸面 → testnet/live 的 alpha 闭环：

| 阶段 | 做什么 | 命令 |
|------|--------|------|
| **research** | 策略与预测质量评估 | `sf pnl-backtest BTC/USDT` · `sf forecast-walkforward BTC/USDT` |
| **paper** | 信号与 outcome 闭环 | `sf analyze BTC/USDT` · `sf admin outcomes` |
| **testnet/live** | Freqtrade 执行 + fill 回灌 | 见下方 |

纸面路径与 live 共用 SignalBridge 契约，但执行来源不同：`trade --paper` 的 OMS 路径经 FakeExchange 成交后写入 paper fill 并自动回灌 ledger `paper_alpha`；`workflow bridge_paper`（`mode=paper`）使用 snapshot mark-to-market `fill_price` 写入 paper fill，app 带 evaluation ledger 时自动回灌，必要时也可用 `admin fill-ingest` 手动补摄取；`mode=shadow` 仅记 intent + artifact。复盘用 `sf paper timeline` / `sf paper pnl` / `sf paper compare-live`，`admin alpha-report` 亦含 `paper_alpha` 分层。

Testnet / live 流程：

```powershell
# 1. config/sigforge.yaml → execution.backend: freqtrade
# 2. 安装 Freqtrade（见 config/integrations.yaml）
pip install freqtrade

# 3. 启动 FT worker（CLI 打印命令，在项目根执行）
sf admin freqtrade-start --testnet   # 或 --live

# 4. 回灌成交到 Evolution ledger
sf admin fill-ingest

# 5. 查看 alpha 分层指标
sf admin alpha-report
sf admin alpha-report --json
```

相关 admin 命令：

```powershell
sf admin alpha-report              # research / signal / paper / live alpha 汇总
sf admin ops-gate                  # Live Alpha Go/No-Go 门禁；no_go 会软拦 testnet/live 新开仓
sf admin execution-gap             # FT vs expected fill 明细（p50/p95）
sf admin alpha-optimize            # 预览 regime 权重调整（需 live_alpha 样本）
sf admin alpha-optimize --apply    # 写入权重（需 optimizer_auto_apply: true）
sf admin weights-status            # 当前 council 席位权重 + 最近 patch
sf admin fill-ingest               # SignalBridge fill → ledger
sf admin freqtrade-backtest        # 包装 freqtrade backtesting
sf admin freqtrade-health          # bridge 队列深度 + 进程模式
sf admin freqtrade-start --testnet # 打印 FT 启动命令
sf admin freqtrade-export BTC/USDT # 导出单次信号 JSON（调试）
```

**紧急 native fallback：** 当 `execution.backend=freqtrade` 且 FT 心跳超时、信号积压或 15 分钟内连续失败时，执行层自动切到 native CCXT 执行。默认 `native_fallback.allow_open=false`，**仅允许平仓类 intent**（close / stop_loss / take_profit 等），新开仓会被拒绝并写入 audit。详见 `config/sigforge.yaml` → `execution.native_fallback`。

Freqtrade 集成细节：`docs/freqtrade/setup.md`  
testnet 运营 runbook（cron / 验收清单）：`docs/ops/p0-live-alpha-runbook.md`  
数据层 crypto 数据源 / degraded（Coinglass · ETF · CryptoQuant）：`docs/ops/l1-crypto-data-providers.md`

## Prediction Engine（L2）

```powershell
# 训练 ml-direction（单 horizon）
sf forecast-train BTC/USDT --horizon 12 --bars 300
sf forecast-train-bootstrap BTC/USDT   # 无 artifact 时从 Hub OHLCV 引导训练
sf forecast-compare-heuristic BTC/USDT # heuristic vs ml-direction 同窗对照

# 批量训练 multi_horizon 配置的全部 horizon
sf forecast-train BTC/USDT --all-horizons

# 联合多 horizon 单模型（horizon_norm 特征，产出 *_joint.joblib）
sf forecast-train BTC/USDT --joint --all-horizons

# 质量检查 + 自动重训
sf forecast-retrain BTC/USDT
sf admin forecast-eval --auto-retrain
sf admin doctor BTC/USDT --model-health
sf admin doctor --model-health-embedding          # 加载 BGE-M3 并 smoke encode
sf admin doctor --model-health-runtime            # Kronos/TimesFM 真推理探针（较重，单独跑）

# 历史回放
sf replay-backtest BTC/USDT --full
sf pnl-backtest BTC/USDT
sf pnl-backtest BTC/USDT --with-execution   # 含执行层风控 + FakeExchange

# 定时重训（单次 tick 或阻塞循环）
sf admin forecast-retrain-scheduler BTC/USDT --once
```

安装 ML 依赖：`pip install -e ".[dev,api,prediction,memory,timegpt,finrl,news]"`

**LLM 多后端：** `config/sigforge.yaml` → `llm.provider: openai|anthropic|ollama`；Ollama 默认 `http://127.0.0.1:11434/v1`（也可用 `OPENAI_BASE_URL`）。

## 新闻 RSS

`config/sigforge.yaml` 已预置 **12 条**精选 RSS（加密快讯 + 监管/宏观）。CPI 等宏观序列用 FRED API。启用采集：

```powershell
pip install -e ".[news]"    # feedparser
sf admin doctor --news-feeds
sf analyze BTC/USDT  # 预测层/研究层将使用真实标题
```

HTTP API 扩展：`POST /forecast/train` · `POST /forecast/walkforward` · `GET /forecast/quality` · `POST /forecast/retrain` · `POST /ledger/sync`

设计文档：`docs/superpowers/specs/2026-06-23-l2-prediction-engine-design.md`

## 运维工具

`sf admin doctor` · `admin doctor --secrets` · `admin doctor --news-feeds` · `admin forecast-eval` · `admin leaderboard` · `admin alpha-report` · `admin fill-ingest` · `admin freqtrade-health` · …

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
# 仅 SigForge（docker-compose.yml）
docker compose up sigforge --build

# SigForge + Freqtrade testnet（共享 ./data SignalBridge）
docker compose --profile freqtrade up --build
```

API 默认 `http://localhost:8000/ui/`，Web 仪表盘含 **Alpha OS** 面板（live α / excess vs BTC / execution gap）。

## 更多 CLI

```powershell
sf brief BTC/USDT ETH/USDT
sf tools list                 # 内部只读工具注册表
sf agent seats                # council.json_seats + agent JSON
sf analyze BTC/USDT --show-tools  # 打印 JSON 席位 tool_trace 摘要
sf admin outcomes
sf admin leaderboard
sf admin freqtrade-export BTC/USDT --out data/freqtrade_signal.json
sf admin finrl-experiment --json
```

## Universe（全币种选择）

```powershell
sf universe refresh              # 从交易所拉全市场并过滤
sf universe list --mode universe --limit 50
sf universe stats
sf universe list --search SOL --mode universe
```

`config/sigforge.yaml` → `universe.mode`: `single` | `universe` | `watchlist`  
Web UI：`/ui/` 顶栏可切换 **自选 / 全市场** 币种列表。

## Factor Lab（因子 MVP）

```powershell
sf factor compute --profile factor_research --limit 50
sf factor rank --profile universe_momentum --top 20
sf factor ic --horizon 4h --window 30d
sf factor report --factor return_7d --horizon 4h --window 30d
sf factor correlate --profile factor_research --window 30d
sf factor leaderboard --profile factor_research --save
sf factor mine --profile factor_research   # GP 挖掘；默认 ingest 写入 panel + IC
sf factor portfolio-backtest --profile universe_momentum --top 5 --horizon 4h
sf scan --profile universe_momentum --dry-run
```

自动化流水线见 `scripts/daily_factor_pipeline.ps1` 与 `docs/ops/factor-pipeline-cron.md`。

数据落盘：`data/factor_panel.db`（因子值、forward return、IC 汇总）；`data/factor_leaderboard.json`（因子榜单缓存）。

`admin alpha-report` 现含 **样本进度**（距离 50 笔 live_alpha + soak 天数）；`--push-feishu` 推送进度卡片。

顶层 `backtest` / `doctor` 等仍可用（legacy 别名）。

## HTTP API

```powershell
sf serve                         # 推荐：内置 uvicorn + 可选后台 alert watch（API/observation runtime，不自动交易）
# 或
uvicorn sigforge.api.app:app --reload
```

鉴权（默认拒绝）：在 `.env` 设置 `SIGFORGE_API_KEY`。除 `/health`、`/metrics`、`/ui/*`、`/docs` 与 `/api/*` 的 GET 请求外，
所有请求都需要 `Authorization: Bearer <key>` 或 `X-API-Key` 头；`/api/*` 的写操作同样需要。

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
  schools_enabled: false   # true → 决策层技术分析师切换为 Livermore 学派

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

层的中文名、包名与命名规则见 `docs/architecture/naming-conventions.md`。

```
数据层 → 预测层 (Regime Router) → 研究层 → 决策层（决策委员会）→ 执行层
                     ↑ 情景层 (MiroFish-lite)
         Feature Store · 记忆层 (Chroma) · 进化层 (Evolution / Retrain)
```

详见 `docs/superpowers/specs/2026-06-22-sigforge-strategy-v2.md`。

## Tests & checks

```powershell
pytest -q tests/test_x.py::test_name     # 单个测试
pytest -q -n 8 --dist load --timeout=900 -m "not windows_only and not embedding_integration" --ignore=tests/test_tsfm_kronos_inference.py
pytest -q tests/characterization         # CLI / HTTP 外部接口快照
python -m sigforge.governance check      # 治理检查（Frozen Zone、架构边界、阈值不变量等）
ruff check src tests scripts             # lint
cd frontend; npm run build               # 前端类型检查 + 构建
```

开发约定、架构说明与禁止事项见 [CLAUDE.md](CLAUDE.md)；领域知识库见 `docs/system-knowledge/README.md`。

## License

MIT
