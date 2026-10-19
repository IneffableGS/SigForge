# Evidence Production（G1）

新 orchestration：fetch → persist → identity/truth → manifest → mapping（run-local）
→ build_research_run（非 admission entry；L2 admission 进程仍缺）→ measure →
compute_measured_edge（复用）→ validate_alpha_evidence（run-scoped record，
window_returns 键、trace 指纹、horizon 6）→ AlphaEvidence → EvidenceIdentityV1。

修过的真实 bug（run 中发现）：dataset_window 键 first/last + ISO 时间；
replay_source POSIX 路径；run_kind 用治理枚举；record 键 window_returns；
identity evidence_type 非空（RESEARCH_OOS_EDGE）。
