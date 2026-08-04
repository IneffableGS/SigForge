# EP1 Phase 6 Implementation Log — signal-source auto-validation（V1 source-type contract）

> **Status:** Implemented（定向验证通过，已合入）
> **Date:** 2026-08-04
> **Basis:** `docs/adr/0508-ep1-signal-source-auto-validation.md` v0.2 Approved（AD-1..AD-6）· `docs/implementation/EP1_Phase6_Issue_Breakdown.md` v0.2 Approved（5 issues；8 条边界断言 C1..C8；4 护栏已并入）· `docs/implementation/EP1_Phase6_Implementation_Plan.md` v0.1（3 处 P0 前置补充已并入）
> **Related:** ADR-0507（AD-4 signal defer → 本阶段兑现）、ADR-0506（signal IC 序列 + window_returns 语义）、ADR-EP1 0401（V1 契约 / IC method / SourceSpec）

## 范围
V1 source-type 契约 + per-hypothesis symbol + hook/CLI 接线 + 四级解析 + C1..C8 测试矩阵。measure / scorecard / governance / memory / lifecycle / layer2_factor 零改动。

## 评审修订（3 处，已并入实施）
1. **P0 前置：锁 `_contract_exists` oracle**——实现前冻结 3 条断言规格（legacy ↔ explicit 同一 identity / factor legacy 不漂移 / conflict 明确拒绝），P1-I1 落地为 `test_canonical_identity_contract_exists`。
2. **迁移策略（不回写存量）**：存量 hypothesis 只在读取/解析时 canonicalize（`_revived_source_type` 读时推断），不自动改写 Registry / DraftStore 持久化数据（ADR-0508 AD-6）。
3. **symbol 不进 contract hash 硬断言**：same source + same source_type + different symbol → same canonical contract identity（`test_canonical_identity_contract_exists` 断言）。

## 实现项
- **P6-I1** V1 契约扩展：
  - `hypothesis_registry.py`：`AlphaHypothesis` 增加 `source_type: Literal["", "factor", "signal", "model"] = ""`（空 = 未声明，走 legacy 推断，防默认值被误判为 explicit factor）与 `symbol: str = ""`；`_with_status` 透传；`_hypothesis_from_creation_evidence` 经 `_revived_source_type` 读时推断（`signal:` 前缀 → signal，显式值优先，零改写存量）。
  - `draft.py`：`DraftHypothesis` 增加 `source_type: str = ""`（symbol 已有）；to_dict/from_dict 序列化；`validate_draft_contract` 校验 source_type ∈ {factor, signal, model, ""} 且 explicit factor + legacy `signal:` 前缀 → failed（草拟阶段拒绝冲突，C1）；`approve_draft` 构造时归一化 source_type（空 + signal 前缀 → signal，否则 factor）+ 透传 symbol；`_approval_evidence` contract dict 增加两字段。
  - `experiment.py:_contract_exists`：契约比较改 canonical source identity（source_type + normalized source，signal strip 前缀）；**symbol 不参与比较**（C2）；conflict → 永不匹配。
- **P6-I2** 四级解析（`validation_runner.py`）：
  - 新增 `canonical_source_identity(source_type, source) -> (source_type, normalized_source) | None`（canonical 契约身份，C2）。
  - `resolve_auto_validation_source` 重写为四级纯函数：explicit factor/signal → 可验证（signal strip 前缀）；legacy `signal:` 前缀 → signal；explicit factor + legacy signal 前缀 → `contract_source_conflict`；model/未知 → `unsupported_source`；裸字符串 → factor。
  - `signal_auto_validation_deferred` 保留给 symbol 缺失 / signal_store 未接线（I3），不再表示路径不支持。
- **P6-I3** hook / CLI 接线：
  - `make_validate_hook` 增加 `signal_store=None`、`default_symbol="BTC/USDT"`；signal 候选 symbol 覆盖链 `hypothesis.symbol > default_symbol > deferred`（C4）；signal_store 未接线 → deferred；factor 候选不消费 symbol（C5）。
  - `cli/alpha.py`：`experiment run` 增加 `--signal-db` + `--symbol`；非 dry-run 装配 `SignalStore` 注入 hook（复用 `_validate_store_paths`）。
- **P6-I4** 测试矩阵（`tests/test_round_validation_hook.py`，16 用例）：
  - C1 四分支解析（explicit / legacy / conflict / model / unknown）；
  - C2 canonical identity（legacy ↔ explicit 同契约；symbol 不同 → 同契约；conflict → 不匹配；factor legacy 不漂移）；
  - C4 symbol 覆盖链（per-hypothesis > default；缺失 → deferred）；
  - C5 factor 不消费 symbol；
  - C6 合法 signal + 空数据 → `no_ic_points`，与 unsupported 分类互斥；
  - C7 signal/factor 统一 `run_validation` parity（同形态 verdict + evidence + lifecycle）；
  - 旧三态用例更新（signal 从 deferred 移入可验证）。
- **P6-I5** 文档：Implementation Log；ADR-0508 标记 Implemented；Plan/Issue Breakdown 落盘。

## 边界断言落地（C1..C8）
- **C1** source_type 优先 + legacy fallback + conflict 不静默——`test_resolve_auto_validation_source_quad_state` / `test_canonical_identity_contract_exists`。
- **C2** canonical source identity + symbol 不进 hash——`test_canonical_identity_contract_exists`。
- **C3** model / unknown → unsupported 零写——四分支测试 + snapshot 分类。
- **C4** symbol 覆盖链——`test_signal_hook_symbol_coverage_chain` / `test_signal_symbol_missing_deferred`。
- **C5** factor 不消费 symbol——`test_factor_ignores_symbol`。
- **C6** no_ic_points（数据不足）vs unsupported（契约/配置）严格区分——`test_signal_no_ic_points_vs_unsupported`。
- **C7** signal/factor 统一 `run_validation` parity——`test_signal_factor_parity_same_run_validation`。
- **C8** 无 `--signal-db`/`--symbol` 时 factor 路径向后兼容——既有 CLI 测试 + B7 None 兼容 + P0 基线。

## 测试
- `tests/test_round_validation_hook.py`：**16 passed**（Phase 5 9 用例更新 + 7 新用例）。
- 定向回归（cli_experiment / cli_alpha_validate / validation_runner / generic_ic_measurement / draft_pipeline / draft_batch / approval / cli_batch_approval / experiment_validate_parity）：**102 passed**。
- B3 退出门 + EP1 生产接线门：**PASS**（P0 与 P2 两轮）。
- CLI 冒烟：`experiment run` 带 `--signal-db`/`--symbol` 生产路径正常（快照报告 + skip 明细 + 退出码 0）。
- 时间戳漂移产物（exit gate report）已还原。

## 已知语义（记录）
- `AlphaHypothesis.source_type` 默认 `""`（未声明）：内置假设与存量数据经 legacy 推断解析为 factor / signal，杜绝"默认值被当作 explicit factor 导致存量 signal 误判 conflict"。
- `deferred` 计数（`RoundResult.deferred`）来自 snapshot resolve 层；signal_store 未接线 / symbol 缺失的 deferred 出现在 `per_candidate` skip reason，不计入 `deferred` 计数（plan 层 vs 执行层分离）。
- signal 测量仍按 symbol 聚合该 symbol 全部 `outcome_checked` 信号（`signal_spec` 不参与数据过滤，ADR-0506 冻结），本阶段不重开。

## 遗留（Phase 6 之后 / 独立工作项）
- 定时/调度连续验证（ADR-0507 AD-3 defer）。
- regime 切片（ADR-B）后 guardrail 语义更新。
- signal_spec 数据层过滤（按信号名过滤，ADR-0506 语义升级，独立评估）。
- `validate_step` / `ics_provider` / `provider_for` 最终删除评审（零删除纪律退出条件）。