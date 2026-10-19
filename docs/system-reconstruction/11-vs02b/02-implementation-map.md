# Implementation Map

唯一新模块：`src/sigforge/application/research_foundation_run.py`
（G1 orchestration + G2 artifacts + G4 run-root；约 500 行）。

复用（零修改）：CcxtOHLCVSource / build_dataset_identity / ReplayManifest /
HypothesisMappingStore / build_research_run / ResearchRunStore /
compute_measured_edge + _edge_stats / validate_alpha_evidence /
EvidenceIdentityV1 / build_qualification_result / HypothesisRegistry(H03) /
build_canonical_economic_binding + verify（G3 验证用）。

关键诚实设计：
- run_kind = HISTORICAL_REMEASUREMENT（治理枚举值，非发明）。
- research_unit_ref = H03-direct-no-unit；lock_sha256 = NO-UNIT-LOCK 声明文档 sha（机械完整性，禁读作 LOCK）。
- production_hypothesis_id = no-production-counterpart（run-local mapping 记录，无生产对应即明说）。
- evidence_type = RESEARCH_OOS_EDGE（声明型；永不 DIRECTIONAL_TRADE_EDGE，HG-04/P0-5）。
- cycles = run-chronological thirds（非治理 35d 窗口，artifact 内明示）。
- multiplicity m=1 Holm vacuous（factor 1.0，明示）。
- claim INSUFFICIENT（claim_insufficiency.json 指纹背书）→ Qualification INSUFFICIENT → 无 Candidate（§10）。
