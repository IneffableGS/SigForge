# Alpha OS + Dual-Engine Execution 设计规格

**日期:** 2026-06-25  
**状态:** Iteration 2 已实现（2026-06-25）  
**前置:** `2026-06-22-sigforge-strategy-v2.md`、`2026-06-23-l2-prediction-engine-design.md`  
**关联:** `freqtrade_export.py`、`ExecutionPipeline`、`EvaluationLedger`

---

## 1. 背景与目标

SigForge 当前定位为 **Crypto Analysis OS**，L7 已有 `EvaluationLedger`、`SignalOutcomeService`、`AgentLeaderboard`，但成功标准仍是「分析准不准」，而非「能否在实盘中产生可持续超额收益（alpha）」。

用户目标：

- 弥补相对开源/商业量化工具在 **执行保真度、alpha 工厂、数据深度、Agent 归因** 上的欠缺（不含产品化合规与分布式工程）
- **引入 alpha 作为第一性原理**，驱动 L2–L5 闭环
- 融合 **方案 A（Alpha-Centered Evolution）** 与 **方案 C 精华（Freqtrade 执行引擎）**，形成 **方案 D**

**已确认执行策略（选项 2）：**

> **Freqtrade 为 live 主执行引擎；SigForge Native（CCXT/Binance）仅作 emergency fallback。**

SigForge 保留 L1–L4 大脑与 L5 Policy Shell（风控、Protector、AlphaGate）；Freqtrade 负责高保真回测与 live 订单生命周期。

---

## 2. 产品定位调整

| 维度 | 原定位 | 新定位 |
|------|--------|--------|
| 一句话 | Crypto Analysis OS | **Crypto Alpha OS** |
| 核心问题 | 现在该不该关注？ | **这个 edge 经 live 验证是否仍为正？** |
| L5 角色 | 直接 CCXT 下单 | **Policy Shell + Freqtrade Engine** |
| 成功标准 | walk-forward > baseline | **testnet/live 超额 > BTC buy-hold，且 execution_gap 可控** |

**非目标（本 spec 不做）：**

- 多租户 SaaS、合规审计、K8s HA
- 高频 / 亚秒级执行
- In-process 嵌入 Freqtrade 内部模块（首版不做）
- Freqtrade 替换 L1–L4 或 L7
- 保证盈利

---

## 3. 架构概览

```mermaid
flowchart TB
    subgraph Brain["L1–L4 大脑（SigForge）"]
        L1[L1 Data]
        L2[L2 Forecast]
        L35[L3.5 Scenario]
        L3[L3 Research]
        L4[L4 Council + PM]
    end

    subgraph AlphaHub["L7 Alpha Hub（新增）"]
        Registry[AlphaRegistry]
        Metrics[AlphaMetrics]
        Decay[AlphaDecayMonitor]
        Gate[AlphaGate]
        Gap[ExecutionGapReport]
        Ledger[(EvaluationLedger 扩展)]
    end

    subgraph L5Policy["L5 Policy Shell（SigForge 保留）"]
        Risk[RiskEngine]
        Protect[Protector]
        Approve[ApprovalManager]
        Bridge[SignalBridge]
    end

    subgraph L5Engine["L5 Execution Engine"]
        FT[FreqtradeEngine<br/>主：回测 + live]
        Native[NativeEngine<br/>备：emergency fallback]
    end

    L1 --> L2 --> L4
    L35 --> L4
    L3 --> L4
    L2 --> AlphaHub
    L4 --> Gate
    Gate --> L5Policy
    L5Policy --> Bridge
    Bridge --> FT
    Bridge -.->|fallback| Native
    FT --> Gap
    Native --> Gap
    Gap --> Ledger
    Decay --> Gate
    Metrics --> Ledger
```

### 3.1 职责切分

| 组件 | 职责 | 不得下放给 Freqtrade |
|------|------|----------------------|
| L2/L3.5/L4 | Alpha 信号产生 | — |
| AlphaGate | 预期 edge > 成本才放行 | ✓ |
| RiskEngine | 仓位、日损、杠杆上限 | ✓ |
| Protector | 孤儿 SL/TP、熔断、API 失败计数 | ✓（监控 FT 账户） |
| ApprovalManager | 人工确认、超时 | ✓ |
| SignalBridge | 意图 → FT 可消费信号 | — |
| FreqtradeEngine | 回测、live 下单、部分成交 | — |
| NativeEngine | FT 宕机/API 全失败时降级下单 | — |
| Alpha Hub | 归因、衰减、execution_gap | ✓ |

---

## 4. 执行策略：选项 2 详细设计

### 4.1 模式矩阵

| 模式 | 主引擎 | Native 角色 |
|------|--------|-------------|
| `paper` | SigForge 内部 FakeExchange / shadow mark | 不参与 |
| `research` | Freqtrade backtesting | 不参与 |
| `testnet` | **Freqtrade testnet live** | parallel shadow（可选，记录 gap） |
| `live` | **Freqtrade mainnet live** | **emergency fallback only** |

### 4.2 Freqtrade 集成方式：Bridge Mode（进程隔离）

**不** in-process import Freqtrade。采用：

1. SigForge `trade` / `watch` 产生 `TradeIntent`
2. L5 Policy Shell 校验通过 → 写入 **SignalBridge**（SQLite：`data/sigforge_signals.db`）
3. Freqtrade 运行自定义 Strategy **`SigForgeSignalStrategy`**，轮询 bridge 表
4. FT 成交后写入 **FillBridge**（同库或 `data/sigforge_fills.db`）
5. SigForge `FillIngestService`  ingest → `EvaluationLedger` + `TradeOutcome` 事件

**Bridge 协议版本：** `sigforge-freqtrade-v2`（升级自现有 v1 export JSON）

### 4.3 Emergency Fallback 触发条件

Native CCXT 仅在 **同时满足** 以下条件时接管（可配置）：

| 条件 | 默认 |
|------|------|
| Freqtrade 进程心跳超时 | > 60s 无 heartbeat |
| SignalBridge 队列积压 | pending > 5 且 oldest > 120s |
| Freqtrade 连续下单失败 | ≥ 3 次 / 15min |
| 用户显式 `--native-fallback` | 强制 Native |

Fallback 行为：

- 仅允许 **reduce / close** 类 intent（不开新仓），除非 `execution.native_fallback_allow_open: true`
- 立即写 `ALERT` 事件 + 飞书告警
- L7 标记 `execution_engine=native_fallback` 供 alpha 归因

### 4.4 Protector 与 Freqtrade 共存

- Protector **继续运行**于 SigForge 进程，通过 CCXT **只读** Binance 账户状态
- 检测：FT 未挂 SL、重复持仓、日损熔断
- 检测到异常 → 写 bridge `force_reduce` intent 或触发 Native close-only fallback

---

## 5. L7 Alpha Hub

### 5.1 Alpha 分层定义

| 层级 | kind（Ledger） | 含义 | 数据源 |
|------|----------------|------|--------|
| research_alpha | `research_alpha` | 历史回测超额 | `pnl-backtest`、`freqtrade backtesting` |
| signal_alpha | `signal_alpha` | L4 方向正确性 | `SignalOutcomeService` |
| paper_alpha | `paper_alpha` | shadow 标记收益 | SignalBridge shadow 行 |
| live_alpha | `live_alpha` | 真实成交 PnL vs benchmark | FillBridge + exchange |
| execution_gap | `execution_gap` | FT sim vs live fill 偏差 | Dual track / backtest vs live |

**Benchmark 默认：** 同 horizon BTC buy-hold；可配置 `alpha.benchmark: btc_buy_hold | eth_buy_hold | zero`。

### 5.2 AlphaGate（L4/L5 门禁）

在 `PortfolioManagerAgent.decide()` 之后、`ExecutionPipeline.propose()` 之前插入：

```python
# 概念接口
class AlphaGate:
    def allow(self, *, expected_edge_bps: float, regime: str, symbol: str) -> AlphaGateResult: ...
```

**放行条件（默认，可配置）：**

- `expected_edge_bps >= alpha.min_edge_bps`（默认 8）
- 该 symbol/regime 的 `signal_decay_30d` 未低于 `alpha.decay_halt_threshold`（默认 -0.05 IC）
- Layer Health 全通过

**expected_edge_bps 来源：**

- L2 `direction_prob` 与 calibration 映射
- 减去估计成本：`fee_bps + slippage_bps + execution_gap_p50`

### 5.3 AlphaDecayMonitor

- 滚动窗口：7 / 30 / 90 天
- 指标：hit rate、IC（forecast vs forward return）、live_alpha bps
- 衰减触发：`optimizer` 降权、`forecast-retrain`、AlphaGate 收紧 `min_edge_bps`

### 5.4 CLI / API

| 命令 | 说明 |
|------|------|
| `sig-forge admin alpha-report` | 四层 alpha + execution_gap 汇总 |
| `sig-forge admin execution-gap` | FT backtest vs live 明细 |
| `GET /alpha/report` | API 同等能力 |
| `POST /ledger/sync` | 已有，扩展 sync fills |

---

## 6. SignalBridge 数据契约

### 6.1 表：`signal_intents`

| 字段 | 类型 | 说明 |
|------|------|------|
| id | INTEGER PK | |
| trace_id | TEXT | |
| symbol | TEXT | `BTC/USDT` |
| pair | TEXT | `BTCUSDT`（FT 格式） |
| intent_type | TEXT | open_long / open_short / close / reduce / reverse |
| side | TEXT | long / short / neutral |
| size_pct_equity | REAL | 来自 TradeIntent |
| stop_loss_pct | REAL | |
| take_profit_pct | REAL | |
| confidence | REAL | |
| regime | TEXT | |
| expected_edge_bps | REAL | AlphaGate 计算 |
| status | TEXT | pending / consumed / rejected / expired / shadow |
| engine_target | TEXT | freqtrade / native / shadow |
| created_at | TEXT ISO | |
| consumed_at | TEXT | |
| metadata | TEXT JSON | agent_votes, forecast_trend |

### 6.2 表：`fill_events`

| 字段 | 类型 | 说明 |
|------|------|------|
| id | INTEGER PK | |
| signal_intent_id | INTEGER FK | |
| trace_id | TEXT | |
| engine | TEXT | freqtrade / native |
| fill_price | REAL | |
| amount | REAL | |
| fee_usdt | REAL | |
| slippage_bps | REAL | |
| success | BOOL | |
| raw | TEXT JSON | FT order dict |
| filled_at | TEXT | |

---

## 7. Freqtrade 侧

### 7.1 目录布局

```
freqtrade/
  user_data/
    strategies/
      SigForgeSignalStrategy.py
    config/
      sigforge_testnet.json
      sigforge_live.json
```

### 7.2 Strategy 行为

- `timeframe` 与 SigForge `default_timeframe` 对齐（默认 1h）
- 每个 candle 或 `process_only_new_candles=False` + 定时 tick：读 `signal_intents` where status=pending
- 映射 FT：`enter_long` / `enter_short` / `exit` / custom reduce
- 消费后更新 status=consumed，写 fill_events
- **不** 在 Strategy 内做 alpha 研究 — 仅执行

### 7.3 运维

| 命令 | 说明 |
|------|------|
| `sig-forge admin freqtrade-backtest` | 包装 `freqtrade backtesting --strategy SigForgeSignalStrategy` |
| `sig-forge admin freqtrade-start` | 启动 FT worker（testnet/live） |
| `sig-forge admin freqtrade-health` | 心跳 + 队列深度 |

Docker Compose 可选增加 `freqtrade` service，共享 `./data` volume。

---

## 8. 配置

### 8.1 `config/sigforge.yaml` 新增块

```yaml
alpha:
  enabled: true
  min_edge_bps: 8
  decay_window_days: 30
  decay_halt_threshold: -0.05
  benchmark: btc_buy_hold

execution:
  backend: freqtrade          # freqtrade | native | paper
  auto_confirm_modes: [paper]
  freqtrade:
    enabled: true
    config_path: freqtrade/user_data/config/sigforge_live.json
    strategy: SigForgeSignalStrategy
    signal_bridge: data/sigforge_signals.db
    heartbeat_sec: 30
    process: managed          # managed | external（用户自启 FT）
  native_fallback:
    enabled: true
    allow_open: false         # fallback 默认仅 close/reduce
    heartbeat_timeout_sec: 60
    max_pending_age_sec: 120
    max_failures_15min: 3

evolution:
  optimizer_dry_run: true     # live 样本 ≥ optimizer_min_trades 后可改 false
  optimizer_min_trades: 20    # 选项 2 建议提高至 20
```

### 8.2 Settings 模型

新增 `AlphaSettings`、`ExecutionFreqtradeSettings`、`NativeFallbackSettings`，扩展 `ExecutionSettings.backend`。

---

## 9. 数据深度（alpha 驱动）

仅为 alpha 验证加深，每源需过 **alpha A/B**：

| 优先级 | 数据源 | 验收 |
|--------|--------|------|
| P0 | Coinglass funding/OI/liquidation 加深 | walk-forward / paper alpha ↑ |
| P1 | CryptoQuant / Etherscan 流入流出 | flow agent hit rate ↑ |
| P2 | Polymarket event-market | 已有，加 alpha 标签 |
| P3 | 社交/RSS 扩展 | 仅当 L3.5 scenario alpha 提升 |

---

## 10. 端到端时序（live）

```
1. watch/analyze → L1–L4 → TradeIntent
2. AlphaGate.allow() → 不通过则 hold + ledger(signal_alpha=rejected)
3. RiskEngine + Approval → SignalBridge.insert(pending, engine_target=freqtrade)
4. FT Strategy 消费 → 下单 → fill_events
5. FillIngestService → TradeOutcome → EvolutionService
6. Protector 并行只读监控
7. 若 FT 心跳丢失 → Native fallback（close-only）+ ALERT
8. admin alpha-report 聚合 research/signal/live/gap
```

---

## 11. 分阶段交付

| 阶段 | 交付 | 验收 |
|------|------|------|
| **D-0** | Alpha Hub 核心 + Ledger kind 扩展 + `admin alpha-report` | pytest + 样例 ledger |
| **D-1** | SignalBridge SQLite + v2 协议 + intent 写入 | trade 后 bridge 有 pending 行 |
| **D-2** | SigForgeSignalStrategy + FT config + backtest CLI | FT backtest 可跑通 |
| **D-3** | FillIngest + live_alpha + execution_gap | testnet 成交回写 ledger |
| **D-4** | AlphaGate + FT testnet live 主路径 | 无 edge 时不写 bridge |
| **D-5** | Native fallback + Protector 联动 + 告警 | 模拟 FT 宕机可 close |
| **D-6** | live mainnet + optimizer 门控 | 小资金跑通 alpha-report |

---

## 12. 测试策略

| 类型 | 内容 |
|------|------|
| 单元 | AlphaGate、Bridge CRUD、FillIngest、fallback 条件 |
| 集成 | FakeExchange + mock FT fills |
| 契约 | sigforge-freqtrade-v2 JSON schema |
| 门禁 | research_alpha Sharpe > 0 才允许 D-4+ |
| 非 CI | testnet 7 天 manual soak |

---

## 13. 风险与缓解

| 风险 | 缓解 |
|------|------|
| FT 与 SigForge 进程不同步 | heartbeat + 队列过期 status=expired |
| 双进程重复下单 | bridge status 原子 consume；FT 侧 idempotent |
| Fallback 开新仓放大风险 | 默认 close-only |
| Alpha 过拟合 | testnet soak + min_trades 门槛 |
| LLM 成本 | AlphaGate 未过不跑 L3.5 LLM（可选 `scenario.run_only_when_alpha_gate`） |

---

## 14. 成功标准

| 指标 | 目标 |
|------|------|
| testnet 7d | fill 回写率 > 95%，execution_gap_p50 < 15 bps |
| live 30d | live_alpha > benchmark，max DD < 配置日损 × 10 |
| 运维 | FT 宕机 60s 内 fallback close 成功 |
| 工程 | pytest 全绿，无 in-process FT hack |

---

## 15. 评审记录

- **2026-06-25:** 用户确认执行策略 **选项 2**（Freqtrade live 为主，Native emergency fallback）
- **方案选择:** 方案 D（A ⊕ C-lite），Bridge Mode，不做 In-Process Adapter 首版
