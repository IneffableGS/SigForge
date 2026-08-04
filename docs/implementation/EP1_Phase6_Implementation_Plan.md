# EP1 Phase 6 Implementation Plan — signal-source auto-validation（V1 source-type contract）

> **Status: Draft for Review — v0.1**
> **Freeze:** `docs/adr/0508-ep1-signal-source-auto-validation.md` v0.2 Approved（AD-1..AD-6）· `docs/implementation/EP1_Phase6_Issue_Breakdown.md` v0.2 Approved（5 issues；8 条边界断言 C1..C8；4 护栏已并入）
> **评审点（本计划冻结六项实现决策）：**
> ① 解析四级优先级：`explicit source_type → canonical source parser → legacy prefix inference → unsupported`；explicit 与 legacy 冲突 → `contract_source_conflict`（不静默，防双真相）（C1）；
> ② canonical source identity：signal 类型 strip `signal:` 前缀，`source="signal:foo"` 与 `source="foo"` 同一契约；**symbol 不进 contract hash**（validation execution context）（C2）；
> ③ symbol 覆盖链：`hypothesis.symbol > experiment default_symbol > missing → signal_auto_validation_deferred`；**factor 不消费 symbol**（C4/C5）；
> ④ `no_ic_points`（数据不足）与 `unsupported / contract_source_conflict`（契约/配置问题）严格区分，不得混用（C6）；
> ⑤ signal 与 factor 统一进 `run_validation`：scorecard / gate / evidence / lifecycle 判定语义零 diff（C7）；
> ⑥ 引擎零改动：measure / scorecard / governance / memory / lifecycle 均未触碰；CLI 无新参数时 factor 路径向后兼容（C8）。
> **范围:** `hypothesis_registry.py`（AlphaHypothesis 字段 + 复活解析）+ `draft.py`（source_type + 契约校验 + approval evidence）+ `experiment.py`（_contract_exists canonical identity）+ `validation_runner.py`（解析规则 + hook 扩展）+ `cli/alpha.py`（--signal-db + --symbol 装配与报告）+ 测试 + 文档。

## 1. 实施总则
- **契约单一真相（C1/C2）**：`source_type` 是研究契约字段；legacy `signal:` 前缀仅兼容 fallback。canonical source identity = `(source_type, normalized_source)`（signal 类型 strip 前缀）；contract hash 用 canonical identity，**symbol 永不参与**。
- **conflict 不得静默（C1）**：explicit source_type 与 legacy 前缀同时存在且冲突 → `(None, "contract_source_conflict")`，零写、不 kill、不毁轮、round 继续；禁止静默选择任一真相。
- **symbol 覆盖链（C4/C5）**：`hypothesis.symbol`（非空）→ hook `default_symbol` → 均缺失 → `signal_auto_validation_deferred`（零写）。factor 路径不读取 symbol（SourceSpec.for_factor 不传）。
- **skip ≠ killed（C3/C6）**：unsupported / contract_source_conflict / deferred / guardrail_skipped / no_ic_points / no_window_returns 全部显式 skip + reason、零写入、status 不变、round 正常完成。数据不足（no_ic_points）与契约/配置问题（unsupported/conflict）分类互斥。
- **存量兼容（D4=A / C8）**：存量 hypothesis 不迁移；`AlphaHypothesis` 新字段带默认值，`_hypothesis_from_creation_evidence` 缺省兼容；CLI 不传 `--signal-db` / `--symbol` 时 factor 路径行为与 Phase 5 逐位一致。

## 2. 里程碑与相位
| Phase | 内容 | Issues | 规模 | 退出 Gate |
|---|---|---|---|---|
| P0 | 基线确认：定向测试基线 + B3 门 + ep1_production_wiring_exit_gate + 范围基线 | — | S | 基线全绿（Phase 5 行为未动） |
| P1 | V1 契约扩展 → 解析规则 → hook/CLI 接线 | I1, I2, I3 | M | 字段/解析/接线单测全绿；factor 路径 parity 未破 |
| P2 | 测试矩阵（C1..C8 全覆盖）+ 退出门双路径 | I4 | M | C1..C8 断言全绿；B3 门 + EP1 生产接线门全绿 |
| P3 | 文档 + 回归 + 合入 | I5 | S | 零引擎改动断言 + 定向回归全绿 + 合入 |

## 3. 相位实施明细
### P0 — 基线确认
- **动作:** 跑定向测试基线（test_round_validation_hook / test_cli_experiment / test_cli_alpha_validate / test_validation_runner / test_generic_ic_measurement）+ B3 退出门 + ep1_production_wiring_exit_gate；记录基线；还原时间戳漂移产物。
- **P0 前置：锁 `_contract_exists` oracle（Phase 6 核心兼容护栏）**——实现前先冻结 oracle 断言规格（P1-I1 落地为单测）：
  - `signal:foo`（legacy）与 `source_type=signal, source=foo` → 同一 canonical identity；
  - factor legacy source（裸字符串）新旧 identity 不漂移；
  - `source_type` 与 legacy 前缀冲突 → 明确拒绝（`contract_source_conflict`），不静默。
- **范围基线:** 记录 `git diff --name-only` + `git status --short`，冻结：P1–P3 结束后变更文件必须仍限制在 `hypothesis_registry.py` / `draft.py` / `experiment.py` / `validation_runner.py` / `cli/alpha.py` / 新增测试 / 文档，不得触碰 engine 层（measure / scorecard / governance / memory / lifecycle / layer2_factor）。
- **验收:** 基线全绿；`test_generic_ic_measurement.py` 零改动。

### P1 — 接线（I1 → I2 → I3）
- **I1 (M)：V1 契约扩展**
  - `hypothesis_registry.py`：`AlphaHypothesis` 增加 `source_type: Literal["factor","signal","model"] = "factor"`、`symbol: str = ""`（带默认值，存量构造点零改动）；`_with_status` 透传；`_hypothesis_from_creation_evidence` 解析新字段（缺省 → `"factor"` / `""`）。
  - `draft.py`：`DraftHypothesis` 增加 `source_type: str = ""`；to_dict/from_dict 序列化（symbol 已有）；`validate_draft_contract` 校验 source_type ∈ {factor, signal, model} 或空（空走兼容解析；非法值 failed）；`approve_draft` 构造时传 source_type/symbol；`_approval_evidence` contract dict 增加两字段。
  - `experiment.py:_contract_exists`：契约比较改 canonical source identity（source_type + normalized source）；**symbol 不参与比较**；`signal:foo`（legacy）与 `source_type=signal, source=foo` 判同契约。
  - **迁移策略（不回写存量）**：存量 hypothesis 只在读取/解析时 canonicalize；**不自动改写 Registry / DraftStore 持久化数据**——与 ADR-0508 AD-6 "存量不强制迁移" 严格一致。
  - **验收:** 字段默认值兼容（存量构造点不改）；复活解析缺省兼容；canonical identity 单测。
- **I2 (S)：source 解析四级优先级**
  - `validation_runner.py`：`resolve_auto_validation_source` 重写为四级纯函数：
    1. explicit `source_type=="factor"` → `SourceSpec.for_factor`；`"signal"` → strip 前缀后 `SourceSpec.for_signal`；`"model"`/非法 → `unsupported_source`；
    2. canonical 裸字符串 → 按默认类型解析（factor）；
    3. legacy：source_type 空 + `signal:` 前缀 → signal（strip）；裸字符串 → factor；
    4. explicit 与 legacy 冲突（如 `source_type="factor"` + `source="signal:foo"`）→ `contract_source_conflict`；其余无法规范化 → `unsupported_source`。
  - 删除 `signal_auto_validation_deferred` 的"路径不支持"用法；该 reason 保留给 symbol 缺失（I3）。
  - **验收:** 四分支矩阵单测（explicit / canonical / legacy / conflict / model / unknown）；conflict 零写不毁轮。
- **I3 (S)：hook / CLI 接线**
  - `validation_runner.py:make_validate_hook`：增加 `signal_store=None`、`default_symbol="BTC/USDT"`；signal 候选 → `run_validation(..., signal_store=..., symbol=hypothesis.symbol or default_symbol)`，均缺失 → `signal_auto_validation_deferred`（零写）；factor 候选不传 symbol（C5）。
  - `cli/alpha.py:cmd_alpha_experiment`：增加 `--signal-db` + `--symbol`（default_symbol）；非 dry-run 装配 `SignalStore`（复用 `_validate_store_paths`）注入 hook；报告保留 deferred 计数（signal symbol 缺失场景）。
  - **验收:** CLI 端到端（signal 候选自动验证产出 verdict + evidence + lifecycle）；symbol 缺失 → deferred 零写；factor 路径不传 symbol。

### P2 — 测试矩阵（I4）
- **动作:** 更新 `tests/test_round_validation_hook.py` + 新增 signal 端到端/parity：
  - C1 四级解析（explicit / canonical / legacy / conflict → `contract_source_conflict`）；
  - C2 canonical identity（`signal:foo` 与 `source_type=signal, source=foo` 同契约；symbol 不同 → 同契约）；
  - 硬断言：same source + same source_type + different symbol → same canonical contract identity（**symbol 不得进入 hash**，防实现时带进）；
  - C3 model / 未知 → unsupported 零写；
  - C4 symbol 覆盖链（hypothesis.symbol > default_symbol > deferred）；
  - C5 factor 不消费 symbol（factor 候选带 symbol 字段不影响测量）；
  - C6 合法 signal + 数据不足 → no_ic_points；与 unsupported 分类互斥（同一 fixture 断言两类 reason 不混）；
  - C7 parity：同一信号数据，signal 与 factor 路径 scorecard/gate/evidence/lifecycle 判定零 diff；
  - C8 无 --signal-db/--symbol 时 factor 路径与 Phase 5 逐位一致；
  - B3 退出门三态断言同步 + ep1_production_wiring_exit_gate 复跑。
- **验收:** C1..C8 全绿；既有定向回归零改动全绿。

### P3 — 文档 + 回归 + 合入（I5）
- **动作:** `docs/implementation/EP1_Phase6_Implementation_Log.md`；ADR-0508 状态行标记 Implemented；定向回归 + B3 门 + ep1_production_wiring_exit_gate。
- **验收:** `git diff --name-only` 仅上述冻结文件；门全绿。

## 4. 测试执行顺序
1. **P0 基线**（先于一切实现）：定向基线 + B3 门 + ep1_production_wiring_exit_gate。
2. **P1**：I1 契约/复活/identity 单测 → I2 四分支单测 → I3 CLI 端到端 + symbol 链。
3. **P2**：C1..C8 矩阵 + 双退出门。
4. **P3**：定向回归全绿 + 合入。
5. **不跑完整 pytest**（网络/LLM/ccxt 挂起约束——手选定向文件）。

## 5. 风险与缓解
| 风险 | 等级 | 缓解 |
|---|---|---|
| AlphaHypothesis 字段变更破坏存量构造点/测试 fixture | 高 | 新字段带默认值；P0 基线先锁定；构造点逐个核实（registry 3 处 + draft + orderbook） |
| _contract_exists 语义变化影响草拟/退出门 | 高 | canonical identity 单测（C2）；存量 `signal:foo` 契约兼容断言；B3 门 P0 基线 |
| explicit 与 legacy 冲突被静默消化（双真相） | 高 | C1 conflict 判定冻结 + 测试断言 `contract_source_conflict` 零写不毁轮 |
| signal 数据路径与 factor 判定漂移 | 中 | C7 统一 run_validation + parity 测试；measure 零改动 |
| symbol 意外污染 factor 路径 | 中 | C5 断言 factor 不消费 symbol；hook 实现明确分路 |
| no_ic_points 与 unsupported 混用 | 中 | C6 分类互斥断言（reason 词表不变，仅归类） |
| 范围膨胀（定时调度 / regime 切片 / signal 数据层过滤） | 高 | 明确不做清单；DoD 零引擎改动断言 |

## 6. 定义完成（EP1 Phase 6 DoD）
- [ ] P0 基线确认：定向基线 + B3 门 + ep1_production_wiring_exit_gate 全绿
- [ ] I1：AlphaHypothesis / DraftHypothesis 新字段（默认值兼容）+ 复活解析 + canonical source identity（C2）
- [ ] I2：解析四级优先级（C1）+ model/未知 → unsupported 零写（C3）
- [ ] I3：make_validate_hook 扩展（signal_store + symbol 链 C4/C5）+ CLI --signal-db/--symbol + factor 不消费 symbol
- [ ] I4：C1..C8 测试矩阵全绿；no_ic_points 与 unsupported 分类互斥（C6）；parity 零 diff（C7）
- [ ] I5：Implementation Log + ADR-0508 标记 Implemented + 退出门全绿
- [ ] 零引擎改动：`git diff --name-only` 仅 hypothesis_registry.py / draft.py / experiment.py / validation_runner.py / cli/alpha.py / 新增测试 / 文档

## 7. EP1 Phase 6 之后（记录，不在本期）
- 定时/调度连续验证（ADR-0507 AD-3 defer）。
- regime 切片（ADR-B）后 guardrail 语义更新。
- signal_spec 数据层过滤（按信号名过滤，ADR-0506 语义升级，独立评估）。
- `validate_step` / `ics_provider` / `provider_for` 最终删除评审（零删除纪律退出条件）。