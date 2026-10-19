# Architecture Reality Map

## L0 / Truth / Identity — GREEN（已实现+已验证为主）

- L1 provider identity / clock（utc_drift NTP<=1.0s，exchange serverTime 缺陷已删）/ dataset identity kinds/state/truth / replay manifest / research requirement / L1->L2 eligibility：contracts/l1_*.py + layer1_data + governance checks config_invariant。
- 证据：`src/sigforge/contracts/l1_*.py`，`src/sigforge/layer1_data/sources/bookticker/utc_drift.py`，CHG-2026-09-014。

## Research — YELLOW（合约全，producer 缺口）

- ResearchRun（含 hg13 builder + store，HEAD 未提交修改正在加 binding deferral 语义）、ResearchUnit admission（Tier1 BOUNDARY_ONLY / Tier2 FROZEN，Decision A）、EvidenceIdentityV1（SG-01）、EvidencePackage producer、evidence_binding（CanonicalEconomicBinding）。
- Owner：Research 拥有 ResearchRun/Evidence；Candidate formation 拥有 Candidate 装配；Certification 拥有 CertificationDecision。
- 缺口：confidence 无 canonical producer（见 HG-D-1）；17bps carrier 未实现（HG-C1-1 仅方向）。

## Qualification — YELLOW

- QualificationResult + measurement-only 分支（R8 canonical slippage rule）+ measurement qualification aggregate/threshold。
- Qualification-backed criteria（oos/robustness/replication/multiplicity）无 QualificationResult 引用即 NOT_RUN（fail-closed，research_certification.py:33-36,84-86）。
- 证据：`src/sigforge/contracts/qualification_result.py`，`measurement_qualification_*.py`。

## Candidate — YELLOW

- Candidate 合约 + formation + registry + lifecycle（FORMED）+ provenance binding（CandidateProvenanceBinding）。
- C06 要求 authority ACTIVE + candidate_lifecycle FORMED，否则拒绝（strategy_decision_to_intent.py:264-267）。

## Certification — GREEN/YELLOW 边界

- CertificationDecision（decision_id=fingerprint(canonical_payload)，immutable）+ research_certification.evaluate（阈值 ci_low>=22bps / n>=50 / net>0 不可放宽）+ canonical economic binding precondition（HEAD 9d9eea3，BindingVerification PASS -> Criteria）。
- Owner：Certification 为唯一终审（DEC-CERTAUTH）。Binding 是 precondition，不是第七 criterion（HG-P0-5）。
- 证据：`src/sigforge/contracts/certification_decision.py:13-74`，`src/sigforge/application/research_certification.py:114-129`。

## Production Strategy Authority — GREEN（合约+store）

- ProductionStrategyAuthority + registry + strategy definition registry（exact-one ref）+ authority window/expiry。
- `src/sigforge/application/production_strategy_authority.py`，`strategy_definition_registry.py`。

## StrategyDecision — RED（主线断点）

- StrategyDecision（strategy_engine/contract.py:146-245，confidence identity-bearing）+ StrategyDecisionStore（write 不校验 confidence:42-51）+ canonical producer（production_strategy_decision.py:105-124 先写后验）。
- C06（StrategyDecisionToTradeIntentAdapter，sole canonical owner）required 含 confidence（:154-169），恒 None 即 STRATEGY_DECISION_PROVENANCE_INCOMPLETE。
- Legacy：intent_adapter.strategy_decision_to_intent 含 `confidence or Decimal(0.5)`（:72），legacy helper 非 C06 producer；LegacyPortfolioDecisionAdapter 显式 LEGACY_UNVALIDATED。
- 证据：HG-D-1 Q1=B（Strategy Decision semantic），Q2=F1（禁止 fallback，缺失 fail-closed），Q3=YES（producer/formula 未裁决）。

## Execution（C06/C07/C08 -> OMS -> Binance）— GREEN（脊柱）/ RED（真实闭环未通）

- C06：StrategyDecisionToTradeIntentAdapter（D7 authorization 必需，attempt ledger 消费计数，symbol scope 一致）。
- C07：production_canonical_gate（仅 admit 可经 C06 逆解析的 TradeIntent）+ production_provenance_assembly（C07 gate stores/resolvers）。
- C08：c08_execution_classification（alternate seams 分类）+ production_execution_authority（pending intent identity 不变 + pipeline configured 检查）。
- OMS：layer5_execution/oms.py（OrderManagementSystem.execute_intent/execute_command，fee NULL 现状见下）。
- 旧链：L5 analyze/trade + freqtrade backend + native CCXT fallback（仅平仓）+ serve observation runtime（不自动下单）并存，属 GRAY，易误认。

## Venue/Economic Truth — YELLOW/RED

- EconomicSample（economic_sample_v1，lifecycle+research_unit+lock+dataset+hypothesis+economic_unit_version 为 identity；state/reason 非 identity；gross/fee/slippage/funding/net 为 measurement）。
- economic_lifecycle.build_sample_from_fills（RealFill 聚合，公式 :306-309）。
- STOP-7：Plane A（EconomicSample realized）!= Plane B（EvidencePackage 统计估计）；expected_* = Historical Research Statistic（owner Research）；CI basis = returns_bps - scalar cost；Certification economic authority = EXECUTION_TRUTH/ACCOUNTING_TRUTH/eligible DERIVED；CONSERVATIVE_MODEL != truth。
- HG-11 现状：execution_fee eligible 但 stored fills fee NULL；funding/slippage NOT_AVAILABLE。EconomicSample canonical basis YES，但完整可认证性仍受限。

## Evaluation/Evolution — BLACK/YELLOW

- layer7_evolution alpha（canonical/draft/spec/hypothesis_registry，HEAD 未提交修改中）+ evaluator + paper/shadow ledger（paper_alpha）+ alpha-report/alpha-optimize。Research 回环未闭合（无 EconomicSample->Evaluation canonical 消费证据）。

## Ownership Audit（canonical owner 一句话）

- Research/ResearchRun/Evidence：Research。Qualification：Qualification plane。Candidate：candidate_formation/registry。CertificationDecision：Certification Authority。Authority：ProductionStrategyAuthority。StrategyDefinition/Version：registry。StrategyDecision：Strategy Decision semantic（HG-D-1）。TradeIntent：C06 adapter。Authorization：D7 producer/store/verifier。ExecutionTruth：OMS/Binance fills。EconomicSample：Economic plane（STOP-7，basis YES）。Evaluation：OPEN（无 canonical owner 证据）。
