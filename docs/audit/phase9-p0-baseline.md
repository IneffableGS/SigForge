# EP1 Phase 9 P0 基线事实（审计证据）

> **Status:** 记录完成 — 2026-08-04
> **Purpose:** 删除 legacy 验证路径前的 3 个基线事实（引用快照 / 行为 oracle / 验证路径快照）；Phase 9 最终验收以本表为 parity 对标。

## 1. Legacy 引用快照

| API | src（生产） | scripts（exit gates） | tests |
|---|---|---|---|
| `validate_step` | 5（定义 experiment.py:101 + docstring 9 + legacy 分支 420 + validation_runner docstring 270） | 2（b3_exit_gate.py:55 import + 484 调用） | 10（validate_parity 5 + replay 2 + 其他） |
| `ics_provider` | 10（参数 352/576 + 校验 371-372 + legacy 分支 418-424 + 透传 620 + docstring） | 7（b3_exit_gate.py 144/238/251/435 + b4_exit_gate.py 345 + helper 定义 2） | 7（experimenter_round 2 + replay 4 + helper） |
| `provider_for` | 3（定义 validation_runner.py:379 + docstring 37-38 + cli/alpha.py:200 注释） | 0 | 3（test_validation_runner.py 255/268 + import 25） |

**关键位置**
- `run_round` legacy 分支：`experiment.py:417-427`（`validate_hook is None` 时 `validate_step(ics=ics_provider(...), window_returns=...)`）。
- parity oracle：`scripts/a2_exit_gate.py:82 validate()`（保留，不在删除范围）。
- `provider_for`：`validation_runner.py:379`（零生产调用）。

## 2. B3/B4 行为 Oracle

### B3 Exit Gate（P0 实测）
- **exit code: 0**（PASS）；报告 `data/b3_exit_gate_p9/exit_report.json`。
- 9 项 checks 全 OK（E1 orchestration / E2 budget / E3 replay / E4 schedule / E5 parity / determinism / M1 / B3 / B1-B2）。

### B3-E5 固定种子验证行为（validate_step oracle，`docs/audit/phase9_b3_validate_step_oracle.json`）

| 用例 | 种子 | IC 生成 | verdict | judgment | ic_mean | sample_n | lifecycle events |
|---|---|---|---|---|---|---|---|
| H01_passed | 11 | mean 0.10, std 0.008 | passed | validated | 0.100058 | 250 | backlog → validating(SAMPLE_INSUFFICIENT) → passed(GATE_PASSED) |
| H02_killed | 22 | mean 0.005, std 0.003 | killed | falsified | 0.005143 | 250 | backlog → validating(SAMPLE_INSUFFICIENT) → killed(IC_BELOW_RANGE) |

- `window_returns`：`RETURNS`（len=250，逐点递减样本见 oracle JSON）。
- evidence payload：完整 IC 序列 + verdict + judgment + falsifiable_ic_range（见 oracle JSON）。
- **已知迁移 diff**：validate_step evidence `measured_regime=""`（旧路径不设）；迁移后 `run_validation(ics=...)` evidence 将带 `measured_regime`（如 "all"）+ `measurement_source="injected"`——判定字段（gate_status/judgment/ic_mean/normalized_ic_mean/sample_n）与 lifecycle events 必须一致，evidence 字段增加属审计性增强（非回归）。

### B4 Exit Gate（P0 实测）
- **exit code: 0**（PASS）；报告 `data/b4_exit_gate_p9/exit_report.json`。
- 9 项 checks 全 OK（E1 cycle advance ADVANCED + cursor / ... / M1 / B3 / B4 / A2+B1+B2+B3）。
- B4-E1 用 `ics_provider=_ics_provider(...)`（固定种子 IC）驱动 run_round deprecated 路径 → cycle advance；迁移后需保持 ADVANCED + cursor 行为。

## 3. 验证路径快照（删除前）

```
run_round
  ├─ validate_hook 非 None（生产 CLI / Phase 5 轮起始）
  │    └─ validate_hook → run_validation   [canonical]
  └─ validate_hook is None + approval_callback（legacy，仅 B3/B4 退出门 + 测试）
       └─ validate_step(ics=ics_provider(...), window_returns=...)   [legacy]

sf alpha validate（cli/alpha.py:285）
  └─ run_validation   [canonical]
```

**canonical 唯一性（生产）**：CLI 全部经 `run_validation`；`validate_step` 仅 legacy 分支触发（退出门/测试）。

## 4. 迁移 parity 验收目标（P3）

- B3-E5：`run_validation(ics=_ics(seed,...), window_returns=RETURNS)` 判定字段 + lifecycle events 与 §2 oracle 一致（evidence 额外带 measured_regime + measurement_source）。
- B3 E1/E3/E7 + B4 E1：注入式 `validate_hook` 后固定种子行为与迁移前一致（exit 0 + checks 全 OK）。
- 零残留搜索门 + canonical-only 断言（见 Implementation Plan §3 P3）。