# SigForge — Strategy-Driven Live Trading Human Gate

> **Type:** Human Gate Decision Package（只读审查；**不含任何批准**，不替人决策）
> **Date (UTC):** 2026-09-26 · **HEAD:** `1ea5e22cb5bcd813b79db26f0e76b7d6f82b2a07` · branch `master`
> **Predecessor:** `docs/audits/2026-09-26-final-engineering-convergence.md`（保留，未修改）
> **Language:** 简体中文 · 标记 FACT / VERIFIED / UNKNOWN / BLOCKER / HUMAN GATE
> **本轮写入:** 仅本文件（代码主线冻结；未 commit / 未 push / 未执行 R8 #8 / 无真实订单）

---

## 1. Executive Summary

```text
问题：如果人类明天正式批准一个真实研究 Candidate，SigForge 能否在无隐式 shortcut 的前提下，
      把这个 Candidate 合法地变成有生命周期/权限/版本/provenance 的 Production Strategy，
      并由它产生真实 TradeIntent，经 C07/C08 → Risk/HITL → OMS → Binance，
      最终把真实 Execution Truth 回写成 EconomicSample，再进入 Evaluation/Evolution？

答案：NO（当前状态）

否定发生在三处，性质各不相同：
  (1) ENGINEERING：C02–C05 与 C06 的 canonical producer 已存在并被测试覆盖，
      但没有任何 operator/runtime 入口可以真正驱动：形成 Candidate、密封 EvidencePackage、
      授予 Production Strategy Authority、创建 canonical StrategyDecision。
      sf trade --strategy-decision-id 所要求的那个 id，目前没有任何受制裁的产生路径。
  (2) ENGINEERING：REAL_TRADING_ELIGIBLE 不是「治理上关闭」，而是结构上恒为 FALSE
      （readiness 由全 False 的默认状态计算，无任何 producer 可提供真实状态），
      并通过不变量 I4「LIVE ⇒ readiness ready」硬阻断 live intent 发布。
      改变它需要新代码 + 治理决定，不是单纯的人类批准。
  (3) ENGINEERING：strategy-driven live 的
      Execution Truth → EconomicSample → Evaluation → Evolution 闭环不存在：
      native live 的成交不会进入 Evaluation 侧（bridge 镜像仅 paper），
      EconomicSample 没有任何生产路径的生产者，
      且 closure 写出的 strategy_outcome 行没有任何消费者。

其余边界（HG-A/B/C/D/E 的 canonical 语义与 fail-closed 性质）在契约与定向测试层面成立，
但它们目前是「code exists + 测试可达」，不是「已由 operator 在真实工件上跑通的 runtime path」。

因此本阶段既有 ENGINEERING BLOCKER，也有 HUMAN GOVERNANCE GATE。
不越权修复、不伪造授权、不执行任何真实订单。
```

**终态（见 §23）：`STATE = BLOCKED`**，并同时列出全部真实 Human Gate 与决策矩阵。

---

## 2. Current Engineering Baseline

```text
FACT HEAD = 1ea5e22cb5bcd813b79db26f0e76b7d6f82b2a07 · branch master · origin/master ahead 34 / behind 0
FACT staged = 空 · 8 项既有 untracked（未触碰、未删除、未提交）
FACT 本轮 git 工作区变更：0（唯一写入 = 本报告文件）
FACT Frozen Zone（src/sigforge/layer5_execution · src/sigforge/core/secrets ·
     src/sigforge/core/config/binance_env.py · src/sigforge/application/live_preflight.py ·
     config/small_live · config/soak_demo）= ZERO-DIFF · git diff --check = clean
FACT Production Strategy Authority registry = config/production/strategy_registry.json
     = {"kind":"production_strategy_registry","version":1,"records":[]}
FACT config/production/ 仅含 strategy_registry.json（无 strategy_definitions.jsonl）
FACT REAL_TRADING_ELIGIBLE = FALSE（结构性；见 §14）
FACT R8：Attempt #1–#7 COMPLETE · Attempt #8 = NOT EXECUTED（本轮未 reserve / 未 submit / 无 order 端点调用）
FACT governance check（head=1ea5e22cb5bc）：architecture_boundary / bootstrap_measurement /
     config_invariant / coverage_enforcement / dead_code_report / frozen_zone_integrity /
     futures_measurement / security_boundary / trend_report = PASS；
     governance_state = PENDING（p5 chain FAIL_CLOSED）
FACT 本轮只读定向验证 = 116 passed
     （test_measurement_qualification · test_mainline_seam_failclosed ·
       test_c07_production_canonical_gate · test_c08_bypass_classification ·
       test_candidate_lifecycle · test_certification_decision ·
       test_production_strategy_registry · test_certification_provenance）
FACT FULL SUITE（上一轮实测，本轮未重跑）：7159 passed / 22 failed / 13 skipped / 3 deselected；
     22 项全部 pre-existing / 环境相关（详见 predecessor §6）
```

---

## 3. Strategy-Driven Definition

```text
STRATEGY-DRIVEN PRODUCTION DEFINITION（审查基准，不新增语义）

一笔真实生产交易只有在同时满足下列条件时才算 strategy-driven：
  1. TradeIntent.intent_source 必须是 IntentSource.STRATEGY_DECISION；
  2. TradeIntent 必须携带完整 canonical DecisionProvenance v2：
     strategy_decision_id / strategy_decision_fingerprint / authority_id / candidate_id /
     certification_decision_ref / certification_decision_fingerprint /
     strategy_identity / strategy_version；
  3. 该 StrategyDecision 必须可反向解析到 CanonicalStrategyDefinition +
     ProductionStrategyAuthority(ACTIVE) + Candidate + CertificationDecision +
     QualificationResult + ResearchEvidence/ResearchRun；
  4. 必须经 C07（production_canonical_gate）与 C08（ExecutionIntentHandler）唯一入口；
  5. 必须有独立于 Certification 的真实执行授权 + REAL_TRADING_ELIGIBLE；
  6. 执行后必须能从真实 execution truth 反向形成 EconomicSample 并进入 Evaluation/Evolution。
```

### IntentSource 准入（FACT）

```text
FACT src/sigforge/contracts/intent_source.py 定义 7 种来源：
     SIGNAL · AI · HUMAN · EXTERNAL · RESEARCH_ADVISORY · EXPERIMENTAL · STRATEGY_DECISION
FACT src/sigforge/application/production_canonical_gate.py（C07）只准入 STRATEGY_DECISION，
     否则 TRADE_INTENT_SOURCE_NON_CANONICAL
FACT src/sigforge/application/factory.py::AnalyzeService._publish_trade_intent 仅在
     mode ∈ {live, testnet} 时调用 C07 ⇒ C07 强制是 mode-scoped（paper 不经 C07）
FACT src/sigforge/application/c08_execution_classification.py 对 seams 的分类：
     execution_intent_handler = canonical_ingress
     trade_service / decision_orchestrator = legacy_noncanonical
     pilot = isolated_human · experiment = isolated_experimental
     research_advisory = paper_only · production_simulation = simulation_only
     bootstrap_measurement = measurement_scope · backtest = offline_only
     emergency_close / native_fallback = emergency_protection
     direct_binance_ops = operational_drill

⇒ 生产可进入 = 仅 STRATEGY_DECISION（且仅 live/testnet 受 C07 强制）；
  其余来源被治理分类为 isolated / paper / measurement / emergency，不得进入生产
UNKNOWN：上述分类中「哪些 seam 在生产部署里实际会被构造」未在本轮运行态验证（见 OBS-1/E-11）
```

---

## 4. Full Identity / Provenance Chain

```text
Candidate            candidate_id = fingerprint(candidate.canonical_payload())
                     contract 内强制 candidate_id == candidate_fingerprint
                     ⇒ §26 的 candidate_fingerprint 由内容寻址天然满足
CertificationDecision decision_id = fingerprint(canonical_payload)
                     decision_fingerprint = fingerprint(decision_integrity_v1)
                     decision_ref() = "<decision_id>:<decision_fingerprint>"
ProductionStrategyRecord authority_id = fingerprint(authority_identity_payload)
                     （含 candidate_id / certification ref + fingerprint /
                       strategy_identity / strategy_version /
                       effective_from / expires_at / granted_by）
StrategyDecision     strategy_decision_id = fingerprint(canonical StrategyDecision payload)
TradeIntent          intent_id = computed_intent_id（内容寻址）
                     DecisionProvenance v2 承载 strategy/candidate/certification/authority 身份
OMS/Repository       execution_fills(fill_id, trace_id, venue_trade_id, venue_filled_at,
                     fee_source, arrival_bbo_observation_id, arrival_bbo_received_at,
                     arrival_slippage_bps) · oms_orders(order_id, internal_order_id, exchange_order_id)
EconomicSample       economic_sample_id = fingerprint(lifecycle_identity + research_unit_ref +
                     lock_sha256 + dataset_identity_fingerprint +
                     hypothesis_identity_fingerprint + economic_unit_version)
```

### 关键链路事实（决定 §17 的可反推性）

```text
FACT execution_fills 没有 intent_id / strategy_decision_id / authority_id / candidate_id 列
FACT oms_orders 没有 correlation_id / intent 列
FACT 但 execution_fills.trace_id = TradeIntent.correlation_id，且 InProcessEventBus 把每个已发布
     事件写入 event store（correlation_id = trace_id）；TRADE_INTENT 事件 payload = 完整
     canonical intent（含 decision_provenance）
⇒ 反推链：fill.trace_id → event_store(correlation_id) → TRADE_INTENT.payload.decision_provenance
          → strategy_decisions.jsonl(strategy_decision_id)
          → strategy_registry.json(authority_id) → candidates.jsonl(candidate_id)
          → bindings / qualification / evidence identity / research run
   这是显式 correlation join，不是 timestamp / filename / symbol / order_id 猜测
   （但依赖 pew/ledger flag 与 event store 可用性，见 OBS-1）
FACT EconomicSample 身份不含 strategy provenance（无 candidate/authority/strategy decision 字段）
⇒「这笔真实成交属于哪个 Production Strategy」在 EconomicSample 层面不可回答（见 E-10）
```

---

## 5. HG-A — Measurement → Candidate

```text
FACT Candidate admission（application/candidate_formation.py::form_candidate）要求：
     qualification_result 非空；qualification_store 存在；
     存储态与传入态逐字节一致（QUALIFICATION_RESULT_NOT_CANONICAL）；
     verify_qualification_result 通过；
     qualification_status == "QUALIFIED"（否则 QUALIFICATION_RESULT_NOT_QUALIFIED）；
     strategy_definition.source_hypothesis_ref == qualification.hypothesis_ref；
     evidence identity 与 qualification 的 evidence_refs 精确 exact-one 绑定
FACT QualificationResult（claim plane）要求 claim_verdict_fingerprint +
     claim_status ∈ {CLAIMED, NOT_CLAIMED, INSUFFICIENT, FALSIFIED} +
     oos/robustness/replication/multiplicity 四 criterion 全 PASS
FACT MeasurementQualificationResult 是另一种 contract，不是 QualificationResult 实例
FACT 定向测试证实：measurement qualification 产物无法通过 form_candidate（类型/属性边界）；
     NOT_QUALIFIED ⇒ CandidateFormationError（fail-closed）
FACT 当前 R8 事实：sample_count 8 / 50 · aggregate_net_bps −10.623172 · status NOT_QUALIFIED
FACT 治理现状：docs/governance/2026-09-26-measurement-to-candidate-boundary-decision-package.md
     = PENDING_HUMAN_DECISION，已备 Q1–Q6 与 PATH α/β/γ；
     CHG-057 §5 明文 “Candidate = NOT FORMED for measurement-only units”
VERIFIED 结论：当前不存在合法的 Measurement → Candidate 路径；这是正确的 fail-closed 行为，
     不是缺陷；即使未来赋予 measurement-only Candidate 语义，本 unit 也因 8/50 与 −10.62 bps 不合格
ENGINEERING：form_candidate 无 operator 入口（唯一 src caller =
     application/foundation_assembly.py::assemble_foundation，仅测试调用）⇒ 见 E-1
```

```text
HG-A 必须由人类回答（不代答）：
Q1 Measurement Qualification 是否可作为 Candidate admission evidence？（YES / NO / 其他）
Q2 若 YES：需要哪些 additional criteria（claim plane 是否仍需独立满足）？
Q3 若 NO：是否要求继续 Research / Claim Qualification（即走 claim plane）？
Q4 Candidate 的 canonical admission evidence 最终定义是什么？
Q5 是否允许 R8 MeasurementResult → Candidate？（当前：禁止，且无实现路径）
```

---

## 6. HG-B — Candidate → Certification

```text
FACT EvidencePackage（contracts/evidence_package.py）是 candidate-bound 的密封包，
     evidence_fingerprint = SHA256(canonical sealed payload)；本阶段未修改该 contract
VERIFIED 定向测试（test_certification_decision / test_certification_provenance /
     test_certification_runtime_chain）覆盖 candidate_id exact-one、fingerprint 精确匹配、
     qualification / research provenance 绑定、非 PASS 即 NOT_CERTIFIED / INVALID
FACT CertificationDecision 字段：candidate_id / research_run_id / hypothesis_id /
     decision ∈ {CERTIFIED, NOT_CERTIFIED, INVALID} / decision_reason / criteria_results /
     evidence_fingerprint / certification_rules_version / decision_id / decision_fingerprint /
     decision_timestamp_utc / certification_input_fingerprint
FACT 不存在 real_trading_eligible 字段（CertificationDecision 与 REAL_TRADING_ELIGIBLE 互不相干）
FACT operator 入口仅一个：python -m sigforge.cli.admin certification-decide
     --package <EvidencePackage 文件> --out <decision 文件>（cli/admin.py:100-111 / 1369）
     内部：EvidencePackage.load → evaluate_evidence_package → DecisionStore.write(decision, out)
FACT 该命令不记录 approver identity / approval artifact；判定由确定性 criteria 计算，
     criteria 全 PASS 即写 CERTIFIED ⇒「谁批准 CERTIFIED」目前只体现为「人类运行了该 governance 命令」
ENGINEERING：canonical 的 ResearchResult/ResearchEvidence → 密封 EvidencePackage 生产者
     （application/evidence_binding.py::produce_bound_evidence_package、
       application/research_result_evidence.py::build_evidence_package_from_research_result）
     无任何 src runtime/CLI 调用者（仅测试）⇒ 密封包目前只能由人手写文件提供（见 E-2）
ENGINEERING：Certification 工件位置未被代码固定（见 E-12）：
     (a) CLI 要求显式 --out（无默认）；
     (b) trade 路径用 DecisionStore.default() = Path.cwd() 递归找 certification_decision.json；
     (c) canonical foundation 图用 data/canonical/certification_decisions/；
     (d) app.certification_decision_store 在 src 内从未被赋值（trade_service 只 getattr 读取）
     ⇒ 同一工件需人工保证落在两个读取根，否则 fail-closed 失配（非 bypass，但会「已认证却解析不到」）
```

```text
HG-B 待决（人类）：
  · 是否认定「显式运行 certification-decide」本身即 Human Approval？
  · 是否需要独立 approval artifact（approver identity / approved_at / decision scope）？
  · 是否要求 CertificationDecision contract 增加 real_trading_eligible 语义（当前不存在）？
```

---

## 7. HG-C — Certification → Production Strategy Authority

```text
FACT producer：application/production_strategy_authority.py::ProductionStrategyAuthority.grant
     前置：granted_by 非空；decision == CERTIFIED；candidate_id / hypothesis_id 匹配；
           candidate.strategy_identity / strategy_version == definition；
           certification decision_id / decision_fingerprint 篡改检测
FACT 持久化：application/production_strategy_registry.py（append-only）
     status ∈ {ACTIVE, SUPERSEDED, REVOKED}；EXPIRED / NOT_YET_EFFECTIVE 为派生；
     freshness 唯一规则 = evaluate_record_status（UTC；naive / inverted / missing 一律 fail-closed）
FACT registry 当前 = {"records": []}（未授予）
```

### §26 要求的 Authority 最小绑定 vs 现有 record

| §26 要求字段 | 现有 record | 判定 |
|---|---|---|
| candidate_id | candidate_id | PRESENT |
| candidate_fingerprint | 无同名字段 | PRESENT-BY-CONSTRUCTION（candidate_id 即内容指纹） |
| certification_id | certification_decision_ref | PRESENT |
| certification_fingerprint | certification_decision_fingerprint | PRESENT |
| strategy_definition_id | 无（可由 strategy_identity + version 解析为 strategy_version_ref） | ABSENT（可派生、未落库） |
| strategy_version | strategy_version | PRESENT |
| strategy_fingerprint | strategy_identity（定义的内容寻址身份） | PRESENT（名称不同） |
| decision_scope | — | ABSENT |
| symbol_scope | — | ABSENT |
| capital_scope | — | ABSENT |
| risk_scope | — | ABSENT |
| execution_scope | — | ABSENT |
| valid_from | effective_from | PRESENT |
| valid_until | expires_at | PRESENT |
| granted_by | granted_by | PRESENT |
| granted_at | 仅 created_at_utc / updated_at_utc（写入时刻，非批准时刻） | ABSENT（grant() 亦无该参数） |

```text
⇒ 按 §26「任何字段缺失 ⇒ Authority = NOT READY」：现有 Authority = NOT READY
   （缺 decision/symbol/capital/risk/execution scope 5 项 + granted_at；strategy_definition_id 未落库）
ENGINEERING：authority.grant 无 operator 入口（唯一 src caller = foundation_assembly，仅测试）见 E-3
ENGINEERING：config/production/ 下无 strategy_definitions.jsonl（当前无任何已注册定义）见 E-4
```

```text
HG-C 待决（人类）：
  · 是否要求 Authority 具备 §26 的 scope 语义？（若要求，需先定义 scope 语义与落地 contract）
  · granted_at 是否必须显式记录人类批准时刻（而非 registry 写入时刻）？
  · 谁有权执行 GRANT（operator identity + 授权来源文档）？
```

---

## 8. HG-D — Production Strategy Authority → StrategyDecision

```text
FACT producer：application/production_strategy_decision.py::produce_canonical_strategy_decision
     fail-closed 条件：authority.status != ACTIVE ⇒ AUTHORITY_NOT_ACTIVE；
       authority.candidate_id != candidate.candidate_id ⇒ AUTHORITY_CANDIDATE_MISMATCH；
       输入 content 已携带 canonical provenance ⇒ STRATEGY_DECISION_CONTENT_ALREADY_CANONICAL；
       经 C06 adapter 的 _validate_decision / foundation resolve / _resolve_definition /
       _validate_foundation / _resolve_symbol 全套复核；
       写入后用 canonical_adapter.adapt(...) 做 read-after-write 复核
FACT store：application/strategy_decision_store.py —— append-only；
     id / fingerprint 篡改即拒；provenance_resolver 钩子可选；
     同 id 同 payload 幂等、同 id 异 payload ⇒ STRATEGY_DECISION_ID_COLLISION
FACT 生产读取路径：production_provenance_assembly 构造 data/canonical/strategy_decisions.jsonl
ENGINEERING：produce_canonical_strategy_decision 无任何 src runtime/CLI/API 调用者（仅测试）见 E-5
ENGINEERING：operator 入口缺口 —— sf trade --strategy-decision-id <id>（cli/trade.py:379）
     要求一个已存在的 canonical StrategyDecision id，但没有任何 CLI/API 命令可创建该 artifact
     （admin 仅 strategy-definition-register）⇒ 生产链无法被 operator 端到端驱动（见 E-6）
```

```text
HG-D 待决（人类）：
  · StrategyDecision 究竟是「研究结论」还是「生产策略执行决策」？（当前 contract 同时被两者引用）
  · 谁 / 以何种命令 / 在何种授权下产生生产 StrategyDecision？
  · 是否需要独立人类批准 artifact（而非仅「人类运行了命令」）？
```

---

## 9. HG-E — StrategyDecision → TradeIntent → C07 → C07-R → C08

```text
FACT 唯一 C06 转换器：application/strategy_engine/strategy_decision_to_intent.py
     StrategyDecisionToTradeIntentAdapter.adapt(decision_id, symbol, correlation_id)
     校验：decision 存在 / id 与 fingerprint 一致 / 必填 provenance 齐全 /
           direction 与 action 一致 / expiry 未过期 / foundation 图可解析且逐字段匹配 /
           sequence canonical / qualification QUALIFIED 且 intrinsic 验证通过 /
           certification == CERTIFIED
     产出：TradeIntent(intent_source=STRATEGY_DECISION, decision_provenance=v2, strategy_source=None)
FACT 生产调用点：application/trade_service.py::resolve_canonical_production_intent
     （app.strategy_decision_adapter 缺失即 CanonicalTradeIntentError）
FACT C07：application/production_canonical_gate.py::ProductionCanonicalTradeIntentGate.validate
     = 非 TradeIntent 拒 / source != STRATEGY_DECISION 拒 / provenance 非 canonical 拒 /
       intent_id != computed_intent_id 拒 / resolver 缺失拒 / 反向解析失败拒
FACT C07-R：application/production_provenance_assembly.py 组装 FoundationProvenanceResolver
     （authority_registry + decision_store + candidate_registry + binding_store +
       qualification_store + evidence_identities + research_run_store +
       strategy_definition_registry + candidate_lifecycle_store）
FACT 发布：factory.py::AnalyzeService._publish_trade_intent
     →（live/testnet）cross_state_invariant → ops gate → data gate → structural provenance
       → C07 canonical gate → ensure_trade_intent_published（bus publish）
FACT C08：application/execution_handler.py::ExecutionIntentHandler（canonical_ingress）
     → application/production_execution_authority.py（propose / confirm_and_execute；
       live/testnet 强制 revalidate + pending 身份不可变）
     → layer5_execution.pipeline（Frozen）→ risk / policy / approval / OMS
VERIFIED 定向测试：C07 / C08 / seam fail-closed 组通过（本轮 116 passed 含
     test_c07_production_canonical_gate.py · test_c08_bypass_classification.py ·
     test_mainline_seam_failclosed.py）
FACT 身份贯穿：candidate_id / certification ref + fingerprint / authority_id /
     strategy_decision_id + fingerprint / strategy_identity + version 全部由
     DecisionProvenance v2 承载并被 C06 / C07 逐字段复核 ⇒ HG-E 身份贯穿性成立
UNKNOWN（非阻塞）：Frozen Zone 内 Policy / Risk / HITL / OMS 逐段行为本轮未重新执行验证
```

---

## 10. HG-F — Real Mainnet Execution Authorization

```text
FACT measurement plane 有完整的真实资金授权 contract：
     contracts/bootstrap_measurement.py（maximum_notional / maximum_capital / attempt_cap …）
     application/futures_declaration_measurement.py（window / symbol / direction / notional /
       capital / concurrency / attempt_cap / valid_sample_target / BBO policy / supersedes）
     scripts/bm_edge_futures_declaration_{write,execute}.py = operator 驱动面
FACT production strategy 侧不存在等价的执行授权 artifact：
     repository-wide 检索 symbol / side / order type / quantity / notional / capital limit /
     risk limit / stop-protection / HITL requirement / execution window / maximum attempts /
     maximum loss / flatten procedure / rollback procedure 的 canonical 生产授权载体 = 无
     （命中全部属于 measurement 平面）
ENGINEERING：§11 要求的 Mainnet 授权参数目前没有 canonical 落点（见 E-7）；
     相关值分散在 strategy_definition.parameters、candidate.symbol、ExecutionPipeline risk
     limits 与 measurement authorization 中，彼此不对应
FACT REAL_TRADING_ELIGIBLE 与上述授权是两个独立平面（见 §14）
FACT 历史声明：docs/audits/2026-08-28-p5-continuity closure 记录含
     `real_trading_not_authorized = true`（2026-09-12 时点）
HG-F 待决（人类）：是否为 production strategy 建立独立的真实执行授权 artifact，
     并定义其最小字段集与人类批准语义？（本阶段不实现）
```

---

## 11. HG-G — Execution Truth → EconomicSample → Evaluation → Evolution

### 11.1 Execution Truth（FACT）

```text
FACT pipeline（Frozen）_record_fill：fill_price 缺失即不落盘（拒绝 synthetic / quote fill），
     交由 fill-recovery 与 venue 对账；否则 OMS.record_fill → repository.record_fill
FACT execution_fills 携带 HG12-C provenance：venue_trade_id / venue_filled_at / fee_source /
     arrival_bbo_observation_id / arrival_bbo_received_at / arrival_slippage_bps
FACT truth/* 提供 reconciliation / verified / startup / position sync / skip policy；
     OMS truth ≠ venue truth 的对账由 truth/reconciliation + recovery/* 承担
```

### 11.2 EconomicSample（FACT）

```text
FACT contract：contracts/economic_sample.py
     identity = lifecycle_identity + research_unit_ref + lock_sha256 +
                dataset_identity_fingerprint + hypothesis_identity_fingerprint +
                economic_unit_version；state / reason_code 不入身份
FACT producer：application/economic_lifecycle.build_sample_from_fills
     （VWAP 双腿；fee 求和；funding / slippage 缺失 ⇒ FAIL；未平仓 ⇒ EXCLUDE；
       部分平仓 ⇒ EXCLUDE；非法 ⇒ INVALID；net_bps quantize(1e-6, ROUND_HALF_EVEN)）
FACT 消费层：application/lifecycle_consumption.consume_lifecycle
     （成本权威化 / account scope / certification track 分离）
     → bootstrap_evidence / futures_measurement_runtime
FACT 可达性：唯一 src 驱动 = bootstrap / futures measurement 运行时与 scripts（measurement 平面）
ENGINEERING：没有 production（strategy-driven）fills → EconomicSample 的驱动面，
     且 EconomicSample identity 不含 strategy provenance（见 E-9 / E-10）
```

### 11.3 Evaluation / Evolution（FACT）

```text
FACT Evaluation ledger 的 strategy 侧行：application/post_trade_closure.py 写
     DecisionLedger.RECONCILIATION + EvaluationLedger.kind="strategy_outcome"
     （已被接到 canonical C08 ingress 与 confirm 入口，并做 (trace, order) 幂等）
FACT 但 repository-wide 检索：strategy_outcome 在 src 内无任何消费者
     （仅 first_strategy_round_trip.py 的 M5 校验器读取；该校验器本身无 runtime 调用者）见 E-11
FACT Evolution 的输入 kind 是 live_alpha / paper_alpha / ft_shadow_alpha /
     alpha_validation / execution_gap（alpha_feedback_loop、learning_driver、
     learning_triggers、risk_evidence.pnls_from_ledger 等）
FACT live_alpha 的唯一生产者是 layer5_execution/bridge/fill_ingest.py::_ledger_kind_for_fill；
     bridge fills 只由 (a) freqtrade_worker（freqtrade 引擎）与
     (b) pipeline._mirror_paper_fill_to_bridge 写入，而后者首行即
     `if self.signal_bridge is None or self.execution_backend != "paper": return`
FACT build_live_app / build_testnet_app 均 _force_native_backend，
     且 config/small_live/sigforge.yaml = backend: native
⇒ native live / testnet 的真实成交不会进入 Evaluation ledger 的 live_alpha 行；
   EvolutionService 也拿不到对应的 OUTCOME 事件（默认 flag 下）
⇒ Execution Truth → EconomicSample → Evaluation → Evolution 在 strategy-driven live 上未闭合
FACT Evolution 生产边界：EvolutionService → planner.propose（永不映射到 Activate，
     `del optimizer_auto_apply`）→ 版本化 Proposal；
     evolution_production_activate flag 已定义但无任何消费者 ⇒ 无自动生产激活路径
FACT 唯一自动配置写入面：layer7_evolution/optimizer.py::propose_update(dry_run=False) 会写
     config/sigforge_regime_weights.yaml（+ 时间戳 .bak）；但
     (a) 出厂 config 全部 optimizer_dry_run: true（config/sigforge.yaml:185；
         small_live / soak_demo 同），(b) EvolutionService 传入 evaluations[-5:] 而
         config optimizer_min_trades: 50 ⇒ 该写入路径在出厂配置下不可达
OBSERVATION：该制动来自「配置 + 切片长度」，是配置级制动而非治理 artifact
     （无 approval / version / rollback 语义，仅有 .bak）；且 M5 flags 可由环境变量
     （SIGFORGE_AGENT_RUNTIME / SIGFORGE_EVOLUTION_PROPOSE / …）覆盖，属既有设计，需人类知悉
```

---

## 12. HG-H — P5 Continuity

```text
FACT state file：docs/audits/2026-08-28-p5-continuity/p5_continuity_state.json
     status = P5_FAIL_CLOSED
     day0_utc = 2026-08-28 · anchor = 2026-08-28T14:43:25.630246+00:00 ·
     completion_target = 2026-09-04T14:43:25.630246+00:00
     chain_days = 2026-08-28 … 2026-09-03（7 天）
     qualifying_days = 2026-08-28 / 08-29 / 08-30（3 / 7）
     missing_days = 2026-08-31 / 2026-09-01 / 2026-09-02 / 2026-09-03
     closed_at_utc = 2026-09-12T03:30:00+00:00
     closure_record = docs/audits/2026-09-12-p5-continuity-closure/report.md
     rules：one_formal_check_per_utc_day · no_backfill · no_auto_restart_on_failure ·
            fail_closed_on_any_day_failure · heartbeat_alone_is_not_p5_evidence ·
            verifier_required_before_p5_pass · round_trip_not_authorized ·
            real_trading_not_authorized
     note：a new chain requires a fresh human-approved day-0
FACT 代码引用范围：P5 仅被 src/sigforge/governance/checks/governance_state.py 读取
     （config/governance.yaml:60 p5_state_path）；
     src/sigforge/application 与 src/sigforge/contracts 中 P5 / continuity = 0 命中
⇒ P5 不是 certification / authority / REAL_TRADING_ELIGIBLE 的代码前置条件；
   它是独立的 governance continuity gate（当前只体现为 governance_state = PENDING）
FACT 是否影响 production authority / REAL_TRADING_ELIGIBLE：代码上不影响；
     治理上是否应当影响 = 需人类裁定
```

```text
HG-H 待决（人类）：APPROVE（开启新的、人类批准的 day-0 chain） / REJECT（维持 FAIL_CLOSED） /
  WAIVE（明确豁免范围与后果） / MORE EVIDENCE
禁止：补造历史 heartbeat / 回填缺失日 / 重建 continuity
```

---

## 13. R8 Measurement State（measurement plane，本轮未改动）

```text
FACT Attempt #1–#7 = COMPLETE · Attempt #8 = NOT EXECUTED
FACT consumed(R8) = 7 / 55 · unit-wide 12 / 60 · valid EconomicSample = 8 / 50（remaining target 42）
FACT snapshot-8 MeasurementQualificationResult
     = 582eea6febbaea71f221ef81bc122b46ac7e08c68b23c5c9d2c6b497bc78f34f
     qualification_status = NOT_QUALIFIED
     provenance_binding = PASS · measurement_completeness = PASS
     sample_sufficiency = FAIL（8 / 50）· economic_edge_threshold = FAIL（aggregate_net_bps −10.623172）
FACT 阈值治理：HG-MQ-THRESHOLD-2026-09-26（50 / 0 bps，CHG-058）
     aggregate：HG-MQ-AGGREGATE-2026-09-26（Σnet_pnl / Σentry_notional × 10000，CHG-059）
     canonical slippage：HG-R8-CANONICAL-MEASUREMENT-001（1e-6 / ROUND_HALF_EVEN，CHG-061）
FACT 本轮未改阈值 / 未改 sample_count / 未改历史 / 未 reserve / 未下单
⇒ 本 unit 当前没有任何通往 Candidate 的合格路径；继续必须来自新的真实测量或新的治理决定
```

---

## 14. REAL_TRADING_ELIGIBLE State

```text
FACT 定义：application/readiness/small_live_readiness.py
     33 项 capability 全 True ⇒ eligible；current_readiness_verdict() 使用
     SmallLiveReadinessState()（全部字段默认 False）⇒ eligible 恒为 False
FACT 无任何 producer / registry / resolver / CLI / env 能提供真实 readiness state
⇒ REAL_TRADING_ELIGIBLE 当前是结构性 FALSE，不是「治理上关闭的可开开关」
FACT 强制点：application/cross_state_invariant.py::snapshot_from_app → readiness_ready =
     current_readiness_verdict().eligible；不变量 I4「LIVE ⇒ readiness ready」⇒
     live intent 发布被 I6 fail-closed 拒绝
FACT 无 env / CLI / fixture / local config 可绕过（无 setter）；该 fail-closed 行为本身正确，
     但意味着「开启能力」当前并不存在
⇒ 若要真正具备开闸能力，需要新代码（readiness state producer）+ 明确治理决定，二者同时成立
FACT Certification ≠ REAL_TRADING_ELIGIBLE（CertificationDecision 无该字段）
FACT Production Strategy Authority ≠ REAL_TRADING_ELIGIBLE（registry 与 readiness 无耦合）
FACT Measurement authorization ≠ REAL_TRADING_ELIGIBLE（futures measurement 明示
     "real_trading_eligible": "NOT_TOUCHED_BY_FUTURES_MEASUREMENT"）
```

---

## 15. Frozen Zone State

```text
FACT git diff（src/sigforge/layer5_execution · src/sigforge/core/secrets ·
     src/sigforge/core/config/binance_env.py · src/sigforge/application/live_preflight.py ·
     config/small_live · config/soak_demo）= 空 ⇒ ZERO-DIFF
FACT governance check frozen_zone_integrity = PASS（findings=144 为既有登记项，pending 空）
FACT 本轮未修改任何 Frozen Zone 文件；未创建第二 execution pipeline / 第二 OMS /
     第二 Binance adapter / 第二 live route
FACT 本轮所有发现均为报告，未以任何修改规避阻塞
```

---

## 16. Exact Human Decisions Required

> 下表每一行都必须由人类填写；本文件不预填任何 APPROVE。

| Gate | Decision（人类填写） | Current Evidence | If APPROVE | If REJECT |
|---|---|---|---|---|
| HG-A Measurement → Candidate | APPROVE / REJECT / MORE EVIDENCE（若 APPROVE 须选 PATH α / β / 其他） | `docs/governance/2026-09-26-measurement-to-candidate-boundary-decision-package.md`（Q1–Q6）；R8 = 8/50 · −10.623172 bps · NOT_QUALIFIED；CHG-057 §5 “Candidate = NOT FORMED” | 才允许设计/实现 measurement→candidate bridge（本单元仍不合格，需继续真实测量）；不得产生 Candidate/Certification/Authority/Mainnet | 维持 Measurement plane 只产出 measurement 结论；Candidate 继续只接受 claim-plane QUALIFIED |
| HG-B Candidate → Certification | APPROVE / REJECT（+ 是否要求 real_trading_eligible 字段 / 独立 approval artifact） | CertificationDecision contract（无 real_trading_eligible）；CLI `admin certification-decide`（无 approver 记录）；密封包生产者无 runtime 入口（E-2）；工件路径未固定（E-12） | 才允许把「运行 governance 命令」定义为批准语义并允许 CERTIFIED 继续（仍不等于 live） | 保持 READY / NOT_CERTIFIED；不得产生 ACTIVE Authority |
| HG-C Certification → Authority | APPROVE / REJECT（+ §26 scope 字段与 granted_at 是否必须） | registry = {"records":[]}；record 缺 decision/symbol/capital/risk/execution scope 与 granted_at（§7 表）；grant 无 operator 入口（E-3） | 才允许在 granted_by / granted_at / scope / window 明确后授予 ACTIVE Authority（仍不等于 live） | registry 保持空；生产策略链终止于 Certification |
| HG-D Authority → StrategyDecision | APPROVE / REJECT（+ StrategyDecision 定位与研究/生产语义分离） | `produce_canonical_strategy_decision` 仅测试可达（E-5）；无 CLI 创建 canonical StrategyDecision（E-6）；`sf trade --strategy-decision-id` 需求该 id | 才允许为生产 StrategyDecision 建立受制裁的 operator 产生路径 | 生产链无法产生 canonical StrategyDecision ⇒ TradeIntent 不可达 |
| HG-E StrategyDecision → TradeIntent → C07 → C08 | APPROVE / REJECT（若要求显式批准工件） | C06 adapter + C07 gate + C07-R assembly + C08 ingress；116 passed；Frozen 内部未重跑 | 才允许把现有 seam 视为已批准的生产入口 | 生产 TradeIntent 不可发布 |
| HG-F Real Mainnet | APPROVE / REJECT（+ 是否建立 production 执行授权 artifact；是否允许 REAL_TRADING_ELIGIBLE 由治理开启） | 无 production 执行授权 contract（E-7）；REAL_TRADING_ELIGIBLE 结构性 FALSE（§14）；measurement 与 production 授权互不相通 | 才允许设计 readiness producer + 授权 artifact（仍需独立批准）；仍不得自动下单 | 保持 REAL_TRADING_ELIGIBLE = FALSE；live intent 继续被 I4/I6 硬阻断 |
| HG-G Execution Truth → EconomicSample → Evaluation → Evolution | APPROVE / REJECT / MORE EVIDENCE（+ 是否需要 production EconomicSample 契约与 outcome 入口平面） | production fills → EconomicSample 无驱动面（E-9）；sample identity 无 strategy provenance（E-10）；strategy_outcome 无消费者（E-11） | 才允许设计 production economic closure（不得另建第二执行链） | 维持现状：生产策略结果不进入 Evaluation/Evolution |
| HG-H P5 | APPROVE / REJECT / WAIVE / MORE EVIDENCE | p5_continuity_state.json（missing 08-31…09-03；closed 2026-09-12；no_backfill；需新 day-0） | APPROVE = 开启新的、人类批准 day-0 chain（禁止回填）；WAIVE = 明确豁免范围与后果 | 保持 FAIL_CLOSED；governance_state 继续 PENDING |
| R8 #8 | APPROVE / REJECT / MORE EVIDENCE | consumed 7/55 · valid 8/50 · Attempt #8 NOT EXECUTED；declaration 与窗口已物化 | 才允许按既有 canonical runner 执行 Attempt #8（真实资金 measurement；仍不得进入 Candidate） | 保持 NOT EXECUTED；measurement 数据不再增长 |

---

## 17. Engineering Blockers（报告，本阶段不修复）

```text
E-1  canonical Candidate formation 无 operator 入口
     file: application/candidate_formation.py::form_candidate
           （唯一 src caller = application/foundation_assembly.py::assemble_foundation，仅测试调用）
     observed: caller 图显示生产/CLI/API 无任何调用点
     why blocks: 无法由 operator 从真实 QualificationResult 合法形成 Candidate
     correction: 受制裁的 operator 入口 + 调用者身份/授权语义（须先由人类定义）

E-2  canonical EvidencePackage 生产无 runtime 入口
     file: application/evidence_binding.py::produce_bound_evidence_package ·
           application/research_result_evidence.py::build_evidence_package_from_research_result
     observed: 仅测试调用（tests/test_mainline_seam_failclosed.py 等）
     why blocks: 密封包只能人手准备，certification-decide 的输入无 canonical 来源
     correction: ResearchResult/ResearchEvidence → 密封 EvidencePackage 的受制裁入口

E-3  Production Strategy Authority grant 无 operator 入口
     file: application/production_strategy_authority.py::grant
     observed: 唯一 src caller = foundation_assembly（仅测试）
     why blocks: 人类无法以可审计方式授予 ACTIVE Authority
     correction: grant 命令 + granted_by / granted_at / scope 记录语义（字段集须人类定义）

E-4  Authority record 缺 §26 的 scope 5 项与 granted_at
     file: application/production_strategy_registry.py::ProductionStrategyRecord
     observed: 无 decision/symbol/capital/risk/execution scope；无 granted_at
     why blocks: §26「任何字段缺失 ⇒ Authority = NOT READY」
     correction: 由人类确定 scope 语义后再扩展 contract（不得自行发明）

E-5  canonical StrategyDecision producer 仅测试可达
     file: application/production_strategy_decision.py::produce_canonical_strategy_decision
     observed: 仅 tests/test_production_strategy_decision.py 调用
     why blocks: 生产链无法产生其唯一消费的 artifact
     correction: operator 入口 + 与 HG-D 决定一致的定位

E-6  sf trade --strategy-decision-id 的 id 无受制裁产生路径
     file: cli/trade.py:379（消费）vs 全仓库（无生产命令）
     observed: admin 命令集中无 strategy-decision 创建命令
     why blocks: 生产主线第一步即不可由 operator 完成
     correction: 与 E-5 合并解决

E-7  production 执行授权 artifact 不存在
     file: 无（measurement 侧为 contracts/bootstrap_measurement.py、
           application/futures_declaration_measurement.py）
     observed: symbol/side/notional/capital/risk/window/attempts/max-loss/flatten/rollback
               在 production plane 无 carrier
     why blocks: §11 要求项无 canonical 落点
     correction: 人类先定义最小字段集与批准语义，再建立 artifact

E-8  REAL_TRADING_ELIGIBLE 结构性 FALSE（无 readiness producer）
     file: application/readiness/small_live_readiness.py::current_readiness_verdict ·
           application/cross_state_invariant.py（I4 / I6）
     observed: 33 项 capability 全为默认 False，且无 setter
     why blocks: 治理批准无法开启 live
     correction: readiness state producer + 33 项证据的可验证绑定（工程 + 治理）

E-9  strategy-driven live 的 Execution Truth → Evaluation 未接入
     file: layer5_execution/pipeline.py::_mirror_paper_fill_to_bridge（仅 backend == "paper"）·
           layer5_execution/bridge/fill_ingest.py（live_alpha 生产者）·
           application/futures_measurement_runtime.py（measurement 侧 EconomicSample）
     observed: native live 成交不写 bridge ⇒ 无 live_alpha；
               production fills → EconomicSample 无驱动面
     why blocks: Evolution 无法获得真实生产 outcome；economic closure 不存在
     correction: 人类先确认真实生产 outcome / sample 的 canonical 入口平面
                 （不得另建第二执行链）

E-10 EconomicSample 身份不含 strategy provenance
     file: contracts/economic_sample.py::canonical_payload
     observed: 仅 research_unit / lock / dataset / hypothesis / economic_unit + lifecycle
     why blocks: §30 要求 sample 携带 strategy provenance；当前只能靠 fill.trace_id 外连接
     correction: 由人类决定是否扩展 sample 身份或外部绑定契约

E-11 strategy_outcome（closure 行）无消费者
     file: application/post_trade_closure.py（生产者）· 全仓库（无读者，除 M5 校验器）
     observed: grep 显示 src 内仅 first_strategy_round_trip.py 读取该 kind
     why blocks: 生产策略结果写入 Evaluation ledger 后无任何流程消费
     correction: 明确该行的 canonical 消费者，或明确它只是审计投影（须人类裁决）

E-12 Certification 工件位置未被代码固定
     file: cli/admin.py:105-110（--out 无默认）·
           application/decision_store.py::default（Path.cwd() 递归）·
           application/production_provenance_assembly.py（data/canonical/certification_decisions）·
           application/trade_service.py（app.certification_decision_store 从未赋值）
     observed: 同一工件需人工保证同时落在两个读取根
     why blocks: 认证工件可落在读取根之外 ⇒ fail-closed 失配（非 bypass）
     correction: 固定唯一 canonical 根并在 wire 层注入 store

OBS-1（观察，非阻塞）：decision ledger 的 STRATEGY_DECISION / TRADE_INTENT / ORDER_RESULT 行
     依赖 ledger_projector_v1 / production_event_wiring_v1，二者在 config/ 中均未配置
     ⇒ 默认 False；canonical provenance 目前主要依赖 event store 的 TRADE_INTENT 事件 payload
     （fill → intent 仍可经 trace_id 确定性反推）
```

---

## 18. Governance Blockers（HUMAN GATE）

```text
GB-1  HG-A：Measurement → Candidate 未授权（PENDING_HUMAN_DECISION；决策包已备）
GB-2  HG-B：Certification 批准语义未定义（谁批准 / 是否需要 approval artifact /
             CertificationDecision 是否需要 real_trading_eligible）
GB-3  HG-C：Authority 的 scope / granted_at / 授予人语义未定义
GB-4  HG-D：StrategyDecision 的研究-生产定位与产生主体未定义
GB-5  HG-E：是否需要显式批准工件（当前仅 seam + 测试证据）
GB-6  HG-F：Real Mainnet 执行授权与 REAL_TRADING_ELIGIBLE 的治理开启路径未定义
GB-7  HG-G：production economic closure（sample 契约 / outcome 入口）未定义
GB-8  HG-H：P5 continuity（新 day-0 或 WAIVE）未决定；governance_state = PENDING
GB-9  R8 #8：真实资金 measurement 续跑授权未给出
（以上均为人类决定；本阶段不代答、不补造、不 waiver）
```

---

## 19. 完整 End-to-End Trace（identity / provenance / authority / human decision / evidence）

| Boundary | Input | Canonical Producer | Output | Human Gate | Status |
|---|---|---|---|---|---|
| Research → ResearchResult | ResearchRun + dataset identity + validation trace + measurement | `application/research_result_adapter.py`（+ `hg13_research_run_builder.py`） | ResearchResult（内容寻址 + store 反向查找） | — | VERIFIED（code + tests）；R8 侧由 scripts 驱动 |
| ResearchResult → ResearchEvidence | ResearchResult + evidence identity | `application/research_evidence_builder.py` / `research_result_evidence.py` | ResearchEvidence（find_by_id / find_by_result_id） | — | VERIFIED（code + tests） |
| ResearchEvidence → Qualification | evidence + claim statistics | claim：`qualification_result_producer.py`；measurement：`measurement_qualification_producer.py` | QualificationResult / MeasurementQualificationResult | HG-A | VERIFIED（双平面严格分离）；measurement producer 仅测试/脚本可达 |
| Qualification → Candidate | claim-plane QUALIFIED + evidence identity + strategy definition | `application/candidate_formation.py::form_candidate` | Candidate（candidate_id = 内容指纹） | HG-A（PENDING） | 语义 VERIFIED / fail-closed；operator 入口缺失（E-1） |
| Candidate → EvidencePackage | Candidate + bound evidence | `application/evidence_binding.py::produce_bound_evidence_package`（canonical）· `evidence_package_producer.py`（alpha 侧） | 密封 EvidencePackage（evidence_fingerprint） | — | VERIFIED（tests）；runtime 入口缺失（E-2） |
| EvidencePackage → Certification | 密封 package | `application/research_certification.py::evaluate_evidence_package` | CertificationDecision（CERTIFIED / NOT_CERTIFIED / INVALID） | HG-B | 语义 VERIFIED + CLI 可达；批准身份语义未定义；工件路径未固定（E-12） |
| Certification → Authority | CERTIFIED decision + candidate + definition | `application/production_strategy_authority.py::grant` → `production_strategy_registry.py` | ProductionStrategyRecord(ACTIVE) + authority_id | HG-C | 语义 VERIFIED；registry 空；缺 scope/granted_at（E-4）+ 无入口（E-3） |
| Authority → StrategyDecision | ACTIVE authority + candidate + certification + definition | `application/production_strategy_decision.py::produce_canonical_strategy_decision` → `strategy_decision_store.py` | canonical StrategyDecision（内容寻址） | HG-D | 语义 VERIFIED；仅测试可达（E-5）+ 无 operator 入口（E-6） |
| StrategyDecision → TradeIntent | strategy_decision_id + symbol | `application/strategy_engine/strategy_decision_to_intent.py`（C06） | TradeIntent（intent_source = STRATEGY_DECISION，provenance v2） | HG-D | VERIFIED（tests + `resolve_canonical_production_intent` 生产调用点） |
| TradeIntent → C07 | canonical TradeIntent | `application/production_canonical_gate.py` | 准入 / 拒绝（fail-closed） | HG-E | VERIFIED（tests；mode-scoped live/testnet） |
| C07 → C08 | 通过 C07 的 intent | `production_provenance_assembly.py`（C07-R）→ `execution_handler.py`（C08）→ `production_execution_authority.py` | 提交至 Frozen 执行脊 | HG-E | VERIFIED（tests）；Frozen 内部本轮未重跑 |
| C08 → Execution | intent + HITL | `layer5_execution/pipeline.py`（Frozen）→ OMS（Frozen） | OrderResult / PendingApproval | HITL（人工确认） | VERIFIED（tests；无真实订单） |
| Execution → Truth | venue / OMS 结果 | `pipeline._record_fill` → `oms.record_fill` → `repository.record_fill` + `truth/*` | execution_fills（含 HG12-C provenance）/ position / flatness / reconciliation | — | VERIFIED（code + tests）；本轮无真实执行 |
| Truth → EconomicSample | fills + lifecycle 声明 + 成本权威 | `application/economic_lifecycle.py` + `lifecycle_consumption.py`（measurement 消费层） | EconomicSample（COMPLETE / FAIL / EXCLUDE / INVALID） | HG-F | BLOCKED：production 侧无驱动面（E-9）；identity 无 strategy provenance（E-10） |
| EconomicSample → Evaluation | sample / 成交 | `application/post_trade_closure.py` → EvaluationLedger（strategy_outcome）；measurement 侧另有 alpha_validation | Evaluation 行 | — | PARTIAL：strategy_outcome 无消费者（E-11）；live_alpha 无 native 生产者（E-9） |
| Evaluation → Evolution | evaluation 行 / OUTCOME 事件 | `layer7_evolution/service.py`（EvolutionService）+ `alpha/learning_driver.py` / `alpha_feedback_loop.py` / `planner.py` | Proposal（永不 Activate） | — | BLOCKED（生产侧）：Evolution 输入 kind 无 native live 生产者；仅 paper / freqtrade 可达 |

```text
标注汇总（§18 要求单列）：
  UNKNOWN 1 项：Frozen Zone 内 Policy / Risk / HITL / OMS 逐段行为本轮未重跑
  AMBIGUOUS 1 项：StrategyDecision 的研究 / 生产定位
  LEGACY 1 项：trade_service 被分类为 legacy_noncanonical，但 sf trade --strategy-decision-id
               仍经它调用 canonical adapter
  HEURISTIC 0 项 · IMPLICIT 0 项（canonical 链无隐式 authority）·
  SYNTHETIC 0 项（未发现 synthetic evidence / authority）
  测试可达但无 runtime 入口 5 项：Candidate · EvidencePackage · Authority ·
    StrategyDecision · readiness state
```

---

## 20. Anti-Shortcut Audit（§35，仅审 A–G）

```text
Gate A（Measurement → Candidate）：PASS（无捷径）
  evidence：form_candidate 只接受 claim-plane QUALIFIED；MeasurementQualificationResult
            非其子类型；NOT_QUALIFIED ⇒ CandidateFormationError（本轮 116 passed 含此组）
Gate B（Candidate → Certification）：PASS（无捷径）
  evidence：密封 package + candidate exact-one + fingerprint / provenance 精确校验；
            无 Certification shortcut；但批准身份语义未定义（GB-2，属治理而非捷径）
Gate C（Certification → Authority）：PASS（无捷径）
  evidence：grant 要求 CERTIFIED + 全字段匹配 + 篡改检测；registry 空；无自动 ACTIVE
Gate D（Authority → StrategyDecision → TradeIntent）：PASS（无捷径）
  evidence：AUTHORITY_NOT_ACTIVE 即拒；content 已携带 provenance 即拒；
            C06 adapter 逐字段复核；无 implicit authority / 无 synthetic decision id
Gate E（TradeIntent → C07 → C08 → Execution）：PASS（无捷径）
  evidence：C07 要求 STRATEGY_DECISION 来源 + provenance 完整 + 反向解析；
            C08 canonical_ingress 唯一；c08_execution_classification 明确其余 seam 分类；
            无第二 execution chain（Frozen Zone ZERO-DIFF）
Gate F（Execution → Truth → EconomicSample）：FAIL（未闭合）
  evidence：production（策略驱动）fills → EconomicSample 无驱动面（E-9）；
            EconomicSample identity 不含 strategy provenance（E-10）；
            无 synthetic fill（pipeline 在 fill_price 缺失时不落盘）——该子项 PASS
Gate G（EconomicSample → Evaluation → Evolution）：FAIL（未闭合）
  evidence：strategy_outcome 无消费者（E-11）；live_alpha 无 native 生产者（E-9）；
            Evolution 仅消费 paper / freqtrade 侧行；
            无 automatic production mutation（planner 永不 Activate；
            evolution_production_activate flag 无消费者）——该子项 PASS
```

---

## 21. Recommended Decision Sequence（只描述条件，不推荐任何选项）

```text
IF HG-A = APPROVE（且选定最小路径 α / β）：
   → 才允许设计 measurement→candidate bridge 的最小实现范围；
     本 unit 仍因 8/50 与 −10.62 bps 不合格
IF HG-A = REJECT：
   → Measurement plane 继续只产出 measurement 结论；Candidate 继续仅接受 claim-plane QUALIFIED
IF HG-A = MORE EVIDENCE：
   → 需要继续真实 R8 measurement（受 R8 #8 授权）或转 claim plane 新研究，
     且必须产生新的、可核验 artifact（不得修改历史）

IF HG-B = APPROVE：→ 才允许把「运行 certification-decide」定义为批准语义并允许 CERTIFIED 继续；
     若同时要求 real_trading_eligible 字段，则需先扩展 CertificationDecision contract
IF HG-B = REJECT：→ Certification 保持 READY / NOT_CERTIFIED，链终止

IF HG-C = APPROVE：→ 才允许定义并实现 Authority scope / granted_at 语义，
     并在 granted_by 与窗口明确后授予 ACTIVE
IF HG-C = REJECT：→ registry 保持 {"records":[]}

IF HG-D = APPROVE：→ 才允许建立 canonical StrategyDecision 的受制裁 operator 产生路径
IF HG-D = REJECT：→ 生产链无法产生 StrategyDecision ⇒ TradeIntent 不可达

IF HG-E = APPROVE：→ 才允许把现有 seam 视为已批准的生产入口（仍不等于执行授权）
IF HG-E = REJECT：→ 生产 TradeIntent 不可发布

IF HG-F = APPROVE：→ 才允许设计 production 执行授权 artifact 与 readiness state producer；
     二者仍需独立批准；本步骤本身不授权任何订单
IF HG-F = REJECT：→ REAL_TRADING_ELIGIBLE 保持结构性 FALSE（I4 / I6 继续硬阻断）

IF HG-G = APPROVE：→ 才允许设计 production economic closure（sample 契约 / outcome 入口），
     且不得另建第二执行链
IF HG-G = REJECT：→ 维持现状：生产策略结果不进入 Evaluation / Evolution

IF HG-H = APPROVE：→ 开启新的、人类批准的 day-0 chain（禁止回填）
IF HG-H = WAIVE：→ 必须写明豁免范围、依据与后果；governance_state 的 PENDING 语义需相应更新
IF HG-H = REJECT：→ 保持 FAIL_CLOSED，governance_state 继续 PENDING

IF Engineering Blockers（E-1…E-12）被判定为必须修复：
   → 必须逐项先取得对应治理决定（尤其 E-4 scope 语义、E-7 授权字段集、E-9 outcome 入口平面），
     再以最小范围实现并独立 commit（本阶段不做）
```

---

## 22. 本轮未做 / 未触碰（边界声明）

```text
NOT DONE：未执行 R8 #8 / 未 reserve / 未 submit / 未调用任何 order endpoint / 无资金动作
NOT DONE：未创建 Candidate / EvidencePackage / CertificationDecision / Authority /
          StrategyDecision / TradeIntent / C07 / C08 / 真实订单
NOT DONE：未修改任何代码、测试、配置、Frozen Zone、历史 artifact
          （r1 / r2 / r3、Attempt #1–#7、EconomicSample、QualificationResult、
           历史 governance decisions 均保持 immutable）
NOT DONE：未修改阈值 / sample_count / canonicalization / aggregate 定义
NOT DONE：未 commit、未 push（本轮唯一写入 = 本报告文件，保持 untracked，
          与 predecessor 的记录方式一致）
NOT RUN：full pytest（本轮指令 §33 明示不要求重跑；沿用上一轮 7159 passed / 22 failed 记录）
NOT AVAILABLE：ruff（仓库未安装、无配置，未伪造结果）
```

---

## 23. 终态

```text
STATE = BLOCKED

Blocker: strategy-driven live 主线的多个工程断点（非单一文件）
  E-1 / E-2 / E-3 / E-5 / E-6
      application/{candidate_formation, evidence_binding, production_strategy_authority,
                     production_strategy_decision}.py
      —— canonical producer 存在，但没有 operator / runtime 入口
  E-4  application/production_strategy_registry.py（缺 scope 5 项 + granted_at）
  E-7  production 执行授权 artifact 不存在
  E-8  application/readiness/small_live_readiness.py（readiness 结构性 FALSE）
  E-9 / E-10 / E-11
      layer5_execution/pipeline.py（bridge 镜像仅 paper）·
      contracts/economic_sample.py（identity 无 strategy provenance）·
      application/post_trade_closure.py（strategy_outcome 无消费者）
  E-12 Certification 工件根不唯一

Observed: 见 §17 逐项（file / observed / why blocks / required correction）

Why it blocks: 上述断点使
  「合法 Candidate → CERTIFIED → ACTIVE Authority → canonical StrategyDecision →
    TradeIntent → C07 / C08 → 真实执行 → Execution Truth → EconomicSample →
    Evaluation → Evolution」
  无法在「无人工手写工件、无新增代码、无新增治理语义」的前提下端到端成立

Required engineering correction: 逐项最小实现（须先取得 §18 对应治理决定；
  不得由 agent 自行发明 scope / 授权字段 / outcome 入口平面）

并列 HUMAN GOVERNANCE GATE（同样必须由人类决定）：
  HG-A Measurement → Candidate · HG-B Certification 批准语义 ·
  HG-C Authority 授予与 scope · HG-D StrategyDecision 定位与产生主体 ·
  HG-E 是否需显式批准工件 · HG-F Real Mainnet 授权 + REAL_TRADING_ELIGIBLE 开启路径 ·
  HG-G production economic closure · HG-H P5 continuity（新 day-0 / WAIVE）·
  R8 #8 真实测量续跑

停止点：本报告即为 Human Gate 的输入；不越权、不修语义、不下单、不 commit、不 push。
```
