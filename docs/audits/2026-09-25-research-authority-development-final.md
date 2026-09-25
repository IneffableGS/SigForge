# Research → Authority Development Convergence — FINAL

> **Type:** Development evidence + final fact audit (this round implemented the HG-2 Option A producer seam; nothing deployed, no authority granted)
> **Date (UTC):** 2026-09-25T13:20Z (local 21:20)
> **Baseline HEAD:** `e458222b53bb6f26913bd720153457ba437afb7e` — unchanged, no commit, no push
> **Language:** 简体中文 · 标记 FACT / INFERENCE / UNKNOWN / HUMAN DECISION

## 1. Baseline

```text
FACT HEAD e458222b… · master · 0 behind / +3 ahead · staged 0 · unstaged 49（既有）· untracked 360 → 362
FACT Frozen Zone = ZERO-DIFF · REAL_TRADING_ELIGIBLE = FALSE（33 blockers）
FACT D-JEV-07 T2 · D-JEV-08 QUARANTINE · D-JEV-09-P1/P2/P3 COMPLETE · D-JEV-10/11 APPROVE-PROPOSAL · D-JEV-12 NOT AUTHORIZED · RCS-16 NOT AUTHORIZED
FACT D-RC-02 = Option A（已实现/已验证）· HG-2 = Option A（本轮据此实现 producer seam）· D-RC-01 = HUMAN INPUT REQUIRED（仍未提供真实值）· D-RC-03 = NOT STARTED
FACT registry 未变（4883528CA98BC442，1 行）· sample1 未变（753571454BE6151B）· strategy_registry.json 未变（5017AA017E7F29DE，records=[]）
```

## 2. Development changes（本轮）

```text
MODIFIED src/sigforge/application/research_result_adapter.py
         sha256 319C2DD603FC3BCB50DD1A998B89F7576A21F0ED9368854C0F066B7F8185137A · 10751 B
         新增 research_result_from_economic_measurement(...)（HG-2 Option A producer seam）
         + ECONOMIC_EDGE_METRIC_FIELDS；既有 research_result_from_validation_run 未改动
NEW      tests/test_research_result_economic_adapter.py
         sha256 756ABD957236B2206173F1508833914DC1F4A2C39E956087A7FFC91A04C21A70 · 11260 B · 23 tests
NEW      tests/test_research_to_evidence_economic_integration.py
         sha256 23CE3E190A68DC318ACF654A37F8D85260E584A4D6E6BEA3253E40903AA9D535 · 5788 B · 3 tests
NEW      docs/audits/2026-09-25-research-authority-development-final.md（本记录）
FACT 未修改：任何 contract schema · Frozen Zone · C06/C07/C08 · EvidencePackage/Certification 语义 · registry · 任何 immutable artifact
```

### 2.1 producer seam 的无损映射规则（HG-2 Option A）

```text
FACT identity 字段全部来自已验证 ResearchRun：research_run_id · research_unit_ref · hypothesis_ref（= run.hypothesis_identity.research_hypothesis_ref）· dataset_identity_fingerprint（= run.dataset_identity.dataset_identity_fingerprint）
FACT edge_metrics = 单个 COMPLETE EconomicSample 的 canonical economics_payload() 数字子集（entry_notional/gross_pnl/fee/slippage/funding/net_pnl/net_bps）——不重算、不改名（event id 属 provenance，不进入 metric 映射）
FACT 明确不进入 payload（真实 economic artifact 无此事实，禁止零填/伪造）：ic_mean / normalized_ic_mean / ir / sharpe / max_drawdown / calmar = None；returns_ref / returns_fingerprint / window_returns_source / oos_artifact_refs / measurement_source_fingerprint = 空；injected_measurement = False；measurement_status = MEASURED
FACT validation_trace_ids / validation_contract_ref / producer_identity = caller 显式声明（不派生）
FACT producer_identity / produced_at_utc = metadata，不进入 identity（测试已断言）
FACT fail-closed 代码：UNIT_MISSING · RESEARCH_UNIT_NOT_LOCKED · UNIT_BINDING_MISMATCH · LOCK_BINDING_MISMATCH · DATASET_BINDING_MISMATCH · RUN_SEQUENCE_BINDING_INVALID · NO_COMPLETE_SAMPLE · SAMPLE_UNIT_MISMATCH · SAMPLE_LOCK_MISMATCH · SAMPLE_DATASET_MISMATCH · SAMPLE_HYPOTHESIS_MAPPING_MISMATCH · SAMPLE_ECONOMIC_UNIT_VERSION_MISMATCH · SAMPLE_NOT_REAL_EXCHANGE_FILL · VALIDATION_TRACE_REQUIRED · VALIDATION_CONTRACT_REF_REQUIRED · PRODUCER_IDENTITY_REQUIRED · EDGE_METRICS_AGGREGATION_UNDEFINED
INFERENCE aggregation 语义未被任何既有 contract 定义 ⇒ >1 COMPLETE 样本时 fail closed（未自行发明 mean/CI 聚合）；真实 50 样本场景需单独裁定
```

## 3. ResearchRun

```text
FACT 真实 BM-EDGE-FUTURES-ROUNDTRIP-1 的 ResearchRun 仍不能形成：build_research_run 首步 mapping_store.validate → 注册表无该行 ⇒ HYPOTHESIS_MAPPING_INVALID（以真实 registry 复现，测试固化）
FACT 真实 run identity 本身可独立复现（c3c8060a…，上轮 MATCH），但缺 mapping 不得绕过
UNKNOWN Human 提供 D-RC-01 三值后才能形成真实 ResearchRun
```

## 4. ResearchResult

```text
FACT 真实 ResearchResult 仍 = MISSING（disk scan 0）；原因 = 上游 ResearchRun 被 D-RC-01 阻断
FACT producer seam 已实现并通过测试：同一 fixture world 多次 materialize → 同一 research_result_id
     （观测示例 research_result_id = 942edd9192d0dcfddabed203d800b37bf4799174c219b626dad7df250bf2f1f3）
FACT 身份敏感性：validation_trace_ids 变化 → id 变化；producer metadata 变化 → id 不变（测试断言）
FACT store round-trip：ResearchResultStore.save → find_by_id → id 与字段完全一致（测试断言）
```

## 5. ResearchEvidence

```text
FACT 由既有 build_research_evidence(research_result_id, result_store=...) 投影；evidence.research_result_id == result.research_result_id（exact-one anchor，测试断言）
FACT ResearchEvidence ≠ ResearchResult：只引用 result identity，不复制语义
FACT 真实 ResearchEvidence 仍未材料化（上游缺失）
```

## 6. DecisionArtifact

```text
FACT 复用 P2 真实产物 decision_fingerprint = ea81378545be12324244816efabe0b83192282f8bb9f4c258231c465bf55cfed（本轮未重建；测试中从存储 observation 离线重建并断言指纹不变）
FACT 经 P3 seam attach_decision_artifact 附着成功：evidence_fingerprints["jev_decision_artifact"] == 该指纹；oos_artifact_refs["jev_decision_artifact_ref"] == response_ref
FACT 附着 identity-bearing：attach 后 ResearchEvidence id 变化（测试断言），原对象不变
```

## 7. Gate B

```text
FACT 针对 fixture 链条执行：断言 无 identity substitution（result→evidence→attachment 三段 anchor 全等）· 无 measurement mutation（edge_metrics 原样、injected_measurement=False）· 无 DecisionArtifact substitution · 无 Jev authority leakage（evidence 无 qualification_status / candidate_ref 属性）
FACT producer 模块无文件名/时间戳/glob 驱动的 identity 派生（源码审查 + 测试）
UNKNOWN 真实链条的 Gate B 仍 = NOT REACHED（等 D-RC-01）
```

## 8. Qualification

```text
FACT 用既有 build_qualification_result 在 fixture 链条上真实执行（未预设结果）：criterion_artifacts = {} · claim_status = CLAIMED · unit lock 已提供 → 真实输出 qualification_status = NOT_QUALIFIED，criterion_results = {oos: NOT_RUN, robustness: NOT_RUN, replication: NOT_RUN, multiplicity: NOT_RUN}
FACT 阈值对照：sample1 COMPLETE 样本数 = 1 · certification_min_samples = 50 · valid_sample_target = 50 · attempt_cap = 60（BM-AUTH-2）
INFERENCE 真实路径即使 D-RC-01 解决，现有证据预计得到 NOT_QUALIFIED / INSUFFICIENT（由 producer 对真实 criterion artifacts 判定，不由 agent 预设）；要 QUALIFIED 需继续采集真实样本（新授权）
```

## 9. Candidate

```text
FACT Candidate = NONE（Qualification ≠ QUALIFIED ⇒ 不进入 form_candidate）
FACT 未以 ResearchEvidence / DecisionArtifact / EconomicSample 直接形成 Candidate
```

## 10. EvidencePackage

```text
FACT EvidencePackage = MISSING：既有 produce_bound_evidence_package 需要 candidate_id ⇒ 前置不存在
FACT 既有已知缺口：window_returns_source 为空时设计文档要求 MISSING_WINDOW_RETURNS_SOURCE；economic 线没有该 artifact，真实链条推进时会在此暴露（不得以零值/占位补足）
```

## 11. Certification

```text
FACT Certification = NOT RUN（无 Candidate / EvidencePackage）
FACT 未修改 EvidencePackage schema、Certification semantics、C06/C07/C08、M2 closure 语义
```

## 12. Authority

```text
FACT Production Strategy Authority = EMPTY；config/production/strategy_registry.json 未修改（69 B，records=[]）
FACT 未创建/授予任何 ACTIVE authority，未以 registration 之名写入
```

## 13. StrategyDecision

```text
FACT = MISSING（需 ACTIVE authority）；未创建 synthetic decision、未用 implicit authority / legacy resolver fallback
```

## 14. TradeIntent

```text
FACT = MISSING（需 StrategyDecision + C06 路径）；未修改 IntentSource 枚举、未绕开 C06/C07/C08、未新建执行链
```

## 15. C07 / C08

```text
FACT C07 = NOT REACHED · C08 = NOT REACHED（上游不存在）；未修改其 CLOSED / AUTHORIZED 语义
```

## 16. Mainnet readiness

```text
FACT = NOT REACHED；未开启 live_confirmation、未提交任何 Binance 订单、无真实资金动作、REAL_TRADING_ELIGIBLE 仍 = FALSE
```

## 17. Verification

```text
FACT targeted tests（本轮实跑）：
  tests/test_research_result_economic_adapter.py ................................ 23 passed
  tests/test_research_to_evidence_economic_integration.py ....................... 3 passed
  tests/test_research_unit_resolver_compatibility.py ............................ 8 passed
  既有相关（test_m2_research_result / _result_store / _evidence_boundary / _research_evidence_provenance /
  test_economic_producer_gate / test_hg01_evidence_boundary / test_decision_artifact_evidence_attachment）… 103 passed
FACT ruff --select F821,F401（本轮改动文件）→ clean
FACT governance：architecture_boundary = PASS · frozen_zone_integrity = PASS（run_id 20260925T125542Z）
FACT full pytest：NOT RUN（按指令不为此扩大范围；targeted 全绿）
```

## 18. Remaining Human Gates

```text
HG-1  D-RC-01：research_hypothesis_ref / production_hypothesis_id / effective_version（真实值）；必须使 mapping_fingerprint == 186f2cde25140a38cab26cbbbbf110341d1f3bdb27e5cc4299bde885e21beccb；不符时需裁定「4 个工件的指纹链 vs 声明值」谁生效。获批后由 agent 机械登记。
HG-2  若真实链条要 materialize >1 COMPLETE 样本：裁定 economic edge metrics 聚合规则（当前 n>1 fail closed）
HG-3  真实样本采集授权（若要 QUALIFIED；BM-AUTH-2 范围之外）
HG-4  Certification approval（未来出现 READY 的 CertificationDecision 时）
HG-5  Production Strategy Authority grant（status=ACTIVE / granted_by=HUMAN / valid_from / valid_until / exact-one binding）——不得由 agent 写 registry
HG-6  REAL MAINNET HUMAN GATE（symbol/side/order type/quantity/capital/risk/protection/HITL/round-trip scope/rollback）——不得自动下单
```

## 19. Blockers

```text
B1  D-RC-01 三值缺失 → 真实 ResearchRun / ResearchResult / ResearchEvidence 全部不可执行（唯一"数据"阻塞）
B2  真实链条缺 criterion artifacts + 样本量 1/50 → Qualification 预计 NOT_QUALIFIED / INSUFFICIENT
B3  n>1 economic edge metrics 聚合规则未定义（design UNKNOWN-02 残余）
B4  economic 线无 window_returns artifact → EvidencePackage handoff 会暴露 MISSING_WINDOW_RETURNS_SOURCE
B5  （非本路径）rg-05 / rcs-11 历史 lock 复用需单独裁定
```
