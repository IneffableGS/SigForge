# Producer Matrix（§16）

| Stage | Contract | Producer | Real Data Capable | Persistable | Canonical Consumer | Status | Evidence |
|---|---|---|---|---|---|---|---|
| Dataset | dataset_identity/kind/state/truth | CcxtOHLCVSource/public_binance/hub | YES | YES | Replay | GREEN | layer1_data/sources/ohlcv.py，hub.py |
| ReplayManifest | l1_replay_manifest | Manifest 组装（本地绑定） | YES | YES | ResearchRun | GREEN | contracts/l1_replay_manifest.py |
| ResearchRun | research_run | build_(canonical_)research_run | YES（函数级） | YES（store） | Evidence | YELLOW | hg13_research_run_builder.py；src 零生产调用 |
| Evidence | AlphaEvidence/EvidenceIdentityV1 | validate_alpha_evidence + production_evidence 读路径 | YES（evaluation.db 依赖） | YES | Qualification | YELLOW | evidence_validation.py；production_evidence.py |
| Qualification | qualification_result | qualification_result_producer:101 | PARTIAL（criterion artifacts 无产出进程） | YES | Candidate | YELLOW | producer 文件；UNKNOWN=artifacts 来源 |
| Candidate | candidate | form_candidate:20 | YES | YES（registry+lifecycle） | EvidencePackage | GREEN | candidate_formation.py |
| EvidencePackage | evidence_package | build_evidence_package_from_alpha_evidence | YES（需 gate_passed+trace） | YES | Certification | YELLOW | evidence_package_producer.py |
| EconomicBinding | binding | evidence_binding build/verify | NO（需真实 fills 行，当前零） | YES | Certification | RED | evidence_binding.py:204,255,310 |
| Certification | certification_decision | evaluate_certification（+HEAD entry） | YES（除 binding 输入） | YES | Authority | YELLOW | research_certification.py:58,370 |
| Authority | authority | grant | YES（需 CERTIFIED+人类 granted_by） | YES | StrategyDefinition | YELLOW | production_strategy_authority.py |
| StrategyDefinition | strategy_definition | registry exact-one | YES | YES | StrategyDecision | GREEN | strategy_definition_registry.py |
| StrategyDecision | strategy_decision | VS-01A from_evidence | YES | YES | VS-01B | GREEN | production_strategy_decision.py |
