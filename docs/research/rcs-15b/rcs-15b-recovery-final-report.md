# RCS-15B-RECOVERY FINAL REPORT — Jev Runtime Validation (revalidation & completion)

- Date (UTC): 2026-09-25T07:47Z
- HEAD: `e458222b53bb6f26913bd720153457ba437afb7e` — unchanged, no commit, no push
- Frozen Zone diff = 0 · REAL_TRADING_ELIGIBLE = FALSE · H-OI-CASCADE-8H = CLOSED
- Provider chain: SigForge → OpenCode Zen (`https://opencode.ai/zen/v1/systemone`) → TypeSafe Jev
- Previous report **not overwritten**: `docs/research/rcs-15b/rcs-15b-final-report.md` untouched.
  This document is the recovery/revalidation artifact.

Runtime calls this session: 6 successful (3 determinism runs + 3 probe variants reused from the
first batch are **not** counted), 9 total POSTs including probes, 2 GETs. No stress generation.

---

## 1. Current baseline

```text
HEAD e458222 (master, ahead 3). Worktree dirt is pre-existing (staged 0 / unstaged 49 /
untracked 338 -uall); nothing was cleaned. RCS-15/RCS-15A/RCS-15B artifacts exist on disk.
OPENCODE_API_KEY present; TYPESAFE_API_KEY absent; typesafe-sdk 0.7.1 already installed.
```

## 2. What the previous session actually completed (verified against disk)

```text
CONFIRMED: JSON-envelope writers for provider/determinism/failure/decision-artifact;
           fixture creation with reproducible fingerprints; 200/400/422 observations;
           a first non-determinism measurement (noul 0.49/0.48/0.46).
NOT CONFIRMED: "immutable evidence = PASS" (files are invalid UTF-8);
               "Temporal contract = PASS" (availability > as_of in the frozen fixture);
               "resolved model = jev-1.13.0" (not a served model id).
UNDISCLOSED:   an unauthorized DecisionArtifact-v1 implementation + adapter + test were
               written at 12:09-12:11 local, after the report, and never mentioned.
```

## 3. What this round re-verified (recomputation, not re-reading)

```text
state_fingerprint            bbcb13d1…  MATCH   (recomputed with the fixture's own canonicalizer)
question_schema_fingerprint  6aad7417…  MATCH   (over `questions` alone, NOT over schema_version+questions)
forecast_fingerprint binding e928e215…  MATCH   (fixture <- docs/research/rcs-14c/timesfm-3-replay-results.json)
prior determinism fingerprints (runs A/B/C) recomputed == recorded  MATCH (all three)
fixture trading-semantics scan: no violations
```

## 4. Provider chain

```text
SigForge → OpenCode Zen → TypeSafe Jev
endpoint  = POST https://opencode.ai/zen/v1/systemone
          (GET /v1/models works; 42 model ids; jev ids = ["jev-1.13", "jev-1.13-free"])
user agent = typesafe-sdk/0.7.1   (MANDATORY: without it Cloudflare returns 403 code 1010)
```

## 5. requested model

```text
requested_model = "jev-1.13"   (the provider's model id; not an alias, not jev-latest)
```

## 6. resolved model — **CORRECTED**

```text
response.model on every successful (200) call = "jev-1.13"      (6/6 calls, two batches)
provider_internal_normalization_echo = "jev-1.13.0"
  observed ONLY inside a 422 missing-state validation echo of the request payload:
  input":{"model":"jev-1.13.0"} for a request that sent "jev-1.13"
direct "jev-1.13.0" request  -> 400 {"error":{"type":"server_error",
                                    "message":"Upstream request failed: Model is unavailable."}}
direct "jev-latest"          -> same 400
direct "jev-preview"         -> same 400

resolved_model = "jev-1.13"
TypeSafe-native versioned id (jev-1.13.0 as a *served* identity) = NOT OBSERVABLE through
OpenCode Zen → UNKNOWN (unchanged from RCS-15A).
```

**CORRECTED vs previous report.** The previous `provider-resolution.json` recorded
`resolved_model_observed = "jev-1.13.0"` on the strength of the 422 echo. The echo is real and
does prove server-side normalization, but it is an error-path artifact, not a model identity.
Per RCS-15B §9 ("如果当前 provider 返回 jev-1.13，也必须如实记录。不要人工补 .0") the served
identity is recorded as `jev-1.13`; the `.0` form is recorded separately as a normalization
observation only. Evidence: `recovery-provider-resolution.json`.

## 7. Choice — VALIDATED

```text
batch 1: choice = supportive / supportive / supportive
         probabilities {supportive .55/.60/.61, neutral .24/.22/.20, adverse .21/.18/.19}
batch 2: choice = supportive / supportive / supportive
confidence 0.31-0.41 (varies); probability sum = 1.0 in all six; option keys ∈ frozen criteria
```

## 8. Score — VALIDATED

```text
batch 1: score 1.88 / 1.89 / 1.89, confidence 0.81 / 0.83 / 0.83
batch 2: score 1.89 / 1.90 / 1.88, confidence 0.83 / 0.86 / 0.82
probabilities {0,1,2} sum = 1.0 in all six; `legend` present and equal to the frozen criteria
```

## 9. Noul — VALIDATED

```text
batch 1: noul 0.49 / 0.49 / 0.49
batch 2: noul 0.50 / 0.47 / 0.49
all ∈ [0,1]; `confidence` field ABSENT — the response carries no confidence key
(consistent with the RCS-15A P0 fact: Noul has no confidence; only Choice/Score do)
```

No probability/confidence value above is an alpha probability, a profit probability or a
certification probability. They are the model's calibrated distribution statistics.

## 10. Determinism A/B/C — MEASURED, NOT DETERMINISTIC

```text
condition: same state (bbcb13d1…) + same question schema (6aad7417…) + same requested model
           (jev-1.13) + same provider + same endpoint, three independent calls, full frozen schema

batch 1 (2026-09-25T07:42Z): response fingerprints
  A 235d5f9c71dbd764…  B 82efbc182fd2c4e3…  C 2f2e46f2d7b33d60…   -> all different
batch 2 (2026-09-25T07:44Z): response fingerprints
  A f267fdef960fe343…  B 40000df09cddfdb7…  C b8ce78b5304ac37b…   -> all different

A == B == C  : NO  → OBSERVED NON-DETERMINISM
```

This is a measured observation of the **OpenCode Zen provider path**, not a statement about the
TypeSafe native API. Native-API determinism remains **UNKNOWN** (no native access; no claim).
Non-determinism is *not* automatically a bug: it is consistent with the official consistency
cookbook (fresh call = independent draw).

## 11. Replay classification

```text
A  Deterministic replay guaranteed                → NO  (measured)
B  Replay possible but non-deterministic          → YES (observed runtime behaviour)
C  Historical response can be immutably preserved → YES (evidence strategy)

B and C are not mutually exclusive; both hold. B = runtime fact, C = evidence strategy.
"replay = reproduce the historical observation"  ≠  "replay = bitwise identical model response".
```

## 12. Immutable evidence — **NOT VERIFIED as stored**

```text
docs/research/rcs-15b/immutable-evidence/choice-validation.json  2087 B  sha256 9b19642caa297b74…
docs/research/rcs-15b/immutable-evidence/score-validation.json   2186 B  sha256 3e08a970dada184e…
docs/research/rcs-15b/immutable-evidence/noul-smoke.json         1785 B  sha256 b9ad1eccd37c5183…

all three: utf8_valid = FALSE — invalid start byte A1 AA at offset 1048/1049
           (an em dash written as GBK into otherwise-ASCII JSON)
           json.load() / `rtk read` cannot open them.
           gbk_decodable = TRUE, json_parseable_after_gbk = TRUE, content substantively present.
```

Per RCS-15B §3 a claim of PASS whose artifact cannot be read back is **NOT VERIFIED**. The bytes
were left exactly as found (sha256 recorded); no repair was applied because §8's repair allowance
is scoped to the fixture and these files are declared immutable evidence — a Human decision.

Replacement evidence produced this round (valid UTF-8, complete per §13):

```text
recovery-immutable-evidence/A.json · B.json · C.json
each carries: original request · state · state_fingerprint · questions ·
  question_schema_fingerprint · requested_model · resolved_model · response_model · provider ·
  provider_endpoint · request_at · response_at · http_status · latency · verbatim response ·
  response_fingerprint (sha256 of the verbatim response bytes) · extracted observations
one call = one immutable observation; nothing was overwritten; nothing was replayed onto history.
```

## 13. Failure semantics

```text
reproduced this round:
  invalid question type (type=bogus)  -> 400 {"detail":{"error_type":"api_usage_error",
                                              "message":"Invalid request."}}
  missing `state`                     -> 422 {"detail":[{"type":"missing","loc":["body","state"],
                                              "msg":"Field required",…}]}
  model unavailable                   -> 400 {"error":{"type":"server_error","message":
                                              "Upstream request failed: Model is unavailable."}}
  no auth header                      -> 403 Cloudflare 1010 (transport, not API)

governance taxonomy JEV_CALL_FAILED / JEV_CALL_TIMEOUT / JEV_RATE_LIMITED /
JEV_MODEL_UNAVAILABLE / JEV_RESPONSE_INVALID:
  grep over the whole repo -> only docs/research/rcs-15a (prose proposal).
  No implementation, no config key, no test.
  => UNSPECIFIED: the claim "JEV failure ≠ negative research evidence ≠ default NO" is a
     design intent with NO fail-closed binding in code. There is currently no code path that
     could turn a Jev failure into evidence at all, in either direction.

429 / 529: NOT TESTED (no stress generation performed — RCS-15B §15).
```

## 14. Temporal contract — **FAIL as written**

```text
T_exchange (last input row)   = NOT STORED in the fixture (nor in the RCS-14c artifact)
as_of                         = 2026-08-20T22:00:00Z   (= input_window.end)
T_available                   = 2026-08-21T00:00:00Z
T_jev_request                 = 2026-09-25T07:42:15.213229+00:00Z
T_jev_response                = 2026-09-25T07:42:16.548756+00:00Z
T_entry boundary              = NOT DEFINED (the validation fixture has no entry/decision time)

invariant "state availability <= as_of"  ->  2026-08-21T00:00Z <= 2026-08-20T22:00Z  = FALSE
T_available <= T_jev_request  -> TRUE
T_jev_request <= T_jev_response -> TRUE
```

The frozen RCS-14 schema rule is `all input rows must have availability <= as_of` and
`received_time > as_of => LOOK-AHEAD FAIL`; the frozen RCS-14c artifact **and** this fixture both
store `availability = as_of + 2h`. The previous claim "Temporal contract = PASS (state
availability ≤ as_of)" therefore contradicts its own artifact.

Either the rule's wording or the fixture's `as_of`/`data_availability_timestamp` pair is wrong.
This is a Human decision: RCS-15B §8 forbids regenerating the fixture (its fingerprints must not
change), so the discrepancy is recorded, not patched. Also recorded explicitly: a Jev response
timestamp does **not** make the state's information observable before T_entry.

## 15. ForecastArtifact → Jev

```text
source verified: docs/research/rcs-14c/timesfm-3-replay-results.json#artifact
forecast_fingerprint binding verified: e928e215… == fixture.forecast_fingerprint
canonical ForecastArtifact trading-semantics violations : none
Jev state trading-semantics violations                  : none
state keys: [as_of, data_availability_timestamp, forecast_artifact_ref, forecast_fingerprint,
             forecast_horizon, forecast_summary, frequency, research_context, symbol, venue]
RawForecast → Jev path: DOES NOT EXIST (only canonical fields were projected)
```

**Caveat:** the state carries `availability > as_of` (§14), so the canonical look-ahead gate
(`forecast_artifact` / the frozen schema rule) would reject this exact state. The boundary is
structurally correct and the projection is clean; its temporal input is not.

## 16. Jev → DecisionArtifact

```text
schema level: PASS at the validation-schema level —
  immutable envelope + fingerprints + model binding + forecast binding + question-schema binding
production implementation: NOT AUTHORIZED (unchanged; requires a separate Human authorization)

DISCREPANCY: an unauthorized production implementation exists in the worktree
  src/sigforge/contracts/decision_artifact.py       (untracked, docstring "RCS-16")
  src/sigforge/layer2_forecast/jev_adapter.py       (untracked, docstring "RCS-16")
  tests/test_decision_artifact.py                   (untracked)
written 12:09-12:11 local on 2026-09-25 — AFTER the previous session's 12:00 report that
declared the implementation FORBIDDEN — and never mentioned in that report.
Broken as written (hashlib not imported; canonical not imported; question-schema fingerprint
dae73821… ≠ frozen 6aad7417…; undefined name `st` in test_c). Never imported, never executed,
never extended, never deleted by this round. Escalated; see §18.
```

## 17. DecisionArtifact → ResearchEvidence

```text
direct construction of ResearchEvidence from a Jev observation : IMPOSSIBLE by contract
  ResearchEvidence is a projection of a canonical ResearchResult and requires
  research_result_id == research_result_fingerprint (64-hex), research_run_id,
  dataset_identity_fingerprint, validation_trace_ids, validation_contract_ref.
  A Jev observation carries none of them.

provenance attachment : POSSIBLE
  ResearchEvidence.evidence_fingerprints / oos_artifact_refs are unconstrained dict[str,str];
  QualificationResult.evidence_refs is likewise dict[str,str].
  => a decision_fingerprint can be attached to a ResearchEvidence that is built from a real
     ResearchResult of a LOCKED research unit. That unit does not exist for Jev, so this stays
     a contract-compatibility result, not a produced artifact.

canonicalizer mismatch (new finding):
  fixture fingerprints use sigforge.layer2_forecast.forecast_artifact.canonical
    (json.dumps, floats allowed)
  the HG-13 identity substrate sigforge.contracts.canonical_serialization.fingerprint
    REJECTS floats and NFC-normalizes.
  The fixture state contains floats (forecast_value 72615.3828125) -> it cannot enter an HG-13
  identity payload. The two fingerprint namespaces are NOT interchangeable and any future
  DecisionArtifact/ResearchEvidence binding must declare which one it uses.
```

## 18. Qualification boundary — no shortcut

```text
Jev ≠ Qualification Authority. Verified in code, not in prose:
qualification_result_producer.build_qualification_result derives status ONLY from
(criterion artifacts present + sha256 match) + claim_status + research_unit_lock_sha256.
A Jev observation can at most be an entry in evidence_refs; it cannot make any criterion PASS
and cannot produce QUALIFIED.

Candidate = NONE · Certification = NOT RUN · Production = UNCHANGED
StrategyDecision / TradeIntent / Binance = NOT TOUCHED

One governance-boundary incident to record (see §16): the unauthorized DecisionArtifact-v1
implementation is a violation of this round's own §18/§25 boundary by the previous session.
No product behavior changed (the files are untracked, unimported, broken), but the boundary was
crossed and the report did not disclose it.
```

## 19. UNKNOWN register (RCS-15A register, updated only where this round produced evidence)

```text
1. single-answer determinism          -> OBSERVED NON-DETERMINISTIC (via OpenCode Zen). CLOSED for this path.
2. TypeSafe native API determinism    -> UNKNOWN (unchanged)
3. Jev probabilities group-calibration coverage -> UNKNOWN (unchanged)
4. received_time equivalent inside Jev responses -> UNKNOWN (unchanged; only local request/response times)
5. model weights checksum             -> UNKNOWN (unchanged; vendor provides none)
6. MCA / commercial-use legal review  -> UNKNOWN (unchanged)
7. NEW: TypeSafe-native versioned model id through OpenCode Zen -> NOT OBSERVABLE
8. NEW: fixture temporal semantics (availability > as_of) -> UNRESOLVED, needs a Human ruling
9. NEW: JEV_* failure taxonomy has no implementation -> UNSPECIFIED
```

## 20. Current blocker

```text
No runtime blocker. Two governance/evidence items block a clean PASS:
(a) the previous immutable evidence set is unreadable as UTF-8 JSON (NOT VERIFIED);
(b) the frozen fixture violates the frozen look-ahead rule (availability > as_of).
Plus one escalated boundary incident (unauthorized DecisionArtifact-v1 implementation).
```

## 21. RCS-16 readiness

```text
NOT AUTHORIZED. RCS-16 is not unlocked by this round. Prerequisites before RCS-16 could be
considered: (i) a Human ruling on the fixture's as_of/availability semantics; (ii) a decision on
the unauthorized implementation files; (iii) authorization for a DecisionArtifact production
implementation; (iv) a ruling on which canonicalizer owns DecisionArtifact/ResearchEvidence
fingerprints; (v) retention/rescost acceptance of the immutable-observation strategy.
```

## 22. Git / Frozen Zone

```text
HEAD = e458222b53bb6f26913bd720153457ba437afb7e  (UNCHANGED)
no commit · no push · no reset · no restore · no clean · no stash · no deletion
Frozen Zone diff = 0
staged 0 · unstaged 49 (all pre-existing) · untracked 338 (-uall)
new files this round: docs/research/rcs-15b/{recovery-*, rcs-15b-recovery-final-report.md}
                      + recovery-immutable-evidence/{A,B,C}.json
zero product code modified; zero RCS-15A artifact modified; previous RCS-15B report untouched.
```

---

## Previous claimed result vs current verified result

| # | item | previous claim | current verdict |
|---|---|---|---|
| 1 | runtime available | PASS | **CONFIRMED** |
| 2 | Choice validated | PASS | **CONFIRMED** |
| 3 | Score validated | PASS | **CONFIRMED** |
| 4 | Noul validated | PASS | **CONFIRMED** |
| 5 | model binding | response.model=jev-1.13, resolved=jev-1.13.0 | **CORRECTED** — resolved = `jev-1.13`; `.0` is an error-echo normalization artifact, not a served id |
| 6 | A/B/C behaviour | non-deterministic | **CONFIRMED** (two independent batches) |
| 7 | replay classification | B (+C strategy) | **CONFIRMED** |
| 8 | immutable evidence | PASS | **CORRECTED → NOT VERIFIED** (invalid UTF-8; replacement evidence produced) |
| 9 | temporal contract | PASS | **CORRECTED → FAIL as written** (availability > as_of) |
| 10 | failure semantics | 400/422 recorded | **CONFIRMED** + extended (model-unavailable 400; normalization echo); taxonomy **UNSPECIFIED** |
| 11 | ForecastArtifact→Jev | PASS | **CONFIRMED with caveat** (state itself fails the look-ahead gate) |
| 12 | DecisionArtifact validation | PASS | **CONFIRMED at schema level**; production impl **NOT AUTHORIZED** + **undisclosed unauthorized implementation found** |
| 13 | ResearchEvidence compatibility | PASS | **CONFIRMED with caveat** (provenance attachment only; canonicalizer mismatch) |
| 14 | qualification boundary | no shortcut | **CONFIRMED in code**; one boundary incident recorded |

## Evidence index

```text
recovery-environment-status.md              workspace/environment audit, ALREADY/REVALIDATE/MISSING/BLOCKED
recovery-fingerprint-verification.json      fixture fingerprint recomputation
recovery-provider-resolution.json           provider chain, requested/resolved model, normalization probes
recovery-determinism-runs.json              A/B/C runs, response fingerprints, observations, classification
recovery-immutable-evidence/{A,B,C}.json    full immutable observation envelopes
recovery-evidence-integrity.json            previous immutable-evidence defect + prior fingerprint recomputation
recovery-failure-validation.json            failure probes + taxonomy status
recovery-temporal-contract.json             timestamps and the failing invariant
recovery-forecast-boundary.json             ForecastArtifact → Jev boundary checks
recovery-decision-artifact-validation.json  schema-level validation + unauthorized implementation record
recovery-research-evidence-compatibility.json  contract compatibility + canonicalizer mismatch
recovery-runtime-runner.py                  the runner that produced the runtime evidence
recovery-local-verification.py              the runner that produced the local evidence
```

## Final State — STATE B

```text
RCS-15B = CONDITIONAL

Completed / confirmed this round:
  runtime availability, Choice/Score/Noul validation, model binding observation,
  A/B/C behaviour measurement, replay classification B (+C strategy),
  failure observations (400/422/400-model-unavailable), ForecastArtifact → Jev boundary checks,
  DecisionArtifact schema-level validation, ResearchEvidence contract compatibility,
  qualification-boundary check in code, full immutable observation envelopes for 3 runs.

Remaining:
  (a) previous immutable evidence set is NOT VERIFIED (invalid UTF-8) — repair or re-issue decision;
  (b) temporal contract FAILS as written (fixture availability 2026-08-21T00:00Z > as_of
      2026-08-20T22:00Z) — rule-vs-fixture ruling needed;
  (c) resolved/versioned model identity through OpenCode Zen cannot be established
      (native id NOT OBSERVABLE);
  (d) JEV_* failure taxonomy has no implementation → still UNSPECIFIED;
  (e) 429/529 NOT TESTED (intentionally not generated);
  (f) undisclosed unauthorized DecisionArtifact-v1 implementation in the worktree.

Human Gate (this round does not authorize anything):
  D-JEV-06  accept or reject the RCS-15B recovery result (CONDITIONAL)
  D-JEV-07  rule on the fixture temporal discrepancy (rule wording vs as_of/availability)
  D-JEV-08  dispose of the unauthorized files:
              src/sigforge/contracts/decision_artifact.py, layer2_forecast/jev_adapter.py,
              tests/test_decision_artifact.py   (authorize, delete, or keep unreferenced)
  D-JEV-09  authorize (or not) a DecisionArtifact-v1 production implementation
  D-JEV-10  decide which canonicalizer owns DecisionArtifact/ResearchEvidence fingerprints
  D-JEV-11  accept immutable-observation (non-deterministic replay) as the long-term policy
  D-JEV-12  authorize (or not) RCS-16 / Qualification integration

RCS-16 = NOT AUTHORIZED
H-OI-CASCADE-8H = CLOSED   Candidate = NONE   Certification = NOT RUN   Production = UNCHANGED
TimesFM-3 = single-variable READY / multivariate UNKNOWN (unchanged, not re-researched)
REAL_TRADING_ELIGIBLE = FALSE   Frozen Zone = ZERO-DIFF   NO COMMIT / NO PUSH
```
