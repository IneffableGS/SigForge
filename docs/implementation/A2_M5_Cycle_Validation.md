# A2 M5 — Cycle Validation Issue Spec

> **Status: Approved for Implementation (frozen by A2 v0.1 blueprint §6 M5 + 访谈退出标准 A 修正/R1)**
> **Freeze:** A2 v0.1 · ADR-EP1 v0.2
> **前置:** EP1 + M2-b + M3 + M4 完成（ValidationSpec、Memory 证据视图、Research Loop、Draft Pipeline 就绪）
> **关联:** `docs/A2_Alpha_Research_Infrastructure.md`（M5、退出标准 A-D、§7）、`docs/implementation/A2_M4_Draft_Pipeline.md`

## 1. 目标

把"周期消化 + 退出断言"做成可运行的工具，给人类作者一个结构化回顾，并把 A2 退出标准 A/B/C/D 变成可执行断言：

```
周期 digest（本轮过了 / 死了 / 为什么）-> sf alpha cycle check（退出断言工具化）
```

## 2. 范围与边界

**范围内**
- `src/sigforge/layer7_evolution/alpha/cycle.py`：
  - `split_cycles`：按 terminal lifecycle event 时间戳相对 `cycle_start` 划分 cycle 1 / cycle 2（与 `cycle_digest` 语义一致；无边界时全部视为 cycle 2）。
  - `check_exit_a`：**禁止无解释重复**（退出标准 A）——cycle 2 的 (source, regime) 与 cycle 1 已杀假设碰撞时，必须携带 `extends_prior`（EXTENDS_PRIOR）或 `human_override`（HUMAN_OVERRIDE）；否则 violation。
  - `check_exit_b`：**引用**（退出标准 B）——每个 cycle 2 草稿的 provenance（含 extends_prior）必须引用 ≥1 条 cycle 1 判决（killed/passed）。
  - `check_exit_c`：**证据链完整**（退出标准 C）——两周期参与假设的 状态 + IC + reason 齐全（creation-only 脚手架除外）。
  - `check_exit_d`：**分配端到端**（退出标准 D）——Passed → Candidate → Eligible Pool 可查询，且永不与 bandit arm 碰撞。
  - `run_cycle_validation`：端到端装配，输出 `CycleValidationReport`（两个周期 digest + 4 项断言 + passed）。
- CLI `sig-forge alpha cycle check --cycle-start <ISO> [--eval-db ...]`。
- Registry 跨进程恢复：`hypothesis_registry.restore_from_ledger` 从 Ledger 重建投影，revive 非 builtin 的草稿批准假设（H06+）；批准事件证据携带完整 V1 contract（M4 追加字段，向后兼容）。
- 验证：`tests/test_cycle_correlation.py`。

**范围外（不做）**
- 不改变 Gate / IC / pruning / bandit 任何行为。
- 不做 B 阶段 Autonomous Researcher；cycle 2 假设仍由人类作者产出（W2）。
- 不做周期数参数化（cycle 1/2 二分；多周期滚动留待后续）。

## 3. 冻结契约

1. **周期归属 = terminal event 时间戳**：`terminal.timestamp < cycle_start` → cycle 1；否则 cycle 2。无 `cycle_start` → 全部 cycle 2（单周期退化模式）。
2. **A（修正版）**：碰撞判定为 (source 相等) 且 (regime overlap：相等或任一侧为 "all")。放行仅两类：`extends_prior ∈ killed_ids`（EXTENDS_PRIOR）或 `human_override` 非空（HUMAN_OVERRIDE）。无解释碰撞 = violation。
3. **B**：cycle 2 草稿的 `provenance ∪ {extends_prior}` 与 cycle 1 判决 id 集合（killed/passed）交集非空。
4. **C**：参与者 = 有 validation 证据或 lifecycle 超过 creation 的假设；每位参与者须有 status（terminal event）、ic（最近 validation.ic_mean）、reason（validation.judgment 或 terminal reason.primary）。
5. **D**：pool 存在、`is_arms=False`、candidate_ids 与 `ARM_IDS` 不相交、每个 validated+passed 候选可经 `pool.by_hypothesis` 解析。
6. **Ledger 可自愈**：`restore_from_ledger(ledger)` 能重建 builtin + 草稿批准假设；重建后 cycle 校验结果与进程内一致。

## 4. 验收标准

- 种子双周期（cycle 1: H01 passed / H02 killed / H05 killed；cycle 2: H06 extends H02 + H07 引用 H01）→ `run_cycle_validation` passed=True，digest 正确。
- 无解释重复（同 (source, regime) 且无 extends/override）→ A violation。
- cycle 2 草稿无 provenance → B violation。
- 被杀假设无 IC 证据 → C violation。
- pool 空仍可查询（D ok，count=0）；arm 标志守卫可被检出。
- `restore_from_ledger` 后重新运行 cycle check，cycle 2 成员与结果不变（跨进程一致性）。
- CLI `alpha cycle check --json` 输出 report；pass 时退出码 0，fail 时 1。

## 5. 退出 Gate

- `rtk pytest tests/test_cycle_correlation.py tests/test_draft_pipeline.py tests/test_p2_evolution.py` 全绿。
- alpha 受影响面回归全绿（`test_alpha_*`、`test_loop_wiring`、`test_alpha_memory_view`、`test_lifecycle_ledger`、`test_registry_ledger`、`test_bandit_*`）。
- 不修改 Gate / IC / pruning / bandit / execution / policy 任何行为。
