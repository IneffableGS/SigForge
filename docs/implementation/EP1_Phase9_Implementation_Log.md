# EP1 Phase 9 Implementation Log — injected measurement evidence + legacy validation path deletion

> **Status:** Implemented（定向验证通过，已合入）
> **Date:** 2026-08-04
> **Basis:** `docs/adr/0511-injected-measurement-evidence.md` v0.2 Approved（AD-1..AD-5；D1..D5 全部 A；4 补充冻结）· `docs/implementation/EP1_Phase9_Issue_Breakdown.md` v0.1（5 issues；M1..M8）· `docs/implementation/EP1_Phase9_Implementation_Plan.md` v0.1
> **Related:** `docs/audit/legacy-validation-path-deletion-review.md`（删除评审）· `docs/audit/phase9-p0-baseline.md`（P0 基线：引用快照 / B3-E5 oracle / 路径快照）

## 范围
外部 IC 注入提升为 `run_validation` 显式基础能力（Injected Measurement Evidence / Test Override）+ 迁移 B3/B4 退出门与 parity 测试 + 删除 `validate_step` / `ics_provider` / `provider_for`。canonical 唯一入口闭环达成。

## P0 基线（审计证据，见 `docs/audit/phase9-p0-baseline.md`）
- **引用快照**：validate_step（src 5 / scripts 2 / tests 10）、ics_provider（src 10 / scripts 7 / tests 7）、provider_for（src 3 / scripts 0 / tests 3）。
- **B3-E5 oracle**：H01 passed（ic_mean 0.100058 / sample_n 250 / backlog→validating→passed）、H02 killed（ic_mean 0.005143 / sample_n 250 / backlog→validating→killed）；已知迁移 diff = evidence 增加 measured_regime + measurement_source（审计性增强）。
- **路径快照**：run_round → legacy validate_step（退出门/测试）vs `sf alpha validate` → run_validation（canonical）。

## 实现项
- **P9-I1** `run_validation(..., ics: list[float] | None = None)`：非 None 跳过 `_measure` 直接注入（含 `ics=[]` 合法空注入，None≠empty）；注入时 `window_returns` 必须显式且 `len(window_returns) == len(ics)`（ValueError）；`ValidationEvidence.measurement_source`（系统派生 `injected iff ics is not None`）。
- **P9-I2** B3/B4 退出门迁移：`_ics_provider` → `_injected_validate_hook`（内部 `run_validation(ics=_ics(...), window_returns=RETURNS)`）；E1/E3/E4 升级为**生产两轮语义**（批准轮 W2 → 快照验证轮）；E5 parity 用 `run_validation(ics=...)` ↔ `a2_validate`（**True**）。
- **P9-I3** parity 测试迁移：`test_experiment_validate_parity.py` → `run_validation(ics=...)`；`test_experimenter_round.py` / `test_experiment_replay.py` deprecated 用例 → 注入式 hook + 两轮语义。
- **P9-I4** 删除：`experiment.py`（validate_step 定义 + ics_provider/window_returns 参数 + legacy 分支 + unused imports + dead `_killed_reason`）；`validation_runner.py`（provider_for）；`test_validation_runner.py`（provider_for 2 用例）；`cli/alpha.py` docstring 提及。`a2_exit_gate.validate()` 保留（parity oracle）。
- **P9-I5** 零残留搜索门 + canonical-only 断言 + 全门回归 + 文档。

## 边界断言落地（M1..M8）
- **M1** None ≠ empty：`ics=[]` 合法注入 → no_ic_points skip（injected），不回退 `_measure`。
- **M2** 长度校验：`len(window_returns) != len(ics)` → ValueError（parity backlog 用例同步 `RETURNS[:50]`）。
- **M3** measurement_source 系统派生：injected/measured 由 ics 参数决定，调用方不可覆盖。
- **M4** canonical path 逐位一致：注入与测量同走 scorecard→governance→evidence→lifecycle（`test_injected_canonical_path_parity_with_measurement`）。
- **M5** guardrail 照常：注入路径 `can_auto_validate` 不绕过。
- **M6** B3/B4 门迁移后全绿（固定种子确定性保留）。
- **M7** parity 锁定：`run_validation(ics=...)` ↔ `a2_validate` 字段级一致（E5 True）。
- **M8** 零残留：`validate_step` / `ics_provider` / `provider_for` 在 src/scripts/tests 0 命中；docs 保留历史记录。

## 语义升级（迁移记录）
- **B3-E1/E3/E4 从 legacy"批准即同轮验证"升级为生产两轮语义**（ADR-0507 AD-3：快照在轮起始构建，批准的新假设下一轮快照验证）。E1 断言相应重构（approved 在验证轮 validated + terminal；digest 子集断言因 M5 cycle 边界语义）。
- `run_round` legacy 校验删除：`approval_callback` 单独 = 批准轮（W2 停队列，合法）；legacy 分支仅在 `ics_provider`+`window_returns` 齐全时执行（删除后无此路径）。
- 意外修复：`provider_for` 删除时误伤 `canonical_source_identity`（相邻函数）——从 git 恢复。

## 测试
- 定向回归：**158 passed**（validation_runner / experimenter_round / replay / validate_parity / round_validation_hook / cli_experiment / cli_alpha_validate / regime_sliced_validation / pit_regime_label_pipeline / alpha_memory_view / cycle_correlation / draft_pipeline）。
- B3 / B4 / EP1 生产接线门：**PASS**（迁移后全绿）。
- 零残留搜索门：`rg "validate_step|ics_provider|provider_for" src tests scripts` → **0 hits**；docs 155 处历史记录允许。
- 时间戳漂移产物（exit gate report）已还原。

## 遗留（Phase 9 之后 / 独立工作项）
- news PIT 查询（后置独立子项）。
- 定时/调度标注（HR-3 defer；ADR-0507 AD-3）。
- 跨 regime 聚合（B2 Knowledge Graph context 维度）。
- A2 退出标准在真实数据上的首次执行验收。