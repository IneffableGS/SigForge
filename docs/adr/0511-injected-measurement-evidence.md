# ADR-0511: Injected Measurement Evidence（外部 IC 注入提升为 run_validation 基础能力 + Legacy Path Deletion）

> **Status: Approved — v0.2**
> **Architecture Freeze: A2 v0.1 · EP1 v0.2**
> **Date: 2026-08-04**
> **Related:** `docs/audit/legacy-validation-path-deletion-review.md`（删除评审）· `docs/adr/0507-ep1-round-validation-hook.md`（AD-1 run_validation 唯一入口 / Phase-3 defer）· `docs/adr/0503-automated-experimentation.md`（validate_step parity）

## Context

Legacy Validation Path Deletion Review 结论：
- **canonical 已收敛**：生产路径（`sf alpha validate` / `experiment run`）唯一经 `run_validation`；`validate_step` 仅存于 `run_round` legacy 分支，现实调用者 = B3/B4 退出门 + parity 测试。
- **`validate_step` / `ics_provider` 必须保留的唯一理由** = B3/B4 官方退出门依赖**确定性外部 IC 注入**（固定种子、零 panel 依赖），且 parity 测试锁定 `validate_step` ↔ `a2_exit_gate.validate`（同为外部 ics 注入）。
- **`provider_for` 零生产依赖**，可直接删除。

本 ADR 冻结：把"外部 IC 注入"从 `validate_step` 的隐式能力**提升为 `run_validation` 的显式基础能力（Injected Measurement Evidence / Test Override）**，迁移全部消费者（B3/B4 退出门 + parity 测试），再删除 legacy 验证路径（`validate_step` / `ics_provider` / `provider_for`）。

## Approval Record（v0.1 → v0.2）

**D1–D5 全部 Approved（A 方案）。**

### 补充冻结（4 条）

1. **None ≠ empty**：`ics=None` = 走测量（`_measure`）；`ics=[]` = **注入空序列**（合法的测试 override，走 canonical path 产生 no_ic_points skip 语义，来源标记 injected）。两者语义严格区分，不得混淆。
2. **IC/returns 长度一致**：注入 `ics` 时 `window_returns` 必须显式且 `len(window_returns) == len(ics)`；不一致 → 硬错误（ValueError），不静默对齐。
3. **measurement_source 系统派生**：`"measured"` / `"injected"` 由系统按 `ics` 参数是否提供**自动派生**（`injected if ics is not None else measured`），调用方不能手动设置或覆盖。
4. **注入后 canonical path 逐位一致**：注入 `ics` 必须进入与真实测量**完全相同的** `scorecard → governance → evidence → lifecycle` canonical path（判定语义、证据形态、生命周期迁移逐位一致；仅 measurement_source 不同）。

## Current Architecture Findings

- `validate_step`（`experiment.py:101`）：`ics` + `window_returns` 显式注入 → scorecard → gate → evidence → lifecycle；与 `run_validation` 判定链路同构，独有能力 = 外部 ics 注入。
- `a2_exit_gate.validate()`（`scripts/a2_exit_gate.py:82`，parity oracle）：同样接受 `ics` 注入 + `expected_status` 断言。
- `run_validation`（`validation_runner.py`）：`ics` 始终来自 `_measure`（factor/signal 测量），无注入参数。
- B3 门 E1/E3/E7/E5 + B4 门 E1 使用 `_ics_provider`（固定种子 IC）+ `validate_step`；scripts 无任何 `validate_hook` 使用（"双路径"仅存在于测试层面）。
- `provider_for`（`validation_runner.py:379`）：factor-only 纯测量，零 src/scripts 调用。

## Architectural Decisions（Approved）

### AD-1 — `run_validation` 增加 `ics` 注入参数（Injected Measurement Evidence / Test Override）
- `run_validation(..., ics: list[float] | None = None)`：**`ics` 非 None 时跳过 `_measure`，直接使用注入序列**（含 `ics=[]` 空注入，None≠empty 冻结）；`None`（默认）= 现状测量路径，生产行为零变化。
- 定位：**测试/验证 override，不是生产测量路径**——退出门确定性验证、parity 测试、未来测试夹具使用。
- guardrail 保持：`can_auto_validate`（terminal / regime 语义）在注入路径下**同样执行**（AD-2）。

### AD-2 — 注入不绕过 guardrail、不改变判定语义（canonical path 逐位一致）
- 注入 ics 仅替换"测量结果"；**后续链路（scorecard → gate → evidence → lifecycle）逐位一致**（补充冻结 4）。
- `can_auto_validate` 在注入路径下照常执行（terminal 不重验、regime 语义不变）。
- Approval Record：不改变 scorecard / governance / Gate threshold / terminal verdict 语义。

### AD-3 — 注入与 window_returns
- 注入 `ics` 时 `window_returns` **必须显式提供**（与 `validate_step` / `a2_exit_gate.validate` 现状一致）；不触发测量派生。
- **长度一致校验**：`len(window_returns) == len(ics)`，不一致 → ValueError（补充冻结 2）。
- 显式 `window_returns` 仍经 `WINDOW_RETURNS_EXPLICIT` 标记（现状语义）。

### AD-4 — 注入证据必须可审计（measurement_source 系统派生）
- `ValidationEvidence` 增加 `measurement_source: str = ""`：`"measured"`（默认）/ `"injected"`。
- **系统派生**：`"injected" if ics is not None else "measured"`（补充冻结 3）；调用方不能手动设置/覆盖。
- 目的：Alpha Memory / EvaluationLedger 可区分"真实测量"与"测试 override"，防止注入证据污染死因账本/周期相关性判断（审计性）。
- ledger 行 payload 携带该字段；`from_validation` / `_evidence_from_payload` 同步。

### AD-5 — 迁移所有消费者后删除 legacy 验证路径
- 迁移顺序：① `run_validation(ics=...)` 落地（含 measurement_source 标记 + 长度校验）→ ② B3/B4 退出门由 `ics_provider` + `validate_step` 迁移到 `validate_hook` / `run_validation(ics=...)`（保持固定种子确定性）→ ③ parity 测试迁移（`run_validation(ics=...)` ↔ `a2_exit_gate.validate`）→ ④ 删除 `validate_step` / `ics_provider` / `provider_for` + 连带测试。
- 删除边界：`experiment.py`（validate_step + ics_provider/window_returns/approval_callback 参数 + legacy 分支）、`validation_runner.py`（provider_for）、连带测试重写。
- `a2_exit_gate.validate()`（scripts oracle）**保留**（parity 对标物，不在删除范围）。

## Alternatives Considered

- **Alt-1 退出门造真实 panel + label 测量**（不注入）：拒绝。破坏退出门确定性（固定种子 IC 是可复现断言的前提），成本高（panel/label 依赖）。
- **Alt-2 保留 validate_step 作为 deprecated 壳**（不删）：拒绝。双路径长期并存违反 canonical 收敛；AD-1 注入参数已吸收其全部语义。
- **Alt-3 注入不标记（measurement_source）**：拒绝。注入证据与真实测量在 Memory 中不可区分，污染死因账本与周期相关性审计。
- **Alt-4 注入绕过 guardrail**：拒绝。注入是验证 override，不是豁免；guardrail 语义必须统一。
- **Alt-5 注入空序列与 None 等同**：拒绝（补充冻结 1）。None = 走测量；`[]` = 注入空序列（合法 override），两者来源语义不同。

## Consequences

**正向**
- canonical 唯一入口 `run_validation` 同时承载测量与注入两种证据来源，legacy 路径可安全删除。
- B3/B4 退出门确定性验证能力保留（固定种子注入 + 显式 wr），迁移后语义不变。
- `measurement_source` 使 Memory 可审计"真实测量 vs 测试 override"。
- 零删除纪律退出条件达成（ADR-0507 Phase-3 defer 项关闭）。

**成本与风险**
- `run_validation` 签名扩展（默认 None 零变化）+ `ValidationEvidence` 字段变更（序列化/投影测试同步）。
- 长度校验（ics 与 window_returns）可能暴露既有测试的隐式长度不匹配——需同步修正（语义修正，非回归）。
- B3/B4 退出门迁移需保持固定种子 parity（风险中，迁移后双路径全绿断言）。
- parity 测试重构目标从 `validate_step` 迁移到 `run_validation(ics=...)`。
- 不改变 scorecard / governance / policy / lifecycle 判定。

**不扩大范围**
- 不引入"注入走生产路径"的语义（注入仅测试/退出门/parity 用）。
- 不改 `a2_exit_gate.validate()`。
- 不做 news PIT / 定时调度 / 跨 regime 聚合。

## Migration Boundary

**范围内（批准后实施）**
1. `run_validation(ics=None)` 注入参数 + 长度校验 + `measurement_source` 标记（ValidationEvidence / ledger）。
2. B3/B4 退出门迁移（`_ics_provider` → `run_validation(ics=...)` / `validate_hook`）。
3. parity 测试迁移（`validate_step` → `run_validation(ics=...)`）。
4. 删除 `validate_step` / `ics_provider` / `provider_for` + 连带测试（test_validation_runner 2 用例、test_experimenter_round / test_experiment_replay deprecated 用例）。
5. 文档更新（ADR-0507/0503/audit + 本 ADR 标记 Implemented）。

**范围外（明确不做）**
- 删除 `a2_exit_gate.validate()`。
- 注入证据进入生产测量语义（production 注入）。
- scorecard / governance / policy / lifecycle 判定改动。

## Decision Record（v0.1 → v0.2）

- **D1** 注入参数形态：**A=`ics: list[float] | None = None`（Approved）**；B 拒绝。
- **D2** 注入证据标记：**A=`ValidationEvidence.measurement_source`（Approved，系统派生）**；B 拒绝。
- **D3** 注入时 guardrail：**A=保持（Approved）**；B 拒绝。
- **D4** 注入时 window_returns：**A=必须显式 + 长度一致校验（Approved）**；B 拒绝。
- **D5** 迁移范围：**A=迁移 B3/B4 门 + parity 测试后删除 legacy（Approved）**；B 拒绝。
- **补充冻结**：None ≠ empty / IC-returns 长度一致 / measurement_source 系统派生 / 注入后 canonical path 逐位一致（4 条冻结）。