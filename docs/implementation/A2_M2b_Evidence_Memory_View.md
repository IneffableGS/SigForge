# A2 M2-b — Evidence Memory View Issue Spec

> **Status: Approved for Implementation (frozen by A2 v0.1 blueprint §6 M2 + ADR-EP1 AD-5)**
> **Freeze:** A2 v0.1 · ADR-EP1 v0.2
> **前置:** EP1 完成（M0 Ledger + M1 IC Engine + Gate 三值判决已落地）
> **关联:** `docs/A2_Alpha_Research_Infrastructure.md`（M2）、`docs/adr/0401-generic-hypothesis-validation.md`（AD-5）、`docs/implementation/A2_EP1_Issue_Breakdown.md`（I5：原始 IC 证据保留）

## 1. 目标

把 Lifecycle Ledger（M2-a 已就绪）与 M1 的测量/判决产物聚合为**只读的 Alpha Memory 投影**，按 `hypothesis_id` 形成证据链：

```
hypothesis → lifecycle events → validation evidence (IC → Gate → Reason) → pruning → decay
```

并支持**死因账本**查询（by source / by regime / by reason）与 **cycle digest**（给人类作者的结构化回顾，供 M5 消费）。

## 2. 范围与边界

**范围内（本 issue）**
- `src/sigforge/layer7_evolution/alpha/memory.py`：
  - `ValidationEvidence` 结构化记录（raw IC + normalized IC + verdict + judgment + reason 关联；`ic_series` 原始证据随行保留）。
  - `record_validation_evidence` / `load_validation_evidence`：EvaluationLedger `kind="alpha_validation"` 的写入（ledger append，允许）与读取（schema 单点定义）。
  - `HypothesisMemory` 聚合视图 + `build_memory_view`（组合 LifecycleLedger 事件、EvaluationLedger 验证证据与 gate 快照、pruning verdict、decay provider）。
  - `death_ledger` / `death_ledger_by_source` / `death_ledger_by_regime` / `death_ledger_by_reason`。
  - `cycle_digest`（passed / killed / backlog + 死因计数；可选 `cycle_start` 时间窗）。
- 验证：`tests/test_alpha_memory_view.py`（种子存储装配断言）。

**范围外（不做）**
- 不新建平行存储（决策 4）；投影只读，唯一写入是 EvaluationLedger 的 validation append。
- M3 Research Loop Wiring（谁调用 `record_validation_evidence` 的接线）、M4 Draft Pipeline、M5 Cycle Validation 工具化、B 阶段。
- 不改 `LifecycleLedger` / `hypothesis_registry` / `evaluate_gate` / `scorecard` 既有行为。

## 3. 数据来源（均为现有存储/产物）

| 证据段 | 来源 | 说明 |
|---|---|---|
| lifecycle 迁移事件 | `LifecycleLedger.events()` | 顺序事件，`reason.primary` 受控词表 |
| validation 证据 | `EvaluationLedger` `kind="alpha_validation"` | IC 汇总 + normalized + verdict + judgment |
| gate 快照 | `EvaluationLedger` `kind="alpha_gate_snapshot"` | 复用 `pruning_run.load_gate_snapshots` |
| pruning 杀因 | `pruning.evaluate_pruning` | 滚动窗口 kill 统计 |
| decay | 调用方注入的 provider（如 `AlphaDecayMonitor.snapshot`） | 可选 |

## 4. 冻结契约（本 issue）

1. `ValidationEvidence` 同时携带 **raw 与 normalized** IC 证据（方向归一不改原始值；Memory 能回答"判了什么"与"原始证据是什么"）。
2. `ic_series` 原始序列随 validation 记录保留（I5 契约的落点）。
3. 死因 = 终端迁移事件的 `reason.primary` + 最近一条 validation 的 IC 证据；`DeathCause` 为只读值对象。
4. 投影函数全部只读；测试断言构建视图后各 ledger 计数不变。

## 5. 验收标准

- `test_alpha_memory_view`：种子装配后，视图含全部注册假设；lifecycle 有序；validation 正确 join；current_status 与 ledger 回放一致。
- 死因账本：`by_source / by_regime / by_reason` 分组正确；killed 假设的死因可回答"为什么死 + 原始 IC 是什么"。
- `cycle_digest`：passed/killed/backlog 计数正确；可选 `cycle_start` 过滤生效。
- SHORT 假设经 `ValidationEvidence.from_validation` 后 `normalized_ic_mean = -raw`，raw 原样保留。
- 只读性：构建视图前后，LifecycleLedger 与 EvaluationLedger 行数不变。

## 6. 退出 Gate

- `rtk pytest tests/test_alpha_memory_view.py` 全绿。
- alpha 层受影响面回归全绿（`test_alpha_*`、`test_validation_*`、`test_lifecycle_ledger`、`test_registry_ledger` 等）。
- 无未解释行为变化；`memory.py` 不修改任何既有模块行为。