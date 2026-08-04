# A2 首次真实执行验收（First Real-Execution Acceptance）

> **Status:** PARTIAL — 主标准闭环达成；退出标准 A/C/D 通过；**B 发现真实缺口** — 2026-08-04
> **Basis:** `docs/A2_Alpha_Research_Infrastructure.md` §7（退出标准 A-D）· `docs/adr/0511-injected-measurement-evidence.md`（注入通道）· 真实持久化 `data/a2_first_execution/`（lifecycle / evaluation / draft 真实 SQLite/JSON）
> **数据说明:** 真实 `data/factor_panel.db` 数据不足（factor_values 9 行 / forward_returns 2 行），验证证据经 ADR-0511 Injected Measurement Evidence 通道注入（该通道是正式测试/验收路径）；Research 环节由 B1 规则生成器真实执行。

## 执行链路（全真实代码路径）
1. **Cycle-1 验证**：`run_validation`（内置 H01 funding_zscore → passed；H02 ob_imbalance → killed）。
2. **Research**：B1 规则生成器（`generate_drafts`，directive `allowed_lineage=[NEW_SOURCE, EXTENDS_PRIOR, COUNTER_HYPOTHESIS, CONDITIONING]`，sources=[open_interest, funding_zscore]）→ 生成 2 个 NEW_SOURCE 草稿。
3. **W2 批准**：`approve_draft`（author_of_record="a2-acceptance"）→ H06/H07（open_interest）。
4. **Cycle-2 验证**：`run_validation` → H06/H07 passed。
5. **Memory**：`build_memory_view`（完整证据链）。
6. **Allocation**：`build_strategy_candidates` + `bandit_eligible_pool` → 3 candidates（H01/H06/H07）→ pool=3，`is_arms=False`。
7. **双周期 Cycle Validation**：`run_cycle_validation(cycle_start=boundary)`。

## 验收结果

| 标准 | 结果 | 证据 |
|---|---|---|
| **主标准** 完整闭环周期跑通（Research→Validation→Memory→Allocation） | ✅ PASS | 全链路真实执行：B1 生成 2 → 批准 2 → 验证 4（verdict+evidence+lifecycle）→ Memory → 3 candidates → pool 3 |
| **A** 禁止无解释重复 | ✅ OK | cycle 2 无与 cycle 1 杀假设碰撞（NEW_SOURCE open_interest 非 ob_imbalance） |
| **B** cycle 2 草稿引用 cycle 1 判决 | ✅ **PASS（ADR-0512 修复后）** | NEW_SOURCE 草稿经 machine/human provenance 引用 cycle 1 判决（重跑 B OK） |
| **C** 证据链完整（状态+IC+reason） | ✅ OK | 参与假设（4 个）全有 evidence + judgment + 状态迁移 |
| **D** 分配端到端（Passed→Candidate→Eligible Pool） | ✅ OK | 3 passed+validated → candidates → pool（is_arms=False，可查询） |
| **周期 2 相关性**（cycle 2 与 cycle 1 Memory 相关） | ⚠️ 待 B 补齐 | 引用机制（check_exit_b）已实现；NEW_SOURCE 无引用 → 相关性未闭合 |

## 发现：退出标准 B 与 B1 生成器的真实缺口

### 现象
Cycle 2 的 NEW_SOURCE 草稿（B1 规则生成器产出）**provenance 为空、lineage 无 ref** → `check_exit_b` 要求每个 cycle 2 草稿引用 ≥1 条 cycle 1 判决 → violation。

### 根因
- B1 规则生成器对 NEW_SOURCE 候选**不附加 provenance**（新 source 无自然父；`_candidate_params` 只设 basis/source/direction/regime/context）。
- W2 人类批准环节（`approve_draft`）**不强制补充 provenance**——批准 NEW_SOURCE 草稿时研究动因可留空。
- 结果：cycle 2 的"全新研究方向"草稿天然无法满足 B（引用义务），除非人类批准时显式附加。

### 影响
- 周期 2 相关性（A2 追加退出标准）依赖 B 机制——NEW_SOURCE 无引用时相关性未闭合。
- 这不是测试问题：真实 W2 流程（B1 生成 → 人类批准）同样会产生无引用的 NEW_SOURCE 草稿。

### 修复方向（待裁决，非本验收实施）
1. **B1 生成器**：NEW_SOURCE 草稿附加 provenance（引用一条 cycle 1 判决作为研究动因，如"cycle 1 的 ob_imbalance 杀因启示 open_interest"）——机器生成候选动因。
2. **W2 批准**：`approve_draft` 校验——cycle 2 批准 NEW_SOURCE 草稿时强制 `provenance` 非空（人类补充研究动因）。
3. **B 标准细化**：对 NEW_SOURCE 定义"引用义务"（必须引用，但引用对象可为 cycle 1 任意判决作动因）——不豁免（豁免削弱相关性）。

## 结论
- **A2 主标准闭环达成**：Research → Validation → Memory → Allocation 在真实持久化上端到端跑通，A/C/D 全绿。
- **B 缺口真实存在**：NEW_SOURCE 草稿的研究动因引用未在任何环节强制生成 → 周期 2 相关性未闭合。
- 建议：按修复方向 1/2（或组合）补齐后重跑本验收 → 目标 A-D 全绿 + 周期 2 相关性闭合。

## 产物
- 验收结果：`data/a2_first_execution/acceptance_result.json`
- 持久化：`data/a2_first_execution/alpha_lifecycle.db` / `sigforge_evaluation.db` / `alpha_drafts.json`
