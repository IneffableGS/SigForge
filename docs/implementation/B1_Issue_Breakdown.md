# B1 Issue Breakdown

> **Status: Approved for planning — v0.2（颗粒度评审通过，2026-08-03）**
> **Freeze:** B v0.1 · ADR-0501 v0.2（Approved with amendments）
> **前置材料:** `docs/B_Autonomous_Alpha_Operating_System.md`（B1）、`docs/adr/0501-research-generator-draft-approval.md`
> **范围:** 仅 B1（Research Agent 骨架 + Draft Approval Model + lineage v0.1）。Validation 引擎零改动；B2 图谱 / B3 排程 / B4 学习循环 / B5 Outcome Wiring 明确不在本 breakdown 内。
> **颗粒度修订 v0.2:** I4 拆 I4a/I4b；I12 拆 I12a（基线前置）/ I12b；I3 内含 Memory 查询扩展（`known_sources()` / `known_contexts()`）；I7 快照钉扎为 cycle 级引用；I8 补 approve 双保险断言。

## 1. 目标

把 ADR-0501 的 9 项冻结契约（AD-1 ~ AD-9）+ 访谈冻结决策（Q5 ResearchDirective / Q6 契约级确定性 / Q3-Q4 lineage v0.1）拆成可执行 issue。每个 issue 含：关联契约、范围（引用文件）、验收标准（可测）、新增/受影响测试、依赖。

## 2. Issue 列表

### Track A — 生成骨架（Directive / Lineage / Generator）

#### B1-I1: ResearchDirective 一级契约
- **契约:** Q5（访谈冻结）、ADR-0501 Frozen Flow
- **范围:** `@dataclass(frozen=True)` `ResearchDirective`：`symbols: list[str]` / `sources: list[str]`（白名单，空=全池）/ `contexts: list[str]`（允许维度，空=仅 regime）/ `budget: int`（每轮机器草拟上限）/ `allowed_lineage: tuple[LineageBasis, ...]`（默认全 6 code）/ `reference_cycle: str | None`。提供 CLI / config 序列化形态；未来 Researcher 组件生成同一类型。不含 planner / 优先级 / 成本调度（B4 职责）。位置：`src/sigforge/layer7_evolution/alpha/`（新模块）。
- **验收:** 从 CLI / config 可构造；`directive_hash`（规范序列化 → hash）稳定可复现（同一 directive 两次构造 hash 相同）。
- **测试:** `test_research_directive`（frozen / hash 稳定性 / 默认值）。
- **依赖:** 无。
- **记录（B1 合入前 code review）:** 序列化形态即 `to_dict/from_dict`；config 文件加载归 B2/B4，不在 B1 范围。

#### B1-I2: DraftHypothesis 扩展 lineage + context（V1 契约不升级）
- **契约:** Q3（lineage v0.1）、B1 冻结边界（不升级 V1 契约）
- **范围:** `DraftHypothesis` 增加 `lineage: ResearchLineage | None`（B1 起强制，默认 None 兼容旧草稿）+ `context: str`；`to_dict / from_dict` 同步。**不升多维 contexts**；`effective_regime` 保持单维；V1.1（`contexts: dict[str,str]`）推迟到 B2 单独 ADR。涉及 `src/sigforge/layer7_evolution/alpha/draft.py`。
- **验收:** 序列化往返一致；无 lineage 旧草稿可加载（默认 None）；V1 五要素校验逻辑零改动。
- **测试:** 更新 `test_draft_*` 序列化用例。
- **依赖:** 无。

#### B1-I3: ResearchLineage v0.1 校验器 + 死因豁免 + Memory 查询扩展
- **契约:** Q3 / Q4（6 code 联动校验 + 死因豁免）、ADR-0501 G3
- **范围:** `LineageBasis` 枚举（`NEW_SOURCE / NEW_CONTEXT / EXTENDS_PRIOR / COUNTER_HYPOTHESIS / CONDITIONING / OVERRIDE_PRIOR`）；受控词表校验（机器只校验 code，不解析自然语言 novelty_evidence）；联动规则：`EXTENDS_PRIOR → 必填 hypothesis_id`、`COUNTER_HYPOTHESIS → 必填被挑战 hypothesis_id`、`OVERRIDE_PRIOR → 必附人工批准依据`、`NEW_SOURCE → source ∉ known_sources()`、`NEW_CONTEXT → 新维度 ∉ known_contexts()`、`CONDITIONING → 声明新增条件`。接入 M4 死因豁免：`check_draft_against_memory` 的 killed 碰撞豁免扩展为 EXTENDS_PRIOR / COUNTER_HYPOTHESIS / OVERRIDE_PRIOR（COUNTER 豁免死因规避本身）。**Memory 投影扩展（内部）**：新增只读查询 `known_sources()`（全部已知 source，含 passed / active / killed，从 Ledger / Memory 投影派生）+ `known_contexts()`（已见上下文维度）——这是 NEW_SOURCE / NEW_CONTEXT 判定的数据源，**不是 B2 图谱**。涉及 `draft.py`（或新 `lineage.py`）+ `memory.py`。
- **验收:** 6 code 联动规则矩阵可测；COUNTER_HYPOTHESIS 挑战 killed 假设不再被 M4 记忆检查误杀；机器不解析自然语言；`known_sources()` / `known_contexts()` 只读、从投影派生、不新增存储；`NEW_SOURCE` 对已知 source **全集**（含 passed / active）判定。
- **测试:** `test_lineage_validator`（6 code × 规则矩阵）；`test_memory_known_sources`；更新 `test_draft_memory_collision`。
- **依赖:** I2。
- **风险:** `known_sources()` 语义必须覆盖全集（不是 death_ledger 的死因子集），否则 NEW_SOURCE 误放行。

#### B1-I4a: Generator Core（规则路径 + 注入 + provenance）
- **契约:** Q6（契约级确定性）、ADR-0501 Frozen Flow、蓝图 B1
- **范围:** `research_agent` 模块骨架 + 生成入口：消费 `ResearchDirective`；Memory 注入（death ledger 查询 + I3 的 `known_sources()` / `known_contexts()`；**图谱查询归 B2**）；数据注入**钉扎**（directive 字段 + 当前 regime 状态 + bounded 面板列子集，不新增 V1 字段）；规则生成器（确定性核心）；每次生成记录 `generator_version + directive_hash + seed` 进 provenance；输出 `DraftHypothesis`（lineage 必填）。
- **验收:** 同一 directive（固定 hash + seed）可重放；provenance 含三要素；规则路径无外部依赖（无网络 / 无 LLM）；数据注入范围可枚举（列表钉扎，不膨胀）。
- **测试:** `test_generator_rule`（确定性断言）；`test_generator_provenance`（三要素）；`test_generator_data_injection_bound`。
- **依赖:** I1、I2、I3。

#### B1-I4b: LLM Generator Adapter
- **契约:** Q6（契约级确定性：LLM 输出在闸门前不被信任、不被记忆）、ADR-0501 Frozen Flow
- **范围:** LLM 生成路径（复用 `create_chat_client` / `llm_configured`）；无 LLM 配置时回退规则路径（fallback 语义）；输出经 V1 + lineage 校验前不被信任、不被记忆；seed / 输入摘要 hash 记录（与规则路径同一 provenance 契约）。
- **验收:** mock client 下输出符合契约；未配置 LLM 时静默回退到规则路径；LLM 输出不绕过 G1–G3（断言）。
- **测试:** `test_generator_llm_mock`；`test_generator_llm_fallback`。
- **依赖:** I4a。
- **风险:** LLM 输出解析稳定性（JSON 契约）；可晚于 I4a 落地（双路径灰度）。

#### B1-I5: M5 Cycle A 断言迁移到 lineage
- **契约:** Q3（M5 A 断言改读 lineage；旧证据回退 `extends_prior / human_override`）
- **范围:** Cycle Validation 的"无解释重复"断言从 `(source, regime)` 碰撞 + reason 词表改为读 `lineage`；无 lineage 的旧证据回退到 `extends_prior / human_override`。涉及 `src/sigforge/layer7_evolution/alpha/cycle.py`。
- **验收:** 周期 2 假设带 lineage（EXTENDS / COUNTER / OVERRIDE）不判"无解释重复"；旧格式证据行为与 A2 一致（回归）。
- **测试:** 更新 M5 定向测试；`scripts/a2_exit_gate.py` 回归全绿。
- **依赖:** I3。
- **风险:** 与 A2 已跑通的退出标准回归冲突——旧证据回退路径语义必须保持不变。

### Track B — Draft 层与批量审批（ADR-0501 核心）

#### B1-I6: ReviewState + 草稿终端态（store 改造）
- **契约:** ADR-0501 AD-1 / AD-9
- **范围:** `ReviewState`（PENDING / APPROVED / REJECTED / ELIMINATED）；draft store 增加状态字段；**修改 A2 M4 的 remove 行为**：APPROVED 可继续移除（Ledger 已携带证据），REJECTED / ELIMINATED 保留终端态 + reason。涉及 `draft.py`（DraftStore）+ `cli/alpha.py`（approve / reject 处理器）。
- **验收:** rejected / eliminated 草稿可查询（含 reason）；approved 后 store 行为与 A2 一致；ReviewState 不被 Registry / Ledger 消费（分层断言）。
- **测试:** `test_draft_review_state`；更新 `test_draft_*` approve / reject 用例。
- **依赖:** 无（可与 Track A 并行）。
- **风险:** 改动 A2 已冻结行为——仅操作层，W2 语义不变（ADR-0501 AD-4 / AD-9）。

#### B1-I7: GateVerdict schema + Memory 快照引用（cycle 级）
- **契约:** ADR-0501 AD-6 / AD-7
- **范围:** `GateVerdict`（`gate` / `gate_version` / `passed` / `reason_code` / `detail` / `memory_snapshot_ref` / `created_at`）；**快照钉扎为 cycle 级引用**（`memory_snapshot_ref = reference_cycle`，collision 判决对某 cycle 的死因账本可复现；**不做时间点快照子系统**）。涉及 `draft.py` 或新 `gate.py`。
- **验收:** verdict 序列化 / 反序列化往返一致；`gate_version` 必填；collision 判决引用 cycle；同一 cycle 下重放结果一致；无新增快照基建断言。
- **测试:** `test_gate_verdict`；`test_memory_snapshot_ref`。
- **依赖:** I6（store 持有 verdicts）。

#### B1-I8: 机器预筛管线 G1–G4 + 队列不变量 + approve 双保险
- **契约:** ADR-0501 AD-2 / AD-3 / AD-6 / AD-4
- **范围:** G1 V1 Contract（复用 `validate_draft_contract`）→ G2 Falsifiability（4 硬规则：`falsifiable_ic_range` 宽度 ≥ 下限 / invalidation 命中可测量词表 / direction 合法 / **lineage 必填**）→ G3 Lineage Valid（I3 校验器，语义合法性）→ G4 Memory Collision（复用 `check_draft_against_memory` + cycle 引用 + lineage 豁免）。淘汰写 verdict（`CONTRACT_INVALID / NOT_FALSIFIABLE / LINEAGE_INVALID / DEATH_COLLISION_UNEXPLAINED`）。**队列只收 GateStatus=PASS**（不变量；不冻结"所有 Gate 都是 boolean"）。**双保险**：`approve_draft` 的 V1 / 死因 blocking 检查保留（ADR-0501 AD-4 执行时点提前 ≠ 删除）。机器零 Ledger 写入。
- **验收:** 队列不变量测试；四类 reason_code 可聚合；机器零 Ledger 写入断言；双保险断言（gate 先淘汰 + approve 仍 block）。
- **测试:** `test_machine_gates`（G1–G4 各自 + 组合）；`test_queue_invariant`；`test_approve_defense_in_depth`。
- **依赖:** I6、I7、I3。
- **风险:** 本 ADR 的核心——先契约与数据结构，再管线。

#### B1-I9: 去重 G5（L1 claim key + L2 lineage collision）
- **契约:** ADR-0501 AD-8
- **范围:** L1 = claim key hash（`source + expected_direction + effective_regime|context`），**不纳入** `falsifiable_ic_range` / `invalidation_condition`；L2 = 同 parent + 同 modification（EXTENDS_PRIOR / COUNTER_HYPOTHESIS 同目标同依据）。批内保留首条，其余 ELIMINATED（`DEDUP_STRUCTURAL / DEDUP_LINEAGE`）。**无 embedding**；语义相似留 B2。
- **验收:** 同一 claim 两次生成只保留一条；包络不同但 claim 相同仍判重复；embedding 依赖为 0。
- **测试:** `test_dedup_l1` / `test_dedup_l2`。
- **依赖:** I8（gate 管线）。

#### B1-I10: DraftBatch + DraftQueue 投影
- **契约:** ADR-0501 AD-5
- **范围:** `DraftBatch`（`batch_id` / `directive_hash` / `generated_at` / `items: tuple[str, ...]`）——**无 status 字段**，batch 状态派生（OPEN if any PENDING else CLOSED）；DraftQueue = 查询投影（`review_state == PENDING` 且 GateStatus=PASS，按 batch 分组），非新存储。
- **验收:** batch 不可变（frozen）；无 `batch.status` 持久化断言；队列不新增存储文件（投影断言）。
- **测试:** `test_draft_batch`（frozen / 派生状态）；`test_draft_queue_projection`。
- **依赖:** I6、I8。

#### B1-I11: 批量审批 CLI（`sf alpha agent draft` + batch 视图）
- **契约:** ADR-0501 Frozen Flow、蓝图 B1
- **范围:** `sf alpha agent draft`（消费 directive + budget 批量生成 → 批内去重 → 机器 gate → 进队列）；`alpha draft list --batch/--round`（按 lineage / source 分组视图）；`alpha draft approve/reject --batch` + `--veto`（整批否决）；注册到 `main.py`。审批仍走 `approve_draft`（author_of_record = 审批人）。
- **验收:** 端到端：directive → 批量生成 → 队列（只含 PASS）→ 批量批准 → Ledger creation event（author_of_record = 审批人）；整批否决路径可用；机器淘汰草稿在审计视图可见（reason_code）。
- **测试:** CLI 端到端 smoke（定向，不跑完整 pytest）；`test_cli_batch_approval`。
- **依赖:** I4a、I8、I10。
- **风险:** 分组 / 分页 UX 只做薄层，不做完整 UI。

### Track C — 验收
- **记录（B1 合入前 code review）:** 实现为平级命令 `sf alpha list/approve/reject`（A2 M4 已冻结的顶层平级形态），批量视图由 `--batch/--round` 与 `--group` 提供；规格文字 `alpha draft list...` 为错误引用，不改 CLI 嵌套。

#### B1-I12a: Validation 零改动基线快照（须在 I6 合入前）
- **契约:** ADR-0501 §B1 验收标准（Validation 零改动）、A2 EP1 教训（基线先于变更）
- **范围:** **必须在 I6 合入前完成**——快照当前 `approve_draft → registry → validate` 行为（H01 / H02 判决）+ M1 定向测试基线 + draft store 现状（approve / reject 的 remove 行为）。产物：`docs/audit/b1_validation_parity_baseline.md`。
- **验收:** 基线可复现（同一输入两次运行一致）；I6 之后可用同一输入对账（判决无 diff）。
- **测试:** 基线脚本（复用 `a2_exit_gate` 的确定性输入）。
- **依赖:** 无代码依赖；**时序上先于 I6**。

#### B1-I12b: B1 退出验收（`b1_exit_gate.py`）
- **契约:** ADR-0501 §B1 验收标准（4 条）
- **范围:** ① 契约稳定率：同一 directive 连续 3 轮，批内通过 G1–G3 ≥ 90%（记录 generator_version + seed）；② Gate soundness：队列只含 PASS（不变量测试）；③ 人工治理不变量：100% creation event 由人类审批产生 + 每轮可触发 REJECTED / 整批否决；④ **Validation 零改动**：M1 定向测试全绿 + 与 I12a 基线 parity（`approve_draft → registry → validate` 判决无 diff）。产物：`scripts/b1_exit_gate.py` + `docs/audit/B1_exit_gate_report.md`。
- **验收:** 4 条全部可测；M1 引擎无 diff 断言（B1 不新增进入 M1 的路径）。
- **测试:** `scripts/b1_exit_gate.py`（对标 `a2_exit_gate.py`）+ M1 定向回归。
- **依赖:** I1–I11、I12a。
- **风险:** LLM 随机性——验收只断言契约与不变量，不断言文本（Q6）。

## 3. 依赖图与执行轨道

```
Track A (生成): I1 → I2 → I3 ─→ I4a ─→ I4b ─┐
                          └→ I5 ───────────┤
Track B (审批): I6 → I7 → I8 ◀─ I3          │
                 └→ I10 → I9 ─→ I11 ───────┤
I12a 基线快照（须在 I6 合入前）─────────────┤
I12b B1 退出验收 ◀──────────────────────────┘
```

**建议顺序:**
1. `I1 → I2 → I3`（契约锚点 + Memory 查询扩展，Track A 先行）。
2. `I6 → I7`（draft 层状态与 verdict schema，与 Track A 并行）。
3. **`I12a` 基线快照——必须在 `I6` 合入前落地**（A2 EP1 教训）。
4. `I4a → I4b`（Generator 骨架，规则先于 LLM）；`I8`（预筛管线，依赖 I6 / I7 / I3）。
5. `I9`（去重）→ `I10`（Batch / Queue）→ `I11`（CLI 端到端）。
6. `I5`（M5 迁移）与 `I12b`（退出验收）收尾；`I12b` = B1 退出门。

## 4. 退出验收

- [x] ResearchDirective + lineage v0.1 契约落地（I1–I3，含 Memory 查询扩展）
- [x] Generator Core（规则 + provenance 三要素）与 LLM Adapter（mock / fallback）（I4a–I4b）
- [x] Draft 层 ReviewState 终端态 + GateVerdict 版本化（I6–I7）
- [x] G1–G5 机器预筛 + 队列只收 PASS 不变量 + approve 双保险（I8–I9）
- [x] DraftBatch / DraftQueue 投影（无 batch.status）（I10）
- [x] 批量审批 CLI 端到端（I11）
- [x] `I12a` 基线快照先于 I6；M5 断言读 lineage，A2 退出标准回归通过（I5）
- [x] `scripts/b1_exit_gate.py` 全绿 + Validation 零改动 parity（I12b）

## 5. B1 范围外（后续工作项，不在本 breakdown 内）

- B2：Alpha Knowledge Graph（语义去重、图谱查询、`contexts` 多维 V1.1 单独 ADR）。
- B3：Automated Experimentation（排程 / 预算执行语义 / 频率并发 / 成本调度）。
- B4：Continuous Learning Loop（相关性护栏、planner / 优先级）。
- B5：Outcome Wiring（Bandit 回注、Strategy Implementation / Execution Policy）。
- WARNING / SOFT_FAIL Gate 状态语义（引入时单独 ADR，不提前造）。
- 时间点 Memory 快照子系统（B1 只用 cycle 级引用，I7）。