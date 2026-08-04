# ADR-0512: Cycle-2 Provenance Contract（NEW_SOURCE 研究动因引用 + W2 强制校验）

> **Status: Approved — v0.2**
> **Architecture Freeze: A2 v0.1**
> **Date: 2026-08-04**
> **Related:** `docs/audit/a2-first-execution-acceptance.md`（B 缺口发现）· `docs/A2_Alpha_Research_Infrastructure.md` §7（退出标准 B）· `docs/adr/0501-research-generator-draft-approval.md`（W2）· `docs/adr/0511-injected-measurement-evidence.md`

## Context

A2 首次真实执行验收发现：**退出标准 B（cycle 2 草稿引用 ≥1 条 cycle 1 判决）对 NEW_SOURCE 草稿必然 FAIL**——B1 规则生成器不附加 provenance（新 source 无自然父），W2 人类批准（`approve_draft`）也不强制补充研究动因。真实 W2 流程同样触发（非 fixture 特例），周期 2 相关性未闭合。

本 ADR 冻结：provenance 契约（结构化引用真实 Cycle 1 事件）、B1 生成器候选动因（machine-generated，仅默认值）、W2 最后治理门（缺失 → blocked，绝不自动补默认）。

## Approval Record（硬护栏 H1-H3 + 3 细节 + D1..D6）

**D1–D6 全部 Approved（A 方案）。**

### 硬护栏 H1 — provenance 必须引用真实 Cycle 1 事件
- 拒绝模糊文本（如 "based on previous research"）。
- 结构化引用至少含：`cycle_id`（来源周期）+ `hypothesis_id`（被引用假设）+ `verdict`（passed/killed）+ `decision_reference`（证据/判决引用）。
- **细节 1 — decision_reference 必须指向真实可定位对象**：不能只是 "cycle1 decision"，必须可追溯到实际 decision/verdict event（如 `trace_id` / EvaluationLedger 行 id / 生命周期事件引用），使引用链可审计、可回放。

### 硬护栏 H2 — B1 自动生成只是默认值，不取代人类判断
- B1 生成器产出 `machine_generated_provenance`（候选动因：如 "基于 H02 被 killed（IC_BELOW_RANGE），尝试 NEW_SOURCE open_interest"）。
- W2 人类批准时可**修改研究动因** → `human_approved_provenance`。
- **Exit Standard B 检查最终批准后的 provenance**（human_approved 优先，无 human 修改时 fallback machine_generated）。
- **细节 2 — machine provenance 确定性 tie-breaker 写死**：`recent killed → latest created_at → hypothesis_id ascending`——同时间戳也不产生非确定性。

### 硬护栏 H3 — approve_draft 是最后一道治理门
- **细节 3 — 双字段最终解析规则写死**：
  ```
  human_approved_provenance（非空）→ 使用
        ↓ 空
  machine_generated_provenance（非空）→ 使用
        ↓ 空
  BLOCK
  ```
- **BLOCK ≠ KILLED**：NEW_SOURCE 双 provenance 皆空 → `blocked / remain draft` → 不进入 Cycle 2 → 不产生 terminal verdict。绝不自动补默认 Cycle 1 引用后 approve（防 B 形式主义）。

### D6 验收边界
- 本阶段验收**继续使用 ADR-0511 injected evidence**——目标 = 验证 **Cycle 2 provenance contract 是否成立**，而非重新证明真实 IC 测量。
- 验收报告必须明确：**"A2 First Execution B 修复验收通过 ≠ Real-Market Measurement Acceptance"**——后者待真实 factor panel 数据补足后单独验收。

## Current Architecture Findings

- `DraftHypothesis.provenance: tuple[str, ...]`：hypothesis_id 字符串列表；`extends_prior: str | None`；`lineage: ResearchLineage | None`（basis + ref_hypothesis_id）。
- `check_exit_b`（`cycle.py:216`）：从 approval evidence 读 `provenance`/`extends_prior`/lineage ref → 与 cycle 1 verdict ids 交集。
- B1 `rule_generate` / `_candidate_params`（`research_agent.py`）：NEW_SOURCE 候选不设 provenance。
- `approve_draft`（`draft.py`）：`validate_draft_contract`（5 要素 + source_type）+ `check_draft_against_memory`（collision）→ 注册；**不校验 provenance**。
- A2 验收：cycle 2 NEW_SOURCE（open_interest）provenance 空 → B violation（H07）。

## Architectural Decisions（Approved）

### AD-1 — provenance 结构化契约（H1 / 细节 1）
- 新增 `ProvenanceRef`（frozen dataclass）：`cycle_id: str` + `hypothesis_id: str` + `verdict: str` + `decision_reference: str`（**真实可定位对象**：trace_id / evidence event id / lifecycle event 引用）。
- `DraftHypothesis.provenance` 扩展为 `tuple[ProvenanceRef, ...]`（旧字符串证据保留解析 fallback，新证据结构化）。
- `resolve_provenance_refs(evidence) -> list[ProvenanceRef]`（approval evidence 反序列化 + 旧格式兼容）。

### AD-2 — machine_generated_provenance（B1 默认值，H2 / 细节 2）
- B1 `rule_generate`：NEW_SOURCE 候选从 memories 选一条 cycle 1 判决作为研究动因 → `machine_generated_provenance`。
- **确定性选择**：`recent killed → latest created_at → hypothesis_id ascending`；无 cycle 1 判决 → 空（cycle 1 首轮无义务）。
- `decision_reference` 用被引用假设的 terminal 事件 / evidence 定位（如 `val-<hypothesis_id>` trace 或 terminal event 时间戳）。

### AD-3 — human_approved_provenance + 批准后写入（H2/H3 / 细节 3）
- `DraftHypothesis` 增加 `human_approved_provenance: tuple[ProvenanceRef, ...] = ()`。
- `approve_draft`：NEW_SOURCE 草稿（lineage basis == NEW_SOURCE）按**解析规则**（human 非空 → human；否则 machine 非空 → machine；双空 → BLOCK）判定；双空 → `blocked`（`provenance_missing`，remain draft）。
- 批准时最终 provenance 写入 creation evidence（human 优先 / machine fallback）。
- 非 NEW_SOURCE 草稿（EXTENDS/COUNTER 等）已有 lineage ref → 不新增校验（ref 必须存在）。

### AD-4 — Exit Standard B 检查最终批准后的 provenance
- `check_exit_b` 读取 approval evidence 的最终 provenance（human 优先 / machine fallback）→ 与 cycle 1 verdict ids 交集。
- 校验逻辑不变（引用机制），引用来源 = 批准后写入的最终动因。

## Alternatives Considered

- **Alt-1 只修 B1 生成器（不加 W2 校验）**：拒绝。机器出 bug / 人工新加草稿仍可无引用批准；B 变形式主义（H3）。
- **Alt-2 approve_draft 自动补默认 Cycle 1 引用**：拒绝。伪造研究动因，B 标准彻底失效（H3 / 细节 3）。
- **Alt-3 provenance 保持模糊字符串（"based on previous research"）**：拒绝。不可审计、不可回放（H1 / 细节 1）。
- **Alt-4 单字段（machine 覆盖 human）**：拒绝。人类动因被机器覆盖，违背 W2 治理权（H2）。
- **Alt-5 machine 动因随机选择**：拒绝（细节 2）。确定性 tie-breaker 保证可复现。

## Consequences

**正向**
- 退出标准 B 在真实 W2 流程下可满足（NEW_SOURCE 有可解析动因引用）。
- 周期 2 相关性闭合（引用链可审计、可回放：decision_reference 可定位到真实事件）。
- W2 治理权保留：机器给候选动因，人类确认/修改；批准是最后治理门。
- 防形式主义：缺失 provenance 绝不自动补默认；BLOCK ≠ KILLED。

**成本与风险**
- `DraftHypothesis` / approval evidence 契约扩展（ProvenanceRef 结构化）→ 序列化/反序列化兼容（旧证据字符串 fallback）。
- B1 生成器改动（NEW_SOURCE 动因选择 + tie-breaker）。
- `approve_draft` 新增 blocked 条件（provenance_missing）→ 现有测试/退出门需同步（B1 门、M4 草拟测试）。
- `check_exit_b` 读取最终 provenance → 现有证据兼容。

**不扩大范围**
- 不改变 A（碰撞 justification）语义。
- 不引入"自动补默认 Cycle 1"。
- 不改 Validation 测量语义（D6：injected 维持）。

## Migration Boundary

**范围内（批准后实施）**
1. `ProvenanceRef` + `resolve_provenance_refs`（序列化/兼容 + decision_reference 可定位）。
2. B1 `rule_generate` NEW_SOURCE 动因生成（machine_generated_provenance + 确定性 tie-breaker）。
3. `DraftHypothesis.human_approved_provenance` + to_dict/from_dict。
4. `approve_draft` 校验 + 最终 provenance 写入（H3 / 细节 3：human → machine → BLOCK）。
5. `check_exit_b` 读最终 provenance。
6. 测试 + 退出门（B1/M4）+ A2 验收重跑（B 修复验收，injected）。

**范围外（明确不做）**
- 不豁免 NEW_SOURCE 的 B 义务。
- 不自动补默认引用。
- 不改 Validation 测量语义。
- Real-Market Measurement Acceptance（待真实 factor panel 数据补足后单独验收）。

## Decision Record（v0.1 → v0.2）

- **D1** provenance 形态：**A=结构化 `ProvenanceRef`（Approved）**；B 拒绝。
- **D2** machine/human 字段：**A=草稿双字段（Approved）**；B 拒绝。
- **D3** 校验时机：**A=`approve_draft` 内 blocked（Approved，最后治理门）**；B 拒绝。
- **D4** B 检查来源：**A=最终批准后的 provenance（human 优先 / machine fallback，Approved）**；B 拒绝。
- **D5** NEW_SOURCE 动因选择：**A=确定性（recent killed → latest created_at → hypothesis_id ascending，Approved）**；B 拒绝。
- **D6** 重跑验收证据：**A=维持 injected（ADR-0511，B 修复验收；Real-Market Measurement 单独验收，Approved）**；B 拒绝。
- **细节冻结**：decision_reference 可定位 / tie-breaker 写死 / 双字段解析规则（human → machine → BLOCK，BLOCK ≠ KILLED）。