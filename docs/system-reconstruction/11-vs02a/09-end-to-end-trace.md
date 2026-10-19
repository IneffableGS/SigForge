# End-to-End Trace（§17，每问号填具体函数）

```text
Binance Historical Data
  → CcxtOHLCVSource.fetch（sources/ohlcv.py）/ public_binance.py
  → DatasetIdentity（contracts/dataset_identity.py）+ byte identity（L1 已 CLOSED）
  → ReplayManifest（contracts/l1_replay_manifest.py，本地源）
  → build_canonical_research_run（hg13_research_run_builder.py）→ ResearchRunStore
  → ? 缺：Run 完成→OOS points→Evidence 的生产编排（函数有：compute_measured_edge/validate_alpha_evidence；调用者仅 tests + production_evidence 读路径经 EvaluationLedger）
  → AlphaEvidence（evidence_validation.py）→ EvidenceIdentityV1（evidence_identity.py:22）
  → ? 缺：criterion artifacts（oos/robustness/replication/multiplicity 冻结文件）的真实产出进程
  → qualification_result_producer:101 → QualificationResult → store
  → form_candidate:20（candidate_formation.py）→ registry + lifecycle FORMED
  → build_evidence_package_from_alpha_evidence → EvidencePackage
  → ? 缺（RED）：build_canonical_economic_binding 需 ledger 真实 fills 行（当前零）→ 否则 BINDING_VERIFICATION_FAILED（HEAD 行为正确）
  → evaluate_certification:58 → CertificationDecision（可诚实 NOT_CERTIFIED）
  → authority.grant（需人类 granted_by）→ ACTIVE Authority
  → registry.resolve_identity_version → StrategyDefinition
  → VS-01A from_evidence（confidence+econ）→ StrategyDecision → VS-01B
```

三个 `?` 即 VS-02B 范围（见 11）。
