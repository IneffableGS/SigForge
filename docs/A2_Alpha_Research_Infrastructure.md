# A2 — Alpha Research Infrastructure

> **Status: Draft for Implementation Review**
> **Architecture Freeze: A2 v0.1**
> **Not implementation complete — this is not a final ADR.**

## 1. 定位

SigForge 从 "Adaptive Trading System" 升级为 "Autonomous Alpha Operating System" 的落地路径。

- 战略终态 **B**：Autonomous Alpha Operating System —— 持续发现、验证、记忆、分配 Alpha。
- 落地路径 **A2**：**Alpha Research Infrastructure 建设，而不是 Alpha 模型升级**。把 SigForge 从"消费已有 Alpha 的交易系统"推进到"能够持续发现、验证、记忆 Alpha 的操作系统"。
- A2 = **人类作者闭环（Human-in-the-loop）**：草拟管线（薄）→ 通用 IC 验证引擎（深）→ 结构化 Alpha Memory（深）→ Bandit 分配（薄）→ 人读 Memory 回边。

## 2. 访谈锁定的决策集（A2 v0.1 依据）

1. **战略**：B 为终态；A2 = 人类作者 + 全自动实验闭环。
2. **退出标准**：首个 Research → Validation → Memory → Allocation 完整闭环周期跑通。
3. **回边 R1（人媒介）**：Memory 结构化回顾 → 人类作者 → 下一轮假设。
4. **Memory 形态**：现有存储之上的结构化证据账本；不新建平行存储。
5. **契约 V1**：假设即数据（正式 `AlphaHypothesis` 5 要素）；IC 测量泛化，任意 source spec 可测。
6. **作者 W2**：草拟 + 人工批准；人是 author of record。
7. **删除纪律**：双路径原则；L3 降级、`research_alpha` 退役、legacy 插件路径删除。
8. **核心能力排序**：① 可证伪验证引擎（IC 测量 + Gate + Pruning）② Alpha Memory（证据链 + 死因账本）；草拟管线和 Bandit 保持商品薄层。

## 3. 关键架构发现

`src/sigforge/layer7_evolution/alpha/hypothesis_registry.py`（165 行）**无任何持久化原语** —— `AlphaHypothesisRegistry` 是纯内存态。

推论：**Alpha Memory 不是后补的分析层，必须从状态迁移持久化开始生长。** 因此 M0 的任务是建立 Lifecycle Ledger，而不是"给 registry 加数据库"。

## 4. 目标架构（三层模型）

```
AlphaHypothesisRegistry          # 运行态（保持内存 dict）
        |
        v
Hypothesis Lifecycle Ledger      # 真相源（append-only 迁移事件）
        |
        v
Alpha Memory Projection          # 读模型（证据链 / 死因账本 / cycle digest）
```

- **Registry 是运行态缓存，Ledger 才是真相（event-sourced）。**
- Alpha Memory 是 Ledger 之上的投影（projection），不是独立存储系统。

## 5. 生命周期事件模型（Transition Event）

`verdict_reason` 不绑定 `update_status`，绑定 **HypothesisTransitionEvent**：

```json
{
  "hypothesis_id": "H001",
  "from": "VALIDATING",
  "to": "FAILED",
  "reason": {
    "primary": "REGIME_MISMATCH",
    "evidence": "IC 连续 240 样本为负，窗口内 3/4 regime 为 high_volatility"
  },
  "timestamp": "2026-08-03T12:00:00Z"
}
```

- **状态 = 事件回放**：Event Ledger → Current State。
- 事件类型预留：`approve` / `reject` / `expire` / `merge` / `supersede` / `archive` —— 不塞进 `update_status` 造成状态机垃圾。
- `reason.primary` 受控词表（初版）：`IC_BELOW_RANGE` / `KILL_RATIO` / `SAMPLE_INSUFFICIENT` / `REGIME_MISMATCH` / `DECAY` / `DATA_UNAVAILABLE` / `HUMAN_OVERRIDE` / `EXTENDS_PRIOR`。

## 6. 里程碑（冻结顺序）

```
M0  Alpha Contract + Lifecycle Ledger
 |     \
 |      +-- M2-a Lifecycle Memory（依赖 M0，立即做）
 |
M1  Generic IC Measurement Engine（旗舰）
 |
M2  Alpha Memory Projection（M2-b Evidence View，依赖 M1）
 |
M3  Research Loop Wiring
 |
M4  Draft Pipeline（保留 legacy adapter）
 |
M5  Cycle Validation
```

### M0 — Alpha Contract + Lifecycle Ledger

- `SourceSpec` 抽象（V1 契约数据形态：`factor_id` / 信号规格）。
- `HypothesisTransitionEvent` 模型 + Lifecycle Ledger 持久化（append-only，SQLite，与 `EvaluationLedger` 同级）。
- `update_status` 改为事件写入驱动；事件 `reason` 必填。
- `research_alpha` 从 `ALPHA_KINDS` 退役；legacy 插件路径删除。
- 验证：`test_transition_event`、`test_lifecycle_ledger`、`test_contract_validation`；更新 `test_module_wiring`、alpha metrics 测试。

### M1 — Generic IC Measurement Engine（旗舰）

- `SourceSpec → 数据 → IC 序列` 泛化路径；任意 source spec 可测，无需手写评估器。
- `build_factor_report` 降为 factor adapter（保 parity）。
- `OrderbookAlphaEvaluator` 测量段并入通用路径，保留为 spec 注册样例。
- **前置动作：迁移影响分析**（见 §9，EP1 之前必须执行）。
- 验证：`test_generic_ic_measurement`（参数化 spec + 与 `build_factor_report` 的 parity 测试）；重构 `test_orderbook_alpha`。

### M2 — Alpha Memory Projection

内部两段，顺序执行：

- **M2-a Lifecycle Memory**（依赖 M0，立即做）：没有状态迁移记录，后面没有 Memory。
- **M2-b Evidence Memory View**（依赖 M1）：IC 序列到位后聚合 `hypothesis → IC → Gate → Reason`。
- 复合证据视图：迁移事件 + IC 序列 + GateSnapshot + pruning 杀因 + decay，按 `hypothesis_id` 聚合；死因账本查询（by source / by regime / by reason）。
- 验证：`test_alpha_memory_view`（种子存储装配断言）。

### M3 — Research Loop Wiring

**分层原则（重要）：**

```
Hypothesis
    |
Signal
    |
Strategy Implementation
    |
Execution Policy
    |
Bandit Arm
```

**Hypothesis ≠ Strategy ≠ Bandit Arm。** A2 只做到：

```
Passed Hypothesis
    |
Research Strategy Candidate
    |
Bandit eligible pool
```

过 Gate 假设**绝不直接成为 arm**，否则污染 Bandit。Reward 保持 counterfactual；真实结果接线（`OutcomeRewardHook`）留到 B。

- 验证：`test_loop_wiring` 端到端（到 eligible pool 为止）。

### M4 — Draft Pipeline

- Memory 注入 + 数据注入 → 结构化草稿 → V1 契约校验 → 人工批准 CLI。
- `generate_factor_hypothesis` **不立即删除**：标记 `deprecated`，作为 **Legacy Adapter** 保留，用于回归测试、输出对比、灰度迁移；A2 退出后再删除。
- 验证：`test_draft_pipeline`（契约校验、死因规避、批准/驳回）；`test_p2_evolution` 更新为断言 deprecation + 输出对齐，而非删除。

### M5 — Cycle Validation

- 周期 digest（结构化回顾：本轮过了/死了/为什么）给人类作者。
- 退出断言工具化（`sf alpha cycle check`）。
- 验证：`test_cycle_correlation`。

## 7. 退出标准（操作化）

- **A（修正版）——禁止无解释重复，而非禁止碰撞**：周期 2 的 `(source, regime)` 与周期 1 已杀假设碰撞时，必须满足二者之一：
  - (a) **extends existing hypothesis**（如 funding reversal 因 high_volatility 被杀 → 新假设 funding reversal + volatility filter，是同源改进，不算违规）；
  - (b) **explicit reason override**（`HUMAN_OVERRIDE` 且附证据）。
- **B 引用**：每个周期 2 草稿的 provenance 引用 ≥1 条周期 1 判决。
- **C 证据链完整**：两周期所有假设的 状态 + IC + reason 齐全。
- **D 分配端到端**：`Passed Hypothesis → Research Strategy Candidate → Bandit eligible pool` 可查询。

## 8. 现有测试冲击面

- L3 降级：`test_research_engine`、`test_research_plugin_registry`、`test_plugin_host_research_forecast`、`test_news_weight_and_grounding`。
- `ALPHA_KINDS` 退役：`test_module_wiring`、`test_alpha_metrics*`。
- 评估器泛化：`test_orderbook_alpha`、`test_portfolio_execution_hypothesis`。
- 生成器 deprecation：`test_p2_evolution`。
- Bandit 测试保持不动（薄层化不加不减，砍机制另行处理，不阻塞 A2 退出）。

## 9. 下一步流程

```
A2_Alpha_Research_Infrastructure.md
        |
        v
ADR Review
        |
        v
Issue Breakdown
        |
        v
Implementation Plan
        |
        v
Coding
```

- **EP1（IC Engine）前置必做**：先由 Agent 执行一次 **"现有 factor evaluator → generic hypothesis validation 的迁移影响分析"** —— 这是整个 A2 最大风险点。
- 完成迁移影响分析之前，不进入 Coding。

## 10. 开放参数（计划阶段定）

- 每周期假设数。
- 验证窗口与样本门槛。
- 符号宇宙。
- LLM 提供方。
- `reason.primary` 词表终版。
