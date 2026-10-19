# H03 Timestamp Governance Amendment Design

> DESIGN ONLY. NOT a DEC. NOT an ADR. NOT an implementation. No RUAC, Schema, Template, Recording, ledger, or history change.

> Baseline: 050e7bf5ec7f3597f35bdd6217ed73b470dd117e. HD-3 outcome_handling candidate text recorded as pending Human confirmation, not written to any Recording here.
## A decided_at_utc
Semantics: SYSTEM-GENERATED Human Decision Capture Time. Capture event is the system observing the Human final ruling message arrival, not any later file write. Recorder identity and clock source must be fixed by the Amendment DEC.
## B recorded_at_utc
Semantics: SYSTEM-GENERATED Formal Recording Time. Produced once by the formal recording write action. brokering, retries, or reprints must not change it.
## C Relation
Independently generated. May differ. Must never overwrite each other. Neither may be Human-supplied. Missing capture due to unreliable mechanism must be recorded as UNKNOWN provenance, never backfilled with write time.
## D Human Session inputs
Human submits selected_option, human_decision, rationale, approver, evidence_refs, effective_scope, follow_up, outcome_handling only. No timestamp field is requested from Human.
## E Historical compatibility
HD-9/HD-1/HD-2 values frozen as legacy human-supplied timestamps. No migration, correction, or rewrite. Old records read as legacy provenance. New records carry dual system timestamps.
## F Amendment surface
1. RUAC s2.2/s5.1/s6/s7: decided_at_utc class human-supplied to system-captured plus recorder rule; add recorded_at_utc system-generated plus independence rule.
2. Schema s4/s5A/s7: dual fields, SYSTEM-GENERATED placeholders, checklist dual items.
3. H03 Template: remove Human timestamp inputs, mark SYSTEM-GENERATED.
4. Recording workflow: capture on ruling arrival, write on formal landing, no overwrite.
5. Tests: keep PDA presence test; add dual presence plus independence plus no-overwrite tests.
## Risks and sufficiency
No architecture, identity, lineage, admission, LOCK, Unit, or Frozen Zone change required. One Amendment DEC is sufficient. No ADR needed. Minimal sequence: Amendment Design approval, Amendment DEC, Template switch, workflow capture-write implementation, then HD-3 Recording under new form.
TIMESTAMP AMENDMENT DESIGN = READY FOR HUMAN DECISION
