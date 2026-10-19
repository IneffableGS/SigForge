# H03 Human Decision Record Template

> TEMPLATE ONLY
> NO DECISION RECORDED
> NO LINEAGE CREATED
> NO AUTHORIZATION GRANTED

> package_version: v0.2-GATE-READY
> baseline_head: 050e7bf5ec7f3597f35bdd6217ed73b470dd117e
> status: TEMPLATE-EMPTY (no ruling recorded)
> scope: HD-9 / HD-1 / HD-2 record structures only
> This file records nothing. Filling requires explicit human action.
>
> Timestamp Removal Amendment (human-approved): Human Session must not request any timestamp input. `recorded_at_utc` is SYSTEM-GENERATED ONLY at formal recording landing (UTC, canonical format, write-once; no human input; no backfill). It is not Human decision time, not message-arrival time, and not a Human-origin time. Historical records stay frozen.

## Shared evidence references (all three notes)

- docs/system-reconstruction/12-vs02i/VS-02U-session-handoff.md
- docs/system-knowledge/00-sigforge-system-map.md
- docs/governance/2026-09-research-unit-admission-contract-v1.md (RUAC v1)
- docs/governance/2026-09-research-unit-artifact-schema-v1.md (Schema v1)
- docs/architecture/constitution.md
- src/sigforge/layer7_evolution/alpha/hypothesis_registry.py:81 (registry-H03)
- src/sigforge/application/h03_event_claim.py:60-61
- src/sigforge/application/canonical_research_entry.py:64
- src/sigforge/application/qualification_result_producer.py:217
- data/foundation_runs/vs02c-h03-foundation/no_unit_lock.json
- data/foundation_runs/vs02c-h03-foundation/directional_claim/long/qualification.json
- config/production/strategy_registry.json
- docs/governance/2026-09-29-h03-v1-contract-freeze.md (SOLFreeze-H03-v1, untracked)
- docs/governance/KNOWN-AMBIGUITIES.md (AMB-002 OPEN, AMB-004/005)

## HD-9 — Order vs D-R4

Options (no recommendation, no selection):
A. HD-1/HD-2/HD-9 first, then D-R4.
B. Parallel.
C. Draft D-R4 first, ratify after HD.

Record:
- hd_id: HD-9
- baseline_head: 050e7bf5ec7f3597f35bdd6217ed73b470dd117e
- selected_option:
- human_decision:
- rationale:
- approver:
- recorded_at_utc: SYSTEM-GENERATED ONLY (formal recording landing; no human input; no backfill)
- evidence_refs:
- effective_scope:
- follow_up:
- outcome_handling: REJECTED never re-enabled / DEFERRED re-confirm+re-lock / SUPERSEDED preserves predecessor_ids (RUAC s7, by analogy).

## HD-1 — Identity model

Options (no recommendation, no selection):
A. Full identity including asset: one market = one hypothesis identity.
B. Family x scope: registry-H03 stays family, unit = family x scope.
C. Other (C1 scaffold-only / C2 market-prefixed / C3 versioned family / C4 migration map).

Record:
- hd_id: HD-1
- baseline_head: 050e7bf5ec7f3597f35bdd6217ed73b470dd117e
- selected_option:
- human_decision:
- rationale:
- approver:
- recorded_at_utc: SYSTEM-GENERATED ONLY (formal recording landing; no human input; no backfill)
- evidence_refs:
- effective_scope:
- follow_up:
- outcome_handling: same RUAC s7 rule as above.

## HD-2 — Untracked freeze lineage

Options (no recommendation, no selection):
A. Adopt as lawful lineage start.
B. Decline; SOL line starts from zero.
C. Reference-only (reading material, no lineage; MUST NOT populate parent_unit_id/predecessor_ids, MUST NOT enter any lock reference).

Record:
- hd_id: HD-2
- baseline_head: 050e7bf5ec7f3597f35bdd6217ed73b470dd117e
- selected_option:
- human_decision:
- rationale:
- approver:
- recorded_at_utc: SYSTEM-GENERATED ONLY (formal recording landing; no human input; no backfill)
- evidence_refs:
- effective_scope:
- follow_up:
- outcome_handling: same RUAC s7 rule as above.
