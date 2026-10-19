# 第四条线：Evidence

链：`evidence_pipeline.compute_measured_edge`（OosPoint→edge/CI，`_edge_stats`）→
`evidence_validation.validate_alpha_evidence`（→AlphaEvidence）→
`EvidenceIdentityV1`（桥）。

1. ResearchRun→Evidence：经由 OOS points/validation records；直接函数调用链在生产侧缺失，但在 `application/production_evidence.py` 有一条真实可用的读路径：`EvaluationLedger(data/sigforge_evaluation.db)` → `load_latest_measured_validation` → `validate_alpha_evidence` → 真实 AlphaEvidence（fail-closed，无绑定/无 store 即 None）。
2. Evidence identity：`evidence_identity.py`（fingerprint 绑定 run/sequence）。
3. 真实 measurement：底为 OOS forward returns（`compute_measured_edge`）或 ledger measured validation；输入最终可溯真实历史数据。
4. Fixture shortcut：仅 tests/；生产模块无 mock。
5. 同名 confidence：`Prediction/Research/Signal.confidence` 与 `StrategyDecision.confidence` 无跨层绑定（HG-D-1 已确权；VS-01A producer 只消费 edge 统计量）。
结论：Evidence 环 YELLOW——真实读路径存在（evaluation.db 依赖），缺“ResearchRun 完成即产出 Evidence”的生产编排。
