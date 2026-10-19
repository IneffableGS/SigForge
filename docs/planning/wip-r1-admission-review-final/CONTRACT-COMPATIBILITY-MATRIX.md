# Contract Compatibility (DRAFT — NOT APPROVED)

B1: remote resolve has _resolve_research_requirement_values + resolve_research_requirement_reference (post-hoc exact-ref check: requirement.requirement_id != requirement_id -> MISMATCH); R1 has inline requirement_id selection (NOT_FOUND/AMBIGUOUS/HYPOTHESIS_MISMATCH) + market/admission_path/lock_path/caller_lock_sha256. Verdict: INCOMPATIBLE without human decision — two requirement_id semantics + unverifiable caller/lock triple (duplicate authority source risk).
B2: coordinator delegates to produce_canonical_strategy_decision_from_evidence (absent in origin/master code; remote has produce_canonical_strategy_decision + evaluate_strategy_authority + decide_with_canonical_authority MISSING too). Verdict: BLOCKED — NO NEW EVIDENCE beyond ImportError.
ResearchIntent +3 fields: new domain identity surface -> REDESIGN/DEFER, needs authority-contract owner.
fetch_bars/persist_dataset/build_entry_run +market: adapter-level, REDESIGN if market helpers adopted.
