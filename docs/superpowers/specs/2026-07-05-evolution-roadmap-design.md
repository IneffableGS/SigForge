# SigForge 演进路线图（Obscura / Backtrader 对标 + AI 能力）

**日期:** 2026-07-05  
**状态:** 已确认（用户批准综合优先级建议）  
**前置:** `2026-06-25-crypto-only-roadmap.md`、`2026-06-25-alpha-os-dual-engine-design.md`  
**非目标:** 引入 Backtrader 作主回测引擎；接入 IB / Alpaca / MultiCharts；A 股 / QC 级通用平台

---

## 1. 战略结论（不变）

| 问题 | 答案 |
|------|------|
| SigForge 是什么？ | **Crypto Alpha OS** — L1–L4 分析 → 信号门控 → Freqtrade 执行 → L7 live α 验证 |
| 回测分工 | SigForge `pnl-backtest` / replay **辅助**；**Freqtrade 为执行级回测主引擎** |
| 外部参考项目 | **借鉴模式**，非整库替换 |

**分工原则：**

```
SigForge  = 大脑 + Alpha 运营（L1–L4, L7, Factor Lab）
Freqtrade = 肌肉（回测 + testnet/live 撮合）
Obscura   = 可选 L1 sidecar（动态网页数据，P2）
Backtrader= 仅工程模式参考（指标/Analyzer 接口），不引入依赖
```

---

## 2. 外部项目融入决策

### 2.1 Obscura（headless browser）

**结论:** P2 接入，作为 L1 可选 Provider sidecar。

| 能力 | 融入点 | 不做什么 |
|------|--------|----------|
| CDP / 并行 scrape / stealth | `layer1_data/sources/web_scrape.py`（新） | 替代 Binance/CCXT 主行情 |
| MCP 工具 | L3/L4 Agent 按需拉网页证据 | 无合规审查的社媒大规模爬取 |
| 低内存 sidecar | Docker `obscura serve :9222` | 与 RSS/DeFiLlama 重复建设 |

**接口草案:**

```
Obscura (9222) → WebScrapeProvider.fetch(url) → RawDocument
    → L3 Research / L4 Sentiment（与 news.py 同契约）
```

**门禁:** robots/ToS 审查、速率限制、本地缓存 TTL ≥ 15min。

### 2.2 Backtrader

**结论:** **不引入** Python 依赖；借鉴以下模式到 SigForge 现有回测栈：

| Backtrader 模式 | SigForge 落地位置 |
|-----------------|-------------------|
| Analyzer 插件（Sharpe、DrawDown、SQN） | `layer7_evolution/alpha/` 或 `application/pnl_backtest.py` 统一 metrics |
| 指标注册表 | `layer2_factor/registry.py` 扩展 TA 类因子 |
| 多周期对齐 | `replay_backtest.py` / walk-forward |
| 佣金/滑点模型 | 已有 `execution_backtest.py`；对照补 funding settlement |

---

## 3. AI / 量化能力演进（按优先级）

### P0 — Live Alpha 闭环（现在，与 crypto-only §2 对齐）

**目标:** 用实盘路径数据验证 edge，而非仅 walk-forward。

| 动作 | 命令 / 配置 |
|------|-------------|
| Alpha 模块 | `alpha.enabled: true` |
| Freqtrade 执行 | `execution.backend: freqtrade` |
| 定时回灌 | cron: `sig-forge admin fill-ingest` |
| 每日看板 | `sig-forge admin alpha-report` |
| 执行损耗 | `sig-forge admin execution-gap` |
| 衰减 | `alpha.decay_metric: ic` |
| 基准 | `alpha.benchmark: btc_buy_hold` |

**过关门槛:**

- `live_alpha` 样本 ≥ **50** 笔（建议 100+ 再加资金）
- 滚动 30 天 `excess_alpha_bps` 相对 BTC buy-hold 可解释
- testnet **14 天** soak：bridge 无积压、`execution-gap` p50 < 15 bps
- `decay` 未触发 `decay_halt_threshold`

### P1 — 近 term（数据 + 因子 + ML + Agent）

#### P1-a L1 Crypto 数据加深

| 优先级 | 数据源 | 说明 |
|--------|--------|------|
| 高 | Binance funding + OI | 默认已接 |
| 高 | Coinglass / 清算类 | `COINGLASS_API_KEY`；补 `liq_bias` 等衍生品因子 |
| 中 | DeFi 多链 | `defi_enabled: true` |
| 中 | RSS + 新闻 | 已有；与 P2 Obscura 互补 |

#### P1-b Auto Factor Mining（Factor Lab 扩展）

| 能力 | 实现方向 |
|------|----------|
| 符号回归 / GP | `gplearn` 或 PySR；IC 门禁后入库 |
| 中性化 | 对 BTC beta / OI 分层中性 |
| 单因子衰减 | rolling IC → leaderboard 自动降权 |
| CLI | `sig-forge factor mine`（默认 `--ingest` 写入 panel + IC） |

#### P1-c AI Alpha（L2 ML）

| 能力 | 实现方向 |
|------|----------|
| Purged / Embargo CV | walk-forward 防过拟合 |
| Regime-conditional 模型 | 绑定 `sigforge_regime_models.yaml` |
| Calibration 闭环 | 预测概率 → L4 权重 → live hit rate |
| Feature drift | 接入 alpha decay |

#### P1-d Multi-Agent（L4 Council）

| 能力 | 实现方向 |
|------|----------|
| 绩效加权投票 | 按 Agent 历史 hit rate 调权 |
| Agent 记忆 | L6 存论点 + outcome |
| 并行拉数 | Technical / Flow / Macro 异步 |
| 保持中心化 orchestrator | 不做分布式 swarm |

### P2 — 中期

| 项 | 说明 |
|----|------|
| Obscura L1 Provider | §2.1 sidecar + `web_scrape.py` |
| LLM hypothesis → backtest | L3 提出假设 → Factor IC → 自动报告 |
| Offline RL sizing | `fill-ingest` 成交 → CQL/IQL → L4 PM multiplier |
| Backtrader 式 Analyzers | 统一 Sharpe / maxDD / SQN 到 `alpha-report` |

**RL 约束:** Reward = Sharpe − λ·turnover − μ·drawdown；硬风控仍走 `sigforge_risk.yaml`；不直接 bypass L5。

### P3 — 可选 / 战略转向时

| 项 | 条件 |
|----|------|
| GNN Phase 1 | 相关矩阵 / lead-lag 图特征 → ML 输入 |
| GNN Phase 2 | GraphSAGE 币对共动图 |
| GNN Phase 3 | DeFi 协议依赖图 |
| TradFi broker（IB 等） | **仅**战略从 crypto-only 扩展时 |

---

## 4. Crypto 策略研究规范

### 4.1 优先策略类型（Crypto 特有 edge）

1. Funding / Basis（永续 funding、现货-永续基差）
2. Liquidation cascade（OI + 清算密度）
3. Regime switch（高/低 vol、趋势/震荡）
4. BTC lead-lag（主流 → 山寨）
5. Event-driven（宏观 FRED + Polymarket + 新闻）

### 4.2 标准研究流水线

```
假设 → factor compute/rank → IC + portfolio-backtest
     → forecast-walkforward → replay-backtest（含 fee/slippage/funding）
     → testnet 14d soak → alpha-report（≥50 live_alpha）
     → Go/No-Go → 小资金 live（live_capital_max_usdt）
```

### 4.3 Crypto 特有风险对策

| 风险 | 对策 |
|------|------|
| 24×7、无 gap | 以 funding 结算点划分样本 |
| 历史短、regime 多 | 分 regime 验证，避免单 bull 段过拟合 |
| 执行损耗 | 必跑 `execution-gap` |
| 数据/执行分离 | mainnet 数据 + testnet 执行（Option A） |

---

## 5. 明确不做

| 项 | 理由 |
|----|------|
| Backtrader 作主引擎 | 与 Freqtrade + 自建 replay 双轨，数值不一致 |
| IB / Alpaca / MultiCharts 接入 | crypto-only 战略；SigForge 已有 CCXT/Freqtrade |
| 200+ 币 universe 工厂 | 路线图 P1-4 限定 3–5 主流永续 |
| QC / 聚宽级通用平台 | 非目标 |
| 无 testnet 直接 live | 违反 Alpha OS 验证原则 |

### 5.1 第三方 API 参考（不接入）

| 平台 | API 费用 | 对 SigForge 价值 |
|------|----------|------------------|
| Interactive Brokers | API 免费；行情按品种（Crypto 实时免费） | 低（tradfi 向） |
| Alpaca | Basic 免费（IEX ~3%）；SIP $99/月 | 低（美股向） |
| MultiCharts | 软件订阅；非免费 API 服务 | 很低（桌面 tradfi） |

---

## 6. 执行顺序（与 90 天计划叠加）

现有 `2026-06-25-crypto-only-roadmap.md` §4 Phase 0–3 **继续有效**。本路线图在其上叠加：

| 周次 | 重点 |
|------|------|
| 现在–6 周 | **P0** testnet soak + fill-ingest + alpha-report |
| 7–10 周 | **P1** Coinglass、Factor mine 原型、Regime ML、Agent 加权 |
| 11–14 周 | **P2** Obscura POC、LLM→backtest 闭环、Offline RL 实验 |
| 战略扩展时 | **P3** GNN / TradFi |

---

## 7. 成功定义（12 周）

| 维度 | 标准 |
|------|------|
| P0 运营 | 云 7×24 ≥ 60 天；`live_alpha` ≥ 50 笔 |
| P0 Alpha | `excess_alpha_bps` 滚动可解释；decay 未 halt |
| P0 执行 | `execution-gap` p50 < 15 bps；bridge 稳定 |
| P1 研究 | Factor Lab 有 ≥1 条 GP/自动挖掘因子过 IC 门禁 |
| P1 ML | walk-forward 优于 heuristic baseline（主币） |
| 战略 | 未投入 Backtrader 替换、TradFi broker、QC 平台化 |

---

## 8. 相关文档

- 仅 Crypto 主路线图：`2026-06-25-crypto-only-roadmap.md`
- Alpha OS：`2026-06-25-alpha-os-dual-engine-design.md`
- Factor Lab：`2026-06-25-crypto-universe-factor-lab-design.md`
- Freqtrade：`docs/freqtrade/setup.md`
- P0 运营：`docs/ops/p0-live-alpha-runbook.md`
