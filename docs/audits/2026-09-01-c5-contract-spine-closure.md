# C5 — Contract Spine Decoupling Closure

* 日期：2026-09-01
* 实现 HEAD：`d70e0a8`（C5 实现）＋ `726028f`（C1-REM-003 baseline removal）＋
  `8ba44c8`（test import alignment）
* 性质：契约层（contracts）与 layer 反向依赖解耦；全部 architecture baseline
  存量债务收口；未改 Frozen Zone / 安全语义 / EvaluationLedger；未启用 live
  trading。

## 1. Capabilities

- **C5.1 Contract Spine Decoupling**：`sigforge.contracts.adapters` 收窄为
  policy/risk 两个纯契约适配器（`build_policy_partial`、`to_risk_verdict`）；
  forecast/research/outcome 适配器迁移至
  `sigforge.application.adapters.*`，切断 `contracts → layer1/2/3/7` 反向依赖。
- **C5.2 Consumer Alignment**：`decision_pipeline`、`trade_service`、
  `strategy_port`、`layer7_evolution/service` 及 8 个测试文件的 import 全部
  对齐新 adapter 位置；`tests/test_contract_adapters.py` 在 `8ba44c8`
  完成收口对齐。
- **C5.3 Baseline Debt Closure（C1-REM-003）**：经 Human Gate 批准后删除
  `config/governance.yaml` 中全部 6 条存量 baseline
  （`cli→layer5_execution`、`layer2_factor→layer5_execution`、
  `contracts→layer1/2/3/7`）；`architecture_baseline.edges = []`，
  无 stale baseline、无新违规。

## 2. 验证

- C5 定向：C5 相关测试全绿（contracts/adapters/decision_pipeline/trade_service
  /strategy_port/outcome/prediction/regime 全量；提交态 `8ba44c8` 新鲜复核
  `tests/test_contract_adapters.py` 等 10 个直接相关文件 56 passed）。
- 提交态一致性：`git diff 726028f 8ba44c8` 仅含
  `tests/test_contract_adapters.py`（4+/4-），即全量回归时工作树中已存在的
  同一内容；commit 不引入行为变化。
- `tests/governance`：66 passed。
- `python -m sigforge.governance check --format json`：
  - `architecture_boundary`：PASS，`new_violations=[]`，`stale_baseline=[]`
  - `frozen_zone_integrity`：PASS（violations=0；仅 91 个忽略的 `__pycache__`
    artifact，无 tracked 变更）
  - `config_invariant`：PASS（22bps / 50 不变）
  - `coverage_enforcement`：PASS（fail_under=75，CI flag 存在）
  - `governance_state`：PENDING（合法；P5 时间轨 + readiness 2/7）
- 全量 CI-equivalent regression：4,958 passed / 1 failed
  （唯一失败 `test_wave2a::test_load_panel_bars_real`，857>850
  pre-existing data drift，独立标记，未修改断言/阈值）。

## 3. Frozen Zone / Baseline / WIP

- Frozen Zone：0 tracked diff（C1-FZ-001/002/003 exceptions 原样保留为批准
  记录）。
- Baseline：`edges=[]`（全部 6 条存量债务经 Human Gate 逐条移除；
  C1-REM-001/002 于 C1 阶段移除，C1-REM-003 于本阶段移除）。
- USER WIP：既有 3 件（e2e_report.json、native-soak-incident-log.md、
  chd_build_canonical.py）及未跟踪文件原样保留，未 stage、未 commit。
- 未 push；未创建 PR。

## 4. 结论

C5 满足 Exit Criteria：契约 spine 无 layer 反向依赖；architecture baseline
  清零；governance / architecture_boundary / config_invariant /
  frozen_zone_integrity 全 PASS；全量回归仅剩已确认 pre-existing failure。

工程主线 C2 → C1 → C3 → C4 → C5 全部收口。后续无已定义、无需 Human Gate
  的工程模块（Master Guide / CTD v2：M5 NOT DEFINED / DO NOT INVENT；
  Research 需 Admission Gate；M4/R4–R7 candidate-dependent；P5 为独立
  时间轨）。
