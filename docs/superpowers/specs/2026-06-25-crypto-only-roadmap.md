# SigForge 仅 Crypto 路线图

**日期:** 2026-06-25  
**状态:** 已确认（用户选择「仅 Crypto」）  
**前置:** `2026-06-25-alpha-os-dual-engine-design.md`  
**非目标:** A 股/期货、QuantConnect/聚宽 级通用量化平台、多租户 SaaS

---

## 1. 战略结论

| 问题 | 答案 |
|------|------|
| SigForge 是什么？ | **Crypto Alpha OS** — 分析 → 信号门控 → Freqtrade 执行 → live α 验证 |
| 对标谁？ | **不对标** QuantConnect / 聚宽；对标目标是 **可持续 Crypto 超额收益（经 testnet/live 验证）** |
| 外包什么？ | 机构级通用回测平台、多资产数据湖、A 股生态 → **不做 / 不接** |
| 自建什么？ | Live alpha 闭环、FT 执行保真、L1 Crypto 数据、轻量多币、云 7×24 |

**分工原则：**

```
SigForge  = 大脑 + Alpha 运营（L1–L4, L7, Policy Shell）
Freqtrade = 肌肉（回测 + testnet/live 撮合）
云 VPS    = 算力 + 磁盘 + 7×24 常驻
QC/聚宽   = 不使用
```

---

## 2. SigForge 应自己补的 5 项

### P0-1 Live Alpha 样本与运营闭环

**目标:** 用数据回答「这个 edge 在实盘路径上是否仍为正」，而非只看 walk-forward。

| 动作 | 命令 / 配置 |
|------|-------------|
| 启用 Alpha 模块 | `alpha.enabled: true` |
| Freqtrade 执行 | `execution.backend: freqtrade` |
| 定时回灌成交 | cron: `sig-forge admin fill-ingest` |
| 每日看板 | `sig-forge admin alpha-report` |
| 执行损耗 | `sig-forge admin execution-gap` |
| 衰减监控 | `alpha.decay_metric: ic`（或 `hit_rate`） |
| 基准对比 | `alpha.benchmark: btc_buy_hold` |

**过关门槛（testnet → 考虑 live 小资金）:**

- `live_alpha` 样本 ≥ **50** 笔（与 `evolution.optimizer_min_trades` 对齐）
- `excess_alpha_bps` 相对 BTC buy-hold 为正（滚动 30 天）
- `decay` 未触发 `decay_halt_threshold`（默认 -0.05）
- `execution-gap` p50 可接受（建议 < 15 bps，按你品种调）

---

### P0-2 执行保真度（Freqtrade 为主）

**目标:** 信号发出 ≠ 成交；gap 必须可度量、可告警。

| 动作 | 说明 |
|------|------|
| Bridge 共享盘 | SigForge 与 FT 同机同 `data/sigforge_signals.db` |
| 健康检查 | `sig-forge admin freqtrade-health` |
| 回测对照 | `sig-forge admin freqtrade-backtest` |
| Native fallback | `native_fallback.allow_open: false`（仅减仓） |
| Docker 栈 | `docker compose --profile freqtrade up -d --build` |

**过关门槛:**

- 连续 **14 天** testnet：无 bridge 积压 > `max_pending_age_sec`
- FT 心跳超时未触发 fallback，或 fallback 有 audit 记录
- 回测 Sharpe/回撤与 `alpha-report` 方向一致（不要求数值完全一致）

---

### P1-3 L1 Crypto 数据加深

**目标:** 提升 L2/L4 edge 原料质量；不造 QC 级数据湖。

| 优先级 | 数据源 | 配置 / 环境 |
|--------|--------|-------------|
| 高 | Binance 永续 OHLCV + funding + OI | 默认已接 |
| 高 | Coinglass 衍生品/链上 | `COINGLASS_API_KEY`，`derivatives_extra_enabled: true` |
| 中 | DeFi 多链 | `defi_enabled: true`，`defi_chains` |
| 中 | RSS 新闻 | `news_feeds`，`pip install -e ".[news]"` |
| 低 | Kronos/TimesFM 本地 GPU | 云上按小时开 GPU；日常 `enabled: false` |

**过关门槛:**

- `sig-forge forecast-walkforward BTC/USDT` 优于 heuristic baseline
- `layer_health` 在云上稳定通过（或见 §5 云配置放宽策略）

---

### P1-4 轻量多标的（非 Universe 工厂）

**目标:** 3–5 个主流永续并行，不做 200+ 币扫描。

| 动作 | 说明 |
|------|------|
| 配置 symbol 列表 | `symbols: [BTC/USDT, ETH/USDT, SOL/USDT, ...]` |
| 批量简报 | `sig-forge brief BTC/USDT ETH/USDT SOL/USDT` |
| Watch 扫描 | `alerts.scan_mode: lite` 控制 API 成本 |
| FT 多币 | Freqtrade `pair_whitelist` 与 SigForge symbols 对齐 |

**不做:** 动态 universe、因子 IC 面板、全市场 batch backtest 调度。

**过关门槛:**

- 至少 **3** 个币有独立 `live_alpha` 子样本或可分 symbol 报表
- 组合级资金上限遵守 `live_capital_max_usdt`

---

### P1-5 云部署与可观测

**目标:** 本机关机 72h，testnet 仍 ingest + 告警。

| 组件 | 建议 |
|------|------|
| 规格 | 4 vCPU / 8 GB RAM / 80 GB 数据盘（L1 标准） |
| 地域 | 新加坡 / 东京 / 香港（低 Binance 延迟） |
| 部署 | `docker compose --profile freqtrade up -d --build` |
| 持久化 | 挂载 `./data`、`./config` |
| 入口 | `http://<云IP>:8000/ui/`（生产建议 Nginx + HTTPS） |
| 告警 | `alerts.run_on_serve: true` + 飞书 |
| 密钥 | `.env`：`BINANCE_*`、`SIGFORGE_API_KEY`、`OPENAI_*`（可选） |

**过关门槛:**

- 云机重启后 compose 自动拉起
- `/alpha/report`、`/alpha/execution-gap` API 可从本机远程访问

---

## 3. 应外包 / 不自己做的 5 项

| # | 能力 | 处理 | 理由 |
|---|------|------|------|
| 1 | 通用多资产数据湖 | **不做** | Crypto 用 API 按需拉取即可 |
| 2 | 机构级事件驱动回测 | **交给 Freqtrade** | 已集成；SigForge 保留 `pnl-backtest` 作辅助 |
| 3 | A 股 / 期货 / 期权 | **不接** | 换赛道，与仅 Crypto 战略冲突 |
| 4 | 多租户 SaaS / 策略广场 | **不做** | 个人 Alpha OS 定位 |
| 5 | 合规审计 / 全经纪商生态 | **不做** | 自托管 + Binance；规模上来再议 |

---

## 4. 90 天执行计划

### Phase 0 — 环境就绪（第 1–2 周）

- [ ] 云 VPS 开通，安装 Docker + git clone
- [ ] 复制 `.env.example` → `.env`，填入 testnet API Key
- [ ] `execution.backend: freqtrade`，`testnet: true`
- [ ] `docker compose --profile freqtrade up -d --build`
- [ ] 浏览器验证 `http://<云IP>:8000/ui/` Alpha 面板
- [ ] cron：`fill-ingest` 每 5–15 分钟

### Phase 1 — Testnet Soak（第 3–6 周）

- [ ] `alerts.run_on_serve: true`，飞书告警通
- [ ] 每日 `admin alpha-report` 记录（表格或脚本）
- [ ] 每周 `admin execution-gap` + `freqtrade-health`
- [ ] `forecast-walkforward` 主币达标后，扩到 2–3 币
- [ ] 目标：`live_alpha` 样本向 50 笔推进

### Phase 2 — 执行与数据加固（第 7–10 周）

- [ ] `admin freqtrade-backtest` 与 live 指标对照
- [ ] 有 Coinglass Key 则打开衍生品加深
- [ ] 调 `alpha.min_edge_bps` / 风控 `sigforge_risk.yaml`
- [ ] 评估 `alpha-optimize --apply`（仅当 `optimizer_dry_run: false` 且样本够）

### Phase 3 — Go/No-Go（第 11–12 周）

- [ ] 对照 §2 P0-1 / P0-2 门槛
- [ ] **Go:** 小资金 live + `live_capital_max_usdt` 硬顶
- [ ] **No-Go:** 回到 L2 数据 / edge 参数 / FT 配置，延长 testnet

---

## 5. 推荐配置档

### 5.1 云上标准（`config/sigforge.cloud.yaml` 建议内容）

在 `sigforge.yaml` 基础上覆盖：

```yaml
# 分析仍用 mainnet 数据；testnet 仅执行
testnet: true
data_market_mode: mainnet

symbols:
  - BTC/USDT
  - ETH/USDT
  - SOL/USDT

forecast:
  models:
    - heuristic
    - structural
    - ml-direction
  kronos:
    enabled: false
  timesfm:
    enabled: false
  scenario:
    enabled: true
    max_agents: 12
    run_only_when_news: true

memory:
  embedding_backend: openai   # 无 GPU 时用 API；或 fake 省资源

layer_health:
  enabled: true
  min_data_quality_score: 70
  require_scenario_when_enabled: false   # news 空时允许跳过
  require_memory_operational: false      # 云上可先弱化

alpha:
  enabled: true
  min_edge_bps: 8
  decay_metric: ic

execution:
  backend: freqtrade
  freqtrade:
    enabled: true
    signal_bridge: data/sigforge_signals.db
  native_fallback:
    enabled: true
    allow_open: false

alerts:
  enabled: true
  run_on_serve: true
  scan_mode: lite
```

> 注：仓库尚未内置 `sigforge.cloud.yaml`；上云时可复制为 `config/sigforge.yaml`（或备份原文件后覆盖），Docker 已挂载 `./config`。

### 5.2 低内存云机（2C4G）

```yaml
forecast:
  models: [heuristic, structural, ml-direction]
scenario:
  enabled: false
memory:
  backend: memory
  embedding_backend: fake
layer_health:
  enabled: true
  min_data_quality_score: 60
  require_ml_direction_ok: false
  require_memory_operational: false
  require_scenario_when_enabled: false
```

依赖：`pip install -e ".[api,news,prediction]"`（不装 memory/finrl）。

---

## 6. 命令检查清单

### 每日（自动化或 2 分钟手动）

```powershell
sig-forge admin fill-ingest
sig-forge admin alpha-report
```

### 每周

```powershell
sig-forge admin execution-gap
sig-forge admin freqtrade-health
sig-forge forecast-walkforward BTC/USDT
sig-forge admin doctor BTC/USDT --model-health
```

### 里程碑前

```powershell
sig-forge admin freqtrade-backtest
sig-forge admin alpha-report --json
sig-forge admin alpha-optimize          # 预览，不 apply
```

### 远程 API（本机控制台）

```powershell
curl -H "Authorization: Bearer $env:SIGFORGE_API_KEY" http://<云IP>:8000/alpha/report
curl -H "Authorization: Bearer $env:SIGFORGE_API_KEY" http://<云IP>:8000/alpha/execution-gap
```

### Docker 运维

```powershell
docker compose --profile freqtrade ps
docker compose --profile freqtrade logs -f freqtrade
docker compose --profile freqtrade restart
```

---

## 7. 风险与边界

1. **不保证盈利** — 路线图目标是 **可验证的流程**，不是收益承诺。
2. **样本量** — 50 笔 live_alpha 仅是下限；Crypto 波动大，建议 100+ 再加大资金。
3. **API Key** — testnet 与 live 分 Key；live 启用 IP 白名单时绑定云机 egress IP。
4. **fallback** — `allow_open: false` 为安全默认；紧急开仓需显式改配置并审计。
5. **成本** — OpenAI embedding/scenario 按量计费；lite 配置可关 scenario 降本。

---

## 8. 成功定义（12 周后）

| 维度 | 标准 |
|------|------|
| 运营 | 云 7×24 运行 ≥ 60 天，无 unexplained 断线 > 24h |
| Alpha | `excess_alpha_bps` 滚动为正或可归因改进 |
| 执行 | `execution-gap` 稳定可解释 |
| 范围 | 3+ 主流币 testnet 有记录 |
| 战略 | 未投入 A 股/QC 平台化建设 |

---

## 9. 相关文档

- Alpha OS 设计：`2026-06-25-alpha-os-dual-engine-design.md`
- Freqtrade 集成：`docs/freqtrade/setup.md`
- 上云方案：见对话「多种上云方案」；本路线图以 **方案 A（单机 VPS）** 为默认
