# RCS-15B — D-JEV-09-P2 EVIDENCE RECORD (Offline Observation Builder)

> **Type:** Implementation evidence record (TYPE D), executed under `D-JEV-09-P2 = GO`
> **Date (UTC):** 2026-09-25T12:10Z (local 20:10)
> **Baseline HEAD:** `e458222b53bb6f26913bd720153457ba437afb7e` — unchanged, no commit, no push
> **Language:** 简体中文

---

## 1. Baseline

```text
FACT HEAD e458222b53bb6f26913bd720153457ba437afb7e · master · 0 behind / +3 ahead
FACT staged 0 · unstaged 49 (all pre-existing) · untracked 351 before P2 (354 after; +3 P2 files)
FACT D-JEV-07 = T2 · D-JEV-08 = QUARANTINE · D-JEV-09-P1 = COMPLETE ·
     D-JEV-10 = APPROVE-PROPOSAL · D-JEV-11 = APPROVE-PROPOSAL · D-JEV-12 = NOT AUTHORIZED
FACT RCS-15B = P1 COMPLETE / P2 executed this round · RCS-16 = NOT AUTHORIZED
FACT Frozen Zone diff = 0 (verified before and after; governance check PASS)
FACT REAL_TRADING_ELIGIBLE = FALSE
FACT quarantine intact and unused (no file copied, restored, imported or repaired)
```

## 2. Selected immutable observation

```text
FACT selected observation path : docs/research/rcs-15b/recovery-immutable-evidence/A.json
FACT why selected              : it is the first run of the preserved recovery batch (07:44Z),
                                 carries the verbatim response bytes, and its batch is the one
                                 whose integrity was re-verified byte-for-byte in pass 2.
FACT observation identity
       request_fingerprint                = 73b36f4e950c9f93b80ba7ffbd124827917e1eb24aa6c206e0bbf0b54ef93a3b
       response_fingerprint               = f267fdef960fe34323d3e6112b125b3348d0af69b378aca060df79086cdb38e0
       response_fingerprint_definition    = verbatim response bytes (definition B)
       response bytes available           = YES (491 UTF-8 bytes, sha256 recomputed and equal)
       provider / endpoint                = opencode_zen · https://opencode.ai/zen/v1/systemone
       requested_model / resolved_model   = jev-1.13 · jev-1.13  (response.model)
       associated state identity          = bbcb13d1ea874ecf2ddac7a31c35aebe7b66f26e463f5fff68beeae03d7293c2
       associated forecast identity       = e928e215aa50eec0f55c8926e00528defd96abf6253a2bee8ed309318cfa7068
       question schema fingerprint        = 6aad741776731fadcee58f0a7f928666a2212aaf608e802799b8322ecb5d05e1
       question schema version           = jev-validation-q-v1  (declared by the frozen fixture; see §5)
       timestamps                         = request_at 2026-09-25T07:44:31.163192+00:00 ·
                                            response_at 2026-09-25T07:44:32.511919+00:00
FACT NOT done: no observation was regenerated, re-fetched, recomputed, renamed or moved;
     the file was read only (its bytes are unchanged).
```

## 3. Builder contract (new seam, offline)

```text
NEW  src/sigforge/layer2_forecast/decision_artifact_builder.py
     sha256 D17620372CFF555AC346234BFD7447D1B9DD66D8964DABEAA18CB3F87589CECD · 13091 B

FACT placement rationale (checked before writing): layer2_forecast has no existing builder seam
     for this purpose (no build_*/assembler in the package); the governance architecture rule
     forbids contracts -> layer* and research-prediction -> layer5_execution, but allows
     layer2_forecast -> contracts, which is exactly the direction this seam needs.  No second
     architecture was introduced: the seam composes the already-frozen P1 contract.
FACT shape
       ImmutableObservationV1      faithful parse of a STORED envelope (extra="allow", frozen);
                                   rejects trading semantics at the envelope top level
       load_observation(path)      offline file read
       load_observation_text(text) offline parse (JSON only)
       build_decision_artifact(...) pure transform: stored observation -> DecisionArtifactV1
     There is no client, session, URL, socket, HTTP or response-object parameter anywhere.
FACT identity is never guessed: forecast/state/question-schema/temporal identity is supplied
     explicitly by the caller and must be corroborated by the observation itself; fingerprints
     are verified by recomputation (read-only), never trusted by label.
FACT fingerprint reuse (no duplicate implementation): the decision fingerprint is produced by the
     P1 model's own auto-bind (definition C, canonicalizer
     sigforge.contracts.canonical_serialization.fingerprint, rule jev-fingerprint-rule-v1).
FACT non-reinterpretation: no answer field exists in the artifact (no score/noul/choice/answers).
     The artifact answers only: what observation, from which request, against which
     state/question schema, under which model binding, at which temporal point, with which
     immutable response.
```

## 4. Materialized DecisionArtifact (offline, from A.json)

```text
FACT decision_id           = jev-observation:73b36f4e950c9f93:f267fdef960fe343
FACT request_fingerprint   = 73b36f4e950c9f93b80ba7ffbd124827917e1eb24aa6c206e0bbf0b54ef93a3b
FACT response_fingerprint  = f267fdef960fe34323d3e6112b125b3348d0af69b378aca060df79086cdb38e0
FACT decision_fingerprint  = ea81378545be12324244816efabe0b83192282f8bb9f4c258231c465bf55cfed
       (recomputed == model self-binding; payload = the frozen FINGERPRINT_PAYLOAD_FIELDS set,
        self-excluding, no floats)
FACT response_ref          = docs/research/rcs-15b/recovery-immutable-evidence/
                             73b36f4e950c9f93b80ba7ffbd124827917e1eb24aa6c206e0bbf0b54ef93a3b/
                             f267fdef960fe34323d3e6112b125b3348d0af69b378aca060df79086cdb38e0.json
FACT created_at_utc        = 2026-09-25T07:44:32.511919Z
FACT as_of                 = 2026-08-20T22:00:00.000000Z   (window end label — NOT an availability boundary)
FACT data_availability_ts  = 2026-08-21T00:00:00.000000Z
FACT model binding         = opencode_zen · https://opencode.ai/zen/v1/systemone ·
                             requested jev-1.13 · resolved jev-1.13
FACT provenance            = provider-scoped observation only.  The TypeSafe-native versioned id
                             remains NOT OBSERVABLE and is therefore ABSENT (no field was invented).
```

**Storage identity vs physical layout (recorded, not "fixed")**

```text
FACT  response_ref follows D-JEV-11 (identity-derived path).  The physical legacy evidence file
      still lives at its pre-policy name .../recovery-immutable-evidence/A.json, because this
      phase is not authorized to move, rename or re-write evidence.
FACT  consequence: the artifact's response_ref is the POLICY identity for this observation; the
      bytes are the ones already stored (byte-identical, sha256 re-verified).  Reconciling the
      physical layout with the identity path is a separate storage-policy step (it would change
      the tracked evidence tree).
```

## 5. Identity corroboration (the only two external declarations)

```text
FACT forecast fingerprint, state fingerprint, as_of, availability and question-schema fingerprint
     all come from the observation itself (state object + envelope fields) and are cross-checked
     against the caller's declaration — a mismatch fails closed.
FACT question_schema_version is the single value the stored envelope does not carry.  It is not
     guessed from the question text or the filename: it is taken from the same frozen declaration
     that produced the question_schema_fingerprint the observation binds to
     (docs/research/rcs-15/validation-fixture.json: question_schema_version="jev-validation-q-v1",
     whose questions hash to the observation's declared 6aad7417… fingerprint).  An empty or
     mismatching declaration fails closed with QUESTION_SCHEMA_IDENTITY_REQUIRED.
INFERENCE (not a fact): if a future observation must be self-sufficient, the question-schema
     version would have to be written into the observation envelope itself — that is an envelope
     change, not a P2 change, and is not performed here.
```

## 6. Verification performed

```text
COMMAND  python -m pytest tests/test_decision_artifact_v1_contract.py tests/test_decision_artifact_builder.py -q
RESULT   41 passed (17 P1 contract + 24 P2 builder)
HAPPY    valid stored observation -> valid DecisionArtifact-v1 (kind/schema/rule versions bound,
         decision_fingerprint 64-hex, response_ref derived from observation identity)
DETERMINISM  three builds + a rebuild after a fresh file parse yield identical decision_id,
         response_ref, request_fingerprint, response_fingerprint, decision_fingerprint,
         created_at_utc
FAIL-CLOSED CASES COVERED
         RESPONSE_BYTES_REQUIRED (empty raw bytes)
         RESPONSE_FINGERPRINT_BINDING_REQUIRED · REQUEST_FINGERPRINT_BINDING_REQUIRED
         MODEL_BINDING_REQUIRED (parametrised over provider / endpoint / requested / resolved)
         FORECAST_IDENTITY_REQUIRED · FORECAST_IDENTITY_MISMATCH
         STATE_IDENTITY_REQUIRED · STATE_IDENTITY_MISMATCH
         QUESTION_SCHEMA_IDENTITY_REQUIRED (fingerprint and version) · _MISMATCH
         TEMPORAL_BINDING_MISMATCH (as_of and availability)
         TEMPORAL_AS_OF_AFTER_AVAILABILITY · TEMPORAL_AVAILABILITY_AFTER_CREATED
         OBSERVATION_CARRIES_FORBIDDEN_FIELDS (trade_intent injected into the envelope)
LEGACY   the real 03:58Z definition-A value baf573d71211635e… is REJECTED
         (RESPONSE_FINGERPRINT_MISMATCH) — a legacy A fingerprint is never promoted to B
REQUEST  a tampered request payload breaks definition A reproducibility ->
         REQUEST_FINGERPRINT_NOT_REPRODUCIBLE
SCOPE    static guards assert the builder carries no network import and no research/qualification
         surface, and that the artifact model exposes no answer/authority field
STATIC   ruff --select F821,F401 on both new files -> clean (exit 0)
GOVERNANCE  python -m sigforge.governance check --check architecture_boundary --check
         frozen_zone_integrity  ->  verdict=PASS
           architecture_boundary: PASS (layer2_forecast -> contracts is the allowed direction)
           frozen_zone_integrity: PASS
NOT RUN  no Jev API test, no network test, no determinism replay, no full-suite run.
```

## 7. Field-by-field status of this phase

```text
RCS-16                    = NOT AUTHORIZED (D-JEV-12)
ResearchEvidence          = UNCHANGED (no ResearchEvidence created or modified)
Qualification             = UNCHANGED (no QualificationResult; no criterion touched)
Candidate                 = NONE
Certification             = NOT RUN
Production Authority      = UNCHANGED
REAL_TRADING_ELIGIBLE     = FALSE
Frozen Zone               = ZERO-DIFF
Jev API / network         = NOT CALLED / NOT USED
Research Run              = NOT RUN
ResearchResult            = UNCHANGED
HEAD                      = e458222b53bb6f26913bd720153457ba437afb7e (unchanged)
Commit / Push             = NO / NO
P3                        = NOT STARTED (requires D-JEV-09-P3 = GO)
```

## 8. Files created by P2

```text
NEW  src/sigforge/layer2_forecast/decision_artifact_builder.py
     sha256 D17620372CFF555AC346234BFD7447D1B9DD66D8964DABEAA18CB3F87589CECD · 13091 B
NEW  tests/test_decision_artifact_builder.py
     sha256 C5E4F27F7B73BFE75AB6DF0124C1740AC223E2350463522E93C650E57DAD5ABB · 10171 B
NEW  docs/research/rcs-15b/rcs-15b-p2-evidence-record.md  (this file)
FACT no existing file was modified by P2; nothing was deleted; the quarantined files, the frozen
     fixture, the RCS-14c artifact and every stored observation byte are untouched.
```
