# A2 M3 — Research Loop Wiring Issue Spec

> **Status: Approved for Implementation (frozen by A2 v0.1 blueprint §6 M3 + 访谈决策 R1/D2)**
> **Freeze:** A2 v0.1 · ADR-EP1 v0.2
> **前置:** EP1 + M2-b 完成（Gate 三值判决、Memory 证据视图就绪）
> **关联:** `docs/A2_Alpha_Research_Infrastructure.md`（M3 分层原则、退出标准 D）、`docs/implementation/A2_M2b_Evidence_Memory_View.md`

## 1. 目标

把 `Passed Hypothesis → Research Strategy Candidate → Bandit eligible pool` 做成**可查询**的端到端链路，到 eligible pool 为止。

## 2. 分层原则（硬约束）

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

- **Hypothesis ≠ Strategy ≠ Bandit Arm。**
- A2 只做到：`Passed Hypothesis → Research Strategy Candidate → Bandit eligible pool`。
- 过 Gate 假设**绝不直接成为 arm**（Bandit arm 是固定 4 school：`ARM_IDS`）；eligible pool 只到"候选"层。
- Reward 保持 counterfactual；真实结果接线（`OutcomeRewardHook`）留到 B 阶段，本 issue 不触碰。

## 3. 范围与边界

**范围内**
- `src/sigforge/layer7_evolution/alpha/loop.py`：
  - `ResearchStrategyCandidate`：一个通过假设的证据驱动候选（携带 provenance：假设 5 要素 + 最近一次 validated 的 IC 证据 + 判决 + reason）。
  - `build_strategy_candidates(memory_view)`：从 M2-b memory view 装配——`current_status == "passed"` 且最近一条 validation `judgment == "validated"`。
  - `bandit_eligible_pool(candidates)`：可查询的 eligible pool（规则单点：最近 validation `verdict_status == "passed"`）；显式断言池内 id 与 `ARM_IDS` 不相交（分层守卫）。
  - `run_research_loop(...)`：端到端装配（registry + ledgers → memory view → candidates → eligible pool）。
- 验证：`tests/test_loop_wiring.py`（端到端到 eligible pool 为止）。

**范围外（不做）**
- 候选→arm 的注入、Strategy Implementation / Execution Policy 层。
- Bandit 决策/奖励任何改动（Bandit 保持 shadow、observe-only、默认 OFF）。
- M4 Draft Pipeline、M5 Cycle Validation、B 阶段。

## 4. 冻结契约（本 issue）

1. 候选必须**证据驱动**：仅 `passed` 状态 + 最近 validation `judgment == "validated"` 的假设成为候选（无证据的 passed 不进池）。
2. eligible pool 规则单点：最近 validation `verdict_status == "passed"`（Gate 语义已含样本门槛，不重复判断）。
3. 分层守卫：eligible pool 的 candidate_id 与 `bandit.ARM_IDS` 永不相交；池对象明确标注"非 arm"。
4. 链路可查询：memory view / candidates / eligible pool 均可按 hypothesis 检索。

## 5. 验收标准

- 端到端：种子装配后 `run_research_loop` 返回 (memories, candidates, eligible_pool)，H01(passed+validated) 进入池，killed/backlog 不进。
- 无验证证据的 passed 假设不进候选。
- 池 id 与 `ARM_IDS` 不相交（守卫断言）。
- eligible pool 对象可查询：candidate_ids / count / provenance。

## 6. 退出 Gate

- `rtk pytest tests/test_loop_wiring.py` 全绿。
- alpha 受影响面回归全绿（`test_alpha_*`、`test_alpha_memory_view`、`test_bandit_*`）。
- 不修改任何既有模块行为（Bandit/决策/执行零改动）。