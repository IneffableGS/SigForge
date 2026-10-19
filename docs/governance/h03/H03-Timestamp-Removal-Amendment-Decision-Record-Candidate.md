# H03 Timestamp Removal Amendment — Decision Candidate

> CANDIDATE ONLY. NOT a DEC. NOT an ADR. NOT an implementation. No RUAC, Schema, Template, Recording, ledger, or history change.

> Baseline: 050e7bf5ec7f3597f35bdd6217ed73b470dd117e. Status: READY FOR HUMAN DECISION.

> Decision: REMOVE decided_at_utc. KEEP recorded_at_utc. Previous dual-timestamp candidate SUPERSEDED by direction (file retained, authority superseded). Implementation NOT AUTHORIZED.
## Decision
REMOVE canonical decided_at_utc. KEEP canonical recorded_at_utc.
## recorded_at_utc semantics
recorded_at_utc equals system-generated Formal Recording Time. It records when the Human Decision was formally committed to the canonical governance record. It is NOT Human Decision Time, message-arrival time, or decision-origin time.
## decided_at_utc semantics
decided_at_utc is removed from the canonical future governance schema. Reason: the current system cannot reliably observe or prove Human Decision message-arrival time. The governance system MUST NOT manufacture or infer such a timestamp.
## Historical compatibility
Historical decided_at_utc values remain unchanged. Affected: HD-9, HD-1, HD-2, existing admission and amendment JSON artifacts. They remain valid historical legacy representations. They are NOT migrated, rewritten, deleted, backfilled, or reinterpreted as recorded_at_utc.
## Amendment scope
Required: RUAC, Schema, H03 Human Decision Template, Formal Recording workflow, Governance tests, CHANGE-LEDGER. Not required: ADR, Production architecture, ResearchUnit identity, Candidate, Certification, Execution, OMS, Binance, Frozen Zone.
## Supersession
Previous Timestamp Dual-Timestamp Candidate equals SUPERSEDED. Superseding direction: Timestamp Removal Amendment (REMOVE decided_at_utc, KEEP recorded_at_utc). Old file retained. Authority established via new Decision Record plus CHANGE-LEDGER.
## Human Decision fields (no timestamps requested)
- selected_option: [ ]
- human_decision: [ ]
- rationale: [ ]
- approver: [ ]
- evidence_refs: [Audit, Session, dual Candidate, Amendment Design, Removal Impact Check, RUAC, Schema, Template, workflow, tests, ledger]
- effective_scope: [ ]
- follow_up: [ ]
- outcome_handling: [ ]
- recorded_at_utc: SYSTEM-GENERATED at future formal recording. No human input.
## Decision boundaries
Authorizes: formal change of canonical governance timestamp model. Does not authorize: immediate RUAC, Schema, Template, Recording workflow, Tests, or Production code changes. Those belong to subsequent Amendment Implementation.
## Outcome handling
This Human Decision supersedes the previous dual-timestamp Timestamp Governance candidate. The canonical future governance model removes decided_at_utc and retains system-generated recorded_at_utc as Formal Recording Time. Existing historical decided_at_utc values remain frozen and are not migrated, corrected, deleted, or reinterpreted. Implementation requires a separate authorized Amendment implementation step covering RUAC, Schema, Template, Recording workflow, and tests. No ResearchUnit, Candidate, Certification, Production Strategy, Execution, Frozen Zone, or User WIP is affected by this amendment.
## Preconditions
Impact Check equals PASS. Semantic Model equals CONSISTENT. Recorded Timestamp equals SUFFICIENT. Historical Compatibility equals PASS. Production Impact equals NONE. ADR equals NOT REQUIRED.
