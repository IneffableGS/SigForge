# H03 Timestamp Governance Decision Record Candidate

> CANDIDATE ONLY. NOT a DEC. NOT an ADR. NOT an RUAC Amendment. NOT a Schema Amendment.

> Baseline: 050e7bf5ec7f3597f35bdd6217ed73b470dd117e.

> Status: PENDING HUMAN APPROVAL FOR RECORDING. Timestamp fields below are SYSTEM-GENERATED ONLY and intentionally left unfilled by any human value in this candidate.
- hd_id: HD-TIMESTAMP-GOV (candidate label; numbering authority reserved for future Amendment DEC)
- baseline_head: 050e7bf5ec7f3597f35bdd6217ed73b470dd117e
- selected_option: C - Dual system-generated timestamps
- human_decision:
  1. decided_at_utc retained as SYSTEM-GENERATED Human Decision Capture Time.
  2. recorded_at_utc added as SYSTEM-GENERATED Formal Recording Time.
  3. The two timestamps are semantically independent, may differ, and must never overwrite each other.
  4. Human Decision Sessions no longer require human timestamp input.
  5. Human decides content only; timestamp provenance is system-owned.
  6. HD-9/HD-1/HD-2 historical timestamps frozen as-is; no migration or correction here.
  7. Historical timestamp correction is a separate future decision.
  8. This candidate changes no RUAC, Schema, Template, Recording, or ledger row.
  9. This candidate only authorizes a future Timestamp Governance Amendment Design and DEC.
- rationale: Manual decided_at_utc has no production consumer, existing derived timestamp patterns exist, manual entry already produced an error surface, and dual timestamps separate decision claim from write proof while enabling automation.
- approver: Lyn
- evidence_refs: H03-Timestamp-Governance-Design-Audit; H03-Timestamp-Governance-Human-Decision-Session; Timestamp Governance Amendment Impact Analysis; RUAC v1 s2.2/s5.1/s6/s7; Schema v1 s4/s5A/s7; research_unit.py:47,96-101; canonical_serialization.py:109; test_pre_discovery_amendment.py
- effective_scope: H03 Timestamp Governance provenance only; no HD-3 Recording, HD-4, HD-5, RUAC/Schema/Template change, DEC/ADR, Unit, admission, LOCK, or code change.
- follow_up: Separate Amendment Design describing minimum RUAC plus Schema plus Template plus workflow changes; approval required before implementation.
- outcome_handling: RUAC semantics unchanged. No Unit or admission decision created, reopened, superseded, rejected, or deferred. Historical records immutable unless separately authorized.
- decided_at_utc: SYSTEM-GENERATED ONLY - NOT HUMAN INPUT - capture instant intentionally not fabricated here; Amendment Design must define reliable capture.
- recorded_at_utc: SYSTEM-GENERATED ONLY - NOT HUMAN INPUT - write instant intentionally not fabricated here; set once at formal recording.
