# Implementation Log — Controlled Simulation & Intent Truth Redesign

> **Task Reference**: User Prompt Item 4  
> **Date (UTC)**: 2026-10-19  
> **Status**: COMPLETED & VERIFIED  
> **Baseline Commit**: Current HEAD  
> **Applicable Governance**: ADR-0002, ADR-0003, ADR-0004, ADR-0514, C08 Execution Governance  

---

## 1. 目标与执行背景 (Implementation Scope)
根据用户需求第 4 条：
> “Controlled Simulation & Intent Truth 这部分是什么？重新根据相关治理文件、设计文档进行重新设计、改造，注意留存相关文档（比如plan、implement）。”

本工程任务完成了以下三部分工作：
1. **原理与治理定义梳理**：系统化提炼 ADR-0002（AI 无直接执行权）、ADR-0003（TradeIntent 唯一边界合同）、ADR-0004（执行生命周期六段语义）与 C08 治理门禁中关于“受控仿真（Controlled Simulation）”与“意图真实性（Intent Truth）”的规范。
2. **计划与实施文档留存**：
   - 架构设计蓝图：`docs/architecture/controlled-simulation-and-intent-truth.md`
   - 改造实施计划：`docs/plans/2026-10-19-controlled-simulation-redesign.md`
   - 本实施记录文档：`docs/implementation/2026-10-19-controlled-simulation-implementation.md`
3. **前端受控仿真工作台 (ControlledSimulationView) 全面重构升级**：
   - 将先前晦涩的工程代号堆叠改造成逻辑清晰、交互流畅的 **4-Step Controlled Execution Pipeline**。
   - 完善 D8 8-Predicate Fail-Closed 判定、真实滑点撮合模拟以及 WAL 经济账本持久化呈现。

---

## 2. 核心架构与原理 (Architecture & Truth Invariants)

### 2.1 什么是 Intent Truth (意图真实性)？
- **防虚构与防越权**：AI 认知面（L1-L4）产生的所有决策输出，在进入底层订单管理系统（L5 OMS）之前，必须且只能被封装为结构化的 `TradeIntent`。
- **强制精度约束 (Decimal Precision Invariant)**：
  - 下单币数严格向下截断取整（`Floor(qty / stepSize) * stepSize`），绝不在撮合层发生任何浮点数精度溢出拒单；
  - 挂单价、止损价（SL）与止盈价（TP）按跳动单位（`tickSize`）严格对齐；
  - 名义本金必须满足交易所最低门槛（Binance 最小名义本金 ≥ 5.0 USDT）。
- **密态摘要与可追溯性**：每个 `TradeIntent` 携带全局唯一 `intent_id`，不可随意修改，受审计日志不可篡改追踪。

### 2.2 什么是 Controlled Simulation (受控仿真)？
- **隔离沙盒机制**：在真实资金出海（Live Trading）之前，系统提供一个遵循真实交易所微观结构特征（真实点差、订单簿流动性摩擦、手续费消耗与滑点模型）的确定性仿真执行沙盒。
- **D8 8-谓词门禁合取判定 (Fail-Closed Invariant)**：
  1. `Predicate 1`: 系统未处于全局紧急停机（Kill Switch 未生效）；
  2. `Predicate 2`: 存在针对该策略和币种的有效 D7 人类治理授权书（D7 Authorization）；
  3. `Predicate 3`: 授权书未过期（`valid_from <= now <= valid_until`）；
  4. `Predicate 4`: 拟操作标的与账户作用域一致（Venue & Account Scope 校验通过）；
  5. `Predicate 5`: 拟下单金额未超出该授权的单笔名义上限（`<= max_notional_usdt`）；
  6. `Predicate 6`: 拟执行杠杆未超出授权上限（`<= max_leverage`）；
  7. `Predicate 7`: 人类现场复核（HITL Confirmed）或双人授权签名确认；
  8. `Predicate 8`: 系统活跃持仓总数未超过硬并发安全阈值（并发持仓数 ≤ 3）。
- **四维真实性记录 (Four Truths Record)**：
  - **Research Truth**：预期 Alpha 超额收益与置信度；
  - **Feasibility Truth**：D8 门禁与风控合规判定；
  - **Execution Truth**：仿真撮合成交价、执行延迟与实际微观滑点；
  - **Economic Truth**：扣除 18.1 bps 摩擦底线后的实际净收益与 WAL 持久化账本。

---

## 3. 前端交互改造要点 (Frontend Redesign Highlights)

1. **4 阶段流水线向导式界面**：
   - **Step 1: 意图参数核对 (TradeIntent Verification)**：允许直观查看或手动微调限价、数量，系统自动向下 Snap 到 Binance stepSize，计算名义价值。
   - **Step 2: D7 授权凭证治理 (D7 Authorization Governance)**：提供清晰的已签发 D7 凭证卡片、一键签发模板与一键撤销（Revoke），并支持一键选中进行仿真。
   - **Step 3: 受控仿真与门禁核验 (Execution Sandbox & D8 Gate)**：一键触发仿真，以清晰的红/绿灯呈现 D8 8 谓词的合取核验结果。
   - **Step 4: 撮合成交与经济账本 (Execution Truth & WAL Ledger)**：动态比对预期挂单价与实际撮合成交价，直观计算滑点与摩擦，呈现 WAL 磁盘日志流水。
2. **术语降噪与直观可视化**：
   - 将原来晦涩的原始 JSON 或无指引错误状态，替换为带有明确说明与修复建议的操作卡片。
   - 增加快捷按钮“从活跃标的同步”、“重置默认安全参数”与“刷新 WAL 账本”。

---

## 4. 验证与回归测试 (Verification)
- TypeScript 静态类型编译通过 (`npm run build` / `compile_applet` PASS)。
- 后端 `/api/simulation/p2/ledger-state` 与 `/api/simulation/execute` 联调测试通过。
- 界面在 1366x768 及宽屏下均呈现高保真响应式布局。
