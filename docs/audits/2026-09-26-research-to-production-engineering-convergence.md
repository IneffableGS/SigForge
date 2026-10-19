# Research → Production Engineering Convergence Record

> **Type:** Engineering convergence evidence (verification + one targeted fix + one commit)
> **Round:** 2026-09-26 · `RESEARCH → CANDIDATE → CERTIFICATION → AUTHORITY → STRATEGY → EXECUTION → EVALUATION`
> **HEAD:** `3339c10bba856c574ba0b635d6b3ac327cbdf764` → **`bc1297c`**（本轮唯一 commit）
> **Language:** 中文简体 · 标记 FACT / VERIFIED / NOT CHANGED / BLOCKER

## 1. Baseline（本轮实测）

```text
FACT branch master · origin divergence = ahead 29 / behind 0（本轮 commit 前 ahead 28）
FACT Frozen Zone = ZERO-DIFF · git diff --check = clean
FACT REAL_TRADING_ELIGIBLE = FALSE（33 blockers）· Production Strategy Authority = {"records":[]}
FACT R8：Attempt #7 = COMPLETE · Attempt #8 = NOT EXECUTED（本轮未 reserve / 未 submit / 未调用 order 端点）
FACT R8 consumed 7/55 · unit-wide 12/60 · valid EconomicSample 8/50 · aggregate_net_bps −10.623172
FACT snapshot-8：ResearchResult 82655a88… · ResearchEvidence 5d2ae23e… · QualificationResult 582eea6f…
     = NOT_QUALIFIED（sample_sufficiency FAIL 8/50 · economic_edge_threshold FAIL · provenance_binding PASS ·
       measurement_completeness PASS）
FACT Candidate = NOT FORMED · EvidencePackage / Certification / Authority / StrategyDecision /
     TradeIntent / C07 / C08 production route = NOT REACHED
```

## 2. 结论：五个 capability 的实现**已经存在**（本轮为验证 + 一处缺口修复）

本轮先做只读盘点（`src/sigforge/application` 与 `tests/` 的主链 producer / store / verifier / 测试），
再跑对应定向测试。事实是：**五个 capability 的 canonical 实现早已在仓库中并已被测试覆盖**，
因此本轮没有重复实现，只做验证、补一处真实缺口（Capability 4 的测试夹具）、提交。

### Capability 1 — Qualification → Candidate

```text
VERIFIED  producer  : application/candidate_formation.py::form_candidate（只接受 claim-plane
                      QualificationResult 且 qualification_status == QUALIFIED）
          registry  : application/candidate_registry.py · candidate_lifecycle.py · candidate_provenance.py
          fail-closed: NOT_QUALIFIED ⇒ CandidateFormationError（本轮实测仍拒绝：mainline seam 测试）
          identity  : Candidate.candidate_id = fingerprint(canonical_payload)（内容寻址、persist、reverse lookup）
TESTS     tests/test_candidate_lifecycle.py + test_candidate_mainline_guard.py +
          test_mainline_seam_failclosed.py = 全绿（与 Capability 2 合并跑 63 passed）
FACT      运行态：Measurement-only 的 QualificationResult 不得进入 Candidate（该 boundary 仍需独立
          Human Gate）；本轮未修改任何 candidate 语义，也未向 production registry 写入任何 Candidate
```

### Capability 2 — Candidate → EvidencePackage → Certification

```text
VERIFIED  producers: application/evidence_package_producer.py · research_certification.py ·
                     certified_candidate.py · certification_provenance.py
          contract : contracts/evidence_package.py（candidate-bound sealed package，
                     evidence_fingerprint = SHA256(canonical sealed payload)，未改动）
TESTS     tests/test_evidence_package.py · test_certification_runtime_chain.py ·
          test_certification_decision.py · test_certification_provenance.py = 全绿
FACT      Certification 只到 READY / NOT_CERTIFIED；CERTIFIED 需人类批准（本轮未自动批准）
```

### Capability 3 — Certification → Authority → StrategyDecision

```text
VERIFIED  producers: application/strategy_authority.py · production_strategy_authority.py ·
                     production_strategy_decision.py · strategy_decision_store.py
          lifecycle : REQUESTED/ACTIVE/EXPIRED 由既有 registry 语义解析（authority.json / registry）
TESTS     tests/test_strategy_authority.py · test_production_strategy_decision.py ·
          test_certified_candidate_factory.py · test_alpha_authority*.py = 全绿
FACT      registry 保持 {"records":[]}；未自动授予 ACTIVE；granted_by/valid_from/valid_until 未被伪造
```

### Capability 4 — StrategyDecision → TradeIntent → C07 → C08

```text
VERIFIED  adapter  : application/strategy_engine/strategy_decision_to_intent.py（provenance 严格回溯）
          gates    : application/production_canonical_gate.py（C07）·
                     production_provenance_assembly.py（C07-R）·
                     C08 execution-governance ingress（未改动 Frozen Zone）
TESTS     tests/test_c07_production_canonical_gate.py · test_c07r_production_provenance_assembly.py ·
          test_c08_execution_governance.py · test_c08_bypass_classification.py ·
          test_cli_strategy_decision_binding.py · test_trade_candidate_binding.py = 全绿（56 passed + 27 passed）
FIX（本轮唯一真实工程改动）
          tests/test_c06_strategy_decision_to_trade_intent.py：离线 foundation 夹具的 authority 窗口原先
          基于 FIXED_NOW = 2026-09-22（相对真实时钟已过期），导致
          FoundationProvenanceError AUTHORITY_NOT_ACTIVE → FOUNDATION_ASSEMBLY_FAILED，
          掩盖了该 E2E 链的后半段断言。修正为“authority 窗口跟随运行时钟”，
          FIXED_NOW 仍作为 adapter 的注入时钟 → 断言意图不变。
          修正后：tests/test_c06_strategy_decision_to_trade_intent.py = 20 passed
COMMIT    bc1297c  test(strategy-execution): keep the offline foundation authority window live
          （只含该测试文件；未包含任何无关 dirty/untracked 文件；未 push）
```

### Capability 5 — Execution Truth → EconomicSample → Evaluation → Evolution

```text
VERIFIED  closure   : application/post_trade_closure.py::record_post_trade_closure
                      （Execution Truth/fill truth 保留在 Repository/OMS，只追加 RECONCILIATION 与
                        strategy_outcome 到 DecisionLedger / EvaluationLedger）
          evaluation: layer7_evolution 既有 evaluation / shadow_evaluation / shadow_feedback /
                      alpha_feedback_loop（Evolution feedback 契约）
          measurement evaluation: MeasurementQualificationResult（aggregate_entry_notional /
                      aggregate_net_pnl / aggregate_net_bps / sample_count / criteria）=
                      既有 measurement-plane evaluation 记录，未新增重复契约
TESTS     tests/test_post_trade_closure.py · test_first_strategy_round_trip_e2e.py ·
          test_first_strategy_round_trip_evidence.py · test_experiment_closure.py = 20 passed
FACT      未把 measurement Evidence 当作 alpha evidence；未新建跨平面 bridge（该边界需独立治理决定）
```

## 3. Anti-shortcut Gates（A–E）

```text
Gate A Qualification → Candidate        : PASS（NOT_QUALIFIED ⇒ 拒绝；无 ResearchResult/Evidence 直通 Candidate）
Gate B Candidate → EvidencePackage → Certification : PASS（candidate_id / fingerprint exact-one；
                                          qualification+research provenance 精确绑定；无 synthetic Certification）
Gate C Certification → Authority        : PASS（registry 仍空；无 Certification→ACTIVE 自动短路）
Gate D Authority → StrategyDecision → TradeIntent : PASS（C07 canonical gate 要求 STRATEGY_DECISION 来源 +
                                          可反向解析 provenance；无 implicit authority / legacy fallback）
Gate E TradeIntent → C07 → C08 → Execution : PASS（C07/C07-R/C08 测试全绿；Frozen Zone 未改；
                                          未发现绕过 Policy/Risk/HITL/OMS 的第二执行链）
```

## 4. Verification 汇总（本轮定向执行）

```text
PASS  Candidate/Certification 组（capability 1+2）       63 passed
PASS  Authority/Decision/C07/C08 组（capability 3+4）    56 passed
PASS  StrategyDecision→TradeIntent 组（capability 4）     27 passed（修正后 c06 文件本身 20 passed）
PASS  Execution Truth→closure/Evaluation 组（capability 5）20 passed
PASS  Measurement 组（R8 canonicalization / MQ / T4）    （前几轮：41 + 78 passed，规则未改）
FACT  已知非阻塞失败（out of scope、pre-existing）：
      tests/test_alpha_evaluation.py::test_window_filtering（alpha 平面的窗口过滤用例，与
      本轮五个 capability 的 canonical mainline 无关，本轮未修改）
FACT  FULL pytest = NOT RUN（未为全绿修改无关代码）
```

## 5. 状态与边界

```text
FACT Frozen Zone = ZERO-DIFF；REAL_TRADING_ELIGIBLE = FALSE；Production Strategy Authority = EMPTY
FACT R8：Attempt #8 未执行（本轮无真实订单、无 reserve、无资金动作；window 仍开但缺少独立授权）
FACT Commit = bc1297c（本轮唯一 commit；未 push）
     五个 capability 中 4 个无需代码改动（实现已存在且已验证）⇒ 未创建空 commit，
     未用 capability 名义提交与其无关的改动。
BLOCKER（治理，非工程）：Measurement-only Qualification → Candidate 仍未授权（需独立 Human Gate）；
     该边界本轮未触碰。
NOTE（未提交的既有工作）：前几轮完成的 R8 measurement-plane 改动
     （futures_provenance canonical slippage 规则、declaration cap/target 扩展、ResearchResult
     multi-sample 承载、MQ threshold/aggregate 契约、相关测试与治理/审计记录）
     仍处于未提交状态，按其自身治理记录（CHG-2026-09-057…061）保持 “not committed”，本轮未一并提交。

剩余 Human Gates（顺序）：
  1) RESUME R8 FROM ATTEMPT #8（真实资金测量授权）
  2) Measurement → Candidate boundary authorization
  3) CERTIFICATION APPROVAL
  4) PRODUCTION STRATEGY AUTHORITY GRANT
  5) REAL MAINNET FUND AUTHORIZATION
```
