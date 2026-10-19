# H03 Phase-0 Decision Recording Candidate v1

> RECORDED. HUMAN APPROVED FOR RECORDING. NOT a DEC. NOT an ADR. Creates no Unit, admission, LOCK, ledger row.

> Baseline: 050e7bf5ec7f3597f35bdd6217ed73b470dd117e. Transcribed from chat rulings; Human confirmation required before any governance effect.
## HD-9 Record
Status: RECORDED
- hd_id: HD-9
- baseline_head: 050e7bf5ec7f3597f35bdd6217ed73b470dd117e
- selected_option: A
- human_decision: SigForge ResearchUnit admission must not create immutable Tier1 identity artifacts before Identity Boundary and Lineage Authority decisions are established. HD-1 defines the identity boundary. HD-2 defines lineage authority. HD-9 defines the governance ordering that protects admission from premature commitment. Preparation and discussion may occur without creating lineage or immutable artifacts. Admission drafting begins only after required Human Decisions are recorded.
- rationale: Admission is an irreversible identity commitment under RUAC s6. Identity Boundary (HD-1) and Lineage Authority (HD-2) must therefore be established before admission design is allowed.
- approver: Lyn
- decided_at_utc: 2026-10-02T17:03:00Z
- evidence_refs: H03-Final-Decision-Brief; H03-Human-Decision-Grill-Report; RUAC v1 s6
- effective_scope: H03 Phase-0 governance ordering
- follow_up: After HD-1 and HD-2 completion, proceed to downstream identity and admission design review. This decision does not authorize admission creation, LOCK creation, or implementation changes.
- outcome_handling: RUAC s7 applied by analogy only. Existing RUAC outcome semantics remain unchanged. REJECTED never re-enabled; DEFERRED re-confirm plus re-lock; SUPERSEDED preserves predecessor_ids.
## HD-1 Record
Status: RECORDED
- hd_id: HD-1
- baseline_head: 050e7bf5ec7f3597f35bdd6217ed73b470dd117e
- selected_option: B
- human_decision: SigForge adopts Family x Scope as Research Identity Boundary. HypothesisFamily is asset-independent research idea. ResearchUnit is its auditable instance under specific market, data, and evaluation constraints. Market and asset belong to ResearchUnit Scope, not HypothesisFamily Identity. Cross-market research uses separate ResearchUnits; sharing Family ID must not imply instance equivalence.
- rationale: HypothesisFamily preserves research-idea continuity across markets. ResearchUnit is the auditable instance under specific market, data, and evaluation constraints.
- approver: Lyn
- decided_at_utc: 2026-10-02T17:07:00Z
- evidence_refs: H03-Final-Decision-Brief; H03-Human-Decision-Grill-Report; RUAC v1 s2/s6/s8; Schema v1 I6-I8
- effective_scope: H03 Identity Boundary
- follow_up: After HD-2, proceed to HD-3 naming, HD-4 artifact disposition, HD-5 registry confirmation. This decision does not authorize admission creation, LOCK creation, or implementation changes.
- outcome_handling: Existing H03 ambiguous references remain historical debt. No automatic promotion of legacy artifacts. Applied by analogy only. Existing RUAC outcome semantics remain unchanged.
## HD-2 Record
Status: RECORDED
- hd_id: HD-2
- baseline_head: 050e7bf5ec7f3597f35bdd6217ed73b470dd117e
- selected_option: C
- human_decision: SOLFreeze-H03-v1 stays historical research reference without Research Lineage Authority. Documents without Human Gate, ResearchUnit admission, or LOCK must not source parent, predecessor, lock lineage, or machine identity fields. Later SOL research starts a formal lifecycle from a new ResearchUnit under HD-1 Family x Scope.
- rationale: Knowledge preservation and lineage authority are separate. Ungated exploration may retain knowledge value as reference, but cannot obtain machine-verifiable ancestry.
- approver: Lyn
- decided_at_utc: 2026-10-02T17:09:00Z
- evidence_refs: H03-Final-Decision-Brief; H03-Human-Decision-Grill-Report; RUAC v1 s6/s7/s8
- effective_scope: H03 Historical Lineage Authority
- follow_up: HD-3/HD-4/HD-5 follow-up governance; formal SOL research re-enters ResearchUnit admission. This decision does not authorize admission creation, LOCK creation, or implementation changes.
- outcome_handling: SOLFreeze-H03-v1 remains reference-only. No lineage inheritance. Applied by analogy only. Existing RUAC outcome semantics remain unchanged.


