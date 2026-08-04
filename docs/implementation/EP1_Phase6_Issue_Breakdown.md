# EP1 Phase 6 Issue Breakdown — signal-source auto-validation（V1 source-type contract）

> **Status: Approved — v0.2**
> **Date: 2026-08-04**
> **Basis:** `docs/adr/0508-ep1-signal-source-auto-validation.md` v0.2 Approved（AD-1..AD-6）· ADR-0507（AD-4 defer）· ADR-0506（signal IC 语义冻结）
> **Scope:** V1 source-type 契约 + symbol 解析 + hook/CLI 接线 + 三态更新 + parity

## 目标
把 signal 假设从 `signal_auto_validation_deferred` 移入轮起始自动验证，与 factor 共享同一 `run_validation` 语义；V1 契约获得结构化 source-type。

## 评审修订（4 护栏，已并入 v0.2）

1. **C1 解析优先级四级冻结**：`explicit source_type → canonical source parser → legacy source prefix inference → unsupported`；显式 source_type 与 legacy 前缀**同时存在但冲突 → 判定 contract/source conflict**（不静默选择，防双真相）。
2. **C2 contract hash 归一保持旧契约兼容**：`source="signal:foo"+source_type="signal"` 与 `source="foo"+source_type="signal"` 为同一 canonical contract identity；**symbol 属于 validation execution context，不进入 contract hash**（同一 Alpha 换 symbol 仍是同一 contract）。
3. **C4 symbol 覆盖链冻结**：`hypothesis.symbol → experiment-level default_symbol → missing → signal_auto_validation_deferred / unsupported`；**factor source 不消费 symbol，symbol 只对 signal validation 生效**。
4. **C6 no_ic_points 与 unsupported 严格区分**：合法 signal + symbol 合法 + 数据存在 + IC 点不足 → `no_ic_points`（数据不足）；source_type 不支持 / symbol 无法解析 / contract 无法规范化 → `unsupported / contract conflict`（契约/配置问题）。

## 代码事实（评审依据）

- `AlphaHypothesis`（`src/sigforge/layer7_evolution/alpha/hypothesis_registry.py`）：5 要素 + `status` + `description`；无 source_type / symbol；构造点：`_BUILTIN_HYPOTHESES`（H01..H05）、`_with_status`、`_hypothesis_from_creation_evidence`、`draft.py:488 approve_draft`、`orderbook_alpha.py:118`。
- `DraftHypothesis`（`draft.py:150`）：**已有 `symbol` 字段**（to_dict/from_dict 已序列化）；无 source_type。`validate_draft_contract`（`draft.py:258`）只校验 5 要素。`_approval_evidence`（`draft.py:415`）序列化 V1 contract dict。
- `_contract_exists`（`experiment.py:283`）：比较 source/expected_direction/effective_regime/falsifiable_ic_range/invalidation_condition——**未纳入 source_type**；`signal:foo` 与 `source_type=signal, source=foo` 会判为不同契约。
- `resolve_auto_validation_source`（`validation_runner.py`）：`signal:` 前缀 → deferred；任何含 `:` → unsupported；裸字符串 → factor。`make_validate_hook` 只接 factor_store。
- `_measure` signal 路径（`validation_runner.py`）：`SourceSpec.signal_spec` → `signal_ic_series_with_returns`；**按 symbol 聚合该 symbol 窗口内所有 `outcome_checked` 信号**计算 directional IC——`signal_spec` 只是假设标识，不参与数据过滤（ADR-0506 冻结语义，本阶段不重开）。
- CLI：`experiment run` 有 `--factor-db`（`cli/alpha.py:861`）；`--signal-db` 存在于 validate 命令（`cli/alpha.py:1158`）未接线到 run。
- 现有三态测试：`tests/test_round_validation_hook.py:131-137`（`signal:` → deferred；`model:` → unsupported）。

## Issue 拆分（5 issues）

### I1 — V1 契约扩展（source_type + symbol）
- `hypothesis_registry.py`：`AlphaHypothesis` 增加 `source_type: Literal["factor","signal","model"] = "factor"`、`symbol: str = ""`；`_with_status` 透传；`_hypothesis_from_creation_evidence` 解析新字段（缺省兼容：无则 `"factor"` / `""`）。内置 H01..H05 不迁移（默认 factor，D4=A）。
- `draft.py`：`DraftHypothesis` 增加 `source_type: str = ""`；to_dict/from_dict 序列化；`validate_draft_contract` 增加 source_type 校验（值 ∈ {factor, signal, model} 或空；空走兼容解析；非法值 failed）；`approve_draft` 构造时传 source_type/symbol；`_approval_evidence` contract dict 增加两字段。
- `experiment.py:_contract_exists`：契约比较用 **canonical source identity**（signal 类型 strip `signal:` 前缀）+ 纳入 source_type；**symbol 不进入契约比较**（validation execution context）。
- `orderbook_alpha.py:118` 构造点：字段有默认值，确认不改。

### I2 — source 解析规则更新（四级优先级）
- `validation_runner.py` 新增 `resolve_source_type(hypothesis) -> (SourceSpec | None, reason)`，优先级冻结（确定性纯函数）：
  1. **explicit source_type**：`"factor"` → `SourceSpec.for_factor`；`"signal"` → 前缀归一后 `SourceSpec.for_signal`；`"model"` / 非法值 → `unsupported_source`。
  2. **canonical source parser**：source 本身是 canonical 形态（无前缀裸字符串）→ 按 source_type 默认解析。
  3. **legacy prefix inference**：source_type 为空 + `signal:` 前缀 → signal（strip 前缀）；裸字符串 → factor。
  4. **conflict 判定**：explicit source_type 与 legacy 前缀同时存在且冲突（如 `source_type="factor"` + `source="signal:foo"`）→ `(None, "contract_source_conflict")`（零写、不 kill、不毁轮）。
  5. 其余无法规范化 → `unsupported_source`。
- `signal_auto_validation_deferred` 保留给 **symbol 缺失**（见 I3），不再表示路径不支持。

### I3 — hook / CLI 接线
- `validation_runner.py:make_validate_hook`：增加 `signal_store=None` + `default_symbol="BTC/USDT"` 参数；signal 候选 symbol 覆盖链：`hypothesis.symbol`（非空）→ `default_symbol` → 缺失 → `signal_auto_validation_deferred`（零写）。
- **factor source 不消费 symbol**：`SourceSpec.for_factor` 路径不传 symbol（C5）。
- `cli/alpha.py:cmd_alpha_experiment`：增加 `--signal-db` + `--symbol` 参数；非 dry-run 装配 `SignalStore`（复用 `_validate_store_paths` 模式）并注入 hook；`--symbol` 作为 default_symbol。
- `RoundResult` 报告：`deferred` 计数覆盖 signal 的 symbol 缺失场景。

### I4 — 测试矩阵
- `tests/test_round_validation_hook.py` 三态用例更新：explicit signal → spec 可验证；legacy `signal:` → spec 可验证；conflict → `contract_source_conflict`；model/未知 → unsupported；裸字符串 → factor。
- 新增 signal 端到端：SignalStore fixture（`evaluated_in_window` 数据注入）→ 轮起始自动验证产出 verdict + evidence + lifecycle；per-hypothesis symbol 覆盖 default；空 symbol + 无 default → deferred；factor 路径不消费 symbol。
- 新增 parity：同一信号数据下，signal 路径与 factor 路径的 scorecard/gate/evidence/lifecycle 判定语义零 diff（同一 `run_validation`）。
- 回归：test_round_validation_hook / cli_experiment / cli_alpha_validate / validation_runner / generic_ic_measurement 定向全绿。

### I5 — 退出门与文档
- B3 退出门（`scripts/b3_exit_gate.py`）三态断言同步；`scripts/ep1_production_wiring_exit_gate.py` 复跑。
- ADR-0508 标记 Implemented；Implementation Log/Plan 落盘。

## 边界断言（C1..C8，v0.2 冻结）

| 边界 | 结论 |
| --- | --- |
| **C1** | `source_type` 优先；legacy prefix 仅 fallback；冲突不得静默（→ `contract_source_conflict`） |
| **C2** | contract hash 使用 canonical source identity（signal 类型 strip `signal:` 前缀），兼容旧 `signal:foo`；**symbol 不进 hash** |
| **C3** | model/unknown → unsupported，零写入 |
| **C4** | `hypothesis.symbol > experiment default_symbol > missing → deferred` |
| **C5** | symbol 只作用于 signal，不进入 factor |
| **C6** | 合法 signal + IC 数据不足 → `no_ic_points`；unsupported/conflict 只表示契约/配置问题，两者严格区分 |
| **C7** | factor/signal 最终统一 `run_validation`，parity 不变 |
| **C8** | engine 层零改动，CLI 保持向后兼容 |

## 验收门

- 定向测试全绿：新增 signal 自动验证 + 四分支解析 + conflict + parity + 回归（test_round_validation_hook / cli_experiment / validation_runner / generic_ic_measurement）。
- B3 退出门 + ep1_production_wiring_exit_gate 全绿。
- 变更面冻结：`hypothesis_registry.py` / `draft.py` / `experiment.py` / `validation_runner.py` / `cli/alpha.py` / `tests/test_round_validation_hook.py` / 文档。
- 零引擎层改动（P0 范围基线复核）。

## 明确不做
- 定时/调度连续验证（ADR-0507 AD-3 defer）。
- regime 切片 guardrail 更新（ADR-B 独立阶段）。
- signal_spec 数据层过滤（按信号名过滤仍是 symbol 级聚合，ADR-0506 冻结）。
- 删除 validate_step / ics_provider / provider_for。
- B2 Knowledge Graph。
