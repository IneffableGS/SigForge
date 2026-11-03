# EVALUATION / EVOLUTION PLANE — FACT AUDIT + BUILD READINESS

> READ-ONLY AUDIT + DESIGN READINESS（非 implementation）。
> VERIFIED_AT_HEAD · HEAD `903bbe9` · 2026-09-29 · 零生产代码写入。
> 前置事实：RESEARCH CANONICAL ORCHESTRATION = COMPLETE（真实链 ResearchIntent → Certification 已跑通，
> 最近一次 E2E：Claim NOT_CLAIMED / Qualification NOT_QUALIFIED / Candidate NO_CANDIDATE /
> EvidencePackage NOT_BUILT / Certification NOT_RUN，Frozen ZERO-DIFF，REAL_TRADING_ELIGIBLE 派生 FALSE，Orders ZERO）。
> 本轮不扩展 Research 链，不碰 Production Strategy Authority、准入链（决策→意图适配器 / 意图闸门 / 执行权限，C06/C07/C08）、生产执行授权（D7）、OMS、Execution Spine，
> 不改变 REAL_TRADING_ELIGIBLE，不修改 210 / Claim / Qualification 既有边界，不创建 Human Gate，不实现下一模块。

## 1. Executive Verdict

```text
EVALUATION / EVOLUTION PLANE = PARTIALLY IMPLEMENTED, UNWIRED TO CANONICAL RESEARCH
```

状态判定（§四）：**状态 B（带 C 色彩）**。

```text
Research（canonical 链 COMPLETE）
  ↓
Evaluation ── 存在，但只覆盖 legacy alpha / outcome / paper / shadow lane；
              对 canonical Research 结果（Evidence/Claim/Candidate）的消费 = 零
  ↓
Evolution ── 契约 + 服务 + 受控管线均已实现，但生产激活路径未接线（tests-only）；
              另有一条 legacy optimizer 自动写配置路径，默认开启，需治理注意（§7）
  ↓
New ResearchIntent ── MISSING（无回路）
```

一句话：Evaluation / Evolution 不是空白（排除状态 D），也不是零散 test helper（排除纯 C），
更不是真实闭环（排除 A）。它是**两套为旧 alpha/outcome 体系建造的、彼此脱节的机器**，
与新 canonical Research 链之间**零接线**。

关键不对称发现：`EvaluationLedger` 这个名字只有**一个**，但它实际是**两个东西**：

1. Legacy 共享账本（`data/sigforge_evaluation.db` 等）：多 producer 按自由 `kind` 字符串写入，
   schema 无 run 绑定、无 provenance、无 research/economic 区分——约定式账本。
2. VS-02C run-scoped 账本（`run_root/claim/evaluation.db`）：claim 平面的**存储复用**，
   每次重建、单 `alpha_validation` kind、run 自有——不是 evaluation 平面接线。

## 2. Current Facts（仅代码 / 测试 / Git / CodeGraph 可证明的事实）

### 2.1 存在对象（§一 Q1）

| 对象 | 位置 | 性质 |
|---|---|---|
| `EvaluationLedger` | `src/sigforge/layer7_evolution/ledger.py` | sqlite 账本：`evaluation_entries(trace_id, symbol, kind, regime, payload, created_at)`，`append/by_trace/by_kind/count`。append-only（无 update/delete API），但**无 hash 链、无 receipt、无签名**，immutable 仅靠“不提供改 API”维持 |
| `TradeEvaluator` | `src/sigforge/layer7_evolution/evaluator.py` | `evaluate(trace_id, TradeOutcome) -> Evaluation`；`evaluate_record(...) -> EvaluationRecord`（M5 v0）。输入是 **TradeOutcome / spine Outcome**，不是 ResearchEvidence/Claim/Candidate |
| `EvaluationRecord` / `EvaluationMetrics` | `src/sigforge/layer7_evolution/evaluation_record.py` | M5 v0：`evaluation_id = evr-{uuid12}`（随机，非内容寻址），`correlation_id`，四族 metrics；`evaluation_meets_production_gate(min_evidence_quality=0.0)` 默认阈值 0 |
| `EvaluationResult`（research） | `src/sigforge/layer7_evolution/research/evaluator.py` | 因果 purged 信号回测：gross/net edge bps、bootstrap CI、win rate、regime breakdown。纯函数，无账本写入 |
| `ResearchResult` | `src/sigforge/layer7_evolution/alpha/research_evaluation.py` | walk-forward ML 评估，自带版本字段（model/feature/dataset/cost_model_version）+ `has_sufficient_evidence(min_samples=50)` |
| `AlphaScore` / `AlphaScoreSet` | `src/sigforge/layer7_evolution/alpha/evaluation.py` | 对账本记录的只读聚合（IC/Sharpe/hit/drawdown/turnover/stability），声明 read-only，复用 decay/measure 语义 |
| `ShadowEvaluationPipeline` | `src/sigforge/layer7_evolution/shadow_evaluation.py` | 聚合 `shadow_alpha` 记录 → AlphaScoreSet；声明 recommendation/observability only，never touches trading/OMS |
| `EvolutionRegistry` | `src/sigforge/layer7_evolution/evolution_registry.py` | 内存版次谱系，RESEARCH/PRODUCTION 双 lane，`append` 深拷贝冻结、同 version 拒绝覆盖 |
| `EvolutionProposal` / `EvolutionUpdate` | `src/sigforge/layer7_evolution/evolution_update.py` | Evolution 唯一对外变更形状（C-M5-12）；`touches_*` 标记含 `touches_approval_or_oms` |
| `EvolutionService` | `src/sigforge/layer7_evolution/service.py` | 订阅 OUTCOME 事件 → TradeEvaluator → Reflection → Optimizer 或 Planner；`_LAST_WEIGHT_PATCH` 全局 |
| `ControlledConfigPipeline` | `src/sigforge/layer7_evolution/controlled_pipeline.py` | validate → approve → apply / rollback；apply 要求 `activate_enabled`；validate 拒绝 RESEARCH 版次入生产管线、拒绝触 OMS/Approval 的 proposal |
| `PromotionRegistry` | `src/sigforge/promotion/registry.py` | append-only sqlite promotion 账本（profile 隔离），`receipt_hash` + `human_approved` 字段；INSERT+SELECT only |
| `CompareSnapshot` | `src/sigforge/workflow/compare.py` | 单次分析内 forecast/research/decision/gate 快照对比；**不是跨 run 比较** |
| `AgentLeaderboard` | `src/sigforge/layer7_evolution/leaderboard.py` | agent 级内存榜单（regime 可选） |

### 2.2 Producer / Consumer（§一 Q2–Q6，§七矩阵见 §4）

- `EvaluationLedger.append` 的真实 producer（CodeGraph + rg 双证据）：`cli/alpha.py`（≥10 处 outcome/优化命令）、
  `cli/admin_alpha_commands.py`（≥5 处）、`cli/paper.py`、`cli/bootstrap_measurement.py`、
  `layer5_execution/pipeline.py`（可选注入）、`shadow_feedback.py`（经 `EvaluationLedgerRewardHook`）、
  `application/claim_plane_adapter.py`（VS-02C run-scoped DB）。**344 个引用点**（含测试），production caller 存在——
  但全部属于 legacy/alpha/CLI/paper lane。
- Canonical Research 链（`canonical_research_entry` / `canonical_research_measurement` /
  `claim_plane_adapter` 的 claim 语义部分 / qualification / candidate / certification）**零处**
  向共享 EvaluationLedger 写入（`claim_plane_adapter` 只写 run 自有 DB 文件；除此外 canonical 文件零 `layer7_evolution` 账本写入）。
  反之 canonical 链对 `layer7_evolution` 的唯一 imports 是只读契约复用：
  `hypothesis_registry`、`claim_evidence`、`claim_verdict`、`evidence_envelope`、`production_contract` 常量。
- `TradeEvaluator` 的唯一生产 consumer 是 `EvolutionService.handle_outcome`（OUTCOME 事件订阅）；
  `EvolutionService` 的装配点是 `application/factory.py` + `factory_cognitive.py::_build_cognitive_stack`
 （legacy cognitive 栈，非 VS-01 canonical 生产路径）。
- `ControlledConfigPipeline.apply` / `EvolutionRegistry.set_active_production` 的调用方：
  **仅 `controlled_pipeline.py` 内部 + tests**（`test_evolution_controlled_pipeline.py` 等）。
  生产 caller = 0。**IMPLEMENTED ＝ TEST-ONLY ≠ WIRED**（§九成立：优先复用，不重造）。
- `CompareSnapshot` 的 consumer 是 workflow 内对比展示；无跨 run caller。
- 死代码 / orphan（§一 Q7）：`layer7_evolution` 下 `bandit/`、`rl/`、`observability/`、`online_adaptation.py`、
  `prediction_retrain.py`、`retrain_scheduler.py`、`risk_evidence.py`、`forecast_outcome.py` 等存在生产 caller = 0
  的模块群；本次不断言逐文件 orphan（需逐符号 callers 审计），仅记录：**该目录是多代实验堆积层，
  canonical 链不依赖其中任何运行时**。

### 2.3 Plane 归属（§一 Q8–Q10）

- Research Plane：`research/evaluator.py`（EvaluationResult）、`alpha/research_evaluation.py`（ResearchResult）、
  `canonical_research_measurement.py` 的度量逻辑、VS-02C run-scoped claim DB（存储借用）。
- Economic / Execution Truth Plane：`EconomicSample`（`contracts/economic_sample.py`，
  由 `economic_lifecycle.py` 从执行事件构造）与 EvaluationLedger **零 schema 级关联**；
  `TradeEvaluator` 输入的 `TradeOutcome.pnl_pct` 是 legacy float 语义，注释明确 modern 路径对 UNKNOWN 保持 None-safe——
  但没有任何代码把 `EconomicSample` 喂给任何 evaluation producer。**两者边界现状 = 物理隔离（无连接），
  不是语义混淆；风险在于未来若有人把 research net_edge_bps 和 execution pnl 写进同一个 kind 自由账本，
  schema 无法阻止——隔离靠人为约定，ledger 本身不 enforcement**。
- Evaluation / Evolution Plane：`ledger.py`、`evaluator.py`、`evaluation_record.py`、
  `alpha/evaluation.py`、`shadow_evaluation.py`、`service.py`、`evolution_registry.py`、
  `evolution_update.py`、`controlled_pipeline.py`、`planner.py`、`optimizer.py`、`promotion/`。

## 3. Current Graph（真实链路，??? 全部定级）

```text
ResearchRun（canonical，content-addressed research_run_id）
    ↓ IMPLEMENTED + WIRED（Slice A/B）
Measurement（canonical_research_measurement，AlphaEvidence + EvidenceIdentityV1）
    ↓ IMPLEMENTED + WIRED（Slice C）
Evidence（validate_alpha_evidence 记录；run-scoped ledger 行仅为 claim 存储）
    ↓ IMPLEMENTED + WIRED（VS-02C adapter）
Claim（evaluate_claim → NOT_CLAIMED / CLAIMED）
    ↓ IMPLEMENTED + WIRED（VS-02C）
Qualification（build_qualification_result）
    ↓ IMPLEMENTED + WIRED（VS-02C）
Candidate（form_candidate；输入恒为 NO_CANDIDATE）
    ↓ IMPLEMENTED，生产 caller = tests/foundation 脚本（无真实输入）
Certification（evaluate_certification；恒 NOT_RUN）
    ↓ MISSING ── 无任何边指向 evaluation 平面（canonical 文件零 ledger 写入，见 §2.2）
Evaluation（legacy lane：TradeOutcome 事件 → TradeEvaluator → EvaluationRecord；
          alpha lane：账本 → AlphaScore / Shadow pipeline。两者都不消费 canonical 结果）
    ↓ PARTIAL ── EvolutionService 消费 OUTCOME 事件产出 EvaluationUpdate proposal（dry_run 语义内）；
                 ControlledConfigPipeline apply 生产 caller = 0；set_active_production 仅管线内 + tests
Evolution（EvolutionUpdate proposals；PRODUCTION 指针移动能力存在但未接线）
    ↓ MISSING ── 无任何边指回 ResearchIntent（HypothesisRegistry 是独立生命周期账本，无 evolution 输入口）
New ResearchIntent（无回路）
```

定级汇总：Certification→Evaluation = **MISSING**；Evaluation→Evolution = **PARTIAL**
（legacy 事件驱动段 WIRED，生产激活段 TEST-ONLY）；Evolution→Research = **MISSING**；
跨 run 比较 = **MISSING**（`CompareSnapshot` 仅单次分析内）；Implementation≠Wired 复用点 =
`ControlledConfigPipeline`、`EvolutionRegistry`、`TradeEvaluator.evaluate_record`、`ShadowEvaluationPipeline`
（全部存在、有测试、缺生产 caller——**禁止重造，只许接线**）。

## 4. Producer / Consumer Matrix（当前事实，非设计愿望）

| Node | Producer | Consumer | Caller | State | Plane | Gap |
|---|---|---|---|---|---|---|
| ResearchResult（ML walk-forward） | `run_research_evaluation` | 无（无生产 caller） | tests / scripts | IMPLEMENTED, UNWIRED | Research | 接线 |
| EvaluationLedger（共享账本） | alpha/paper/shadow/CLI 多 producer（kind 自由字符串） | AlphaScore / ShadowPipeline / bandit hook / ops gate | CLI + legacy production | WIRED（legacy lane） | Evaluation | run 绑定 + provenance + research/economic 区分全缺 |
| EvaluationLedger（run-scoped） | `claim_plane_adapter.assemble_run_ledger` | `load_claim_evidence`（claim 验证） | VS-02C adapter | WIRED（claim 存储） | Research（借用） | 非 evaluation 平面；不要误认 |
| Evaluation（TradeOutcome） | `TradeEvaluator.evaluate` | `EvolutionService` / memory reflection | factory cognitive 栈 | WIRED（legacy 事件） | Evaluation | 不消费 canonical 结果 |
| EvaluationRecord（M5） | `TradeEvaluator.evaluate_record` | `EvolutionPlanner`（propose 路径） | service 内（flag 门控，默认关） | IMPLEMENTED, flag-OFF | Evaluation | 默认未启用；evaluation_id 随机不可比 |
| CandidateComparison | 不存在（无符号、无表、无测试） | — | — | MISSING | Evaluation | 全部（§5） |
| EvolutionDecision/Update | `EvolutionPlanner.propose_async` / optimizer | Controlled 管线（未接线）/ `_LAST_WEIGHT_PATCH` 全局 | tests / service 内 | PARTIAL | Evolution | 生产激活接线 |
| ControlledConfigPipeline | 已实现 | 无生产 caller | tests only | TEST-ONLY | Evolution | 接线或维持封存（二选一，需人类定） |
| PromotionRegistry | promotion 命令（human_approved 字段） | closure 校验（stage/receipt 存在性） | CLI + closure | WIRED（记录侧） | Evolution | 自动 promotion 不存在（好） |
| ResearchIntent（回路） | 无 evolution 输入口 | canonical entry | — | MISSING | Research | 闭环设计（未来） |

## 5. Identity / Provenance Audit

| Identity | 状态 | 证据 |
|---|---|---|
| Run identity | ✅ 存在（内容寻址） | `contracts/research_run.py`：`research_run_id` = run_kind·unit·lock·dataset 指纹等 hash；`ResearchRunStore` 按 id 幂等存取 |
| Dataset identity | ✅ 存在 | sha256 + fingerprint 双轨（canonical entry 双写验证） |
| Replay identity | ✅ 存在 | `ReplayManifest`（Slice A 链条内） |
| Measurement identity | ⚠️ 半存在 | `canonical_research_measurement` 产出 EvidenceIdentityV1；VS-02C 用 `_evidence_trace_id`（ad-hoc，无跨 run 稳定语义） |
| Evidence identity | ✅ 存在（research 侧） | EvidenceIdentityV1；`EconomicSample.economic_sample_id`（执行侧，互不相连） |
| Claim identity | ⚠️ 半存在 | `ClaimSubmission` 绑定存在，但 claim  cargoid 稳定跨 run 键缺失 |
| Candidate identity | ❌ 不存在 | 从未有真实 Candidate（恒 NO_CANDIDATE），无 id 方案验证 |
| **Evaluation identity** | ❌ **不存在可用方案** | `evaluation_id = evr-{随机uuid}`（`evaluation_record.py:38`）——随机即不可比、不可复现、不可跨 run join；`EvaluationLedger` 行无 evaluation_id 列，只有 trace_id+kind 自由文本 |
| **Evolution identity** | ⚠️ 半存在 | `EvolutionUpdate.version` 手工字符串 + `parent_version` 谱系（registry 内有效）；但与 research_run_id / evaluation_id 零关联 |
| Immutable provenance | ❌（账本侧）/ ✅（registry 侧） | Ledger 无 hash 链（vs PromotionRegistry 有 receipt_hash；EvolutionRegistry 有深拷贝冻结+覆盖拒绝）。**同一 plane 内两种 provenance 标准** |
| Research vs Economic 区分 | ⚠️ 物理隔离但无 enforcement | schema 层无 `source_class`（对比 `cost_provenance.py` 的 EXECUTION_TRUTH/ACCOUNTING_TRUTH 分类法——该分类法只活在成本侧，未进入 ledger）。若未来混写，ledger 拦不住 |

## 6. Cross-Run Comparison Readiness

```text
CROSS-RUN COMPARISON = NOT READY
```

| 能力 | 状态 |
|---|---|
| stable identity（run/dataset/replay） | ✅ READY（内容寻址三件套） |
| comparable measurement（同口径度量） | ⚠️ PARTIAL（EvaluationResult 有 horizon/window/cost 字段，但无强制共同 dataset/replay 绑定；ResearchResult 版本字段自声明，无校验） |
| common evaluation metric（统一比较键） | ❌ MISSING（AlphaScore 按 kind/symbol 聚合，无 run 维度；CompareSnapshot 单次分析内） |
| provenance（比较可追溯） | ❌ MISSING（evaluation_id 随机；ledger 无 hash 链） |
| deterministic comparison（确定性比较函数） | ❌ MISSING（无符号） |
| cross-run lineage（谱系链接） | ❌ MISSING（ResearchRunStore 只有 find/get，无 lineage 边；仅 EvolutionUpdate 有 parent_version，且与 run 无关） |

缺失清单即上表 4 个 MISSING + 2 个 PARTIAL。**不要为比较而新造 identity 体系**——run/dataset/replay 三件套已够，
比较层只需“引用它们 + 确定性函数”，这是下一建设单元的最小事实基础（§9）。

## 7. Evolution Safety Audit（只记录事实，不修）

检查五项（§十五模板）：automatic promotion / automatic threshold mutation / automatic strategy mutation /
research → production bypass / evaluation → execution bypass。

1. **Controlled 路径（安全）**：`ControlledConfigPipeline` 三段门（validate→approve→apply）+ `activate_enabled`
   默认 False + `touches_approval_or_oms` 直接拒绝 + RESEARCH 版次禁入生产管线。`planner.py` 显式
   `del optimizer_auto_apply`（注释 must never map to Activate，C-M5-23）。`closure.py` 只记录不推送 promotion。
   `bandit/selection_eval.py` 自带 `never_auto_apply`。**自动 promotion：NOT FOUND。阈值自动修改：NOT FOUND。
   research→production bypass：NOT FOUND。evaluation→execution bypass：NOT FOUND。**
2. **Legacy optimizer 路径（HIGH-RISK GOVERNANCE DRIFT，需人类知晓——非 STOP，因未达 §十三 STOP 条件中的“自动改变生产策略”既成事实，属默认配置风险）**：
   `EvolutionSettings` 默认 `optimizer_dry_run=False` + `optimizer_auto_apply=True`（`settings.py:500+`）；
   `EvolutionService` 默认 `evolution_propose_enabled=False`（m5 flags 默认）→ 走 legacy 分支；
   legacy 分支 `effective_dry_run = dry_run(False) or (not auto_apply(False)) = False`；
   `RegimeWeightOptimizer.propose_update(dry_run=False)` **执行真实写盘**：`shutil.copy` 备份 +
   `yaml.safe_dump` 重写 `config/sigforge_regime_weights.yaml` + `ConfigCenter.reload`（`optimizer.py:68-95`）。
   触发门槛仅 `optimizer_min_trades=10`（默认）个 OUTCOME 事件。即可达性限定：
   需 legacy cognitive 栈装配（`factory_cognitive._build_cognitive_stack`）+ OUTCOME 事件流 + 10 次评估。
   canonical VS-01 生产路径不经过此栈。**记录为 DRIFT-候选：默认配置允许“评估→直接改策略权重文件”，
   与 Controlled 管线哲学冲突；同一 EvolutionService 内两套哲学并存（planner dry-run-only vs optimizer 默认写盘）。**
   本轮不修，仅建议未来 single-owner 收敛时把默认值翻转为 dry_run=True（需人类决策，非本轮授权）。
3. `evaluation_meets_production_gate` 默认 `min_evidence_quality=0.0`：门恒开（有信号即过）。同属宽松默认，记录备查。

## 8. Gaps（只列真实 gap，无未来愿望）

- G1：Certification→Evaluation 边 MISSING（canonical 结果无人消费做评估）。
- G2：Evaluation identity MISSING（随机 uuid + ledger 无列，跨 run 不可 join）。
- G3：CandidateComparison / 确定性比较函数 MISSING（符号、表、测试全无）。
- G4：Evolution→ResearchIntent 回路 MISSING（HypothesisRegistry 无 evolution 输入口）。
- G5：Ledger provenance 不足（无 hash 链；与 PromotionRegistry/EvolutionRegistry 双标准）。
- G6：Ledger kind 自由字符串，多 producer 无 owner 注册（research/economic 混写拦不住）。
- G7：Controlled 管线 TEST-ONLY（接线或封存，二选一悬置）。
- G8：Legacy optimizer 默认写盘（§7.2，默认值风险）。
- G9：Candidate 身份从未被真实输入验证（恒 NO_CANDIDATE 的下游）。
- 非-gap（明确排除）：另造新 Evaluation 抽象；新 Human Gate；新治理语义；生产代码改动；为 CERTIFIED 改阈值。

## 9. Next Build Unit（只允许一个）

```text
NEXT MAJOR MODULE = EVALUATION IDENTITY + CROSS-RUN COMPARISON READ-ONLY LAYER
（评估身份与跨 run 只读比较层 —— 纯读、不写、不触发、不接生产）
```

WHY:
- 它是打开 Evaluation/Evolution 平面的最小钥匙：没有可比 identity，后续任何 ranking/promotion/evolution
  都是沙上建塔；有了它，G1/G3/G4 都有事实锚点，而它自身零风险（只读）。
- 复用现有 producer ownership（§九原则）：不碰 EvaluationLedger schema（append-only 历史不动），
  不碰 TradeEvaluator，不碰 EvolutionRegistry；只在**读侧**新建一个 comparison 投影，引用既有三件套
  （research_run_id / dataset 指纹 / ReplayManifest）。
- 比“先接 Controlled 管线”更安全（管线涉及生产指针），比“先补 run-scoped ledger 约束”更小
  （不碰写路径），比“Evolution 回路”更前置（回路需要比较结果作为输入）。

INPUT:
- `ResearchRunStore` 内已持久化 runs（含 research_run_id / dataset 指纹）
- `EvidenceIdentityV1` / AlphaEvidence 记录（Slice C 产物）
- `research/evaluator.py` EvaluationResult 纯函数（复用度量口径）
- 现有真实 run-root（含 VS-02B/C 产物；REAL-DATA VERIFICATION 以已有 artifact 为准，不新跑）

OUTPUT:
- 确定性比较函数 `compare_runs(run_a, run_b) -> ComparisonResult`（同 dataset/replay 前提校验，
  口径不一致 fail-closed，比值不持久化、可复算）
- Evaluation 身份方案：`evaluation_id = hash(research_run_id + metric_version + window + cost_version)`
  内容寻址（替代随机 uuid 的**新比较路径**；旧 `evr-` 记录不动，不迁移）
- 一份 comparison 报告 artifact（run-root 外只读投影，原 run 不动）

OWNER: Research plane（application 层只读模块；ledger/evaluator/registry 零修改）。

PRECONDITIONS:
- Research canonical 链保持 COMPLETE 可用（只读消费）
- 真实 run ≥2 个可比（同 dataset 家族；若不足则诚实输出 NOT_COMPARABLE，不合成数据）
- Frozen Zone / 准入链 / 生产执行授权 / OMS / 阈值全冻结

BOUNDARY:
- 只读：不写 EvaluationLedger、不写任何 registry、不移动任何指针、不碰 config 文件
- 不定义 promotion、不动 threshold、不创建 Human Gate、不新治理语义
- synthetic 比较输入一律拒绝（fake candidate / fabricated metrics → fail-closed）

ACCEPTANCE:
- 两个真实 run 的比较报告可复算（相同输入 → 相同输出 hash）
- 前提不满足（异 dataset/异 replay/口径异）时输出 NOT_COMPARABLE 而非数字
- 全仓 Frozen ZERO-DIFF（除新只读模块+测试）；REAL_TRADING_ELIGIBLE 派生 FALSE 不变；Orders ZERO
- CodeGraph 复核：新模块零生产 caller（除 tests），零 ledger 写边

## 10. Explicit Non-Decisions

```text
REAL_TRADING_ELIGIBLE = FALSE（派生，无 setter；本轮未触碰）
Production Authority = unchanged
Execution = unchanged
OMS = unchanged
Certification threshold = unchanged
210 = unchanged（research/claim-only，生产非前提——纪律重申）
Claim semantics = unchanged
Qualification semantics = unchanged
Human Gates = 无新增
```

## 附：方法与证据（可复核）

- 基线：HEAD `903bbe9`，`.codegraph` index（2200 files / 36811 nodes / 106081 edges，fresh）。
- CodeGraph：`explore "EvaluationLedger producer consumer caller"`（36 symbols，344 callers 定位 legacy lane）；
  `explore "EvolutionService EvolutionRegistry controlled_pipeline set_active_production caller"`
  （set_active_production 仅管线内 4 处 + tests；EvolutionService 生产装配仅 factory 双点）。
- rg：`layer7_evolution|` 零命中 canonical research 文件写路径（除 claim 存储复用）；
  `REAL_TRADING_ELIGIBLE` 全仓仅 docs + `cli/production_authorization.py` 注释行（派生、无 setter）。
- git：`diff --name-only` 未含 layer5_execution / core/config / core/secrets / live_preflight / small_live /
  soak_demo（Frozen ZERO-DIFF）；未含准入链 / OMS / execution 语义文件。
- 真实 artifact：VS-02B/C run-root 复用；本轮无新跑。`REAL-DATA VERIFICATION = PARTIAL`
  （读侧复用已有真实产物；比较能力本身 MISSING 故无比较验证——诚实标记，非假装通过）。
- STOP 条件复核（§十三）：contract 与代码冲突未发现；producer 争夺未发现（多 producer 但 kind 命名空间自然隔离，
  无同一 producer 双 owner）；Evaluation/EconomicSample 语义冲突未发生（物理隔离）；Evaluation→Production bypass
  未发现；Evolution 自动改生产策略未达既成事实（仅默认配置风险，§7.2）；identity ownership 可确定。
  → **HUMAN GATE = NONE**，不停。
