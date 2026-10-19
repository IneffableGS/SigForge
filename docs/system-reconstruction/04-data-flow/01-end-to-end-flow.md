# End-to-End Flow Reality

## Research -> Production（逐段 caller/状态）

| Stage | Canonical object | Producer/Caller | Consumer | Fail-closed | Runtime 状态 |
|---|---|---|---|---|---|
| Research | ResearchRun | hg13_research_run_builder + ResearchRunStore | Evidence | sequences/replay 校验 | YELLOW：合约全，binding deferral 语义在改（未提交） |
| Evidence | EvidenceIdentityV1/AlphaEvidence | evidence pipeline/validation | Qualification/Package | integrity checks | YELLOW：无 confidence 字段（envelope :11-32） |
| Qualification | QualificationResult | qualifier（含 R8 measurement-only） | Candidate | 无 ref 即 NOT_RUN | YELLOW：部分实现 |
| Candidate | Candidate | form_candidate + registry.register | Certification | lifecycle FORMED 检查 | YELLOW：FOUNDATION 可装配（offline） |
| EvidencePackage | EvidencePackage + CanonicalEconomicBinding | evidence_package_producer + evidence_binding | Certification | Binding PASS 为 precondition（HEAD） | YELLOW：此前 binding 无生产调用，仅测试调用 |
| Certification | CertificationDecision | research_certification.evaluate | Authority | 阈值+mechanical+qualification 三重 | GREEN：entry 已 enforce binding |
| Authority | ProductionStrategyAuthority | authority producer/registry | StrategyDecision | ACTIVE 检查 | GREEN：合约+store |
| StrategyDecision | StrategyDecision | production_strategy_decision（先写后验） | C06 | fingerprint/id 防篡改 | RED：confidence 恒 None，C06 必失败 |
| Authorization | ProductionExecutionAuthorization | D7 producer/store/verifier + attempt ledger | C06 | consumed/expired 即拒 | GREEN：合约全 |
| TradeIntent C06 | TradeIntent | StrategyDecisionToTradeIntentAdapter.adapt（sole owner） | C07 | 30+ 拒绝码 | GREEN：实现强，缺上游输入 |
| C07 | admitted intent | production_canonical_gate + provenance_assembly | C08 | 逆解析失败即拒 | GREEN |
| C08/OMS/Binance | order/fill | OMS.execute_intent + exchange | ExecutionTruth | pipeline 未配置即拒 | GREEN（嶺柱）/ RED（真实 fill 未回灌闭环） |
| EconomicSample | EconomicSample | economic_lifecycle.build_sample_from_fills | Evaluation | fee NULL/slippage NA 仍可建 sample（partial） | YELLOW |
| Evaluation | - | alpha-report/paper ledger | Research | 无 canonical 消费 | BLACK：未闭合 |

FOUNDATION_ASSEMBLY 事实：`foundation_assembly.assemble_foundation` 为 offline-only C02-C05，止于 StrategyDecision，无 execution imports（docstring 明示）。即 offline 链可走到 Decision，online 生产链卡在 confidence。

## MarketData -> EconomicTruth

- Binance mainnet 行情 -> collector -> raw/canonical -> replay -> Research（L1 身份链完整）。
- TradeIntent -> OMS -> Binance -> order/fill -> record_fill/record_execution -> economic_lifecycle RealFill -> EconomicSample（逐样本 net_bps）。
- 真实性缺口：stored fills fee NULL；funding/slippage NOT_AVAILABLE（HG-11）；paper/shadow 用 mark-to-market fill_price，非 venue truth。

## 最小断点（一句话）

canonical StrategyDecision.confidence 无 producer 是 Research->Production 的最小断点；
fee/slippage/funding 真实回灌是 ExecutionTruth->EconomicSample 的最小断点。
