> `DRAFT — NOT APPROVED — PHASE 1 AUDIT OUTPUT`

# Contract and Authority Boundaries — 2026-10-13

## 1. 身份/指纹体系(源码核验)

| 对象 | 指纹 | 定义位置 | 消费 |
|---|---|---|---|
| EvidenceIdentityV1 | substrate 内容 canonical digest | `evidence_identity.py:121-139` | candidate.evidence_identity_fingerprint(form_candidate:68);produce candidate↔identity 校验(:259-263) |
| EvidencePackage.evidence_fingerprint | sealed payload sha256,**= package_id** | `evidence_package.py:158-165` | certification.evidence_fingerprint;produce :266;authority record |
| CandidateProvenanceBinding / CanonicalEconomicBinding | candidate↔package↔run/sequence/ledger 权威 join | `candidate_provenance.py` / `evidence_binding.py` | M06 Plan A lineage(gate :53-59 修正后) |
| CertificationDecision | decision_id/fingerprint(canonical payload) | `certification_decision.py` | M06 gate、authority grant、produce |

**关键关系(Plan A 修正后):** identity ≠ package(by design);权威关联经 binding artifact 验证(M06 gate :53-59 修正版)。

## 2. 权威边界(逐段核验)

| 边界 | 权威 | fail-closed 证据 |
|---|---|---|
| Evidence binding | produce_from_evidence(:210-306 全量校验) | TRACE/BINDING/SUBSTRATE/PACKAGE_MISMATCH 系列错误 |
| M06 authority gate | `production_authority_gate.py`(Plan A binding-based lineage)+ truth set(EconomicQualified/ExecutionFeasible .verdict=PASS) | AUTHORITY_EVIDENCE_* 系列错误 |
| StrategyDecision 持久化 | produce(校验先行,C06 probe,:84-149)+ Store.write | CONTENT_ALREADY_CANONICAL / PROVENANCE_INVALID / PERSISTENCE_FAILED |
| TradeIntent 产出 | C06 adapter(sole canonical owner) | CANONICAL_TRADE_INTENT_ERROR 系列 |
| D7/C08 执行授权 | production_execution_authority(production_auto_confirm_forbidden;pending intent 二次读取) | C08_* 系列 |
| 引擎 regime | RegimeEngineV3(决策时同源派生,R1 待签署) | REGIME_UNDETERMINED(适配层)/REGIME_UNSUPPORTED(引擎) |
| 风险上下文 | build_risk_context_from_account(账户权威透传;total 语义 HD-08 待签) | ENGINE_RISK_TOTAL_EQUITY_UNKNOWN/INVALID |

## 3. 真相分离(Research/Economic/Execution)

- Research 真相:AlphaEvidence/expected economics(Research-owned,canonical_expected_economics.py 文档化);
- Execution 真相:layer5 Frozen Zone(OMS/fills/positions);
- EconomicSample:三费未闭合前 partial(HG-11 遗留);
- 已有防线:canonical_expected_economics 明确"must never be presented as realized execution truth"(:15-17)。

## 4. 会造成多 DEV 返工的语义冲突(已识别)

1. ~~M06 identity/package 等式冲突~~(已按 Plan A 修正并测试);
2. equity 语义(free vs total)——HD-08 签署前 build_risk_context_from_account fail-closed;
3. regime 权威来源(R1 待签署)——签署前不接入真实数据流;
4. StrategyDecisionStore 先写后验窗口(P1-1,recon 审计遗留)——需 owner 确认修复方向。

## 5. 置信度

以上全部 **Confirmed**(源码+测试本轮核验);无 Hypothesis 级结论混入。
