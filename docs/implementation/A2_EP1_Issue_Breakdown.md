# A2 EP1 Issue Breakdown

> **Status: Draft for Review**
> **Freeze:** A2 v0.1 · ADR-EP1 v0.2（Approved with amendments）
> **前置材料:** `docs/audit/migration-impact-factor-evaluator-generic-hypothesis-validation.md`
> **范围:** 仅 EP1（Generic Hypothesis Validation Migration）。M4/M3/B 阶段、`research_alpha` 退役、L3 降级明确不在本 breakdown 内。

## 1. 目标

把 ADR-EP1 的 7 项冻结契约拆成可执行 issue。每个 issue 含：关联契约、范围（引用文件）、验收标准（可测）、新增/受影响测试、依赖。

## 2. Issue 列表

### Track A — M0 前置：Lifecycle Ledger

#### EP1-I1: HypothesisTransitionEvent schema + Lifecycle Ledger 持久化
- **契约:** ADR #5（事件 schema）、AD-5
- **范围:** 新建 `HypothesisTransitionEvent`（`hypothesis_id / from / to / reason{primary,evidence} / timestamp`）；append-only Lifecycle Ledger（SQLite，与 `EvaluationLedger` 同级设施）；按 `hypothesis_id` 可回放。涉及 `src/sigforge/layer7_evolution/alpha/`（新模块）与 `hypothesis_registry.py`。
- **验收:** 事件 append 原子；回放可重建任一 hypothesis 的状态序列；非法 schema 拒绝写入。
- **测试:** `test_transition_event`、`test_lifecycle_ledger`（append-only 不可变、回放顺序）。
- **依赖:** 无。

#### EP1-I2: reason.primary 受控词表 + 写边界校验
- **契约:** ADR #5（词表）
- **范围:** 9 词（`IC_BELOW_RANGE / KILL_RATIO / SAMPLE_INSUFFICIENT / REGIME_MISMATCH / DECAY / DATA_UNAVAILABLE / HUMAN_OVERRIDE / EXTENDS_PRIOR / GATE_PASSED`）；写边界拒绝未知 code；`evidence` 自由文本长度上限。
- **验收:** 未知 `primary` 拒绝；已知通过；词表单点定义。
- **测试:** `test_reason_vocabulary`。
- **依赖:** I1。

#### EP1-I3: Registry 状态迁移事件化（update_status → transition event）
- **契约:** ADR #6（职责边界）、AD-5
- **范围:** Registry 保持命令 API + 运行态缓存；`update_status` 改为"append event → 更新缓存"；启动时从 Ledger 回放重建；更新全部 callers（13+）。
- **验收:** 每次状态变更必有带 reason 的持久化事件；registry 状态与 ledger 回放状态一致（可重建）。
- **测试:** 更新 `test_alpha_*`、`test_module_wiring`；新增 registry ↔ ledger 一致性测试。
- **依赖:** I1、I2。
- **风险:** callers 多，签名变更需逐一过；本次不改状态机语义，仅改写入路径。

### Track B — EP1 契约与测量

#### EP1-I4: ValidationSpec / SourceSpec 契约
- **契约:** ADR #1
- **范围:** `ValidationSpec` = AlphaHypothesis 5 要素 + `ic_method` + policy 引用；`SourceSpec` = `factor_id | signal spec` + `ic_method`。涉及 `layer7_evolution/alpha/`（新 `spec.py`）。
- **验收:** 从 `AlphaHypothesis` 构造 ValidationSpec；`ic_method` 必填（无静默默认）；validation 边界不再接收裸 IC 列表。
- **测试:** `test_validation_spec`。
- **依赖:** 无（契约先行，Track A/B 的汇合点）。

#### EP1-I5: canonical evaluation layer（方向归一）
- **契约:** ADR #2（canonical 定义）
- **范围:** 按 `expected_direction` 符号变换出 `normalized_IC`；**原始 IC 序列与 normalized 同时记录**（进入 scorecard 证据与 ledger）。
- **验收:** SHORT + IC=-0.03 → normalized=+0.03；原始值保留；neutral 不变换。
- **测试:** `test_canonical_normalization`。
- **依赖:** I4。

#### EP1-I6: Gate 判决空间三值化 + falsifiable_ic_range 消费
- **契约:** ADR #2
- **范围:** `evaluate_gate` 消费 ValidationSpec；判决 `falsified / validated / insufficient_evidence` → `killed / passed / backlog`；`invalidation_condition` 可执行化；`stability/decay` 不进判决（防范围膨胀）。
- **验收:** 负向假设正确通过；IC 落 `falsifiable_ic_range` 外且错误方向 → `falsified`；样本不足 → `insufficient`；H01/H02 判决变化全部进 parity 报告。
- **测试:** `test_alpha_gate_hypothesis_semantics`；更新 `test_alpha_governance`、`test_alpha_scorecard`。
- **依赖:** I4、I5、I8。

#### EP1-I7: IC method 显式化 + 阈值按 method 隔离
- **契约:** ADR #3
- **范围:** `cross_sectional_pearson | directional_pearson` 枚举；factor 路径默认 `cross_sectional`，signal 路径默认 `directional`；IC 阈值按 method 隔离进 ValidationPolicy。
- **验收:** 同一数值在不同 method 阈值下独立判决；无跨 method 共享的 `IC_MEAN_MIN`。
- **测试:** `test_ic_method_isolation`。
- **依赖:** I4、I8。

#### EP1-I8: ValidationPolicy 统一（三类门槛单点定义）
- **契约:** ADR #4
- **范围:** `ValidationPolicy` 数据对象：`computation_min` / `judgment_min` / `window_min` + 按 method 的 IC 阈值；`governance.py` 模块级常量迁入；gate/scorecard/decay monitor 消费同一 policy；policy 版本化（延续"改阈值需 ADR"文化）。
- **验收:** 除 policy 定义处外无魔法常量；各路径门槛单一来源。
- **测试:** `test_validation_policy`。
- **依赖:** I4。

#### EP1-I9: signal→IC 泛化测量桥
- **契约:** ADR #6
- **范围:** 通用 `SourceSpec → IC 序列` 路径（方向 IC 泛化 + 截面 IC 适配）；`build_factor_report` 保留为 factor adapter（保 parity）；`OrderbookAlphaEvaluator` 测量段并入或由通用路径覆盖（其 evaluate 保持 test-only）。
- **验收:** 任意 SourceSpec 无需手写评估器即可产出 IC 序列；与 `build_factor_report` parity。
- **测试:** `test_generic_ic_measurement`（参数化 + parity）；重构 `test_orderbook_alpha`。
- **依赖:** I4。

### Integration / Exit

#### EP1-I10: parity 基线 + validation_migration_parity_report.md
- **契约:** ADR #7
- **范围:** **第一步：迁移前基线快照（须在 I5/I6 合入前完成）**——用现路径对 H01/H02 与代表性 factor 假设取判决基线；迁移完成后同输入过泛化路径；产出 `docs/audit/validation_migration_parity_report.md`（parity 结果 + 前后判决对比表 + canonical 归一前后证据对照）。
- **验收:** 报告存在；每个判决翻转有解释；parity 测试通过。
- **测试:** parity 测试 = EP1 验收门。
- **依赖:** I4-I9；基线快照必须在 I5/I6 之前。

## 3. 依赖图与执行轨道

```
Track A (Ledger):  I1 → I2 → I3 ──────────────┐
Track B (Contract): I4 ─┬→ I5 → I6 ◀── I8     │ (I3 为 I6 提供判决记录路径)
                        ├→ I7 ◀── I8           │
                        └→ I9                  │
I10a 基线快照（须在 I5/I6 前）─────────────────┤
I10b parity 报告（EP1 验收）◀──────────────────┘
```

**建议顺序:**
1. `I1 → I2 → I3`（M0 完成，Track A）。
2. `I4` 先行（契约锚点），随后 `I5 / I7 / I8 / I9` 平行推进。
3. `I10a` 基线快照——必须在 `I5/I6` 合入前落地。
4. `I6` 合入（Gate 语义变更，依赖 I5+I8+I3）。
5. `I10b` parity 报告 = EP1 退出验收。

## 4. 退出验收

- [ ] Track A 完成：Registry=投影 / Ledger=真相（I1-I3）
- [ ] Validation 边界输入 = ValidationSpec（I4）
- [ ] canonical 层 + Gate 三值判决（I5-I6）
- [ ] IC method 隔离 + ValidationPolicy 单点（I7-I8）
- [ ] 泛化测量桥 parity（I9）
- [ ] `validation_migration_parity_report.md` 产出，判决翻转全部有解释（I10）

## 5. EP1 范围外（后续工作项，不在本 breakdown 内）

- M0 独立项：`research_alpha` 退役、legacy 插件路径删除、L3 降级（D2）。
- M3：Research Loop Wiring（Hypothesis → Research Strategy Candidate → Bandit eligible pool）。
- M4：Draft Pipeline（legacy adapter 保留，deprecated）。
- M5：Cycle Validation（周期 2 相关性断言工具化）。
*** End Patch

