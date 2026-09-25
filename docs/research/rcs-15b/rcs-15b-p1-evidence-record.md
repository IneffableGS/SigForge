# RCS-15B — D-JEV-09-P1 EVIDENCE RECORD (DecisionArtifact-v1 Contract Surface)

> **Type:** Implementation evidence record (TYPE D — research/contract implementation, no
> production state), executed under Human Decision `D-JEV-09-P1 = GO`
> **Date (UTC):** 2026-09-25T12:06Z (local 20:06)
> **Baseline HEAD:** `e458222b53bb6f26913bd720153457ba437afb7e` — unchanged, no commit, no push
> **Language:** 简体中文

---

## 1. Baseline restored before writing code

```text
FACT HEAD e458222b53bb6f26913bd720153457ba437afb7e · master · 0 behind / +3 ahead
FACT staged 0 · unstaged 49 (all pre-existing) · untracked 347 before this phase (350 after)
FACT Frozen Zone diff = 0 (verified before AND after; governance check frozen_zone_integrity PASS)
FACT REAL_TRADING_ELIGIBLE = FALSE (re-derived: eligible=False, 33 blockers)
FACT D-JEV-07 = T2 · D-JEV-08 = QUARANTINE · D-JEV-09 = AUTHORIZED(phased) · D-JEV-10 =
     APPROVE-PROPOSAL · D-JEV-11 = APPROVE-PROPOSAL · D-JEV-12 = NOT AUTHORIZED
FACT quarantine intact: docs/research/rcs-15b/quarantine/decision-artifact-v1-unauthorized/
     (README + 3 files, hashes unchanged) — none of them was copied, restored or repaired
FACT RCS-16 = NOT AUTHORIZED (unchanged)
```

## 2. P1 scope (as authorized)

```text
ALLOWED and delivered : DecisionArtifact canonical envelope · DecisionArtifact-v1 schema ·
                        fingerprint-rule-v1 constants/definitions · canonicalization contract ·
                        contract tests · P1 documentation
NOT TOUCHED at all    : Jev API / network · recovery runner behaviour (only D-JEV-11 policy
                        applied earlier) · Research Run · ResearchResult · ResearchEvidence ·
                        QualificationResult · Candidate · Certification · Production Authority ·
                        StrategyDecision · TradeIntent · C07/C08 · RCS-16 · Binance/Mainnet
FACT the quarantined implementation was NOT used: this is a fresh contract built from the
     approved specification (SPEC -> CONTRACT -> TEST), not a repair of the old files
```

## 3. Approved contract (frozen)

```text
kinds            kind = "canonical_decision_artifact"
                 schema_version = "decision-artifact-v1"
                 fingerprint_rule_schema_version = "jev-fingerprint-rule-v1"
identity         decision_id · created_at_utc
input identity   forecast_fingerprint · state_fingerprint · question_schema_fingerprint ·
                 question_schema_version
temporal         as_of (window end label) · data_availability_timestamp
model binding    provider · provider_endpoint · requested_model · resolved_model
fingerprints     request_fingerprint(+definition+canonicalizer_id) ·
                 response_fingerprint(+definition+canonicalizer_id) ·
                 decision_fingerprint(+definition+canonicalizer_id)
provenance       response_ref (must be derived from the observation identity, D-JEV-11)
forbidden        14 fields inherited verbatim from the frozen ForecastArtifact schema
                 (position/side/order/leverage/trade_intent/promotion_* …) + extra="forbid"
FACT no business field was invented: unresolved-by-observation items (e.g. the TypeSafe-native
     versioned model id, which is NOT OBSERVABLE through OpenCode Zen) are simply absent rather
     than filled with a fabricated field.
FACT the published schema document is machine-generated from the model
     (docs/research/rcs-15b/decisionartifact-v1-schema.json) and a test asserts it stays equal to
     DecisionArtifactV1.model_json_schema() -> the contract surface cannot drift silently.
```

## 4. Fingerprint semantics applied (D-JEV-10)

```text
request_fingerprint  = A = sha256(canonical(request))
    canonicalizer_id = "sigforge.layer2_forecast.forecast_artifact.canonical"
    NOTE: contracts must not import layer* (governance architecture_boundary rule at
    src/sigforge/governance/checks/architecture_boundary.py:24), so the canonicalizer is declared
    by ID and the TEST proves the declared ID resolves to the frozen implementation and reproduces
    the stored RCS-15B request fingerprint (73b36f4e…).
response_fingerprint = B = sha256(verbatim response bytes)
    canonicalizer_id = "verbatim-bytes"  — re-serialising the parsed body is FORBIDDEN;
    response_fingerprint(b"") raises RESPONSE_BYTES_REQUIRED, so no B value can be claimed
    without the raw bytes.
decision_fingerprint = C = sha256(canonical_serialization.fingerprint(payload))
    canonicalizer_id = "sigforge.contracts.canonical_serialization.fingerprint" (HG-13)
    payload = FINGERPRINT_PAYLOAD_FIELDS (self-excluding; no floats — HG-13 rejects them)
FACT every envelope answers: what is hashed · with which canonicalizer · under which rule version
     · what the value is.  Altering any declaration fails closed
     (FINGERPRINT_RULE_DECLARATION_MISMATCH / *_SCHEMA_VERSION_MISMATCH).
FACT no canonicalizer was modified; the legacy A-style fingerprints of the 03:58Z batch stay
     recorded and are explicitly non-comparable (unchanged).
```

## 5. Temporal semantics applied (D-JEV-07 = T2)

```text
FACT as_of = 输入窗口最后一个 bar 的标签时间（= input_window.end），NOT an availability boundary
FACT data_availability_timestamp = 最后一个输入行真正可用的时间（保留）
FACT contract-level invariants enforced in the envelope:
        as_of <= data_availability_timestamp <= created_at_utc
     (the PT chain's T_exchange <= T_available <= T_forecast_created <= T_entry otherwise stays
      unchanged; T_entry is DELIBERATELY NOT represented — the research plane has no entry time,
      so the contract must not pretend to assert it)
FACT NO new runtime temporal enforcement was implemented.  src/sigforge/layer2_forecast/
     forecast_artifact.py is byte-unchanged; its stale docstring (old rule wording, no enforcement)
     remains a recorded CONTRACT DRIFT owned by a future authorization.
```

## 6. Files created/changed by P1

```text
NEW   src/sigforge/contracts/decision_artifact_v1.py
      sha256 5972CFC294860483897499CF437B8030793A8C9EEFF470A09972E226D6AFBBEC · 12714 B
NEW   tests/test_decision_artifact_v1_contract.py
      sha256 8E8A2155227960B3B7E692F69E9D679C4A4997A25EA452D7C459A3B22670C9A1 · 12060 B
NEW   docs/research/rcs-15b/decisionartifact-v1-schema.json
      sha256 5C9E7DC89FCA585E900F2E10DCFDDA825F3AC3F2B1425622264D44E8C839F320 · 6313 B
NEW   docs/research/rcs-15b/rcs-15b-p1-evidence-record.md  (this file)
FACT  no existing file was modified in this phase; nothing was deleted; the quarantined files,
      the frozen artifacts, the fixtures and every RCS-15B evidence byte are untouched.
```

## 7. Tests (contract surface only)

```text
COMMAND  python -m pytest tests/test_decision_artifact_v1_contract.py -q
RESULT   17 passed in 1.02s
COVERED  schema/kind/version binding · rule-version binding · required fields ·
         fingerprint-definition + canonicalizer binding (fail closed) · hex64 enforcement ·
         unknown field rejection · forbidden trading-semantics rejection ·
         decision fingerprint auto-bind / round-trip / tamper detection ·
         canonicalization determinism (key order, NFC, value sensitivity, float rejection) ·
         response fingerprint definition B (verbatim vs re-serialised, empty-bytes fail closed) ·
         request fingerprint definition A resolved through the declared canonicalizer id ·
         temporal representation + both temporal fail-closed branches · timestamp canonicalisation ·
         storage-identity derivation of response_ref · no research/qualification shortcut in the
         module surface · frozen schema document == model_json_schema (drift guard) ·
         RCS-15B known-vector reproduction (stored response bytes -> stored B fingerprint;
         stored request -> stored A fingerprint)
NOT RUN  no Jev API test, no network test, no qualification test, no candidate/certification test,
         no mainnet test, and no full-suite run (out of P1 scope).
STATIC   ruff --select F821,F401 on both new files -> clean (exit 0)
GOVERNANCE  python -m sigforge.governance check --check architecture_boundary --check
         frozen_zone_integrity  ->  verdict=PASS
           architecture_boundary: PASS (contracts plane did not import any layer* module)
           frozen_zone_integrity: PASS
```

## 8. Negative boundaries (explicitly held)

```text
FACT  DecisionArtifact != ResearchResult · != ResearchEvidence · != QualificationResult
FACT  the module contains no import of research_evidence / research_result /
      qualification_result / candidate / certification and exposes no builder for them
      (asserted by a test over the module source and its public attribute names)
FACT  no ResearchResult / ResearchRun / LOCK / ResearchEvidence / QualificationResult /
      Candidate / Certification / Production Authority was created or modified
FACT  no shortcut from DecisionArtifact to qualification is possible through this surface:
      a DecisionArtifact can only be data; a later phase may attach its decision_fingerprint as
      an evidence REFERENCE to a ResearchEvidence built from a real LOCKED unit (P3, not authorized)
FACT  RCS-16 = NOT AUTHORIZED (D-JEV-12) · Jev != Qualification Authority
```

## 9. Final state of this phase

```text
D-JEV-09-P1 = COMPLETE (Contract Surface · tests PASS)
P2 = NOT STARTED (requires D-JEV-09-P2 = GO)
RCS-16 = NOT AUTHORIZED · D-JEV-12 = NOT AUTHORIZED
ResearchEvidence = UNCHANGED · Qualification = UNCHANGED
Candidate = NONE · Certification = NOT RUN · Production Authority = UNCHANGED
REAL_TRADING_ELIGIBLE = FALSE · Frozen Zone = ZERO-DIFF
HEAD unchanged · NO COMMIT · NO PUSH · NO API CALL · NO NETWORK · NO DELETION
```
