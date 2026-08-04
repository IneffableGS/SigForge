# A2 Exit-B Fix Implementation Log — Cycle-2 Provenance Contract

> **Status:** Implemented（A2 B 修复验收 PASS，已合入）
> **Date:** 2026-08-04
> **Basis:** `docs/adr/0512-cycle2-provenance-contract.md` v0.2 Approved（AD-1..AD-4；H1-H3；3 细节；D1..D6 全部 A）· `docs/implementation/A2_B_fix_Issue_Breakdown.md` v0.1（5 issues；P1..P8）· `docs/implementation/A2_B_fix_Implementation_Plan.md` v0.1（3 硬门）
> **Related:** `docs/audit/a2-first-execution-acceptance.md`（B 缺口 → 本阶段修复）

## 范围
Cycle-2 provenance contract：`ProvenanceRef` 结构化契约（可解析 + 可定位）+ B1 machine 动因（确定性 tie-breaker）+ W2 强制校验（human → machine → BLOCK）+ `check_exit_b` 读最终 provenance + A2 验收重跑（双结果）。

## 实现项
- **I1** `ProvenanceRef`（`lineage.py`）：cycle_id/hypothesis_id/verdict/decision_reference + `is_resolvable`（**可解析 + 可定位**，硬门 1）+ `resolve_provenance_refs`（新 dict / 旧字符串 fallback）。
- **I2** B1 `rule_generate` / `_draft_from_llm_item`：NEW_SOURCE 候选附加 `machine_generated_provenance`（`_pick_machine_provenance`，**确定性 tie-breaker：recent killed → latest created_at → hypothesis_id ascending**）；`decision_reference = terminal:<hid>:<ts>`（可定位）。
- **I3** `DraftHypothesis.machine_generated_provenance` / `human_approved_provenance` + to_dict/from_dict；`approve_draft`：
  - NEW_SOURCE 双字段解析：human 非空 → human；machine 非空 → machine；**双空 → BLOCK**（`provenance_missing`；首轮无判决豁免，AD-2）。
  - **可定位校验**（硬门 1）：final refs 的 `decision_reference` 必须 resolve 到 ledger 真实 terminal 事件，否则 `provenance_unresolvable` BLOCK。
  - 批准时最终 provenance 写入 creation evidence（human 优先 / machine fallback）。
- **I4** `check_exit_b` 用 `resolve_provenance_refs` 读**最终批准后的 provenance**（human 优先 / machine fallback 已写入 evidence）。

## 边界断言落地（P1..P8 + 硬门）
- **P1** decision_reference 可定位（is_resolvable；vague 文本不合法）。
- **P2** machine tie-breaker 确定性（重复生成一致；recent killed → H02）。
- **P3** 双字段解析：human → machine → BLOCK（human 覆盖 machine 测试）。
- **P4** BLOCK ≠ KILLED：草稿保持 draft、零 lifecycle、无 terminal（`test_approve_new_source_missing_provenance_blocks`）。
- **P5** check_exit_b 读最终 provenance（machine ref 使 B OK）。
- **P6** 旧字符串 provenance 兼容（fallback 解析）。
- **P7** 非 NEW_SOURCE 不新增校验（EXTENDS 草稿无 provenance 也 approve）。
- **P8** A2 验收重跑：**b_fix_acceptance = PASS**（B 从 FAIL → OK；A/C/D 全绿）；**real_market_measurement = NOT CLAIMED**（硬门 3 双结果）。

## 语义澄清（实施中发现）
- **首轮豁免**：`approve_draft` 的 BLOCK 只在 registry 存在 terminal 判决（cycle-2+ 场景）时触发；cycle-1 首轮（无判决可引用）NEW_SOURCE 双空豁免（与 AD-2 "cycle 1 首轮无义务" 一致，否则首轮无法批准任何新 source，A2 主标准闭环被阻断）。

## 测试
- `tests/test_cycle2_provenance.py`：**11 passed**（P1..P8 + 硬门）。
- 定向回归：**180 passed**（draft_pipeline / draft_batch / approval / cycle_correlation / loop_wiring / replay / experimenter_round / research_agent / draft_lineage / round_validation_hook / validation_runner / cli_experiment）。
- B1 退出门：**PASS**。
- A2 验收重跑：**b_fix_acceptance PASS**（A/B/C/D 全绿 + 相关性闭合）；`data/a2_first_execution/acceptance_result.json`。

## 遗留
- Real-Market Measurement Acceptance：真实 factor panel 数据补足后单独验收（NOT CLAIMED）。
- A2 退出标准最终确认（双结果合流）。