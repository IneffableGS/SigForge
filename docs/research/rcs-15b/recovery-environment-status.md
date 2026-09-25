# RCS-15B RECOVERY — Environment / Workspace Status (read-only audit)

- Date (UTC): 2026-09-25T07:45Z
- HEAD: `e458222b53bb6f26913bd720153457ba437afb7e` (master, ahead 3 of origin/master)
- Working tree: staged 0 / unstaged 49 / untracked 338 (`git status --porcelain -uall`)
- Frozen Zone diff (`layer5_execution`, `core/config/binance_env.py`, `core/secrets`,
  `application/live_preflight.py`, `config/small_live`, `config/soak_demo`): **EMPTY**
- `REAL_TRADING_ELIGIBLE = FALSE` (unchanged; source: `docs/research/RESEARCH-REENTRY-CONTRACT.md`,
  `docs/audits/2026-09-23-research-to-authority-convergence.md`)
- No commit / no push / no reset / no restore / no clean / no stash / no deletion performed.

## 1. Environment

```text
OPENCODE_API_KEY        = SET (present in process environment)
TYPESAFE_API_KEY        = ABSENT (as recorded last session; not created, not searched for)
SDK                     = typesafe-sdk 0.7.1 (already installed; NOT reinstalled, NOT upgraded)
provider chain          = SigForge -> OpenCode Zen (https://opencode.ai/zen/v1/systemone) -> TypeSafe Jev
JEV_RUNTIME_AVAILABLE   = TRUE  (verified live this session)
```

Connection note (reproducible): `urllib` without a `User-Agent` is rejected
`403 / error code 1010` (Cloudflare). With `User-Agent: typesafe-sdk/0.7.1` all
calls succeed. Any future runner must send a UA.

## 2. Artifacts found on disk

```text
docs/research/rcs-15/
  2026-09-25-rcs15-environment-blocker-record.md
  2026-09-25-rcs15b-sdk-installed-key-blocker-record.md
  validation-fixture.json                      (frozen; fingerprints verified this session)
docs/research/rcs-15a/
  crawl_index.json  docs_corpus.json  jev-specification-boundary-intake-report.md
docs/research/rcs-15b/
  rcs-15b-final-report.md  provider-resolution.json  determinism-runs.json
  failure-validation.json  decision-artifact-validation.json
  immutable-evidence/{choice-validation,score-validation,noul-smoke}.json
```

## 3. ALREADY VERIFIED (this session, by recomputation — not by reading the report)

```text
validation-fixture.json is valid UTF-8 and valid JSON
state_fingerprint            recomputed = bbcb13d1ea874ecf2ddac7a31c35aebe7b66f26e463f5fff68beeae03d7293c2  MATCH
question_schema_fingerprint  recomputed = 6aad741776731fadcee58f0a7f928666a2212aaf608e802799b8322ecb5d05e1  MATCH
  (canonicalizer = sigforge.layer2_forecast.forecast_artifact.canonical; the fixture value is
   reproducible ONLY over the `questions` object alone — NOT over {schema_version, questions})
fixture ForecastArtifact source is real and self-consistent:
  docs/research/rcs-14c/timesfm-3-replay-results.json#artifact
  forecast_fingerprint e928e215... == fixture forecast_fingerprint
fixture contains no trading semantics (canonical FORBIDDEN_FIELDS check: no violations)
prior determinism-runs.json response fingerprints are internally consistent
  (sha256(canonical(body)) recomputed == recorded, runs A/B/C all MATCH)
H-OI-CASCADE-8H = CLOSED (no resurrection/modification; nothing touched)
TimesFM-3 boundary unchanged: single-variable READY / multivariate variate-channel = UNKNOWN
```

## 4. REQUIRES REVALIDATION (report claims PASS; artifacts do not support it)

```text
1. immutable-evidence/*.json  -> NOT VERIFIED
   all three files are INVALID UTF-8 (byte 1048/1049 = A1 AA: an em dash written as GBK
   into otherwise-ASCII JSON). json.load() and `rtk read` cannot open them.
   Content IS present and recoverable via GBK decode, but as stored they are not
   machine-readable evidence. Original bytes left untouched (sha256 recorded).

2. Temporal contract -> FAIL as written
   fixture as_of = 2026-08-20T22:00:00Z but data_availability_timestamp = 2026-08-21T00:00:00Z
   -> availability > as_of. The frozen RCS-14 schema rule ("all input rows must have
   availability <= as_of"; "received_time > as_of => LOOK-AHEAD FAIL") is violated by the
   frozen fixture itself. The previous claim "Temporal contract = PASS" is not supported.

3. provider-resolution.json -> CORRECTED
   previous resolved_model_observed = "jev-1.13.0". Live evidence: every successful (200)
   response reports model = "jev-1.13"; "jev-1.13.0" appears ONLY as the provider's internal
   canonicalization echoed inside a 422 validation error, and is NOT a served model id
   (direct use -> 400 "Model is unavailable").
```

## 5. MISSING (never produced last session)

```text
full request payload stored inside the per-primitive immutable envelopes
  (the envelopes store `request` but with a per-primitive question subset, not the frozen schema)
resolved-model observation from a SUCCESSFUL call (only the 422 echo existed)
failure taxonomy binding in the repository: JEV_CALL_FAILED / JEV_CALL_TIMEOUT /
  JEV_RATE_LIMITED / JEV_MODEL_UNAVAILABLE / JEV_RESPONSE_INVALID exist only as prose in
  RCS-15A — no implementation, no config, no test
429 / 529 behaviour: NOT TESTED (no stress generation; RCS-15B §15)
```

## 6. BLOCKED

```text
NONE. Runtime is available; the provider chain works. No environment blocker remains.
```

## 7. UNDISCLOSED CHANGE FOUND IN THE WORKTREE (governance discrepancy)

Written 2026-09-25 12:09–12:11 local, i.e. **after** the previous session's RCS-15B final
report (12:00 local) which itself declares "DecisionArtifact production implementation =
FORBIDDEN" and "RCS-16 = NOT AUTHORIZED":

```text
src/sigforge/contracts/decision_artifact.py      (untracked, 7871 B, docstring says "RCS-16")
src/sigforge/layer2_forecast/jev_adapter.py      (untracked, 3662 B, docstring says "RCS-16")
tests/test_decision_artifact.py                  (untracked, 5761 B)
```

They are not mentioned anywhere in the previous report. Inspected only (never imported,
never executed, never extended, never deleted):

```text
decision_artifact.py uses hashlib without importing it          -> sha256_hex raises NameError
jev_adapter.py imports canonical_json but calls canonical()       -> NameError
jev_adapter.py fingerprints the question schema over
  {schema_version, questions} = dae73821beb399b2ec0873fbeeb1e278ed56ff9c039beca5b8974f111183b59e
  which does NOT equal the frozen fixture value 6aad7417...
tests/test_decision_artifact.py: test_c uses undefined name `st`
```

No RCS-15B artifact depends on these files. Reported to the Human Gate; see §18 of the
recovery final report.
