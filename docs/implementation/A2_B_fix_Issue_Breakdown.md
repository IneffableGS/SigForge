# A2 Exit-B Fix Issue Breakdown — Cycle-2 Provenance Contract

> **Status: Draft for Review — v0.1**
> **Date: 2026-08-04**
> **Basis:** `docs/adr/0512-cycle2-provenance-contract.md` v0.2 Approved（AD-1..AD-4；H1-H3；3 细节；D1..D6 全部 A）
> **Scope:** ProvenanceRef 契约 + B1 machine 动因 + W2 强制校验 + check_exit_b 最终 provenance + A2 验收重跑

## 目标
退出标准 B 在真实 W2 流程下可满足：NEW_SOURCE 草稿有可解析、可定位的研究动因引用（machine 默认 + human 可改）；缺失 → BLOCK（≠ KILLED）；周期 2 相关性闭合。

## 代码事实（评审依据）

- `DraftHypothesis.provenance: tuple[str, ...]`（`draft.py`）+ `extends_prior` + `lineage`（basis/ref_hypothesis_id）。
- `check_exit_b`（`cycle.py:216`）：从 approval evidence 读 provenance/extends/lineage ref → 与 cycle 1 verdict ids 交集。
- B1 `rule_generate` / `_candidate_params`（`research_agent.py`）：NEW_SOURCE 候选不设 provenance。
- `approve_draft`（`draft.py`）：validate_draft_contract + check_draft_against_memory → 注册；不校验 provenance。
- approval evidence：`_approval_evidence`（`draft.py`）写入 creation event（contract + provenance + lineage + school 等）。
- `_approval_evidence` / `_lineage_from_evidence`（`cycle.py`）读取。

## Issue 拆分（5 issues）

### I1 — ProvenanceRef 契约 + resolve（P1/P6）
- `ProvenanceRef`（frozen dataclass）：`cycle_id` + `hypothesis_id` + `verdict` + `decision_reference`（**可定位**：trace_id / evidence event id / lifecycle event 引用）。
- `resolve_provenance_refs(evidence) -> list[ProvenanceRef]`：从 approval evidence 反序列化；旧字符串 provenance（["H01"]）fallback 解析（hypothesis_id + 空引用）。
- `ProvenanceRef.to_dict/from_dict` + `decision_reference` 校验非空（拒绝模糊文本）。
- **验收:** 结构化序列化/反序列化；旧证据 fallback；decision_reference 可定位（非空且格式校验）。

### I2 — B1 machine 动因生成（P2）
- `rule_generate` NEW_SOURCE 候选：从 memories 选 cycle 1 判决 → `machine_generated_provenance`。
- **确定性 tie-breaker**：`recent killed → latest created_at → hypothesis_id ascending`；无 cycle 1 判决 → 空。
- `decision_reference` 用被引用假设的 terminal 事件定位（如 `val-<hypothesis_id>` trace 或 terminal 时间戳）。
- **验收:** 同 memories 重复生成结果一致（确定性）；选择规则正确；无判决 → 空。

### I3 — human_approved_provenance + approve_draft 校验（P3/P4/P7）
- `DraftHypothesis.human_approved_provenance: tuple[ProvenanceRef, ...] = ()` + to_dict/from_dict。
- `approve_draft` NEW_SOURCE 分支：按解析规则（human 非空 → human；machine 非空 → machine；双空 → BLOCK）→ `blocked`（`provenance_missing`，remain draft，不注册、不进 cycle 2、无 terminal）。
- 批准时最终 provenance 写入 creation evidence（human 优先 / machine fallback）。
- 非 NEW_SOURCE（EXTENDS/COUNTER 等）不新增校验（ref 已存在）。
- **验收:** 双空 → blocked（≠ killed，status 不变）；human 覆盖 machine；最终写入正确；非 NEW_SOURCE 不受影响。

### I4 — check_exit_b 读最终 provenance（P5）
- `check_exit_b`：从 approval evidence 读最终 provenance（human 优先 / machine fallback）→ 与 cycle 1 verdict ids 交集（校验逻辑不变）。
- **验收:** 最终 provenance 生效；human 修改后按 human 判定。

### I5 — 测试 + 退出门 + A2 验收重跑（P8）
- 测试：I1-I4 断言（P1..P7）+ B1 门 / M4 草拟测试同步（approve_draft blocked 新条件）。
- A2 验收重跑：真实持久化 + B1 生成（machine 动因）→ approve（human 确认）→ 双周期 cycle check → **B 修复验收 PASS（injected，D6）**。
- 验收报告标注：**"A2 First Execution B 修复验收通过 ≠ Real-Market Measurement Acceptance"**。
- **验收:** B 修复验收全绿（A/B/C/D + 相关性闭合）。

## 边界断言（P1..P8）

- **P1** `decision_reference` 可定位（trace_id/event 引用，拒绝模糊文本）。
- **P2** machine tie-breaker 确定性：`recent killed → latest created_at → hypothesis_id ascending`。
- **P3** 双字段解析规则：`human_approved（非空）→ machine_generated（非空）→ BLOCK`。
- **P4** BLOCK ≠ KILLED：remain draft、不进 Cycle 2、无 terminal verdict。
- **P5** B 检查最终批准后的 provenance（human 优先 / machine fallback）。
- **P6** 旧字符串证据兼容（fallback 解析）。
- **P7** 非 NEW_SOURCE 草稿不新增校验。
- **P8** A2 验收重跑 B 修复验收 PASS（injected；Real-Market Measurement 单独验收）。

## 验收门

- 定向测试全绿（ProvenanceRef / B1 动因 / approve blocked / check_exit_b / 兼容）。
- B1 门 + M4 草拟测试 + 相关退出门全绿。
- A2 验收重跑：B 修复验收 PASS（A/B/C/D + 相关性闭合）。
- 变更面冻结：`draft.py` / `research_agent.py` / `cycle.py` / `lineage.py`（如需）/ `memory.py`（如需）/ 测试 / 文档。

## 明确不做
- 不豁免 NEW_SOURCE 的 B 义务。
- 不自动补默认 Cycle 1 引用。
- 不改 Validation 测量语义（injected 维持）。
- Real-Market Measurement Acceptance（真实 factor panel 数据补足后单独验收）。