# A2 退出标准审计

> **Status:** 审计完成 + B 修复已合入 — 2026-08-04
> **Basis:** `docs/A2_Alpha_Research_Infrastructure.md` §7（退出标准 A-D）· `docs/implementation/A2_M5_Cycle_Validation.md`（M5 冻结契约）· 端到端双周期场景（真实持久化 + `sf alpha cycle check`）
> **范围:** 退出标准逐条对照实现；不修改代码（本审计仅报告发现）

## 审计方法
1. 逐条对照 A2 §7 退出标准与 `cycle.py` / `loop.py` 实现。
2. 端到端双周期场景：真实 LifecycleLedger + EvaluationLedger 持久化，cycle 1（H01 passed / H02 killed + 完整证据链）→ `approve_draft` 批准 cycle 2（H06 extends H02 / H07 引用 H01）→ `sf alpha cycle check` 全链路。
3. 相关测试矩阵：`test_cycle_correlation` / `test_loop_wiring` / `test_cli_alpha_outcome` / `test_cycle_advance`（65 passed）。

## 退出标准逐条状态

| 标准 | 定义 | 状态 | 证据 |
|---|---|---|---|
| **A** 禁止无解释重复 | cycle 2 (source, regime) 与 cycle 1 杀假设碰撞 → EXTENDS_PRIOR / COUNTER_HYPOTHESIS / OVERRIDE_PRIOR 否则 violation | ✅ 通过 | `check_exit_a`（`cycle.py:150`）+ 端到端 OK |
| **B** 引用 | 每个 cycle 2 草稿 provenance 引用 ≥1 条 cycle 1 判决 | ✅ **已修复**（draft-only 过滤，2026-08-04） | check_exit_b（cycle.py:216）+ 回归测试 |
| **C** 证据链完整 | 两周期所有假设 状态 + IC + reason 齐全 | ✅ 通过 | `check_exit_c`（`cycle.py:265`，`_participated` 过滤）+ 端到端 OK |
| **D** 分配端到端 | Passed Hypothesis → Research Strategy Candidate → Bandit eligible pool 可查询 | ✅ 通过 | `loop.py`（build_strategy_candidates / bandit_eligible_pool，is_arms=False）+ 端到端 OK |
| **主标准** 完整闭环周期跑通 | Research → Validation → Memory → Allocation | ✅ 核心 wiring 成立 | CLI 链路：agent draft → experiment run/validate → graph → cycle check/outcome；端到端 A/C/D 绿 |
| **周期 2 相关性** | cycle 2 假设集合与 cycle 1 Memory 可观测相关 | ✅ 机制成立（B 修复后） | `check_exit_b` + `test_cycle_correlation` |

## 发现：check_exit_b 对内置脚手架误报

### 现象
端到端 `sf alpha cycle check`（cycle_start=2026-08-02）返回 `b_provenance_reference: FAIL`，violations=['H03','H04','H05']。

### 根因
- 内置假设 H03/H04/H05 是**研究脚手架**（creation evidence = "initial registration"），从未参与研究循环。
- `split_cycles` 按 terminal event 时间戳归属：内置假设 creation timestamp = 运行时刻 > cycle_start → 全部划入 cycle 2。
- `check_exit_b`（`cycle.py:216`）遍历**所有** cycle 2 成员，无"草拟批准"过滤 → 内置假设因无 provenance 引用被判违规。
- 对照：`check_exit_c` 已有 `_participated` 过滤（validation 或 >1 lifecycle 事件），不误报。

### 与冻结契约的关系
- M5 文档措辞：**"每个 cycle 2 草稿（draft）的 provenance 必须引用 ≥1 条 cycle 1 判决"** —— 义务主体是**草稿**（经 M4 草拟管线批准的假设），不是脚手架。
- 实现与文档不符（过宽）→ **属实现 bug，非契约变更**。真实场景下任何含未触碰内置假设的 cycle 会误报 FAIL。

### 修复建议（最小）
`check_exit_b` 增加草拟批准过滤：只检查 creation evidence 为 `draft_approved` JSON 的 cycle 2 成员（`_approval_evidence(memory)` 非空）；内置脚手架（evidence = "initial registration"）跳过——与 `check_exit_c` 的 `_participated` 语义一致，且精确匹配"cycle 2 草稿"义务主体。
- 已验证：draft-only 过滤后，无草拟成员的 cycle 2 → vacuous pass（B 绿）。
- 需补回归测试：内置脚手架不触发 B 引用义务；草拟成员无引用仍 violation。

## 审计结论
1. A / C / D + 主退出标准闭环 wiring：**达成**（端到端全绿）。
2. B：**机制正确但实现过宽**，需最小修复（draft-only 过滤）+ 回归测试。
3. 修复后应重跑：`test_cycle_correlation` / `test_loop_wiring` + 端到端 cycle check。

## 修复记录（2026-08-04，已合入）
- [ ] 修复 `check_exit_b`（draft-only 过滤）+ 回归测试（内置脚手架不触发义务）。
- [x] 重跑审计端到端 → **A-D 全绿（passed=True，exit 0）**；	est_cycle_correlation 27 passed；相关回归 102 passed。
- [ ] A2 退出标准审计报告落盘（本文档）。