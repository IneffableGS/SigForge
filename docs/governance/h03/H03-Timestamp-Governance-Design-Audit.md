# H03 Timestamp Governance Design Audit

> Audit only. NOT a Decision. No Template change. No Recording change. No ledger write. No DEC/ADR/Unit/admission/LOCK. Frozen ZERO-DIFF.

> Baseline: 050e7bf5ec7f3597f35bdd6217ed73b470dd117e. Trigger: HD-3 chat timestamp 02:38 vs Phase-0 17:0x suggests manual-entry error.
## FACT
[FACT] decided_at_utc defined in RUAC s2.2 Tier1 table plus s5.1/s6/s7 and Schema s4/s5A/s7. Class REQUIRED human-supplied or human+derived. Schema template placeholder TBD-BY-HUMAN. Only code ref is tests/governance/test_pre_discovery_amendment.py:78 assert presence. No src validator consumes it.
[FACT] Sibling timestamps: created_at_utc, admitted_at_utc, baseline_git_head derived; produced_at_utc optional with canonical_timestamp coercion in research_unit.py:96-101; canonical_timestamp defined in canonical_serialization.py:109. approved_at_utc and approved_by appear in futures materialize plus ledger narratives.
[FACT] H03 current values: HD-9 17:03, HD-1 17:07, HD-2 17:09 on 2026-10-02. Template holds 3 empty slots. Brief and Questionnaire hold blanks.
## CURRENT CONTRACT
[FACT] RUAC requires decided_at_utc as human-supplied decision time, paired with approver and human_decision. RUAC s7 makes the triple mandatory. Schema repeats it for admission and amendment.
[FACT] Template requires Human to provide it. No system-generation path exists in contract.
## CURRENT USAGE
[FACT] H03 uses it as session必填 field. CHANGE-LEDGER Date column is change date, not decided_at_utc copy. DEC headers carry Date plus Approved by, not decided_at_utc. No machine schema validates its format.
## COMPATIBILITY
[ASSESSMENT] Keep-human: zero contract change, preserves error surface. Keep-name-system-generated: needs RUAC class change from human-supplied to system-derived plus recorder identity. Rename recorded_at_utc: needs RUAC plus Schema plus Template triple rename. Delete: needs RUAC s2.2/s5.1/s6/s7 plus Schema s4/s5A/s7 plus test amendment.
## HISTORICAL IMPACT
[FACT] Historical admissions and amendments carry decided_at_utc values. Rename without alias breaks readers. Delete orphans historical rows. Dual timestamps preserve history.
## MIGRATION IMPACT
[ASSESSMENT] A zero migration. B needs generator plus recorder rule. C needs rename plus alias plus reader update. D needs contract surgery plus history note. E reuses produced_at_utc plus canonical_timestamp coercion pattern if adopted.
## AUDITABILITY
[ASSESSMENT] Human Decision Time and Formal Recording Time are distinct events and should be distinguishable. Current single field conflates them. Dual-field keeps decision claim separate from system write proof. Deletion loses ordering evidence.
## OPTIONS A-E
- A keep human: no contract change; error surface stays.
- B keep name system-generated: same key, new provenance; needs recorder rule.
- C rename recorded_at_utc system-generated: clearest provenance; needs alias for history.
- D delete: smallest schema; loses decision-time evidence; needs history note.
- E existing better pattern: produced_at_utc optional plus canonical_timestamp coercion plus admitted_at_utc derived plus ledger Date. Dual-field decided plus recorded reuses it. No ranking stated.
## HUMAN DECISION QUESTIONS
- Is decided_at_utc decision claim or write proof, and must both be kept? Who is the recorder for system timestamps? Is rename with alias acceptable for history? Is deletion with history note acceptable? Which option, and does it need RUAC plus Schema amendment DEC?
## STOP CONDITIONS
- STOP if HEAD drifts, Frozen diff appears, or any file besides this audit is modified. None triggered: audit only.
AUDIT_STATUS = READY_FOR_HUMAN_DECISION
