# H03 Timestamp Governance Human Decision Session

> Session Preparation only. NOT a Decision. No timestamp filled. No RUAC/Schema/Template/Recording change.

> Baseline: 050e7bf5ec7f3597f35bdd6217ed73b470dd117e. Audit H03-Timestamp-Governance-Design-Audit READY_FOR_HUMAN_DECISION.
# PART 1 - Decision Boundary
This session decides timestamp provenance only. It does not modify any historical HD-9/HD-1/HD-2 timestamp, Template, Recording, RUAC, or Schema.
# PART 2 - Decision Question
A. Keep decided_at_utc, Human manual entry.
B. Keep decided_at_utc, system captures Human Decision Time.
C. Dual field: decided_at_utc system-captured Decision Time plus recorded_at_utc system-generated Recording Time.
D. Delete decided_at_utc, keep Recording Time only.
E. Other model as specified by Human.
# PART 3 - Evidence
RUAC s2.2 Tier1 plus s5.1/s6/s7 human-supplied triple. Schema s4/s5A/s7 TBD-BY-HUMAN. Only code ref tests/governance/test_pre_discovery_amendment.py:78 presence assert. Sibling derived plus optional-coercion patterns: created_at_utc, admitted_at_utc, produced_at_utc with canonical_timestamp, approved_at_utc narratives. No src consumer of decided_at_utc.
# PART 4 - Consequences
- auditability: single field conflates decision and write; dual field separates claim from proof; deletion loses ordering.
- historical compatibility: rename needs alias; deletion orphans history; dual preserves history.
- provenance: manual asserts Human memory; system capture asserts recorder; dual asserts both.
- implementation complexity: A zero; B generator plus recorder rule; C rename plus alias plus reader update; D contract surgery.
- AI/Codex automation: manual blocks automation; system capture enables it; dual is automation-ready.
- future governance recording: manual keeps error surface; system removes it; dual is strictest.
# PART 5 - Historical Handling Boundary
This decision does not modify HD-9/HD-1/HD-2 historical timestamps. Correction, retention, annotation, or migration is a separate decision.
# PART 6 - Human Decision Fields
- selected_option: [ ]
- human_decision: [ ]
- approver: [ ]
- rationale: [ ]
- evidence_refs: [ ]
- effective_scope: [ ]
- follow_up: [ ]
- outcome_handling: [ ]
- timestamp: SYSTEM-GENERATED - NOT HUMAN INPUT
# PART 7 - STOP CONDITIONS
- STOP if HEAD drifts, Frozen diff appears, Template modified, RUAC/Schema modified, historical Recording modified, or DEC/ADR/Unit/admission/LOCK created. None triggered: preparation only.
STATUS = READY_FOR_HUMAN_DECISION
