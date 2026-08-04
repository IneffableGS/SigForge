# Legacy Validation Path Deletion Review（只读审计）

> **Status:** 审计完成 + 已实施（2026-08-04，ADR-0511 / EP1 Phase 9）
> **Scope:** `validate_step` / `ics_provider` / `provider_for` 三个 legacy API 的删除可行性
> **Basis:** 全仓库调用方搜索（src / scripts / tests / docs）；canonical 收敛验证
> **约束:** 不修改代码、不删除 API、不创建实施 PR——本报告仅给出删除评审结论与最小删除范围

## 1. Canonical Validation Path 收敛验证

**生产路径已唯一收敛到 `run_validation`：**

| 生产入口 | 路径 | 是否 canonical |
|---|---|---|
| `sf alpha validate`（`cli/alpha.py:276`） | → `run_validation` | ✅ |
| `sf alpha experiment run`（`cli/alpha.py` `make_validate_hook`） | → `validate_hook` → `run_validation` | ✅ |
| 轮起始自动验证（Phase 5） | → `validate_hook` → `run_validation` | ✅ |
| `sf alpha cycle check` / outcome / graph | 不调用验证（只读投影） | n/a |

**非生产遗留验证路径**：`validate_step`（`experiment.py:101`）——仅在 `run_round` 的 legacy 分支（`validate_hook is None` 且 `approval_callback` 注入时）被触发；该分支的**唯一现实调用者 = B3/B4 退出门 + 测试**。生产 CLI 永远传 `validate_hook` 或走 `simulate`，不触发。

## 2. 调用方分类（全仓库）

### `validate_step`（定义 `experiment.py:101`）
| 类别 | 调用方 | 行号 |
|---|---|---|
| 生产（legacy 分支） | `experiment.py` run_round 内 | 420 |
| scripts / exit gates | `scripts/b3_exit_gate.py`（E5 parity 直接调用） | 484 |
| tests | `test_experiment_validate_parity.py`（parity 锁定） | 61/83/96/112/124 |
| tests | `test_experiment_replay.py` | 206 |
| docs | ADR-0507（F4/AD-1/Phase-3）、ADR-0503、audit/EP1_Phase1_review 等 | 引用性 |
| dead code | 无（无孤立定义） | — |

### `ics_provider`（参数，`experiment.py:352/576`）
| 类别 | 调用方 | 行号 |
|---|---|---|
| 生产（legacy 分支） | `experiment.py` 校验 + 分支 | 371-372/418-424 |
| scripts / exit gates | `scripts/b3_exit_gate.py`（`_ics_provider` 注入） | 144/238/251/435 |
| scripts / exit gates | `scripts/b4_exit_gate.py` | 345 |
| tests | `test_experimenter_round.py` | 114/187 |
| tests | `test_experiment_replay.py` | 107/128/173 |
| dead code | 无 | — |

### `provider_for`（定义 `validation_runner.py:379`）
| 类别 | 调用方 | 行号 |
|---|---|---|
| 生产 / CLI / scripts / exit gates | **零** | — |
| tests | `test_validation_runner.py`（纯测量契约 + 未知假设 raises） | 255/268 |
| docs | `validation_runner.py` docstring、`cli/alpha.py:200` 注释、ADR-0507（F4） | 引用性 |

## 3. 逐 API 评审

### 3.1 `provider_for`
- **生产路径依赖**：无（零 src/scripts 调用）。
- **语义替代**：factor-only 纯测量（`build_ics`），已被 `run_validation` / `_measure` 内部取代。
- **Exit gate 影响**：无。
- **删除风险**：低（连带删除 `test_validation_runner.py` 2 个测试 + docstring 提及）。
- **推荐：DELETE**（可立即执行）。

### 3.2 `validate_step`
- **生产路径依赖**：无（CLI 不触发；legacy 分支仅退出门/测试）。
- **语义替代**：判定链路（scorecard→gate→evidence→lifecycle）与 `run_validation` 同构；**唯一独有能力 = 外部注入 `ics` 序列**（`run_validation` 当前无此参数）。`a2_exit_gate.validate()`（scripts 内 parity oracle）同样依赖外部 ics 注入。
- **Exit gate 影响**：B3 门 E5（直接调用做 parity）+ E1/E3/E7（经 deprecated 路径间接）；B4 门 E1（间接）。B5 / A2 / EP1 门无引用。
- **删除风险**：中。前置 = B3/B4 退出门迁移（见 §5）+ parity 测试重构。
- **推荐：DEPRECATE（维持现状标记）→ 条件 DELETE**（迁移完成后）。

### 3.3 `ics_provider`
- **生产路径依赖**：无（仅 legacy deprecated 分支）。
- **语义替代**：`validate_hook` 已替代（测量驱动）；**但退出门用 `_ics_provider` 做确定性固定 IC 注入**（无真实 panel 依赖）——这是 deprecated 路径的独有用途。
- **Exit gate 影响**：B3（E1/E3/E7）+ B4（E1）。
- **删除风险**：同 `validate_step`（退出门迁移捆绑）。
- **推荐：DELETE（与 `validate_step` 捆绑删除）**。

## 4. 结论：是否可安全删除

- **`provider_for`：可以安全立即删除**（零生产依赖，测试可同步删）。
- **`validate_step` + `ics_provider`：当前不能安全删除**——B3/B4 官方退出门仍依赖 deprecated 路径的**确定性外部 IC 注入**（固定种子、无 panel 依赖），且 parity 测试（`validate_step` ↔ `a2_exit_gate.validate`）锁定语义。删除前必须先完成退出门迁移 + parity 重构（§5 前置）。

## 5. 删除前置（最小迁移）

### 5.1 前置 A — `run_validation` 增加显式 `ics` 注入参数
- `run_validation(..., ics: list[float] | None = None)`：`ics` 非 None 时跳过测量（`_measure`），直接用注入序列（`window_returns` 显式或派生）。默认 None = 现状（测量）。
- 目的：吸收 `validate_step` / `a2_exit_gate.validate` 的"外部 ics 注入"语义，使删除后语义无损；B3/B4 退出门与 parity 测试改用此参数。
- 影响面：`validation_runner.py` 签名扩展（默认 None 零变化）+ 文档。

### 5.2 前置 B — B3/B4 退出门迁移
- `scripts/b3_exit_gate.py`：E1/E3/E7 由 `ics_provider=_ics_provider(...)` 改为 `validate_hook=make_validate_hook(...)` + `run_validation(ics=_ics(...))` 注入式 hook（或 `run_validation(ics=...)` 直连）；E5 parity 由 `validate_step` 改为 `run_validation(ics=...)` ↔ `a2_validate`。
- `scripts/b4_exit_gate.py`：E1 同步迁移。
- 保持确定性：固定种子 IC 注入在 `run_validation(ics=...)` 下可复现。

### 5.3 前置 C — parity 测试重构
- `tests/test_experiment_validate_parity.py`：`validate_step` 调用改为 `run_validation(ics=..., window_returns=RETURNS)`，锁定对象从 `validate_step` 迁移到 `run_validation`（判定语义不变，parity 目标保持）。

## 6. 最小删除范围（迁移完成后）

| 文件 | 符号/行 | 动作 |
|---|---|---|
| `layer7_evolution/alpha/experiment.py` | `validate_step` 定义（101-~170） | DELETE |
| `layer7_evolution/alpha/experiment.py` | `ics_provider` / `window_returns` / `approval_callback` 参数（352/371-372/576/620）+ legacy 分支（418-425） | DELETE |
| `layer7_evolution/alpha/validation_runner.py` | `provider_for`（379-~410）+ docstring 提及（37-38） | DELETE |
| `layer7_evolution/alpha/validation_runner.py` | 新增 `ics` 注入参数（前置 A） | ADD（吸收语义） |
| `tests/test_validation_runner.py` | `test_provider_is_pure_measurement` / `test_provider_unknown_hypothesis_raises`（252-270） | DELETE |
| `tests/test_experiment_validate_parity.py` | 迁移到 `run_validation(ics=...)` | REWRITE |
| `tests/test_experimenter_round.py` / `test_experiment_replay.py` | deprecated 用例（ics_provider/validate_step） | REWRITE |
| `scripts/b3_exit_gate.py` / `b4_exit_gate.py` | `_ics_provider` helper + deprecated 调用 | REWRITE（前置 B） |
| 文档 | ADR-0507（Phase-3 defer 项）、ADR-0503、audit 相关 | UPDATE |

## 7. 删除后测试与 Exit Gate 验收矩阵

| 门/测试 | 验收 | 前置 |
|---|---|---|
| B3 退出门 | deprecated 路径 → hook 路径迁移后全绿（E1-E5 + determinism + 双路径） | 前置 A/B |
| B4 退出门 | E1 迁移后全绿（cycle advance） | 前置 A/B |
| EP1 生产接线门 | 全绿（不受影响，零变更） | 无 |
| A2 cycle check | 全绿（不受影响） | 无 |
| `test_experiment_validate_parity.py` | 重构后 parity 锁定 `run_validation(ics=...)` ↔ `a2_validate` | 前置 A/C |
| `test_validation_runner.py` | provider_for 2 测试删除后其余全绿 | 直接 |
| `test_experimenter_round.py` / `test_experiment_replay.py` | deprecated 用例重构后全绿 | 前置 A/C |
| 定向回归（round_validation_hook / cli_* / experiment_* / draft / cycle） | 全绿 | 前置 A |
| **零判定改动断言** | scorecard / governance / policy / lifecycle / 判定语义不变 | 全程 |

## 8. 保留理由（若不做迁移）

- `validate_step` + `ics_provider` **必须保留的唯一原因** = B3/B4 官方退出门依赖"确定性外部 IC 注入"（固定种子、零 panel 依赖）。若不做前置 A（`run_validation(ics=...)` 注入），删除将破坏退出门的确定性验证能力。
- `provider_for` 无任何保留理由。

## 9. 推荐执行顺序（供后续阶段，本报告不实施）

1. 前置 A：`run_validation` 增加 `ics` 注入参数（+ 测试）。
2. 前置 B：B3/B4 退出门迁移 deprecated → 注入式路径（双路径全绿）。
3. 前置 C：parity 测试重构。
4. DELETE 三个 API + 连带测试 + 文档更新。
5. 验收矩阵全绿后关闭 ADR-0507 Phase-3 defer 项（零删除纪律退出条件达成）。