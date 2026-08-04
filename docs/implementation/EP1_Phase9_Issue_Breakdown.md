# EP1 Phase 9 Issue Breakdown — injected measurement evidence + legacy validation path deletion

> **Status: Draft for Review — v0.1**
> **Date: 2026-08-04**
> **Basis:** `docs/adr/0511-injected-measurement-evidence.md` v0.2 Approved（AD-1..AD-5；D1..D5 全部 A；4 补充冻结）· `docs/audit/legacy-validation-path-deletion-review.md`（删除评审）
> **Scope:** run_validation 注入参数 + measurement_source 标记 + B3/B4 门迁移 + parity 迁移 + 删除 validate_step/ics_provider/provider_for

## 目标
把"外部 IC 注入"提升为 `run_validation` 显式基础能力（Injected Measurement Evidence / Test Override），迁移 B3/B4 退出门与 parity 测试后删除 legacy 验证路径；canonical 唯一入口闭环达成。

## 代码事实（评审依据）

- `run_validation`（`validation_runner.py`）：ics 始终来自 `_measure`；`window_returns` 显式/派生；`ValidationEvidence.from_validation` 构造证据。
- `validate_step`（`experiment.py:101`）：ics + window_returns 注入 → scorecard → gate → evidence → lifecycle；`run_round` legacy 分支（418-425）用 `ics_provider`。
- B3 门（`scripts/b3_exit_gate.py`）：E1/E3/E7 `_ics_provider`（固定种子）+ E5 直接 `validate_step` ↔ `a2_validate`。
- B4 门（`scripts/b4_exit_gate.py`）：E1 `_ics_provider`。
- `provider_for`（`validation_runner.py:379`）：零生产调用。
- parity 测试：`tests/test_experiment_validate_parity.py`（validate_step ↔ a2）；`test_experimenter_round.py` / `test_experiment_replay.py`（ics_provider deprecated 用例）。

## Issue 拆分（5 issues）

### I1 — run_validation 注入参数 + measurement_source
- `run_validation(..., ics: list[float] | None = None)`：非 None 跳过 `_measure` 直接注入；`ics=[]` 合法注入（None≠empty）。
- 长度校验：注入时 `window_returns` 必须显式且 `len(window_returns) == len(ics)`，不一致 ValueError。
- `ValidationEvidence.measurement_source: str = ""`（"measured"/"injected"，**系统派生** `injected iff ics is not None`）；`from_validation` / `to_dict` / `_evidence_from_payload` 同步。
- **验收:** None → 测量零变化；[] → no_ic_points skip（injected）；长度校验；measurement_source 派生且不可覆盖。

### I2 — B3/B4 退出门迁移
- `scripts/b3_exit_gate.py`：E1/E3/E7 由 `ics_provider=_ics_provider(...)` 迁移到 `validate_hook`（内部 `run_validation(ics=_ics(...), window_returns=RETURNS)` 注入式）；E5 parity 由 `validate_step` 迁移到 `run_validation(ics=...)`。
- `scripts/b4_exit_gate.py`：E1 同步迁移。
- 保持固定种子确定性（`_ics` 生成逻辑不变）。
- **验收:** B3/B4 门迁移后全绿（E1-E5 + determinism）；固定种子 parity 与迁移前一致。

### I3 — parity 测试迁移
- `tests/test_experiment_validate_parity.py`：`validate_step(...)` → `run_validation(ics=..., window_returns=RETURNS)`；parity 目标（`run_validation(ics=...)` ↔ `a2_validate`）判定字段一致。
- `tests/test_experimenter_round.py` / `test_experiment_replay.py`：deprecated 用例（ics_provider）迁移到 `validate_hook` 注入式。
- **验收:** parity 锁定迁移后全绿；字段级/迁移形态/reason 三锁保持。

### I4 — 删除 legacy 验证路径
- `experiment.py`：删除 `validate_step` 定义 + `ics_provider`/`window_returns`/`approval_callback` 参数（run_round/run_experiment）+ legacy 分支（418-425）+ 校验（371-372）。
- `validation_runner.py`：删除 `provider_for`（+ docstring 提及）。
- 连带测试：`test_validation_runner.py` 删 provider_for 2 用例；其他测试同步去 legacy 引用。
- `a2_exit_gate.validate()` 保留（parity oracle，不在删除范围）。
- **验收:** `validate_step` / `ics_provider` / `provider_for` 零残留（src/scripts/tests 无定义/无调用）；全仓库 grep 干净。

### I5 — 回归 + 文档 + 合入
- 定向回归（validation_runner / round_validation_hook / experimenter_round / replay / validate_parity / cli_* / cycle / draft）+ B3/B4 门 + EP1 门 + A2 cycle check。
- 文档：ADR-0511 标记 Implemented；ADR-0507 Phase-3 defer 项关闭；deletion review 更新为已实施。
- **验收:** 全绿 + 零判定改动断言（scorecard/governance/policy/lifecycle 不变）。

## 边界断言（M1..M8）

- **M1** None ≠ empty：`ics=None` → 测量；`ics=[]` → 注入空序列 → no_ic_points skip（measurement_source=injected）。
- **M2** 长度一致：注入时 `len(window_returns) == len(ics)`，不一致 ValueError（不静默对齐）。
- **M3** measurement_source 系统派生：`injected iff ics is not None`；调用方不可手动设置/覆盖。
- **M4** canonical path 逐位一致：注入与测量走完全相同 scorecard → governance → evidence → lifecycle；仅 measurement_source 不同。
- **M5** guardrail 在注入路径照常：can_auto_validate（terminal/regime）语义不变。
- **M6** B3/B4 门迁移后全绿：固定种子确定性保留（迁移前后 parity 一致）。
- **M7** parity 锁定迁移：`run_validation(ics=...)` ↔ `a2_validate` 字段级一致。
- **M8** legacy 零残留：`validate_step` / `ics_provider` / `provider_for` 删除后无定义/无调用；`a2_exit_gate.validate` 保留。

## 验收门

- 定向测试全绿（新增注入参数 + measurement_source + 长度校验 + 迁移后 parity）。
- B3/B4 退出门 + EP1 生产接线门 + A2 cycle check 全绿。
- 变更面冻结：`validation_runner.py` / `experiment.py` / `scripts/b3_exit_gate.py` / `scripts/b4_exit_gate.py` / `tests/test_validation_runner.py` / `tests/test_experiment_validate_parity.py` / `tests/test_experimenter_round.py` / `tests/test_experiment_replay.py` / 文档。
- 零判定改动：scorecard / governance / policy / lifecycle 判定路径不变。

## 明确不做
- 删除 `a2_exit_gate.validate()`。
- 注入证据进入生产测量语义。
- news PIT / 定时调度 / 跨 regime 聚合。
- `run_validation` 之外的新验证入口。