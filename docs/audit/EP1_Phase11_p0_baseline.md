# EP1 Phase 11 P0 Baseline（Claim Gate 实施前）

> **Run:** 2026-08-05 · **Branch:** `codex/ep1-phase11-claim-gate`（自 `master@4d9a542` 创建）
> **Scope:** 只读基线核验，零代码变更。

## 1. Git / 工作区状态

- master HEAD: `4d9a542 feat(layer2): complete EP1 phase 10 real factor measurement acceptance`
- 分支：`codex/ep1-phase11-claim-gate`（新建，基于 master）
- 未跟踪文档（本基线 commit 一并纳入）：`docs/adr/0514-alpha-validity-claim-gate.md`（v0.3）、`docs/implementation/EP1_Phase11_Issue_Breakdown.md`（v0.1）、`docs/implementation/EP1_Phase11_Implementation_Plan.md`（v0.1）
- 无生产代码变更；无其他未跟踪/修改文件。

## 2. Phase 10 真实证据核验（data/phase10_r1/sigforge_evaluation.db）

| hypothesis | measurement_source | sample_n | measured_regime | verdict |
|---|---|---|---|---|
| H-R1 | measured | 210 | all | killed |
| H-R2 | measured | 210 | all | killed |
| H-R3 | measured | 210 | all | killed |

- `kind='alpha_validation'` 行数：3（与 `docs/audit/phase10_i6_r2_acceptance_evidence.json` 一致）。

## 3. 定向基线测试

- `tests/test_validation_runner.py`：**25 passed**（17.18s）。
- 说明：全量 269 定向集与 B1/B2/B3/B4/B5/EP1 既有退出门的回归在 P4 退出门阶段执行（PARITY-2）。

## 4. 结论

- 基线干净；前置条件满足（ADR-0514 v0.3 / IB v0.1 / Plan v0.1 / Phase 10 证据在位）。
- 进入 P1（I1 `ClaimPolicy` v1 + I2 claim 证据读取 / REAL-PROV / label provenance）。
