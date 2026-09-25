# RCS-15B RECOVERY — VERIFICATION PASS 2 (independent re-check of the recovery artifacts)

- Date (UTC): 2026-09-25T10:25Z (local 18:25)
- HEAD: `e458222b53bb6f26913bd720153457ba437afb7e` — unchanged, no commit, no push
- Frozen Zone diff = 0 · REAL_TRADING_ELIGIBLE = FALSE · H-OI-CASCADE-8H = CLOSED
- Previous artifacts **not overwritten**: `rcs-15b-final-report.md`, all `recovery-*` files,
  and `docs/research/rcs-15b/immutable-evidence/*` left byte-identical (sha256 re-checked).
- This pass produced exactly two new files:
  `recovery-verification-pass2.py` (runnable check, no API calls) and
  `recovery-verification-pass2.json` (its output).

Scope of this pass: re-derive every claim the recovery session recorded, from the bytes on disk.
No determinism replay, no fixture regeneration, no product code touched, no artifact overwritten.
One (1) read-only `GET https://opencode.ai/zen/v1/models` probe was made to re-check runtime
availability live; the served-model claim itself was **not** re-probed (see §4 F5).

---

## 1. ALREADY VERIFIED (recomputed this pass, not re-read)

```text
state_fingerprint            bbcb13d1ea874ecf2ddac7a31c35aebe7b66f26e463f5fff68beeae03d7293c2  MATCH
question_schema_fingerprint  6aad741776731fadcee58f0a7f928666a2212aaf608e802799b8322ecb5d05e1  MATCH
   -> reproducible ONLY over `questions` alone (over {schema_version,questions} it is dae73821…)
forecast_fingerprint binding e928e215…  fixture <- docs/research/rcs-14c/timesfm-3-replay-results.json#artifact  MATCH
fixture trading-semantics scan (FORBIDDEN_FIELDS) : 0 violations
recovery-immutable-evidence/{A,B,C}.json :
   valid UTF-8 JSON · all 17 required envelope fields present · response_fingerprint
   == sha256(verbatim response bytes) for A, B and C · http_status 200 · response_model jev-1.13
   · request.state == frozen state · request.questions == frozen question schema
   · probability sums 1.0 (Choice, Score) · Noul has no confidence field
   · cross-check against recovery-determinism-runs.json : identical fingerprints
runtime availability (live, this pass): GET /v1/models -> 200, 42 ids,
   jev ids = ["jev-1.13","jev-1.13-free"]   (User-Agent: typesafe-sdk/0.7.1 required)
REAL_TRADING_ELIGIBLE = FALSE  (re-derived by calling current_readiness_verdict():
   eligible=False, 33 blocker capabilities)
H-OI-CASCADE-8H = CLOSED  (docs/research/rcs-14/forecast-foundation-validation-report.md:12,
   docs/research/rcs-13/architecture-audit-report.md:14) — untouched by this pass
TimesFM-3 boundary unchanged (single-variable READY / multivariate variate-channel UNKNOWN)
previous determinism fingerprints recompute: sha256(canonical(parsed body)) == recorded for A/B/C
```

## 2. REQUIRES REVALIDATION → REVALIDATED (recovery findings independently confirmed)

```text
1. previous immutable evidence  = NOT VERIFIED      CONFIRMED
   choice-validation.json 2087 B sha256 9b19642c…  invalid start byte at 1048, bytes A1 AA
   score-validation.json  2186 B sha256 3e08a970…  invalid start byte at 1049, bytes A1 AA
   noul-smoke.json        1785 B sha256 b9ad1ecc…  invalid start byte at 1049, bytes A1 AA
   GBK-decodes and json-parses; body http_status 200 / model jev-1.13 in all three.
   Bytes left exactly as found (sha256 above is this pass's recomputation).

2. temporal contract = FAIL as written               CONFIRMED, and strengthened
   the frozen schema defines the two fields as (docs/research/rcs-14/forecast-artifact-schema.json):
     as_of                      = "input data availability boundary; all input rows must have
                                   availability <= as_of"
     data_availability_timestamp = "when the last input row became available"
   fixture AND the frozen RCS-14c artifact both store as_of = 2026-08-20T22:00:00Z with
   data_availability_timestamp = 2026-08-21T00:00:00Z  ->  availability > as_of by 2 h.
   The contradiction is internal to the frozen schema's own field definitions, not merely to
   the audit-rule sentence, and it predates the fixture (it originates in the RCS-14c artifact).
   T_available <= T_jev_request <= T_jev_response still holds; a Jev response timestamp is
   still not evidence of state availability.

3. resolved model = "jev-1.13" (served id)             CONFIRMED (from stored probe evidence)
   every 200 response reports model = jev-1.13; "jev-1.13.0" appears only as the provider's
   internal canonicalization echoed inside a 422 error; jev-1.13.0 / jev-latest / jev-preview
   -> 400 "Model is unavailable". TypeSafe-native versioned id = NOT OBSERVABLE -> UNKNOWN.

4. unauthorized worktree implementation, broken as written   CONFIRMED (statically, by ruff)
   ruff --select F821,F401 on the three files: 5 x F821 undefined name —
     src/sigforge/contracts/decision_artifact.py:53  `hashlib` (never imported)
     src/sigforge/layer2_forecast/jev_adapter.py:53,90,101  `canonical` (only canonical_json imported)
     tests/test_decision_artifact.py:102  `st`
   jev_adapter would fingerprint the question schema as dae73821… (over {schema_version,questions})
   != frozen 6aad7417… (over `questions`). Nothing imports these modules (only the test does).
   Not imported, not executed, not extended, not deleted by this pass.

5. JEV_* failure taxonomy has no implementation      CONFIRMED
   rg over the repo: the five JEV_* codes appear only in RCS-15A prose + this round's own
   artifacts. No code, no config key, no test. 429/529 = NOT TESTED (unchanged).

6. qualification boundary / ResearchEvidence compatibility   CONFIRMED in code
   research_evidence.py requires research_result_id == research_result_fingerprint,
   research_run_id, dataset_identity_fingerprint, validation_trace_ids, validation_contract_ref
   -> direct construction from a Jev observation is impossible; only
   evidence_fingerprints / oos_artifact_refs (free dict[str,str]) can carry a decision fingerprint.
   canonical_serialization.fingerprint rejects float (identity payloads) and NFC-normalizes,
   while the fixture canonicalizer (forecast_artifact.canonical) allows float
   -> the two fingerprint namespaces are not interchangeable.
   qualification_result_producer.build_qualification_result derives status only from
   criterion artifacts + claim_status + research_unit_lock_sha256 -> a Jev observation cannot
   make any criterion PASS and cannot produce QUALIFIED.
```

## 3. New findings from this pass

```text
F1  The recovery session's own FIRST batch (2026-09-25T07:42Z, fingerprints 235d5f9c…/82efbc18…/
    2f2e46f2…) is NOT on disk: those three raw responses were overwritten in place by the second
    batch at the same paths (recovery-immutable-evidence/{A,B,C}.json, mtime 07:44:3x).
    Root cause: the runner writes fixed filenames (`{tag}.json`), so re-running it cannot satisfy
    RCS-15B §13 ("禁止重放覆盖历史 evidence"). Per §3 the first batch is therefore NOT VERIFIED
    (it survives only as prose in the recovery report's §10). Minimal fix, if wanted later:
    name each envelope by request/response fingerprint instead of by tag.
    Impact on the conclusion: none — non-determinism is independently supported by two preserved
    batches: the pre-recovery batch (response_fingerprint = sha256(canonical(body)), 03:58Z) and
    the recovery batch 2 (sha256 over raw bytes, 07:44Z).

F2  Two different `response_fingerprint` definitions are in use across sessions:
    pre-recovery set = sha256(canonical(parsed body)); recovery set = sha256(verbatim response
    bytes). Both reproduce exactly (this pass verified both), but they are not comparable to each
    other. Any future DecisionArtifact/ResearchEvidence spec must pin one definition explicitly.

F3  The temporal finding is stronger than reported: it is a self-contradiction inside the frozen
    schema's field semantics (see §2.2), and the same as_of/availability pair already exists in the
    frozen RCS-14c artifact — so the defect predates the fixture and cannot be blamed on the fixture
    only. Human ruling needed on which side is authoritative.

F4  Runtime availability re-measured live in this pass (GET /v1/models, 200). The provider chain and
    the jev model namespace still resolve; "Runtime available" is therefore a live-verified PASS.

F5  Not re-probed this pass (unchanged, from stored evidence only): the 400 "Model is unavailable"
    probes, the 422 normalization echo, the three determinism draws, and the 400 invalid-question
    body. §32 requires verification rather than re-manufacture; they are recorded in
    recovery-provider-resolution.json / recovery-failure-validation.json / recovery-determinism-runs.json.

F6  Bookkeeping: untracked (`-uall`) measured 343 this pass vs 338 in the recovery record;
    3 of the delta are this pass's own artifacts. No untracked file other than those three has an
    mtime after the recovery report, no pre-existing dirty file was touched, and FZ diff is 0 —
    so this is a counting discrepancy in the recovery record, not a state change.
```

## 4. MISSING / NOT TESTED (unchanged, must not be upgraded)

```text
- Jev observation cannot be turned into ResearchEvidence directly (contract), only attached
  as a fingerprint ref to a ResearchEvidence built from a real LOCKED research unit's ResearchResult
  -> that unit does not exist for Jev; compatibility stays an analysis, not a produced artifact.
- JEV_* failure taxonomy: UNSPECIFIED (no fail-closed binding in code).
- 429 / 529: NOT TESTED (intentionally not generated).
- TypeSafe-native (non-OpenCode) API behaviour + deterministic guarantee: UNKNOWN.
- Family/group calibration coverage, weights checksum, commercial-use legality: UNKNOWN.
```

## 5. BLOCKED

```text
NONE. Runtime is available. What blocks a clean PASS is not the environment but two governance
items — (a) the previous immutable-evidence set is unreadable as UTF-8 JSON, (b) the frozen
fixture/artifact pair violates the frozen look-ahead rule — plus the disclosed boundary incident
(unauthorized DecisionArtifact-v1 implementation in the worktree) and finding F1.
```

## 6. Previous claim vs current verified result

| # | item | previous (12:00) claim | recovery (15:45) verdict | this pass |
|---|---|---|---|---|
| 1 | runtime available | PASS | CONFIRMED | CONFIRMED (live GET 200) |
| 2 | Choice validated | PASS | CONFIRMED | CONFIRMED |
| 3 | Score validated | PASS | CONFIRMED | CONFIRMED |
| 4 | Noul validated | PASS | CONFIRMED | CONFIRMED |
| 5 | model binding | resolved = jev-1.13.0 | CORRECTED → jev-1.13 | CONFIRMED (stored probe evidence) |
| 6 | A/B/C behaviour | non-deterministic | CONFIRMED | CONFIRMED (2 preserved batches) |
| 7 | replay classification | B + C | CONFIRMED | CONFIRMED |
| 8 | immutable evidence | PASS | CORRECTED → NOT VERIFIED | CONFIRMED (A1 AA bytes re-derived) |
| 9 | temporal contract | PASS | CORRECTED → FAIL as written | CONFIRMED + strengthened (F3) |
| 10 | failure semantics | 400/422 recorded | CONFIRMED + taxonomy UNSPECIFIED | CONFIRMED |
| 11 | ForecastArtifact → Jev | PASS | CONFIRMED with caveat | CONFIRMED |
| 12 | DecisionArtifact validation | PASS | schema PASS; prod impl NOT AUTHORIZED | CONFIRMED (ruff F821 evidence) |
| 13 | ResearchEvidence compat. | PASS | CONFIRMED with caveat | CONFIRMED (contracts re-read) |
| 14 | qualification boundary | no shortcut | CONFIRMED in code | CONFIRMED |

## 7. Git / Frozen Zone

```text
HEAD = e458222b53bb6f26913bd720153457ba437afb7e (UNCHANGED) · no commit · no push
staged 0 · unstaged 49 (all pre-existing) · untracked 343 (-uall)
Frozen Zone (src/sigforge/layer5_execution, src/sigforge/core/config/binance_env.py,
  src/sigforge/core/secrets, src/sigforge/application/live_preflight.py, config/small_live,
  config/soak_demo per config/governance.yaml): git status + git diff = EMPTY
No reset / restore / clean / stash / delete / overwrite of any pre-existing file.
New files this pass: recovery-verification-pass2.py, recovery-verification-pass2.json,
  rcs-15b-recovery-verification-pass2.md (this document).
```

## 8. Final state (unchanged from the recovery report — now independently verified)

```text
RCS-15B = CONDITIONAL

Runtime available · Choice/Score/Noul validated · model binding observed ·
A/B/C non-determinism measured (2 preserved batches) · replay = B (+C strategy) ·
immutable evidence: recovery set VERIFIED, previous set NOT VERIFIED ·
temporal contract FAIL as written · failure semantics 400/422/400-model-unavailable observed,
taxonomy UNSPECIFIED · ForecastArtifact → Jev boundary clean (temporal input not) ·
DecisionArtifact schema-level PASS, production NOT AUTHORIZED · ResearchEvidence compatibility
= provenance attachment only · Qualification boundary holds in code.

Remaining: (a) previous immutable-evidence encoding; (b) fixture as_of/availability ruling;
(c) native versioned model id NOT OBSERVABLE; (d) JEV_* taxonomy UNSPECIFIED;
(e) 429/529 NOT TESTED; (f) unauthorized DecisionArtifact-v1 files; (g) new: batch-1 evidence
overwrite + fingerprint-definition divergence (F1/F2).

RCS-16 = NOT AUTHORIZED
Candidate = NONE · Certification = NOT RUN · Production = UNCHANGED
TimesFM-3 = single-variable READY / multivariate UNKNOWN
H-OI-CASCADE-8H = CLOSED · REAL_TRADING_ELIGIBLE = FALSE · Frozen Zone = ZERO-DIFF
NO COMMIT / NO PUSH
```

## 9. Human Gate (nothing is authorized by this document)

```text
D-JEV-06  accept or reject RCS-15B recovery result (CONDITIONAL)
D-JEV-07  rule on the fixture temporal discrepancy (schema field semantics vs stored values)
D-JEV-08  dispose of src/sigforge/contracts/decision_artifact.py · layer2_forecast/jev_adapter.py ·
            tests/test_decision_artifact.py (authorize / delete / keep unreferenced)
D-JEV-09  authorize (or not) a DecisionArtifact-v1 production implementation
D-JEV-10  rule: which canonicalizer owns DecisionArtifact/ResearchEvidence fingerprints (F2)
D-JEV-11  decide the immutable-observation policy, including file naming so re-runs cannot
            overwrite history (F1)
D-JEV-12  authorize (or not) RCS-16 / Qualification integration
```
