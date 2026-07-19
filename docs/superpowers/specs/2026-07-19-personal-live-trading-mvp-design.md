# Personal Live Trading MVP — Architecture Design

> **Status:** Accepted  
> **Date:** 2026-07-19  
> **Approach:** A — 脊柱硬化演进（Spine Hardening）  
> **Plan:** [`docs/superpowers/plans/2026-07-19-personal-live-trading-mvp.md`](../../plans/2026-07-19-personal-live-trading-mvp.md)  
> **Checklist:** [`docs/implementation/Live_MVP_WP_Checklist.md`](../../../implementation/Live_MVP_WP_Checklist.md)  
> **Non-claim:** 本文**不**宣称 production live readiness、PnL / 收益正确性、OKX 执行就绪，或 Freqtrade 作为 MVP 主路径。主网人工 HITL 试跑为**运营项**，非自动化 Golden。

## 1. 目标与约束

### 1.1 目标

在保留现有 Event / Intent / Outcome 架构的前提下，交付 **Personal Live Trading MVP** 路线图能力：

1. Exchange Adapter（Binance 优先；OKX 执行后置）
2. Live OMS
3. Market Data Service（双事实模型）
4. Risk Guard
5. Paper → Testnet → Live 切换（ModeRuntime）
6. Backtest / Strategy 与 Live 共用交易脊柱接口

### 1.2 硬约束

| 约束 | 说明 |
|------|------|
| 单一交易脊柱 | `TradeIntent → RiskGuard → Approval → PositionSizer → RiskGuard.post → OrderCommand → LiveOMS → Adapter → record_fill → Outcome` |
| 无独立 live_spine | Live 仅通过 ModeRuntime 切换 Adapter / RiskProfile / ApprovalPolicy / CapitalGuard |
| G01-B | Paper Production Event Golden 不可回归；禁止 glue / bus forge 退化 |
| 小步可回滚 | Flag 默认 OFF；降档不删 EventStore / Ledger 事实 |
| Freqtrade | 排除 MVP 主路径与 StrategyPort；代码可保留为非门旁路 |
| AI 边界 | 策略/AI 只提出 Intent，不可绕过 RiskGuard |

### 1.3 已锁定产品选择

| 项 | 选择 |
|----|------|
| 执行交易所 | Binance 优先 |
| 执行后端 | Native OMS（非 FT Bridge） |
| 品种 | USDT-M 永续 |
| HITL | OPEN_LONG / OPEN_SHORT / ADD / REVERSE @ testnet/live **必须**人工确认；CLOSE / REDUCE 允许自动（可配置） |
| 模式 | paper → testnet → live 三档升档；降档随时 |
| 演进策略 | 脊柱硬化（非并行 Live Plane、非 Adapter 平台优先） |

---

## 2. 总体架构

```
L1 MarketDataHub → MarketSnapshot ──► L2/L3/L4 / StrategyPort
                                              │
                                              ▼
                                         TradeIntent
                                              │
TradingContext + ExecutionQuote ──────────────┤
                                              ▼
                    RiskGuard.pre → ApprovalPolicy → PositionSizer → RiskGuard.post
                                              │
                                              ▼
                                         OrderCommand
                                              │
                                              ▼
                              LiveOMS → ExchangeAdapter (Fake | Binance)
                                              │
                                              ▼
                                    OMS.record_fill() ＝ Filled 真相
                                              │
                                              ▼
                              PEW-1 Outcome → EventStore / DecisionLedger
```

**真相分层：**

| 层 | 职责 |
|----|------|
| LiveOMS / Repository | Order / Fill / Position 唯一真相（ADR-0206） |
| Application PEW | Intent / Outcome 唯一生产入口 |
| EventStore | Intent + Outcome（v0）；Policy 段可 sync→Ledger |
| DecisionLedger | 审计投影；非成交真相源 |
| ExchangeAdapter | 纯执行；ACK ≠ Filled |

---

## 3. ModeRuntime / Paper→Live（§2 冻结）

### 3.1 模式状态

```
paper ──promote──► testnet ──promote──► live
  ▲                  │                    │
  └──── demote（随时；不删账本事实）──────┘
```

- **升档：** 显式确认 + 预检（API key、preflight、Risk limits、资本、可选 Position Sync）
- **降档：** 仅改 mode / 关闭相关 flag；**不删除** EventStore / Ledger / OMS 历史事实

### 3.2 TradingContext

`ModeRuntime` 输出唯一运行时上下文：

```text
TradingContext:
  mode                 # paper | testnet | live
  venue                # e.g. fake | binance_testnet | binance_live
  execution_backend    # native（MVP）；非 freqtrade 主路径
  risk_profile         # 限额档位
  approval_policy      # 按 IntentType 的 HITL 规则
  capital_limit        # min/max 等
  allow_real_order     # false 时禁止 venue 真单
```

Live **不**分叉第二套 Pipeline；只替换 Context 驱动的组件绑定。

### 3.3 模式行为矩阵

| 维度 | paper | testnet | live |
|------|-------|---------|------|
| Exchange | FakeExchange | Binance testnet | Binance mainnet |
| 开仓 HITL | 可 auto | 必须 | 必须 |
| CLOSE/REDUCE | 可自动（可配置） | 可自动（可配置） | 可自动（可配置） |
| 资本门 | 宽松 | 中 | 严 |
| G01-B | 默认基线路径 | 不进 Golden | 不进 Golden |

---

## 4. Risk Guard · Live OMS · Exchange Adapter（§3 冻结）

### 4.1 执行主链

```
TradeIntent + TradingContext
→ RiskGuard.pre
→ ApprovalPolicy
→ PositionSizer
→ RiskGuard.post
→ OrderCommand
→ LiveOMS
→ ExchangeAdapter
→ OMS.record_fill()
→ Outcome
```

### 4.2 职责边界

| 组件 | 负责 | 不负责 |
|------|------|--------|
| RiskGuard | 交易资格、风险否决、额度/资本校验；包裹现有 RiskEngine + CapitalGuard | 计算仓位数量 |
| PositionSizer | 订单数量 / authorized size（演进现有 PortfolioEngine） | 政策否决、HITL |
| ApprovalPolicy | HITL 决策（按 IntentType × mode） | 风控公式、下单 |
| Strategy / AI | 提出 TradeIntent | 绕过 RiskGuard、直连 Broker |
| LiveOMS | 订单状态机、Fill/Position 真相 | 预测、策略 |
| ExchangeAdapter | submit / cancel / query / fill_stream | Position 真相、Ledger、Outcome |

### 4.3 Live OMS 状态机

```
Created
→ PendingApproval
→ Accepted
→ Submitted
→ PartialFilled
→ Filled

异常：Rejected | Canceled | Failed | Expired
```

**明确：**

- Exchange ACK / Adapter accept ≠ Filled  
- **只有** `OMS.record_fill()` 可产生成交事实  
- `OrderResult.success` 不得再混用「已受理 / 已提交 / 已成交」

### 4.4 Exchange Adapter（MVP）

- 协议：现有 `ExchangeClient` 演进，对齐 `submit_order` / `cancel_order` / `query_order` / `fill_stream` 语义  
- 实现：Fake + Binance USDT-M（testnet / live 由 `TradingContext.venue` 注入）  
- OKX：接口预留，MVP **不**实现执行路径  
- MVP `fill_stream`：可为下单后 query 轮询；WS 后置  

---

## 5. Market Data · Strategy/Backtest · Testing（§4 修订冻结）

### 5.1 双事实模型

#### MarketSnapshot（分析事实）

- 认知面输入：L2/L3/L4、Strategy  
- 复用 `MarketDataHub`  
- 含 `analysis_venue`、`captured_at`（一等字段或规范化 metadata）  
- 允许 mainnet 分析行情；**不得**单独作为 testnet/live 下单定价依据  

#### ExecutionQuote（执行事实）

最小字段：`symbol`、`venue`、`price`、`mark_price?`、`ts`、`source`、`stale`

- **必须**绑定 `TradingContext.venue`  
- **仅**供 RiskGuard.post、PositionSizer、确认价漂移使用  
- Strategy **不**依赖 ExecutionQuote 下单  

#### Stale 策略

| 模式 | 开仓类 Intent | CLOSE / REDUCE |
|------|---------------|----------------|
| paper | 可配置拒/降级 | 可配置 |
| testnet / live | stale 或超阈值 → **硬拒开仓** | 拒单或失败安全；不得用过期价加仓；可单独更宽阈值 |

阈值：`execution_quote_max_age_ms` 等配置项；**≠** Hub cache TTL。  
`allow_real_order=true` 且无有效 ExecutionQuote → 不得提交 OrderCommand。

### 5.2 StrategyPort

```text
StrategyPort.propose(snapshot: MarketSnapshot, context: TradingContext) → TradeIntent | None
```

- 唯一可交易出口：`TradeIntent`  
- 禁止注入/依赖：OMS、ExchangeAdapter、Repository、直接读写 Position/Fill  
- 现有 Supervisor 为实现之一  
- Freqtrade **排除** MVP StrategyPort  

### 5.3 BacktestPort（完整脊柱）

与 Live **同一编排**，仅替换 Adapter 与时间源：

```
TradeIntent
→ RiskGuard.pre → ApprovalPolicy（可模拟 auto-approve）
→ PositionSizer → RiskGuard.post
→ OrderCommand → LiveOMS → FakeAdapter
→ OMS.record_fill() → Outcome
```

- 历史 bar → 构造当时 `ExecutionQuote`（venue=paper/sim）  
- 旧 `pnl-backtest` / 仅 `propose` 的 replay = **legacy**，不算脊柱复用（Non-claim）  

### 5.4 恢复与失败边界

| 能力 | MVP 边界 |
|------|----------|
| Fill Recovery | 重启后扫描 Submitted/PartialFilled → query/fill_stream 对账 → 仅 `record_fill`；幂等 |
| Position Sync | OMS vs venue；不一致告警并阻断 testnet/live 新开仓；不静默改写 |
| Exchange Failure | 可重试→保持 Submitted 后 Failed；硬拒→Rejected/Failed；部分成交→PartialFilled |
| Ledger 补偿 | Fill 优先；Outcome/Ledger/EventStore 失败 → 按 correlation_id+fill_id/order_id 幂等重试队列；禁止永久静默丢失 |

### 5.5 测试门禁

#### CI 硬门（每 PR）

| ID | 内容 |
|----|------|
| T0 | G01-B Golden + PEW（禁 glue） |
| T1 | 硬拒 / Approval 拒绝无 OrderCommand、无 Fill；单一脊柱 ModeRuntime 纪律 |
| T3 | OMS 状态机；ACK≠Filled；仅 `record_fill` |

#### MVP Exit 门

| ID | 内容 |
|----|------|
| T2 | TradingContext 矩阵（paper Fake / testnet mock）；开仓 HITL；ExecutionQuote 绑定 venue |
| T4 | StrategyPort → 完整脊柱 → Fake fill → Outcome/Ledger |
| T5 | Fill Recovery、Position Sync、Exchange Failure |
| T6 | testnet/live 过期 ExecutionQuote 硬拒开仓 |

#### Non-claim

真实主网盈亏、Alpha 正确性、OKX 执行、FT 主路径、legacy pnl 与 Live 数值等价、FullStore 全量 Policy 进 EventStore。

---

## 6. 建议实现阶段（Roadmap，非编码任务拆解）

> 详细 WP 与测试步骤留给 Implementation Plan。此处仅阶段顺序，保证可回滚。

| 阶段 | 内容 | 回归锚点 |
|------|------|----------|
| L0 | 文档 + TradingContext / 双事实模型合同；G01-B 保持绿 | T0 |
| L1 | OMS 状态机语义 + ACK≠Filled；Outcome 补偿钩子（paper） | T0+T3 |
| L2 | RiskGuard / PositionSizer / ApprovalPolicy 按 Context 拆清 | T0+T1 |
| L3 | ModeRuntime 升降档门禁；paper↔testnet（mock） | T2 |
| L4 | Binance Adapter 硬化 + ExecutionQuote；Fill Recovery / Position Sync | T5+T6 |
| L5 | StrategyPort + BacktestPort 全脊柱烟雾 | T4 |
| L6 | testnet 人工 HITL 试跑清单（运营，非 Golden） | Exit checklist |

每阶段：默认 flag OFF → 验收 ON → 可一键 OFF 回滚；**不改** G01-B harness 为 live 路径。

---

## 7. 与现有代码的映射（设计意图）

| 设计概念 | 现有锚点（演进，非重写） |
|----------|-------------------------|
| TradeIntent / OrderCommand / Outcome | `contracts/*` |
| PEW | `trade_intent_publish` / `outcome` / `confirm_outcome` |
| Pipeline 编排 | `layer5_execution/pipeline.py`（注入 Context，不平行分叉） |
| RiskEngine | RiskGuard 门面之下 |
| PortfolioEngine | PositionSizer |
| OMS | `layer5_execution/oms.py` + `Repository` |
| ExchangeClient | Fake / BinanceExchange；语义对齐 Adapter |
| MarketDataHub | MarketSnapshot 源 |
| G01-B | `tests/integration/test_wp_g01b_golden_chain.py` |

**Live 与 Paper spine flags：** 不引入第二套 live_spine；通过 ModeRuntime + 既有 flag 纪律控制能力开启；`live_trading=True` 时的强制关闭行为若与「单一脊柱渐进开启」冲突，在 Implementation Plan 中用 **显式、可测的 Context 绑定** 解决，而不是新建平行 Pipeline。

---

## 8. 显式非目标（MVP）

- OKX / 多 venue 路由执行  
- Freqtrade 作为主执行引擎或 StrategyPort  
- 分布式消息总线、完整 Event Swarm  
- 多账户组合优化、全自动 live 开仓（无 HITL）  
- 以收益/Alpha 指标作为架构验收门  

---

## 9. 验收标准（设计级）

1. G01-B 持续 PASS；PEW 边界 AST 持续 PASS  
2. 同一套主链可在 paper（Fake）跑通 Intent→Filled→Outcome  
3. testnet/live 开仓必须经 ApprovalPolicy；ExecutionQuote 绑定 venue  
4. Adapter ACK 不能产生 Position/Fill；仅 `record_fill` 可以  
5. Mode 降档不删除历史事实；升档需显式确认  
6. CI 硬门 T0+T1+T3 绿；MVP Exit 含 T2/T4/T5/T6  

---

## 10. 修订记录

| 日期 | 变更 |
|------|------|
| 2026-07-19 | 初稿：§1–§4 头脑风暴冻结；§4 经评审修订（双事实、完整脊柱回测、Recovery、CI/Exit 分门） |
| 2026-07-19 | **Accepted：** Implementation Plan WP-00..WP-10 落地；本表收录计划级修订（相对初稿增量） |

### 10.1 计划级修订落地（Accepted）

相对初稿，Implementation Plan 明确并已实现的增量如下（详见 Plan「计划级修订」与各 WP）：

| 修订 | 落点 WP | 摘要 |
|------|---------|------|
| Fill 不可变 · Position 计算态 | WP-03 | Fill append-only / idempotent by `fill_id`；Position 自 Fill 派生，不得双真相 |
| Outcome 生命周期 | WP-02 | Outcome 显式状态；不得用 `OrderResult.success` 冒充 Outcome / Filled |
| Approval Expired | WP-04 | Expired 为一等终态；过期不得 confirm 进 OrderCommand |
| ExecutionQuote.`quote_id` | WP-01 · WP-05 · WP-07 | 执行报价必含 `quote_id`；RiskGuard.post / PositionSizer 可引用审计 |
| Binance `client_order_id` 幂等 | WP-07 | 稳定业务键 → client order id；重试前 query，失败闭包 |
| TradingContext kill / trading state | WP-01 · WP-05 | Kill / HALTED 等禁止新开仓类 Intent 进入真单 |

**CI / Exit 分门（与 §5.5 一致）：**

- **CI 硬门（每 PR）：** T0 + T1 + T3  
- **MVP Exit：** T2 + T4 + T5 + T6  
- **运营（非 Golden）：** 主网 / testnet 人工 HITL 试跑、promote/demote 清单 — 见 `Live_MVP_WP_Checklist.md`

**仍成立的 Non-claim：** 非 production live ready；非 PnL 正确性证明；OKX 与 Freqtrade **不是** MVP 主路径。
