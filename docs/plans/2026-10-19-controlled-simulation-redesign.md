# Implementation Plan — Controlled Simulation & Intent Truth Redesign

> **Task Reference**: User Prompt Item 4  
> **Date (UTC)**: 2026-10-19  
> **Author**: Autonomous Alpha Engineering Team  

---

## 1. 现状剖析与改造原因 (Why Redesign?)
在先前的实现中，`ControlledSimulationView` 存在以下不足：
1. **术语堆砌严重**：展示了过多的工程和审计代号（如 `Goal 2 Mandate`, `D8 8-Predicate Fail-Closed Conjunct`, `FAIL_CLOSED (FALSE)`），缺乏清晰的操作指引。
2. **流程断层**：用户无法清晰理解“TradeIntent”是如何从前置的 L4 委员会产生的，以及它与“Controlled Simulation”之间如何流转。
3. **反馈弱**：执行仿真后结果卡片缺乏对比（预期价格 vs 仿真撮合成交价，名义价值 vs 实际滑点损耗）。

---

## 2. 改造方案 (Implementation Details)

### 2.1 结构重新分层 (4-Step Lifecycle Pipeline)
- **Step 1: TradeIntent 意图参数核对**
  - 支持直接继承当前选中币种或 L4 委员会的最新分析结果，也可自由微调拟测试价格与数量。
- **Step 2: 治理授权管理 (D7 Authorization)**
  - 展示当前系统有效的 D7 授权凭证清单；如果当前没有针对该币种的授权，提供一键签发快速模板。
- **Step 3: 运行受控仿真 (Execution Sandbox)**
  - 触发 `/api/simulation/execute`，在前端以动画与状态徽章实时核验 8 谓词约束。
- **Step 4: 经济账本与摩擦核算 (Economic Ledger Truth)**
  - 直观呈现成交价、滑点 bps、手续费与清算缓冲距离，并实时追加至 WAL 经济账本。

### 2.2 涉及文件变更清单
1. `docs/architecture/controlled-simulation-and-intent-truth.md` (已创建)
2. `docs/plans/2026-10-19-controlled-simulation-redesign.md` (本文档)
3. `src/components/ControlledSimulationView.tsx` (全面重构与美化)
4. `src/server/services/SimulationService.ts` (核实接口与数据兼容性)
