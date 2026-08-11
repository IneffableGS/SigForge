# SigForge 配置目录

本目录集中存放**可提交**的配置；密钥只放在项目根目录的 `.env`（不要提交 git）。

## 文件一览

| 文件 | 用途 | 含密钥？ |
|------|------|----------|
| [`sigforge.yaml`](sigforge.yaml) | 主配置：交易所、L2 模型、数据源开关、memory、scenario | 否 |
| [`sigforge_risk.yaml`](sigforge_risk.yaml) | L5 硬风控限额 | 否 |
| [`sigforge_regime_weights.yaml`](sigforge_regime_weights.yaml) | 各 regime 下 Agent 权重 | 否 |
| [`sigforge_regime_models.yaml`](sigforge_regime_models.yaml) | Regime → L2 模型路由 | 否 |
| [`integrations.yaml`](integrations.yaml) | **外服注册表**：API 变量名、官网、付费等级、公开数据源 | 否 |
| [`sigforge.example.yaml`](sigforge.example.yaml) | canonical sigforge.yaml 的示例副本（从 sigforge.yaml 重生成；复制后按环境修改） | 否 |
| [`sigforge.cloud.yaml`](sigforge.cloud.yaml) | P0 testnet 云上推荐 profile | 否 |

## 我该改哪个文件？

| 想做什么 | 改哪里 |
|----------|--------|
| 填 Binance / OpenAI / CryptoQuant 等 Key | 根目录 `.env`（从 `.env.example` 复制） |
| 查有哪些 Key、是否付费、官网链接 | [`integrations.yaml`](integrations.yaml) 或 `sig-forge admin doctor --secrets` |
| 链上插件栈（BTC/ETH） | `sigforge.yaml` → `data_providers.onchain.providers` |
| ETH 链上 Key | `.env` → `ETHERSCAN_API_KEY` |
| 飞书应用机器人推送报告 | `.env` → `FEISHU_APP_ID` / `FEISHU_APP_SECRET` / `FEISHU_CHAT_ID` |
| 飞书群自定义机器人 Webhook（备用） | `.env` → `LARK_WEBHOOK_URL` |
| 换本地 embedding 模型 | `sigforge.yaml` → `memory.local_embedding_model` |
| Kronos 仓库路径 | `.env` → `KRONOS_REPO_PATH`，或依赖 `forecast.kronos.auto_clone` |
| Chroma 向量库路径 | `sigforge.yaml` → `memory.chroma_path`（相对 `data/`） |
| ml-direction 模型文件目录 | `sigforge.yaml` → `forecast.prediction.artifact_dir` |
| Alpha 门禁与 decay 阈值 | `sigforge.yaml` → `alpha` |
| L5 执行后端（paper / native / freqtrade） | `sigforge.yaml` → `execution.backend` |
| Freqtrade bridge 路径与策略名 | `sigforge.yaml` → `execution.freqtrade` |
| FT 心跳超时后的 native fallback | `sigforge.yaml` → `execution.native_fallback` |

## Alpha 与执行（`sigforge.yaml`）

### `alpha` — L7 Alpha Hub

| 字段 | 含义 |
|------|------|
| `enabled` | 是否启用 alpha 门禁与 metrics |
| `min_edge_bps` | signal gate 最小预期 edge（bps） |
| `decay_window_days` | rolling alpha decay 窗口（天） |
| `decay_halt_threshold` | decay 低于此值时 halt 新信号 |
| `decay_metric` | `ic`（Pearson IC）或 `hit_rate`（命中率 - 0.5） |
| `benchmark` | 对比基准：`btc_buy_hold` · `eth_buy_hold` · `zero` |

查看汇总：`sig-forge admin alpha-report`  
执行滑点明细：`sig-forge admin execution-gap`  
权重调优：`sig-forge admin alpha-optimize [--apply]`  
P0 testnet 运营清单：[`docs/ops/p0-live-alpha-runbook.md`](../docs/ops/p0-live-alpha-runbook.md)

### `execution` — L5 执行后端

| 字段 | 含义 |
|------|------|
| `backend` | `paper`（默认）· `native`（CCXT 直连）· `freqtrade`（SignalBridge） |
| `auto_confirm_modes` | 无需 `--confirm` 的模式列表 |

**`execution.freqtrade`**（`backend=freqtrade` 时生效）：

| 字段 | 含义 |
|------|------|
| `enabled` | 是否启用 FT bridge |
| `config_path` | FT JSON 配置（testnet/live 各一份，见 `freqtrade/user_data/config/`） |
| `strategy` | 策略类名（默认 `SigForgeSignalStrategy`） |
| `signal_bridge` | SQLite bridge 路径（SigForge 写 intent，FT 写 fill） |
| `heartbeat_sec` | FT 心跳写入间隔 |
| `process` | `managed`（SigForge 可管理）· `external`（自行启动 FT） |

**`execution.native_fallback`** — FT 失联时的紧急降级：

| 字段 | 含义 |
|------|------|
| `enabled` | 是否启用 fallback |
| `allow_open` | `false` 时仅允许平仓类 intent |
| `heartbeat_timeout_sec` | 无心跳则触发 |
| `max_pending_age_sec` | 与 pending 积压联合判断 |
| `max_failures_15min` | 15 分钟内失败次数阈值 |

```powershell
sig-forge admin freqtrade-health
sig-forge admin freqtrade-start --testnet
sig-forge admin fill-ingest
```

安装 Freqtrade：`pip install freqtrade`（或 `pip install -e ".[freqtrade]"`）。详见 [`integrations.yaml`](integrations.yaml) 与 [`docs/freqtrade/setup.md`](../docs/freqtrade/setup.md)。

## 密钥 vs 配置 vs 注册表

```
.env                 ← 只放 secret（API Key、Webhook URL）
config/sigforge.yaml ← 行为开关、模型名、路径（非敏感）
config/integrations.yaml ← 文档化外服清单（给人和 doctor 用）
```

## 常用命令

```powershell
copy .env.example .env
sig-forge admin doctor --secrets          # 哪些 Key 已填 / 未填
sig-forge admin doctor --model-health     # 模型与数据源注册状态
```

代码入口：`src/sigforge/core/config/settings.py`（`load_sigforge_settings`、`load_env_settings`）。
