# SigForge — Strategy-Driven Production Human Gate（最高层决策包）

> **Type:** Human Gate Decision Package（**只读审查**；不含任何批准、不替人类选择）
> **Date (UTC):** 2026-09-26 · **HEAD:** `1ea5e22cb5bcd813b79db26f0e76b7d6f82b2a07` · branch `master`
> **Predecessors:** `docs/audits/2026-09-26-final-engineering-convergence.md` ·
> `docs/audits/2026-09-26-strategy-driven-live-trading-human-gate.md`（均保留，未修改）
> **Labels:** FACT / INFERENCE / PROPOSAL / UNKNOWN / BLOCKER（anti-drift protocol）
> **本轮写入:** 仅本文件（CODE FREEZE = ON；未 commit / 未 push / 未执行 R8 #8 / 无真实订单）

---

## 1. Executive Summary

```text
核心问题：若明天存在一个真实、合格、已 Certification 的 Candidate，
          SigForge 能否在无 shortcut、不手写中间工件、不隐式补字段、不绕过 C07/C08、
          不借用 measurement authorization、不依赖 paper-only bridge 的前提下，
          合法完成 Candidate → … → Evaluation → Evolution 全生命周期？

答案 = NO（当前状态）；且不是单一原因，而是三类问题叠加：

TYPE 2 ENGINEERING（能力边界缺失）
  · C02–C06 的 canonical producer 全部存在且被测试覆盖，但**无 operator/runtime 入口**：
    form_candidate · produce_bound_evidence_package · authority.grant ·
    produce_canonical_strategy_decision 的 src 调用者只在测试中；
    `sf trade --strategy-decision-id` 所需的 canonical StrategyDecision 无任何产生路径。
  · REAL_TRADING_ELIGIBLE 由「全 False 默认状态」计算（无 producer），
    经不变量 I4「LIVE ⇒ readiness ready」硬阻断 live intent 发布。
  · strategy-driven live 的 Execution Truth → EconomicSample → Evaluation → Evolution 未闭合
    （native live 成交不进入 Evaluation 侧；EconomicSample 无生产路径生产者；
      strategy_outcome 行无消费者）。

TYPE 1 GOVERNANCE（语义未定义，必须人类决定）
  · Measurement Qualification 是否可作 Candidate admission evidence（HG-A）
  · Certification 是技术结论还是治理批准（HG-B）
  · Production Strategy Authority 的 scope 语义与授予主体（HG-C）
  · StrategyDecision 的定位与产生主体（HG-D）
  · Production Execution Authorization 是否存在及其字段集（HG-F）
  · EconomicSample 的 strategy provenance 归属（HG-G1）与 economic closure 责任方（HG-G2/G3/G4）
  · REAL_TRADING_ELIGIBLE 的治理语义（衍生状态 vs 显式批准）
  · P5 continuity 是否重新开启 day-0（HG-H）

TYPE 3 EVIDENCE（证据不足以断言）
  · 无任何真实 strategy-driven 生产执行；因此无真实 Execution Truth → EconomicSample 证据
  · event store 的 canonicality / durability / backup / recovery 无治理定义（反向追溯依赖它）
  · 「手写 JSON 作为 canonical production artifact」无法由代码判定为 0
    （canonical store 只做内容寻址完整性 + 篡改检测，无 producer attestation / 签名）
  · Frozen Zone（Policy/Risk/HITL/OMS）逐段行为本轮未重跑

最终判定：
  STATE = BLOCKED（存在 TYPE 2 + TYPE 3 阻断）
  并且并列列出全部 Human Gate（TYPE 1）与 Production Readiness Contract（P1–P20）。

本阶段未修改任何代码 / 契约 / schema / 配置 / Frozen Zone / 历史 artifact；
未创建 Candidate / Certification / Authority / StrategyDecision / TradeIntent；
未打开 REAL_TRADING_ELIGIBLE；未执行 R8 #8；未 commit；未 push。
```

---

## 2. Current Baseline（重新核验，未采信旧值）

```text
FACT HEAD = 1ea5e22cb5bcd813b79db26f0e76b7d6f82b2a07 · branch master · origin/master ahead 34 / behind 0
FACT staged = 空；untracked = 9 项（既有 8 项 + 上一轮报告），均未触碰、未删除、未提交
FACT 本轮 git 变更 = 0（唯一写入 = 本报告文件）
FACT Frozen Zone（src/sigforge/layer5_execution · src/sigforge/core/secrets ·
     src/sigforge/core/config/binance_env.py · src/sigforge/application/live_preflight.py ·
     config/small_live · config/soak_demo）= ZERO-DIFF · git diff --check = clean
FACT Production Strategy Authority registry = config/production/strategy_registry.json
     = {"kind":"production_strategy_registry","version":1,"records":[]}
FACT config/production/ 仅含 strategy_registry.json（无 strategy_definitions.jsonl）
FACT REAL_TRADING_ELIGIBLE = FALSE（结构性 = TRUE 不可能，见 §12）
FACT R8：Attempt #1–#7 COMPLETE · Attempt #8 = NOT EXECUTED（本轮未 reserve / 未 submit / 无端点调用）
FACT governance check（head=1ea5e22cb5bc）：architecture_boundary / bootstrap_measurement /
     config_invariant / coverage_enforcement / dead_code_report / frozen_zone_integrity /
     futures_measurement / security_boundary / trend_report = PASS；
     governance_state = PENDING（p5 chain FAIL_CLOSED）
FACT 上一轮只读定向验证 = 116 passed（MQ / seam fail-closed / C07 / C08 bypass /
     candidate lifecycle / certification decision / production registry / certification provenance）
FACT FULL SUITE（上一轮实测，本轮未重跑）：7159 passed / 22 failed / 13 skipped / 3 deselected，
     22 项全部 pre-existing / 环境相关
```

```text
按 constitution §0 优先级核验（FACT）：
  accepted ADR > architecture constitution > 本 development constitution > roadmap > task instructions
  → 本轮为 TYPE B（read-only audit），依 constitution §F 不需要 Human Gate；
    但报告内容涉及 TYPE E/F/G/H 边界的定义，全部留给人类决定，不自行升级授权。
```

---

## 3. Code Freeze State

```text
FACT CODE FREEZE = ON（本轮生效）
FACT 未修改：src/ · tests/ · config/ · contracts（src/sigforge/contracts）·
     application（src/sigforge/application）· layer5_execution · layer7_evolution · Frozen Zone
FACT 未执行：新功能 / bug fix / refactor / adapter / producer / CLI / schema 修改 /
     contract 修改 / readiness setter / authority 修改 / economic sample 修改 / execution 修改
FACT 未执行：commit · push · reset · restore · clean · stash · 删除未知文件 /
     覆盖 dirty · untracked 文件
FACT 允许的唯一写入 = 本报告文件（新建，未覆盖既有文件）
FACT 全部 shell 命令使用 rtk 前缀
FACT 本轮读取的治理材料（存在性核验）：
     docs/governance/2026-09-sigforge-development-constitution.md          EXISTS (ADOPTED)
     docs/governance/2026-09-sigforge-development-roadmap.md               EXISTS (ADOPTED)
     docs/governance/2026-09-ai-development-anti-drift-protocol.md         EXISTS (ADOPTED)
     docs/governance/2026-09-research-audit-protocol.md                    EXISTS (ADOPTED)
     docs/governance/KNOWN-AMBIGUITIES.md                                  EXISTS (ACTIVE)
     docs/governance/FORBIDDEN-SHORTCUTS.md                                EXISTS (ACTIVE)
     docs/audits/2026-09-26-final-engineering-convergence.md               EXISTS
     docs/audits/2026-09-26-strategy-driven-live-trading-human-gate.md     EXISTS
     docs/audits/2026-09-26-hg1-attempt2-execution-readiness.md            EXISTS
     docs/audits/2026-09-26-hg1-attempt2-human-gate-readiness.md           EXISTS
FACT NOT FOUND（未创建、未回填）：
     docs/governance/2026-09-hg-a-decision.md · …-hg-h-decision.md（不存在；
     HG-A…HG-H 目前仅存在于任务指令与上一轮报告，无独立治理决策文件）
```

---

## 4. Strategy-Driven Definition

```text
STRATEGY-DRIVEN PRODUCTION（审查基准；与 constitution §B 的架构链一致）

ResearchRun → ResearchResult → ResearchEvidence → QualificationResult → Candidate
  → EvidencePackage → CertificationDecision → Production Strategy Authority
  → StrategyDecision → TradeIntent → C07 → C08 → Policy/Risk/HITL → OMS → Binance
  → Execution Truth → EconomicSample → Evaluation → Evolution Proposal
  → Human Gate → New Strategy Version

强制属性（每一层都须满足）：
  canonical identity · exact provenance · explicit authority · canonical consumer ·
  persisted evidence · Human Gate · fail-closed on any missing/unknown/ambiguous

TradeIntent 的来源必须是 Production Strategy Decision（IntentSource.STRATEGY_DECISION），
不得是 raw signal / legacy alpha / AI / HUMAN / EXTERNAL / RESEARCH_ADVISORY / EXPERIMENTAL。

FACT constitution §B 与 roadmap PHASE A–J 已把该链写成治理目标；
     PHASE D/E 明确把 Candidate 与 Certification 列为 Human Gate 阶段；
     PHASE F 明确 Mainnet Pilot 需要独立 trading authorization；
     PHASE G 明确 production enablement 是独立 Human Gate；
     PHASE H 明确 Strategy Handoff 需要 approval；
     PHASE I 明确禁止 external script 产生方向、executor 决定方向。
⇒ 「strategy-driven 的定义」在治理文档层面已存在；本轮核验的是**是否被执行**。
```

---

## 5. Research → Candidate（第一层）

```text
FACT Chain（契约 + producer + store 均存在）：
  ResearchRun         contracts/research_run.py · store: application/research_run_store.py
                      （find_run + verify_run_binding；内容寻址 research_run_id）
  ResearchResult      contracts/research_result.py · store: application/research_result_store.py
                      （find_by_id / find_by_run_and_trace；BLOCKED 结果拒持久化）
  ResearchEvidence    contracts/research_evidence.py · store: application/research_evidence_store.py
                      （find_by_id + find_by_result_id 双向绑定）
  Qualification       claim: contracts/qualification_result.py + qualification_result_producer.py
                      measurement: contracts/measurement_qualification_result.py +
                      measurement_qualification_producer.py
  Candidate           contracts/candidate.py + application/candidate_formation.py
FACT Candidate identity：candidate_id = fingerprint(canonical_payload)，
     contract 内强制 candidate_id == candidate_fingerprint（内容寻址）
FACT form_candidate 的 admission 输入：
     (a) qualification_result（必须已在 store 中逐字节一致 + 通过 verifier）；
     (b) qualification_status == QUALIFIED；
     (c) strategy_definition.source_hypothesis_ref == qualification.hypothesis_ref；
     (d) evidence_identity 与 qualification.evidence_refs 的 exact-one 绑定
```

### R-CANDIDATE-1 … R-CANDIDATE-5（FACT 回答）

```text
R-CANDIDATE-1  canonical admission evidence =
     claim-plane QualificationResult（QUALIFIED，且四 criterion PASS）
     + EvidenceIdentityV1（研究单元/生产假设/economic unit 绑定）
     + CanonicalStrategyDefinition（source_hypothesis_ref 必须指向同一 hypothesis）
     —— 三者由 form_candidate 逐字段交叉校验

R-CANDIDATE-2  是，必须 claim-plane QUALIFIED。证据：
     candidate_formation.py 在 qualification_status != "QUALIFIED" 时抛
     CandidateFormationError("QUALIFICATION_RESULT_NOT_QUALIFIED")；
     tests/test_mainline_seam_failclosed.py 与 test_candidate_lifecycle.py 覆盖该拒绝路径

R-CANDIDATE-3  Measurement Qualification **当前不可以**作为 Candidate admission evidence。
     证据：MeasurementQualificationResult 是另一种 contract（非 QualificationResult 子类），
     form_candidate 的类型/属性边界直接拒绝；CHG-057 §5 明文
     "Candidate = NOT FORMED for measurement-only units"；
     决策包 docs/governance/2026-09-26-measurement-to-candidate-boundary-decision-package.md
     = PENDING_HUMAN_DECISION（Q1–Q6 + PATH α/β/γ）
     ⇒ 若人类要允许，必须由 Human Decision 明确；不得自行实现 shortcut

R-CANDIDATE-4  是，Candidate 必须全绑定：
     candidate_id / candidate_fingerprint（同一内容寻址量）· strategy_identity ·
     strategy_version · symbol · hypothesis_ref · research_unit_ref(+identity/lock sha256) ·
     evidence_identity_ref + evidence_identity_fingerprint · economic_unit_version
     （Candidate contract 字段 + form_candidate 交叉校验）
     注：qualification provenance 通过 evidence_identity 的 exact-one 绑定间接固定，
         qualification_result.result_id 由调用方另行提供（见 E-1）

R-CANDIDATE-5  Candidate identity 是否存在 filename / timestamp / symbol / hypothesis /
     legacy report / heuristic 生成路径？
     FACT 无。Candidate.canonical_payload 只含内容字段，identity 为纯内容指纹；
          timestamp 不入身份；无 legacy report 解析器参与 Candidate；
          research_unit_resolver 的 legacy 降级路径只影响 research unit 解析，
          不生成 Candidate identity（且该降级在 byte 层面保持历史一致，CHG-062 记录）
     ⇒ 该项 = 0（无 BLOCKER）
BLOCKER-CHECK R-CANDIDATE-5 = PASS（0 heuristic identity）
```

---

## 6. Candidate → EvidencePackage → Certification（第二层）

```text
FACT EvidencePackage：contracts/evidence_package.py（candidate-bound sealed package，
     evidence_fingerprint = SHA256(canonical sealed payload)，save/load 存在）
FACT canonical producer 存在：application/evidence_binding.py::produce_bound_evidence_package
     （+ build_canonical_economic_binding / verify_canonical_economic_binding，
       内含 22 bps / n>=50 / 净值为正 等既有阈值引用与 execution-model fingerprint）
FACT alpha 侧 producer 亦存在：application/evidence_package_producer.py
     ::build_evidence_package_from_alpha_evidence
FACT Certification 侧：application/research_certification.py::evaluate_evidence_package
     —— 按 sealed package 的 candidate_id / evidence_fingerprint / qualification 引用 /
     evidence_type（从 ledger 的 alpha_validation 行解析，注释明示
     "never producer self-attestation"）计算 criteria，产出 CertificationDecision
ENGINEERING BLOCKER E-2：produce_bound_evidence_package 与
     build_evidence_package_from_research_result 在 src 内**无任何 runtime/CLI 调用者**
     （caller graph 仅 tests/test_mainline_seam_failclosed.py、tests/test_evidence_binding.py、
       tests/test_m2_evidence_boundary.py 等）
     ⇒ EvidencePackage 目前只能由人手写 JSON 提供，而 certification-decide 正需要它
     （本阶段记录，不修）
```

---

## 7. Certification → Authority（第三层）与 Certification 的治理语义

```text
FACT CertificationDecision 是什么（契约事实）：一个**确定性的、可复算的评估结论记录**
     字段：candidate_id / research_run_id / hypothesis_id /
           decision ∈ {CERTIFIED, NOT_CERTIFIED, INVALID} / decision_reason /
           criteria_results / evidence_fingerprint / certification_rules_version /
           decision_id（= 内容指纹）/ decision_fingerprint / decision_timestamp_utc /
           certification_input_fingerprint
FACT 它**不包含**：approver identity / approved_at / scope / real_trading_eligible
FACT operator 入口：`python -m sigforge.cli.admin certification-decide
     --package <file> --out <file>`（cli/admin.py:100-111 · 1370）→
     EvidencePackage.load → evaluate_evidence_package → DecisionStore.write(decision, out)
FACT 因此当前的「批准」只能被理解为「人类运行了该 governance 命令」——
     这是一个 UNKNOWN 治理语义（无审批工件、无审批身份），必须由人类定义（HG-B / Decision 2）
FACT 平面分离（PASS）：
     CERTIFIED 只允许进入 Production Strategy Authority（grant 要求 decision == CERTIFIED）；
     它不改变 REAL_TRADING_ELIGIBLE（CertificationDecision 无该字段；
     readiness 平面与 certification 平面无代码耦合）
⇒ CERTIFIED ≠ PRODUCTION AUTHORITY（Authority 需要独立 grant + 窗口 + granted_by）
⇒ CERTIFIED ≠ REAL_TRADING_ELIGIBLE（后者结构性 FALSE，见 §12）
```

---

## 8. Authority → StrategyDecision（第四层）

```text
FACT 生产策略身份：production_strategy_registry.ProductionStrategyRecord
     authority_id = fingerprint(authority_identity_payload)
     授权动作：ProductionStrategyAuthority.grant（要求 CERTIFIED + 全字段匹配 + 篡改检测）
     freshness：唯一规则 evaluate_record_status（ACTIVE / SUPERSEDED / REVOKED +
                派生 EXPIRED / NOT_YET_EFFECTIVE；naive / inverted / missing 一律 fail-closed）
FACT registry 当前 = {"records":[]}（未授予任何 ACTIVE）
ENGINEERING BLOCKER E-3：authority.grant 的唯一 src 调用者是
     application/foundation_assembly.py::assemble_foundation（offline 组装器），
     而该函数仅被测试调用 ⇒ 无 operator 入口
ENGINEERING BLOCKER E-5：production_strategy_decision.produce_canonical_strategy_decision
     亦仅测试可达（tests/test_production_strategy_decision.py）
ENGINEERING BLOCKER E-6：`sf trade --strategy-decision-id`（cli/trade.py:379）要求已存在的
     canonical StrategyDecision id，但 CLI 无任何创建该 artifact 的命令
     ⇒ 生产者与消费者不对称，生产链无法被 operator 端到端驱动
```

### §9/§10 要求的 Authority 绑定：CURRENT / REQUIRED / MISSING / PROPOSED ONLY

| 字段 | CURRENT CONTRACT | REQUIRED BY CURRENT GOVERNANCE | MISSING | PROPOSED ONLY（待人类定） |
|---|---|---|---|---|
| authority_id | PRESENT（内容指纹） | 有（registry 语义） | — | — |
| candidate_id | PRESENT | 有（§26） | — | — |
| candidate_fingerprint | 无同名字段（candidate_id 即内容指纹） | 有（§26） | 名义字段 | 是否需显式字段 |
| certification_id | PRESENT（certification_decision_ref） | 有 | — | — |
| certification_fingerprint | PRESENT | 有 | — | — |
| strategy_definition_id | 未落库（可由 identity+version 解析为 strategy_version_ref） | 有（§26） | 落库字段 | 是否必须落库 |
| strategy_identity | PRESENT | 有 | — | — |
| strategy_version | PRESENT | 有 | — | — |
| strategy_fingerprint | PRESENT（即 strategy_identity） | 有（§26） | — | 命名统一 |
| decision_scope | 不存在 | 有（§26/§10） | 字段 + 语义 | 候选值域 |
| symbol_scope | 不存在 | 有（§26/§10） | 字段 + 语义 | 单 symbol / allowlist / 全局 |
| capital_scope | 不存在 | 有（§26/§10） | 字段 + 语义 | 上限口径 |
| risk_scope | 不存在 | 有（§26/§10） | 字段 + 语义 | 与 risk limits 关系 |
| execution_scope | 不存在 | 有（§26/§10） | 字段 + 语义 | 是否含 venue/order type |
| time scope（valid_from/valid_until） | effective_from / expires_at PRESENT | 有 | — | 时长上限 |
| attempt scope | 不存在 | §10 明确要求讨论 | 字段 | 单次 / N 次 |
| granted_by | PRESENT | 有 | — | 身份来源 |
| granted_at | 不存在（仅 created_at_utc / updated_at_utc = 写入时刻） | 有（§26） | 字段 | 语义 = 人类批准时刻 |
| status | PRESENT（ACTIVE/SUPERSEDED/REVOKED） | 有 | — | — |

```text
FACT 按 §26「任何字段缺失 ⇒ Authority = NOT READY」：现有 Authority = NOT READY
FACT 指令 §9 明确要求不要自行决定字段是否「必须」⇒ 上表 PROPOSED ONLY 列不构成设计，
     仅为人类决策提供的候选范围；本阶段不写入任何 contract
```

---

## 9. StrategyDecision → TradeIntent

```text
FACT 唯一转换器：application/strategy_engine/strategy_decision_to_intent.py
     StrategyDecisionToTradeIntentAdapter.adapt(decision_id, symbol, correlation_id)
     校验：decision 存在 / id 与 fingerprint 一致 / 必填 provenance 齐全 /
           action ∈ {OPEN_LONG, OPEN_SHORT} / direction 一致 / expiry 未过期 /
           foundation 图逐字段匹配（authority status 必须 ACTIVE、candidate lifecycle 必须 FORMED、
           certification CERTIFIED、qualification QUALIFIED 且 intrinsic 通过、
           sequence canonical、binding 逐字段一致）
     产出：TradeIntent(intent_source = IntentSource.STRATEGY_DECISION,
                       decision_provenance = DecisionProvenance(version="2", …),
                       strategy_source = None)
FACT 生产调用点：application/trade_service.py::resolve_canonical_production_intent
FACT TradeIntent 携带的 strategy 身份（DecisionProvenance v2，逐项）：
     strategy_decision_id · strategy_decision_fingerprint · authority_id · candidate_id ·
     certification_decision_ref · certification_decision_fingerprint ·
     strategy_identity · strategy_version —— is_canonical_strategy_decision 属性要求全部非空
FACT 反向解析器：TradeIntentProvenanceResolver.resolve（同一文件），
     校验 intent_source == STRATEGY_DECISION、intent_id == computed_intent_id、
     provenance 与 store 中 decision 逐字段相等，并重建 canonical intent 做字节比较
⇒ 通过 HUMAN / SIGNAL / AI / EXTERNAL / RESEARCH_ADVISORY 的 intent 无法满足
  intent_source 与 provenance 要求（C07 直接拒绝）
UNKNOWN（非阻塞）：Frozen Zone 内 Policy / Risk / HITL / OMS 逐段行为本轮未重跑；
     其门禁语义依赖既有测试与历史记录
```

---

## 10. C07 / C07-R / C08

```text
FACT C07 = canonical production admission：
     application/production_canonical_gate.py::ProductionCanonicalTradeIntentGate.validate
     拒绝条件：非 TradeIntent / source != STRATEGY_DECISION / provenance 非 canonical /
               intent_id 被篡改 / resolver 缺失 / 反向解析失败
FACT C07-R = provenance resolver 组装：
     application/production_provenance_assembly.py::build_production_provenance_assembly
     （authority registry + decision store + candidate registry + binding store +
       qualification store + evidence identities + research run store +
       strategy definition registry + candidate lifecycle store + strategy decision store）
FACT C08 = canonical execution ingress：
     application/execution_handler.py::ExecutionIntentHandler（c08_execution_classification
     标记为 canonical_ingress）→ application/production_execution_authority.py
     （live/testnet 下 propose 与 confirm 都强制 revalidate；pending approval 身份不可变）
     → layer5_execution.pipeline（Frozen）
FACT C07 强制范围 = mode ∈ {live, testnet}（factory._publish_trade_intent）；
     paper 模式不经过 C07
FACT 无第二 execution chain：c08_execution_classification 显式列出其余 seam 类别
     （legacy_noncanonical / isolated_* / paper_only / simulation_only / measurement_scope /
       offline_only / emergency_protection / operational_drill）；
     Frozen Zone = ZERO-DIFF（本轮实测）
OUTPUT（§15 要求）：C07 / C07-R / C08 = PASS（不存在第二链、legacy fallback、
     implicit authority、synthetic decision、direct Binance bypass）
     唯一保留项：trade_service 被分类为 legacy_noncanonical，却是
     `sf trade --strategy-decision-id` 的实际调用者（见 §19 与 E-6）
```

---

## 11. Production Execution Authorization（第五层）

```text
FACT 现状：production strategy 侧**不存在** execution authorization artifact。
     repository-wide 检索 authorization / maximum_notional / capital limit / risk limit /
     attempt_cap / flatten procedure / rollback procedure 的命中全部落在 measurement 平面：
       contracts/bootstrap_measurement.py（maximum_notional / maximum_capital / attempt_cap）
       application/futures_declaration_measurement.py（window / symbol_allowlist / direction /
         concurrency / attempt_cap / valid_sample_target / BBO policy / supersedes）
       scripts/bm_edge_futures_declaration_{write,execute}.py（operator 驱动面）
FACT 计划/治理文档承载的等价概念：constitution §F TYPE H「Trading authorization」需要
     explicit Human Gate；roadmap PHASE F 明确 “explicit trading authorization” 与
     “Human authorization recorded”；但**没有对应 contract 或 artifact**
ENGINEERING BLOCKER E-7：production execution authorization 无 contract / 无 producer /
     无 store / 无 consumer ⇒ §16 的候选字段（authorization_id · strategy_authority_id ·
     strategy_decision_scope · symbol · side · order_type · notional · maximum_capital ·
     risk_limit · maximum_loss · execution_window · attempt_cap · HITL requirement ·
     stop/protection · flatten procedure · rollback procedure · account scope · venue scope ·
     approved_by · approved_at · expires_at）目前**没有任何 canonical 落点**
⇒ 这些字段仅是 HUMAN DECISION 候选，本报告不写入任何 contract（§16 明确要求）
```

### Measurement Authorization 与 Production Authorization 必须分离（§17）

```text
FACT 结构分离（代码证据）：
  · measurement 侧：application/bootstrap_measurement.py 只 import
    bootstrap_measurement_store / contracts.bootstrap_measurement，
    完全不 import production_strategy_registry / production_strategy_authority
  · production 侧：production_strategy_registry 只接受 CERTIFIED + candidate + definition，
    不含任何 measurement authorization 字段，也不读取 measurement store
  · REAL_TRADING_ELIGIBLE 明示 "NOT_TOUCHED_BY_FUTURES_MEASUREMENT"
    （application/futures_measurement_evidence.py · futures_preflight.py · cli/futures_measurement.py）
  · C08 分类把 bootstrap_measurement 标为 measurement_scope（非 canonical_ingress）
FACT 历史授权：HG-1-SOLUSDT-1 为 measurement declaration 授权，其 attempt_cap = 1 已耗尽
     （消费不可逆；Attempt #1 = ABORTED/CONSUMED，EconomicSample = NOT PRODUCED）
⇒ measurement authorization → production authority 的 shortcut 路径 = 不存在（0）
⇒ R8 approval → production approval = 不存在（0）
⇒ EconomicSample(measurement) → production certification = 不存在（0）
```

---

## 12. REAL_TRADING_ELIGIBLE

```text
FACT 当前值 = FALSE；实现方式：application/readiness/small_live_readiness.py
     current_readiness_verdict() → evaluate_small_live_readiness(SmallLiveReadinessState())
     33 项 capability 全部默认 False ⇒ eligible 恒为 False
FACT 无 producer / setter / registry / CLI / env 可提供真实 readiness state
     ⇒ 它不是「治理上关闭的开关」，而是结构性 FALSE（UNKNOWN 的是它「应当」是什么）
FACT 强制点：application/cross_state_invariant.py::snapshot_from_app
     → readiness_ready = current_readiness_verdict().eligible
     → 不变量 I4「LIVE ⇒ readiness ready」⇒ live intent 发布被 I6 fail-closed 拒绝
FACT 平面分离（PASS）：Certification ≠ REAL_TRADING_ELIGIBLE；
     Production Strategy Authority ≠ REAL_TRADING_ELIGIBLE；
     Measurement authorization ≠ REAL_TRADING_ELIGIBLE
FACT governance_state 检查关联：src/sigforge/governance/checks/governance_state.py
     对「real_trading_eligible = true 但无 certified candidate」直接报 finding
⇒ 开启 live 需要：新代码（readiness state producer + 33 项证据的可验证绑定）
   + 明确治理决定（谁、依据什么、是否需要 expiry、是否可自动恢复 FALSE）
   —— 本阶段只做决策定义，不实现（§19 明确）
DECISION（留给人类，见 §23 HG-F / §24 P12）：REAL_TRADING_ELIGIBLE 应当被定义为
     Governance state / Derived capability / Explicit approval / Runtime readiness /
     Composite predicate 中的哪一种（或多者组合）？
```

---

## 13. Execution Truth（第六层）

```text
FACT 写入路径（Frozen）：pipeline._record_fill → OMS.record_fill → repository.record_fill
FACT 反合成保护：result.fill_price is None ⇒ **直接 return，不落盘**
     （拒绝 synthetic / quote fill；由 fill-recovery 后续对账真实 venue 执行）
FACT execution_fills 列（实测 schema）：
     fill_id(PK) · symbol · side · amount · price · fee_usdt · intent_type · trace_id ·
     realized_pnl · filled_at（本地持久化时刻）· venue_trade_id · venue_filled_at ·
     fee_source · arrival_bbo_observation_id · arrival_bbo_received_at · arrival_slippage_bps
FACT oms_orders 列：order_id(PK) · symbol · status · client_order_id · updated_at ·
     internal_order_id · exchange_order_id
FACT truth 平面：layer5_execution/truth/{reconciliation, verified, startup, position_sync,
     sync_universe, skip_policy}.py（OMS truth 与 venue truth 的对账与 flatness）
```

### 能否确定性回答「这笔真实成交是谁产生的」（§20/§21）

```text
FACT execution_fills **没有** intent_id / strategy_decision_id / authority_id / candidate_id 列
FACT 但 trace_id 存在，且 InProcessEventBus.publish 会把每个事件写入
     SQLiteEventStore（event_id PK，INSERT OR IGNORE ⇒ 幂等 append-only），
     TRADE_INTENT 事件 payload = intent.model_dump(mode="json")（含 decision_provenance）
⇒ 可达的反推链（确定性，无 heuristic）：
     fill.trace_id → event_store(correlation_id / trace_id) → TRADE_INTENT.payload.decision_provenance
     → strategy_decisions.jsonl(strategy_decision_id) → strategy_registry.json(authority_id)
     → candidates.jsonl(candidate_id) → bindings.jsonl → qualification → evidence identity
     → research_runs / sequences
DEPENDENCY（§21 要求记录）：
  · 该反推**依赖 event store**（因为 fill 行本身不带 strategy 外键）
  · 也依赖 execution pipeline 侧是否把 TRADE_INTENT 事件写入 event store
    （bus 挂 store 时总是写；publish 即 append）
FACT event store 属性：SQLite（<data_dir>/sigforge_events.db）· event_id 主键 ·
     INSERT OR IGNORE（append-only 语义）· by_trace(trace_id) 可 replay
UNKNOWN / 无治理定义：备份策略 · 保留期 · schema migration 治理 · 损坏恢复流程 ·
     「event store 是否为 canonical 审计源」的正式声明
     证据：docs/governance/2026-09-20-notification-human-gate-decision.md F-11 记录过
     “event backbone 存在但运行态 0 行”；docs/architecture/
     2026-07-15-sigforge-principal-quant-architecture-review.md:367 明确指出 live 运行需要
     明确事务边界 / 锁竞争 / 备份策略 / schema migration
⇒ 该项 = HUMAN GATE + EVIDENCE BLOCKER（见 §18/§19 E-14 与 §21 E-B2）
```

---

## 14. EconomicSample（第七层）

```text
FACT contract：src/sigforge/contracts/economic_sample.py
     identity（economic_sample_id = fingerprint(canonical_payload)）绑定：
       lifecycle_identity（grouping rule + symbol + side + entry/exit components）·
       research_unit_ref · lock_sha256 · dataset_identity_fingerprint ·
       hypothesis_identity_fingerprint · economic_unit_version
     state ∈ {COMPLETE, INVALID, EXCLUDE, FAIL, BLOCK} 与 reason_code **不入身份**
     economy 字段：entry_notional · gross_pnl · fee · slippage · funding · net_pnl · net_bps
     provenance ∈ {REAL_EXCHANGE_FILL, PAPER_SIMULATION, HISTORICAL_OOS_RECONSTRUCTED}
FACT producer：application/economic_lifecycle.py::build_sample_from_fills
     （VWAP 双腿聚合；fee 求和；funding / slippage 缺失 ⇒ FAIL；未平仓 ⇒ EXCLUDE；
       部分平仓 ⇒ EXCLUDE；非法 ⇒ INVALID；net_bps 以 1e-6 ROUND_HALF_EVEN 量化）
FACT 消费层：application/lifecycle_consumption.py::consume_lifecycle
     （成本权威化 + account scope + certification track；HEDGE 账户与 fee unit 必须可证明，
       否则 sample 不进入 certification track）
FACT 权威门（禁止 paper / synthetic 伪装）：application/economic_producer_gate.py
     AUTHORITATIVE_SAMPLE_PROVENANCE = "REAL_EXCHANGE_FILL"；
     COMPLETE 且 provenance != REAL_EXCHANGE_FILL ⇒ REASON_PROVENANCE_NOT_AUTHORITATIVE；
     混合 provenance ⇒ MIXED_SAMPLE_PROVENANCE
FACT 可达性：consume_lifecycle / evaluate_measurement_sample 的 src 调用者 =
     application/bootstrap_evidence.py 与 futures measurement 运行时（measurement 平面）
     + scripts/（bm_edge_futures_*）
ENGINEERING BLOCKER E-9：不存在 production（strategy-driven）fills → EconomicSample 的驱动面；
     production 成交目前不会被物化为 EconomicSample
ENGINEERING BLOCKER E-10：EconomicSample identity **不含** strategy provenance
     （无 candidate / authority / strategy decision 字段）
     ⇒ 无法回答「这个 EconomicSample 属于哪个 Production Strategy / StrategyDecision / Authority」
     （§23 的核心要求）
FACT 不得从 paper / synthetic shortcut 产生 production sample：paper fill ≠ native live fill
     （EconomicSample.provenance 区分 PAPER_SIMULATION 与 REAL_EXCHANGE_FILL，
      且 economic_producer_gate 拒绝非 REAL_EXCHANGE_FILL 的 COMPLETE 样本）；
     pipeline 在 fill_price 缺失时不落盘 ⇒ quote → fill 不成立；
     backtest / HISTORICAL_OOS_RECONSTRUCTED 亦被同一门拒绝进入 measured 证据
     ⇒ 该三项 shortcut = 0（PASS）
```

---

## 15. Evaluation（第八层）

```text
FACT 现有 Evaluation 载体：layer7_evolution/ledger.py::EvaluationLedger（SQLite，
     by_kind(kind) 读取；kind 包括 live_alpha / paper_alpha / ft_shadow_alpha /
     alpha_validation / execution_gap / ops_gate_block / data_gate_block /
     provenance_block / canonical_provenance_block / strategy_outcome …）
FACT strategy 侧行（本轮前一轮接通）：application/post_trade_closure.py
     写 DecisionLedger.RECONCILIATION + EvaluationLedger.kind="strategy_outcome"
     （payload: trace_id / intent_id / candidate_id / strategy_id / order_id /
       exchange_order_id / fill_id / reconciliation_status / experiment_id /
       realized_pnl=None / evaluation_timestamp；已做 (trace, order) 幂等）
ENGINEERING BLOCKER E-11：repository-wide 检索显示 strategy_outcome 在 src 内**无消费者**
     （唯一读取者 = application/first_strategy_round_trip.py 的 M5 校验器，
       而该校验器自身无 runtime 调用者）
⇒ EconomicSample → Evaluation 目前**不存在 canonical consumer**；
  规格上要求的 Evaluation identity / provenance / aggregation / lifecycle 均未定义
  （UNKNOWN → 需人类定义，见 §23 HG-G3 / Decision 11）
FACT（避免混淆）：Evolution 的输入 kind 是 live_alpha / paper_alpha 等；
     live_alpha 的唯一生产者是 layer5_execution/bridge/fill_ingest.py，
     而 bridge fills 只由 freqtrade worker 与 pipeline._mirror_paper_fill_to_bridge 写入，
     后者在 execution_backend != "paper" 时立即 return
     ⇒ native live 成交不产生 live_alpha 行（E-9 的另一面）
```

---

## 16. Evolution（第九层）

```text
FACT 反馈回路现状：
  · EvolutionService（layer7_evolution/service.py）订阅 EventType.OUTCOME，
    用 TradeEvaluator 评估 → 记忆/反思 → （flag 打开时）EvolutionPlanner.propose
  · planner 明确 del optimizer_auto_apply（注释：must never map to Activate）⇒ 只产出 Proposal
  · 学习/触发面：alpha/learning_driver.py · alpha/learning_triggers.py ·
    alpha_feedback_loop.py · bandit/* · online_adaptation.py，读取 live_alpha / paper_alpha 等 kind
  · evolution_production_activate flag 已在 layer4_decision/runtime/flags.py 定义，
    **无任何消费者** ⇒ Evolution 无法自动激活生产
FACT 唯一自动配置写入面：layer7_evolution/optimizer.py::propose_update(dry_run=False)
     会写 config/sigforge_regime_weights.yaml（+ 时间戳 .bak）；
     但出厂 config 全部 optimizer_dry_run: true（config/sigforge.yaml:185；
     small_live / soak_demo 同），且 EvolutionService 传入 evaluations[-5:] 而
     config optimizer_min_trades: 50 ⇒ 出厂配置下该路径不可达
FACT 因此「Evaluation → optimizer → 自动修改生产策略」= 0（不存在）
ENGINEERING/GOVERNANCE BLOCKER E-13：Evolution → Proposal → Human Review →
     versioned StrategyDefinition → Certification → Authority 这条**闭环**目前只有
     Proposal 端存在；新版本 StrategyDefinition 的登记（admin strategy-definition-register）
     与再认证路径存在，但没有把「Proposal → 人类评审 → 新版本」串起来的 canonical 流程
     （§26 要求：Evolution 不能直接 Activate；当前确实不 Activate，但正向闭环未定义）
⇒ 判定：Evolution 生产反馈 = NOT IMPLEMENTED（正向闭环），
        「不得自动 Activate」= PASS
```

---

## 17. P5 Continuity

```text
FACT state file：docs/audits/2026-08-28-p5-continuity/p5_continuity_state.json
     status = P5_FAIL_CLOSED · day0_utc = 2026-08-28 ·
     anchor = 2026-08-28T14:43:25.630246+00:00 ·
     completion_target = 2026-09-04T14:43:25.630246+00:00 ·
     chain_days = 2026-08-28 … 2026-09-03（7 天）·
     qualifying_days = 2026-08-28 / 08-29 / 08-30（3/7）·
     missing_days = 2026-08-31 / 2026-09-01 / 2026-09-02 / 2026-09-03 ·
     closed_at_utc = 2026-09-12T03:30:00+00:00 ·
     closure_record = docs/audits/2026-09-12-p5-continuity-closure/report.md
FACT rules：one_formal_check_per_utc_day · no_backfill · no_auto_restart_on_failure ·
     fail_closed_on_any_day_failure · heartbeat_alone_is_not_p5_evidence ·
     verifier_required_before_p5_pass · round_trip_not_authorized · real_trading_not_authorized
FACT note：a new chain requires a fresh human-approved day-0
FACT 代码引用范围：仅 src/sigforge/governance/checks/governance_state.py 读取
     （config/governance.yaml:60 p5_state_path）；
     src/sigforge/application 与 src/sigforge/contracts 中 P5 / continuity = 0 命中
FACT 当前 governance_state = PENDING（两条 pending：
     「p5 chain FAIL_CLOSED (missing days …); a new human-approved day-0 chain is required」·
     「post-p5 readiness audit FAIL_CLOSED (p5 chain has no continuity)」）
FACT 是否允许新 day-0 / 是否允许 WAIVE：治理上无既成答案；roadmap PHASE G 把
     「Production Qualification」列为独立 Human Gate，但未把 P5 明文绑成其前置条件
⇒ P5 = 独立 governance continuity gate；是否阻断 production authority /
   certification / REAL_TRADING_ELIGIBLE 必须由人类裁定（Decision 14）
禁止：backfill · 伪造 heartbeat · 修改历史 continuity（本轮未做）
```

---

## 18. R8 State

```text
FACT Attempt #1–#7 = COMPLETE · Attempt #8 = NOT EXECUTED（本轮未执行、未 reserve、未 submit）
FACT consumed(R8) = 7 / 55 · unit-wide 12 / 60 · valid EconomicSample = 8 / 50
FACT snapshot-8 MeasurementQualificationResult
     = 582eea6febbaea71f221ef81bc122b46ac7e08c68b23c5c9d2c6b497bc78f34f
     provenance_binding PASS · measurement_completeness PASS ·
     sample_sufficiency FAIL（8/50）· economic_edge_threshold FAIL（aggregate_net_bps −10.623172）·
     qualification_status = NOT_QUALIFIED
FACT 阈值与口径：HG-MQ-THRESHOLD-2026-09-26（50 / 0 bps，CHG-058）·
     HG-MQ-AGGREGATE-2026-09-26（Σnet_pnl/Σentry_notional×10000，CHG-059）·
     HG-R8-CANONICAL-MEASUREMENT-001（1e-6 ROUND_HALF_EVEN，CHG-061）
FACT 历史（未改动）：HG-1-SOLUSDT-1 授权已耗尽（attempt_cap 1 / consumed 1，不可重放）；
     Attempt #1 = ABORTED / CONSUMED · POSITION = FLAT · EconomicSample = NOT PRODUCED
FACT 平面分离：R8 #8 ≠ Candidate approval ≠ Certification ≠ Production Authority ≠
     Real Mainnet authorization
本轮：R8 #8 = NOT EXECUTED（保持）；是否继续 = Human Gate（Decision 15）
```

---

## 19. Anti-Shortcut Audit（Gate A–G）

```text
Gate A — Research → Candidate：PASS
  evidence：form_candidate 只接受已持久化的 claim-plane QUALIFIED + exact-one evidence 绑定；
            MeasurementQualificationResult 非其子类，被类型边界拒绝；
            NOT_QUALIFIED ⇒ CandidateFormationError（tests 覆盖）
Gate B — Candidate → Certification：PASS（语义）＋ ENGINEERING BLOCKER
  evidence：密封 package + candidate exact-one + fingerprint / provenance 精确校验；
            certification 从 ledger 的 alpha_validation 行解析 evidence_type
            （注释明示 never producer self-attestation）；
            BLOCKER：canonical 密封包生产者无 runtime 入口（E-2）
Gate C — Certification → Authority：PASS（语义）＋ ENGINEERING BLOCKER
  evidence：grant 要求 CERTIFIED + 全字段匹配 + 篡改检测 + 有效期窗口；
            registry 当前空；无自动 ACTIVE；
            BLOCKER：无 operator 入口（E-3）；record 缺 scope / granted_at（E-4）
Gate D — Authority → StrategyDecision：PASS（语义）＋ ENGINEERING BLOCKER
  evidence：AUTHORITY_NOT_ACTIVE 即拒；content 已带 provenance 即拒；
            read-after-write 经 C06 复核；
            BLOCKER：producer 仅测试可达（E-5）；无创建命令（E-6）
Gate E — StrategyDecision → TradeIntent → C07 → C08：PASS
  evidence：C06 adapter 逐字段复核 → C07 canonical gate（source + provenance + 反向解析）
            → C08 canonical_ingress → production execution authority（live/testnet revalidate）；
            无第二 execution chain（Frozen Zone ZERO-DIFF；c08 分类显式）
Gate F — C08 → Execution Truth → EconomicSample：FAIL
  evidence：Execution Truth 侧 PASS（fill 落盘带 HG12 provenance、fill_price 缺失即不落盘、
            truth/* 对账）；但 production fills → EconomicSample 无驱动面（E-9），
            且 sample identity 无 strategy provenance（E-10）
Gate G — EconomicSample → Evaluation → Evolution：FAIL
  evidence：strategy_outcome 无消费者（E-11）；native live 不产生 live_alpha（E-9）；
            Evaluation 的 canonical input / identity / provenance / aggregation / lifecycle 未定义；
            Evolution 正向闭环（Proposal → Human → 新版本 → Certification → Authority）未实现（E-13）；
            「不得自动 Activate」子项 = PASS
```

### Shortcut Checklist（§33，逐项计数）

```text
legacy identity guessing = 0（PASS；无 filename / timestamp / symbol 身份生成）
heuristic provenance = 0（PASS；provenance 全部为内容指纹 + 逐字段匹配）
implicit authority = 0（PASS；未 ACTIVE 即拒；StrategyDecision ≠ Authority）
synthetic evidence = 0（PASS；无 synthetic authority、无伪造证据路径）
synthetic fill = 0（PASS；fill_price 缺失时不落盘）
paper→live masquerade = 0（PASS；EconomicSample.provenance 区分 PAPER_SIMULATION 与
    REAL_EXCHANGE_FILL，且 economic_producer_gate 拒绝非 REAL_EXCHANGE_FILL 的 COMPLETE 样本）
measurement→production shortcut = 0（PASS；授权平面结构隔离，见 §11）
certification→live shortcut = 0（PASS；CertificationDecision 无 real_trading_eligible 字段）
authority→execution shortcut = 0（PASS；Authority 不产生 intent；
    live 仍被 readiness 不变量 I4 阻断）
second execution chain = 0（PASS；Frozen Zone ZERO-DIFF + c08 分类显式）
manual JSON as canonical production artifact = NOT PROVABLE（UNKNOWN）
  证据：canonical store（candidate_registry / strategy_decision_store / decision_store /
        qualification store 等）只做内容寻址完整性 + 篡改检测
        （如 candidate_id == fingerprint(payload)、decision_id / decision_fingerprint 重算比对），
        没有任何 producer attestation / 签名 / 审批身份；
        repository-wide 检索 attestation / produced_by = 0 命中
        （仅 cost_semantics 的说明性 producer_ref 字符串，非运行时认证）
  ⇒ 「内容自洽的手写 artifact」与「producer 产生的 artifact」在代码层不可区分
  ⇒ 该项记为 UNKNOWN，并作为 EVIDENCE / GOVERNANCE BLOCKER 交由人类裁定（见 E-B3）
```

---

## 20. Engineering Blockers（TYPE 2）

```text
E-1  Candidate formation 无 operator 入口
     file: src/sigforge/application/candidate_formation.py::form_candidate
     caller graph: 唯一 src caller = application/foundation_assembly.py::assemble_foundation
                   （其调用者仅 tests/）
     why blocking: 无法由 operator 从真实 QualificationResult 合法形成 Candidate
     required engineering correction: 受制裁的 operator 入口 + 调用者身份语义
     required human decision: 谁 / 在何种授权下可形成 Candidate（HG-A / Decision 1）

E-2  密封 EvidencePackage 无 runtime 生产者入口
     file: application/evidence_binding.py::produce_bound_evidence_package ·
           application/research_result_evidence.py::build_evidence_package_from_research_result
     caller graph: 仅 tests/
     why blocking: certification-decide 的输入只能由人手写 JSON 提供
     required engineering correction: ResearchResult / ResearchEvidence → 密封 package 的入口
     required human decision: 该入口的所有者与授权（HG-B / Decision 2）

E-3  Production Strategy Authority 无 operator 入口
     file: application/production_strategy_authority.py::ProductionStrategyAuthority.grant
     caller graph: 仅 application/foundation_assembly.py（tests-only）
     why blocking: 无法以可审计方式授予 ACTIVE Authority
     required engineering correction: grant 命令 + granted_by / granted_at / scope 记录
     required human decision: 谁可授予 + scope 语义（HG-C / Decision 3、4）

E-4  Authority record 缺 scope（decision / symbol / capital / risk / execution / attempt）
     与 granted_at
     file: application/production_strategy_registry.py::ProductionStrategyRecord
     why blocking: §26「任何字段缺失 ⇒ Authority = NOT READY」
     required engineering correction: 依人类定义的 scope 语义扩展 contract
     required human decision: scope 的值域与必填性（HG-C / Decision 4）

E-5  canonical StrategyDecision producer 仅测试可达
     file: application/production_strategy_decision.py::produce_canonical_strategy_decision
     caller graph: 仅 tests/test_production_strategy_decision.py
     why blocking: 生产链无法产生其唯一消费的 artifact
     required engineering correction: operator 入口 + 与 HG-D 定位一致
     required human decision: StrategyDecision 的定义与产生主体（HG-D / Decision 5）

E-6  `sf trade --strategy-decision-id` 的 id 无受制裁产生路径
     file: src/sigforge/cli/trade.py:379（消费）· 全仓库（无生产命令）
     why blocking: 生产主线第一步不可由 operator 完成（与 E-5 同源）
     required engineering correction: 与 E-5 合并
     required human decision: 同上（Decision 5）

E-7  Production Execution Authorization 不存在
     file: 无（measurement 侧为 contracts/bootstrap_measurement.py、
           application/futures_declaration_measurement.py）
     why blocking: §16 要求的字段集当前没有 canonical 落点
     required engineering correction: 建立 artifact（contract + producer + store + consumer）
     required human decision: 是否必须独立于 Authority + 字段集（HG-F / Decision 7）

E-8  REAL_TRADING_ELIGIBLE 结构性 FALSE（无 readiness producer）
     file: application/readiness/small_live_readiness.py::current_readiness_verdict ·
           application/cross_state_invariant.py（I4 / I6）
     why blocking: 治理无法开启 live；该能力本身不存在
     required engineering correction: readiness state producer + 33 项证据绑定
     required human decision: REAL_TRADING_ELIGIBLE 的语义与产生方式（§12 / Decision 8）

E-9  strategy-driven live 的 Execution Truth → EconomicSample / Evaluation 未接入
     file: layer5_execution/pipeline.py::_mirror_paper_fill_to_bridge（仅 backend == "paper"）·
           layer5_execution/bridge/fill_ingest.py ·
           application/futures_measurement_runtime.py（measurement 侧）
     why blocking: production 成交既不产生 EconomicSample，也不进入 Evaluation 的 live 行
     required engineering correction: 定义并实现 production economic closure 入口
     required human decision: 由谁负责生产 EconomicSample（HG-G2 / Decision 10）

E-10 EconomicSample identity 不含 strategy provenance
     file: src/sigforge/contracts/economic_sample.py::canonical_payload
     why blocking: 无法回答 sample 属于哪个 strategy / decision / authority
     required engineering correction: 依 HG-G1 选择扩展身份或另建绑定契约
     required human decision: pathway A / B / C（HG-G1 / Decision 9）

E-11 Evaluation 侧无 canonical consumer 消费 strategy 结果
     file: application/post_trade_closure.py（producer）· 全仓库（reader = 仅 M5 校验器）
     why blocking: Evaluation 的 canonical input / identity / provenance / aggregation /
                  lifecycle 全部未定义
     required engineering correction: 定义并实现 canonical Evaluation consumer
     required human decision: EconomicSample → Evaluation 的责任方（HG-G3 / Decision 11）

E-12 Certification 工件根未被代码固定
     file: cli/admin.py:105-110（--out 无默认）· application/decision_store.py::default
           （Path.cwd() 递归）· application/production_provenance_assembly.py
           （data/canonical/certification_decisions）· application/trade_service.py
           （app.certification_decision_store 从未被赋值）
     why blocking: 认证工件可能落在读取根外 ⇒ fail-closed 失配（非 bypass）
     required engineering correction: 固定唯一 canonical 根 + wire 层注入 store
     required human decision: canonical 工件根（并入 Decision 2）

E-13 Evolution 正向闭环未实现
     file: layer7_evolution/planner.py（Proposal）· cli/admin_alpha_commands.py
           （strategy-definition-register）· 无 Proposal → Human → 新版本的流程
     why blocking: §26/§27 要求的「Evaluation → Proposal → Human Gate → 新版本 →
                   Certification → Authority」缺少中段
     required engineering correction: 依人类定义的流程实现（若要求）
     required human decision: Proposal 是否必须经新 Certification + Authority（Decision 13）

E-14 反向追溯依赖 event store，且其治理属性未定义
     file: src/sigforge/persistence/event_store.py（SQLite / INSERT OR IGNORE / by_trace）·
           src/sigforge/core/event_bus/inprocess.py::publish（publish 即 append）
     why blocking: fill 行不含 strategy 外键；反向追溯完全依赖 event store 的持久性与完整性，
                  而备份 / 保留 / migration / 恢复均无治理定义
     required engineering correction: 明确 canonical 审计源与恢复策略（若人类要求强化）
     required human decision: event store 是否为 canonical 审计源（Decision 6 / 10）
```

---

## 21. Governance Blockers（TYPE 1 · HUMAN GATE）

```text
GB-1  MeasurementResult 成为 Candidate admission evidence 的条件未定义（HG-A / Decision 1）
GB-2  Certification 是技术判定还是人类治理批准未定义；是否需独立 approval artifact
      （approver_identity / approved_at / candidate_id / evidence_fingerprint / decision_id /
        scope）未定义（HG-B / Decision 2）
GB-3  谁可授予 Production Strategy Authority 未定义（HG-C / Decision 3）
GB-4  Authority 的 scope 语义未定义（strategy / symbol / direction / capital / risk /
      execution / time / attempt scope）（HG-C / Decision 4）
GB-5  StrategyDecision 的定义与产生主体未定义（HG-D / Decision 5）
GB-6  是否认定 C07/C08 为唯一生产入口（含 trade_service 的 legacy 归类）未定义（Decision 6）
GB-7  Production Execution Authorization 是否必须独立于 Authority、字段集为何，未定义
      （HG-F / Decision 7）
GB-8  REAL_TRADING_ELIGIBLE 的语义与合法产生方式未定义（§12 / Decision 8）
GB-9  EconomicSample 如何携带 strategy provenance（pathway A / B / C）未定义（Decision 9）
GB-10 EconomicSample → Evaluation 的 canonical consumer 未定义（HG-G3 / Decision 11）
GB-11 Evaluation → Evolution 的反馈语义、Proposal 是否需要新 Certification + Authority
      未定义（HG-G4 / Decision 12、13）
GB-12 P5 continuity 的处置（新 day-0 / WAIVE / REJECT）未定义（HG-H / Decision 14）
GB-13 R8 #8 是否续跑未定义（Decision 15）
GB-14 最终允许 REAL Mainnet 的条件集合未定义（Decision 16）
（以上均不得由 agent 代答；本轮未做任何 waiver / approval）
```

---

## 22. Evidence Blockers（TYPE 3）

```text
E-B1  无任何真实 strategy-driven 生产执行证据
      ⇒ 无法证明 Candidate → … → Execution Truth → EconomicSample 的真实运行路径
      需要的证据：一次被完整治理授权的 strategy-driven 真实 round trip
                （其前提是 Decision 7 / 8 / 16 先成立）

E-B2  event store 的 canonicality / durability / backup / retention / recovery 无治理定义
      当前事实：SQLite 文件（<data_dir>/sigforge_events.db）· event_id 主键 ·
                INSERT OR IGNORE（append-only 语义）· by_trace 可 replay；
                无备份策略文档 · 无保留期 · 无 schema migration 治理 · 无损坏恢复流程
      需要的证据：明确的 canonical 审计源声明 + 备份 / 恢复演练记录
      旁证：docs/governance/2026-09-20-notification-human-gate-decision.md F-11 曾记录
            event backbone 存在但运行态 0 行；
            docs/architecture/2026-07-15-sigforge-principal-quant-architecture-review.md:367
            明确指出 live 运行需要明确事务边界 / 锁竞争 / 备份策略 / schema migration

E-B3  无法证明 canonical artifact 由 producer 产生而非手写
      当前事实：仅内容寻址完整性 + 篡改检测；无 attestation / 签名 / 审批身份
      需要的证据：producer attestation（或等价的流程性证据 + 人类审批记录）

E-B4  Frozen Zone（Policy / Risk / HITL / OMS）逐段行为本轮未重跑
      当前事实：ZERO-DIFF + 既有测试与历史记录；本轮未做运行态验证
      需要的证据：在获得授权的前提下逐段运行态验证（不属本阶段）

E-B5  BBO freshness / funding attribution 的**生产**证据不存在
      当前事实：measurement 侧有 1000 ms / local_receive_time 契约与 arrival-BBO 存储；
                production 侧无等价证据链（因 E-9）
      需要的证据：production 路径的 BBO / funding 归因证据（依赖 Decision 7 / 10）
```

---

## 23. Human Decision Matrix（最高层）

| Gate | 核心问题 | 当前事实 | Engineering Blocker | Human Decision |
|---|---|---|---|---|
| HG-A | Measurement 是否可以成为 Candidate evidence？ | MeasurementQualificationResult 与 QualificationResult 是两种 contract；form_candidate 只接受 claim-plane QUALIFIED；R8 8/50 · −10.623172 bps · NOT_QUALIFIED；决策包已备（Q1–Q6 / PATH α·β·γ） | E-1（Candidate formation 无 operator 入口） | PENDING |
| HG-B | Certification 是技术结论还是治理批准？ | CertificationDecision 为确定性可复算结论（无 approver / 无 scope / 无 real_trading_eligible）；operator 入口仅 `admin certification-decide` | E-2（密封包无 runtime 生产者）· E-12（工件根不唯一） | PENDING |
| HG-C | 什么构成 Production Strategy Authority？ | registry 为空；grant 要求 CERTIFIED + 全字段匹配；record 无 scope / granted_at；grant 无 operator 入口 | E-3 · E-4 | PENDING |
| HG-D | StrategyDecision 到底是什么？谁产生？ | producer 存在但仅测试可达；`sf trade` 需要其 id 却无创建命令；contract 要求 expiry / action ∈ {开多,开空} | E-5 · E-6 | PENDING |
| HG-E | StrategyDecision → TradeIntent 是否批准为唯一生产入口？ | C06 adapter + C07 gate + C07-R + C08 ingress 齐备（116 passed）；C07 仅在 live/testnet 强制；trade_service 归类为 legacy_noncanonical | 无（语义 PASS）；E-6 影响可达性 | PENDING |
| HG-F | 什么构成真实生产执行授权？ | production 侧无 authorization artifact；字段集仅存在于指令候选；measurement 侧有独立 contract | E-7 | PENDING |
| HG-G1 | EconomicSample 如何携带 strategy provenance？ | sample identity 仅含 lifecycle + research unit / lock / dataset / hypothesis / economic unit | E-10 | PENDING |
| HG-G2 | Execution Truth → EconomicSample 谁负责生产？ | measurement 侧有 consume_lifecycle 生产链；production 侧无驱动面 | E-9 | PENDING |
| HG-G3 | EconomicSample → Evaluation 谁消费？ | strategy_outcome 行有 producer 无 consumer；Evaluation identity / provenance / aggregation / lifecycle 未定义 | E-11 | PENDING |
| HG-G4 | Evaluation → Evolution 的生产闭环是什么？ | Evolution 只产出 Proposal（永不 Activate）；Proposal → Human → 新版本流程缺失 | E-13 | PENDING |
| HG-H | P5 是否重新开启？ | P5_FAIL_CLOSED；missing 2026-08-31…09-03；3/7 qualifying；closed 2026-09-12；须新的人类批准 day-0 | 无（治理项） | PENDING |
| R8 | 是否允许继续真实 Measurement？ | consumed 7/55 · valid 8/50 · Attempt #8 NOT EXECUTED；阈值/口径已治理物化 | 无（治理项） | PENDING |
| LIVE | 是否允许最终 Real Mainnet？ | REAL_TRADING_ELIGIBLE 结构性 FALSE；I4/I6 硬阻断；无 execution authorization | E-7 · E-8 · E-9 | PENDING |

---

## 24. Production Readiness Contract（P1–P20）

| # | 条件 | 判定 | 证据 / 缺口 |
|---|---|---|---|
| P1 | Research provenance complete | PASS | ResearchRun / dataset identity / validation trace / 内容寻址 id；store 反向查找 |
| P2 | Qualification canonical | PASS（双平面） | claim producer + verifier + store；measurement producer + threshold/aggregate 工件 |
| P3 | Candidate canonical | PASS（语义）+ BLOCKER | candidate_formation + registry + lifecycle；但无 operator 入口（E-1） |
| P4 | EvidencePackage canonical | PASS（语义）+ BLOCKER | 密封 contract + producer 存在；无 runtime 入口（E-2） |
| P5 | Certification governance complete | **HUMAN GATE** | 无批准身份语义；无 real_trading_eligible；工件根不唯一（E-12）；须 Decision 2 |
| P6 | Production Strategy Definition canonical | PASS（含缺口） | CanonicalStrategyDefinition（identity/version/fingerprint/parameters/source hypothesis）；config/production/ 尚无已注册定义 |
| P7 | Authority canonical | FAIL | registry 空；record 缺 scope / granted_at；无 operator 入口（E-3 / E-4） |
| P8 | StrategyDecision canonical | FAIL（可达性） | producer + store 存在；仅测试可达、无创建命令（E-5 / E-6） |
| P9 | TradeIntent canonical | PASS | C06 adapter 产出 intent_source=STRATEGY_DECISION + provenance v2；反向解析器存在 |
| P10 | C07 / C08 canonical ingress | PASS | C07 gate + C07-R assembly + C08 ingress（116 passed；Frozen ZERO-DIFF） |
| P11 | Production Execution Authorization canonical | FAIL | artifact 不存在（E-7）；须 Decision 7 |
| P12 | REAL_TRADING_ELIGIBLE derived and governed | FAIL | 结构性 FALSE；无 producer；须 Decision 8 |
| P13 | Execution Truth canonical | PASS（含依赖） | OMS/Repository fill + truth/* + HG12 provenance；反向追溯依赖 event store（E-14 / E-B2） |
| P14 | EconomicSample canonical | PASS（measurement 侧）+ FAIL（production 侧） | contract + producer + 权威 provenance 门；production 无驱动面（E-9） |
| P15 | Strategy provenance survives into economic layer | FAIL | sample identity 无 strategy provenance（E-10）；须 Decision 9 |
| P16 | Evaluation canonical consumer | FAIL | strategy_outcome 无消费者；Evaluation 契约未定义（E-11）；须 Decision 11 |
| P17 | Evolution canonical feedback | FAIL（正向闭环） | Proposal 侧存在；Proposal → Human → 新版本 → Certification → Authority 缺失（E-13）；须 Decision 12 / 13 |
| P18 | Human approval lifecycle | FAIL | 无 approver identity / approved_at / scope 工件（Certification 与 Authority 均缺） |
| P19 | P5 governance satisfied or explicitly waived | **HUMAN GATE** | P5_FAIL_CLOSED；missing 4 天；须 Decision 14 |
| P20 | No shortcut / no second execution chain | PASS（11 项中 10 项为 0） | 唯一 UNKNOWN：manual JSON as canonical artifact（E-B3）；其余 shortcut 计数均为 0 |

```text
汇总（按每项最终判定严格计数，合计 20）：
  PASS（无保留）= 6：P1 · P2 · P6 · P9 · P10 · P13
  PASS（语义）但可用性受限 = 2：P3 · P4（canonical 语义成立，但无 operator 入口 ⇒ E-1 / E-2）
  FAIL = 9：P7 · P8 · P11 · P12 · P14 · P15 · P16 · P17 · P18
  HUMAN GATE = 2：P5 · P19
  PASS 但含 UNKNOWN 子项 = 1：P20（11 项 shortcut 中 10 项为 0，
      manual-JSON 子项为 NOT PROVABLE ⇒ E-B3）
⇒ Production Readiness Contract 未满足：不允许被认为「可以成为策略驱动实盘系统」
```

---

## 25. End-to-End Trace

| Boundary | Input | Canonical Producer | Canonical Store | Consumer | Identity | Authority | Human Gate | Status |
|---|---|---|---|---|---|---|---|---|
| Research → ResearchResult | ResearchRun + dataset identity + validation trace + measurement | `application/research_result_adapter.py`（+ `hg13_research_run_builder.py`） | `data/.../research/runs` · `ResearchResultStore` | ResearchResultStore 反向查找 · 下游投影 | research_result_id（内容寻址） | 无（研究平面） | — | PASS |
| ResearchResult → ResearchEvidence | ResearchResult + EvidenceIdentityV1 | `application/research_evidence_builder.py` / `research_result_evidence.py` | `ResearchEvidenceStore` | `find_by_result_id` 反向绑定 | research_evidence_id（内容寻址） | 无 | — | PASS |
| ResearchEvidence → Qualification | evidence + claim statistics / measurement data | claim：`qualification_result_producer.py`；measurement：`measurement_qualification_producer.py` + threshold/aggregate 工件 | `QualificationResultStore` · measurement artifacts | form_candidate（claim）· MQ verifier（measurement） | result_id（内容寻址） | 阈值由 Human Decision（CHG-058/059） | HG-A | PASS（双平面分离） |
| Qualification → Candidate | claim-plane QUALIFIED + evidence identity + strategy definition | `candidate_formation.py::form_candidate` | `CandidateRegistry`（candidates.jsonl）· CandidateLifecycleStore | foundation resolver / C07-R | candidate_id = 内容指纹 | 需人类定义 admission（HG-A） | HG-A PENDING | 语义 PASS / 可达性 FAIL（E-1） |
| Candidate → EvidencePackage | Candidate + bound evidence | `evidence_binding.py::produce_bound_evidence_package` | EvidencePackage 文件（sealed，`save/load`） | `evaluate_evidence_package`（certification） | evidence_fingerprint（sealed payload 指纹） | 无 | HG-B | 语义 PASS / 可达性 FAIL（E-2） |
| EvidencePackage → Certification | 密封 package | `research_certification.py::evaluate_evidence_package` | `DecisionStore`（certification_decisions）· 工件根未固定（E-12） | Authority grant · trade_service 认证引用校验 | decision_id + decision_fingerprint | 需人类定义批准语义（HG-B） | HG-B PENDING | 语义 PASS / 治理语义 UNKNOWN |
| Certification → Authority | CERTIFIED decision + candidate + definition | `production_strategy_authority.py::grant` → `production_strategy_registry.py` | `config/production/strategy_registry.json`（当前空） | C07-R / foundation resolver · adapter 校验 | authority_id（内容指纹） | 需人类授予 + scope/窗口 | HG-C PENDING | FAIL（E-3 / E-4） |
| Authority → StrategyDecision | ACTIVE authority + candidate + certification + definition | `production_strategy_decision.py::produce_canonical_strategy_decision` | `StrategyDecisionStore`（data/canonical/strategy_decisions.jsonl） | C06 adapter（adapt 时读取） | strategy_decision_id（内容指纹） | Authority ACTIVE 为前置 | HG-D PENDING | FAIL（E-5 / E-6） |
| StrategyDecision → TradeIntent | strategy_decision_id + symbol | `strategy_engine/strategy_decision_to_intent.py`（C06） | intent 随事件持久化（event store TRADE_INTENT payload） | C07 gate · ExecutionIntentHandler | intent_id（内容寻址）+ DecisionProvenance v2 | Authority 经 provenance 绑定 | HG-D | PASS |
| TradeIntent → C07 | canonical TradeIntent | `production_canonical_gate.py` | 不持久化（准入判定） | C08 ingress | 复用 intent_id + provenance | C07 = admission authority | HG-E | PASS（live/testnet 强制） |
| C07 → C08 | 通过 C07 的 intent | `production_provenance_assembly.py`（C07-R）→ `execution_handler.py` | 不持久化（路由） | ExecutionPipeline | 复用 | production execution authority（revalidate） | HG-E | PASS |
| C08 → Execution | intent + HITL | `layer5_execution/pipeline.py`（Frozen）→ OMS | oms_orders · PendingApproval（repository） | 保护单 / flatten / recovery | order_id / internal_order_id / exchange_order_id | HITL + risk/policy（Frozen） | 每笔 HITL | PASS（无真实订单） |
| Execution → Truth | venue 回报 | `pipeline._record_fill` → `oms.record_fill` → `repository.record_fill` + `truth/*` | `execution_fills`（含 HG12-C provenance）· positions | 对账 / flatness / 审计 | fill_id + trace_id + venue_trade_id | 无（事实记录） | — | PASS |
| Truth → EconomicSample | fills + lifecycle 声明 + 成本权威 | `economic_lifecycle.py` + `lifecycle_consumption.py`（measurement 消费层） | EconomicSample（measurement 工件 / canonical sequence） | measurement 证据 / certification track | economic_sample_id（lifecycle + research binding） | 需真实执行授权（HG-F） | HG-F | **FAIL（E-9 / E-10）** |
| EconomicSample → Evaluation | sample / 成交 | `post_trade_closure.py`（strategy_outcome）· measurement 侧 alpha_validation | `EvaluationLedger`（sigforge_evaluation.db） | **无消费者**（E-11） | 行 id + trace_id | 无 | HG-G3 | **FAIL（E-11）** |
| Evaluation → Evolution | evaluation / OUTCOME 事件 | `layer7_evolution/service.py` + `planner.py`（Proposal）· `alpha/learning_driver.py` 等 | EvolutionRegistry（Proposal）/ 记忆 | Human Review（未实现闭环） | evaluation record / proposal id | Human Gate（不得 Activate） | HG-G4 | **FAIL（E-13；不得自动 Activate = PASS）** |

```text
标注：UNKNOWN = 1（Frozen Zone 内部 Policy/Risk/HITL/OMS 逐段行为本轮未重跑）
      AMBIGUOUS = 1（StrategyDecision 的研究 / 生产定位）
      LEGACY = 1（trade_service 归类 legacy_noncanonical，却是 sf trade 的实际调用者）
      HEURISTIC = 0 · IMPLICIT = 0 · SYNTHETIC = 0
      NOT IMPLEMENTED = 2（production economic closure · Evolution 正向闭环）
      HUMAN DECISION REQUIRED = 全部 HG 行
```

---

## 26. Final State

```text
STATE = BLOCKED

依据（§40 STATE B）：存在 TYPE 2 工程阻断（canonical producer 无 operator/runtime 入口、
  readiness producer 缺失、production economic closure 缺失、Evaluation consumer 缺失、
  Evolution 正向闭环缺失）与 TYPE 3 证据阻断（无真实 strategy-driven 执行证据、
  event store 治理属性未定义、无法证明 artifact 非手写、Frozen 内部未重验证）；
  同时存在 14 项 TYPE 1 治理问题必须由人类定义。

并列：STRATEGY-DRIVEN PRODUCTION = HUMAN DECISION REQUIRED（TYPE 1 部分的表述）
  —— 两句话同时成立：工程/证据阻断使能力不可用；治理语义未定义使决定无法被作出。
  本报告不代答任何一项。

FACT Frozen Zone = ZERO-DIFF · REAL_TRADING_ELIGIBLE = FALSE ·
     Production Strategy Authority = EMPTY（{"records":[]}）· R8 #8 = NOT EXECUTED ·
     PUSH = NOT AUTHORIZED · 历史 artifact 未修改 · 无真实订单 · 无资金动作
```

---

## 27. Required Next Human Decisions

> 以下 16 项必须由人类回答；本报告不预填、不推荐、不判断优劣。

```text
Decision 1  MeasurementResult 在什么条件下可以成为 Candidate admission evidence？
            （当前：不可以；HG-A 决策包 Q1–Q6 / PATH α·β·γ 待选）
Decision 2  Certification 是技术判定还是人类治理批准？
            （若需 approval artifact，须定义 approver_identity / approved_at / candidate_id /
              evidence_fingerprint / decision_id / scope）
Decision 3  谁可以授予 Production Strategy Authority？
Decision 4  Authority 的 scope 到底是什么？（strategy / symbol / direction / capital /
            risk / execution / time / attempt；例：单 symbol 与全 USDT-M 是完全不同的授权）
Decision 5  StrategyDecision 是什么？谁产生？是否需要批准？
            （当前事实：contract 要求 expiry、action ∈ {开多, 开空}、provenance 完整；
              producer 仅测试可达；无创建命令）
Decision 6  是否认定 C07 / C08 是唯一生产入口？（含 trade_service 的 legacy 归类如何处理）
Decision 7  Production Execution Authorization 是否必须独立于 Authority？字段集为何？
Decision 8  REAL_TRADING_ELIGIBLE 如何被合法产生？
            （Governance state / Derived capability / Explicit approval / Runtime readiness /
              Composite predicate；谁可使其为真、依据什么、是否需 expiry、可否自动回退）
Decision 9  EconomicSample 如何确定属于哪个 strategy？（pathway A 扩展身份 /
            B 另建 canonical StrategyOutcome 或 StrategySampleBinding / C 其他）
Decision 10 真实 Execution Truth 谁负责生产 EconomicSample？（production 侧入口平面）
Decision 11 EconomicSample 谁消费？（Evaluation 的 canonical input / identity / provenance /
            aggregation / lifecycle 定义）
Decision 12 Evaluation 如何进入 Evolution？（反馈语义与 canonical 边界）
Decision 13 Evolution Proposal 是否必须经过新的 Certification + Authority？
Decision 14 P5 是否重新开启 day-0？（APPROVE new chain / REJECT / WAIVE / MORE EVIDENCE）
Decision 15 R8 #8 是否批准继续真实 Measurement？（保持 NOT EXECUTED 除非明确 APPROVE）
Decision 16 最终什么条件同时成立，才允许 REAL Mainnet？
            （至少需：P5 + P7 + P8 + P11 + P12 + P13 + P14 + P15 + P16 + P17 + P18 + P19 + P20
              同时成立，且不存在任何 shortcut）
```

```text
本阶段结束动作：STOP。
未修改代码 / 契约 / schema / 配置 / Frozen Zone / 历史 artifact；
未创建 Candidate / Certification / Authority / StrategyDecision / TradeIntent；
未打开 REAL_TRADING_ELIGIBLE；未执行 R8 #8；未生成 fresh preview；未发送任何订单；
未 commit；未 push。
```
