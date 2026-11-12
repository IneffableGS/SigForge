# Controlled Simulation & Intent Truth — Architecture & Governance Blueprint
> PROVENANCE: imported from origin/master (commit 4932b6b) on 2026-10-20 as reference material per approved integration plan. Local implementation remains authoritative; the remote TS/Bun server stack described here was NOT adopted.
> STATUS 2026-11-11: the page this blueprint describes and every `/api/simulation` route were removed (CHG-2026-11-070); the production execution authorization and eligibility gates it refers to remain. Kept as background only.


> **System Layer**: Layer 5 / Layer 6 Execution Governance Plane  
> **Applicable ADRs**: ADR-0002 (AI No-Direct Execution), ADR-0003 (TradeIntent Boundary), ADR-0004 (Execution Lifecycle Semantics), ADR-0205 (AI Permission Boundary), ADR-0514 (Alpha Validity Claim Gate)  
> **Human Governance Dec**: `HG-D7-PRODUCTION-EXECUTION-AUTHORIZATION-001` (D7 Authorization Decision)  
> **Timestamp (UTC)**: 2026-10-19  

---

## 1. 核心定义与设计意图 (Core Philosophy)

### 1.1 什么是 Intent Truth (交易意图真实性)？
在 SigForge 自主量化交易系统中，根据 **ADR-0002** 治理总则，**AI 算法与多因子委员会永远仅具备“建议权”，绝对不具备“执行权”**。

```
[ L1-L4 AI Cognition ] ──(Raw Signals)──> [ TradeIntent Formulation ]
                                                 │
                                                 ▼
                                     [ DecimalPrecisionEngine ]
                                                 │
                                                 ▼
                                  [ Canonical TradeIntent Truth ]
```

1. **不可绕过的精度法则 (Precision Invariant)**:
   任何意图必须经过 `DecimalPrecisionEngine` 处理：
   - 下单数量严格向下截断取整 (`Floor(qty / stepSize) * stepSize`)，防止 Binance 拒单或精度溢出。
   - 挂单价格与止损/止盈价格按方向对齐 (`tickSize`)。
   - 严格校验 `MinNotional`（Binance USDⓈ-M 最低 5.0 USDT 限制）。
2. **唯一性与防篡改**:
   每一个 `TradeIntent` 拥有全球唯一 UUID 与基于时间戳、标的、方向、数量、推荐杠杆计算的 SHA-256 意图摘要（Intent Digest）。

---

### 1.2 什么是 Controlled Simulation (受控仿真撮合环路)？
受控仿真是连接纯静态离线回测（Backtesting）与直接实盘交易（Live Execution）之间的**受控执行隔离沙盒**。

```
                                    ┌────────────────────────┐
                                    │  D7 Human Governance   │
                                    │  Authorization Token   │
                                    └───────────┬────────────┘
                                                │
[ TradeIntent ] ──> [ D8 Fail-Closed Gate ] ────┴──> [ Controlled Simulation Engine ]
                           │                                   │
                     (If Rejected)                             ▼
                           ▼                         [ Realistic Slippage Model ]
                     [ Halt & Audit ]                          │
                                                               ▼
                                                     [ Paper OMS Fill Truth ]
                                                               │
                                                               ▼
                                                     [ WAL Economic Ledger ]
```

1. **D8 Fail-Closed 8 谓词合取门禁**:
   - `predicate_1`: 系统未处于 Emergency Kill Switch 熔断状态。
   - `predicate_2`: 存在由人类明确签发的有效 D7 Authorization 授权凭证。
   - `predicate_3`: D7 凭证在有效期内 (`valid_from <= now <= valid_until`)。
   - `predicate_4`: 策略标的与账户范围相匹配 (`symbol`, `account_scope`).
   - `predicate_5`: 拟下单名义本金在单笔最高限额内 (`<= maximum_notional_usdt`).
   - `predicate_6`: 拟用杠杆不高于最高授权杠杆 (`<= maximum_leverage`).
   - `predicate_7`: 人类现场双人复核或 HITL 令牌验证通过。
   - `predicate_8`: 平台活跃持仓数未超出系统风控并发上限 (<= 3).
2. **微观滑点与费用拟真**:
   仿真不是理想化成交，而是根据标的 24h 波动率与当前 ATR，引入确定性吃单滑点与 18.1 bps 摩擦底线，确保仿真测试的数据具备 100% 经济学参考价值。
3. **不可篡改的经济账本 (WAL Economic Ledger)**:
   每一次受控仿真的执行结果都会实时追加写入不可篡改的事件日志，记录撮合成交价、实际滑点、手续费扣除以及权益变动。

---

## 2. 界面改造设计规范 (UI/UX Redesign Blueprint)

为了消除冗余技术代号、提升交易员可操作性，`ControlledSimulationView` 重构为清晰的四步阶段流水线结构：

1. **第一阶段：交易意图检验 (TradeIntent Verification)**
   - 标的合约、方向、名义本金、向下取整数量、止盈止损价位展示。
2. **第二阶段：治理凭证与人类许可 (Governance & Authorization)**
   - 快速签发或选择 D7 真实授权凭证、HITL 人类授权复选框。
3. **第三阶段：受控仿真触发器 (Simulation Execution Trigger)**
   - 一键触发仿真撮合，实时展示 D8 8-谓词门禁的判定结果。
4. **第四阶段：撮合结果与经济账本 (Execution Truth & Economic Ledger)**
   - 撮合成交明细（Fill Price, Slippage, Fee, Net PnL）、持仓更新与 WAL 经济账本历史。
