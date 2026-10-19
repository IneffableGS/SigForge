# H03 — Clean Real Measurement → Statistical Contract v2 → Locked MBB

> **Type:** real-data measurement + evidence + contract v2 + locked inference.
> **Result:** `PASS`. No Claim, no Qualification, no Certification, no orders,
> no commit, no push.
> **Baseline:** `master` @ `35a784f`, 2026-09-30.

---

## 1. Result

```text
H03 REAL MEASUREMENT + LOCKED INFERENCE = PASS

REAL Binance Data (ONE acquisition, closed-candle policy)
    -> CANONICAL_BOUND ResearchRun        b50a4cbc…  (verify_run_binding PASS)
    -> REAL Research Measurement          EVENT, horizon 9, 28 observations (14/14)
    -> REAL AlphaEvidence                 gross 105.741 / net 88.741 bps, n = 14
    -> REAL EvidenceIdentityV1            bc69f60d…
    -> H03 Statistical Contract v2        c3dbf40d…  (h03-statistical-contract-v2)
    -> LOCKED MBB (L=3, R=5000, percentile)
         LONG   n 14  net 88.741182  CI [15.484059, 166.233235]
         SHORT  n 14  net -7.250895  CI [-30.977157, 33.922550]
    -> VERIFIED inference artifacts       (write-once, content-fingerprinted)

Claim / Qualification / Certification = NOT RUN
Orders = ZERO · Commit = NOT DONE · Push = NOT DONE
```

---

## 2. Baseline

```text
HEAD                 35a784f919e12e124e17dbb15c7141bb11b0bd47
branch               master
Frozen Zone          ZERO-DIFF before and after (layer5_execution ·
                     core/config/binance_env.py · core/secrets ·
                     application/live_preflight.py · config/small_live ·
                     config/soak_demo)
git diff --check     exit 0
H03 statistical v1   LOCKED, fingerprint 366c93e4… (unchanged)
old H03 run          50ce0726… LEGACY_UNBOUND (unchanged)
previous slice       closed-candle acquisition PASS (run 48762ef2…)
user WIP             12 modified tracked files + untracked files: untouched,
                     never deleted, never attributed to this slice
```

---

## 3. Clean Acquisition

```text
run root        data/foundation_runs/vs02c-h03-foundation/   (NEW, was empty)
attempts        ONE (single acquisition; no refresh, no overwrite)
source          CcxtOHLCVSource (ccxt 4.5.59, Binance spot public), NO AUTH
window          requested [2026-08-19T22:00:00Z, 2026-09-30T14:00:00Z)  (1000 bars)
observed_at     2026-09-30T15:25:40.109Z  (VENUE SERVER TIME)
fetched         1000 bars
accepted        1000 closed bars   (excluded unclosed tail = 0, out of window = 0)
missing         0 intervals
dataset_ref     binance-spot-btcusdt-1h-1787176800000-1790773200000  (1000 rows)
```

```text
WINDOW DEVIATION, RECORDED HONESTLY (semantic lock §4.1 asked to prefer the
previous 24-bar window):
  the 24-bar window CANNOT feed the locked measurement — MA50 needs > 50 bars and
  the horizon needs 9 more, so the first attempt on that window produced ZERO
  observations and failed closed (MEASUREMENT_WINDOW_TOO_SHORT). The window used
  here is the project's standard 1000-bar foundation lookback (the same length the
  original VS-02B foundation run used) counted back from the same literal
  millisecond end constant as the closed-candle slice; because 1000 bars were
  counted back, the effective end lands at 2026-09-30T14:00:00Z (2 h before the
  24-bar attempt's end). The window was fixed BEFORE any result existed, and it was
  NOT chosen to change any statistic.

SUPERSEDED SCRATCH ROOTS (deletion is blocked by harness policy; recorded so no
future slice consumes them):
  data/foundation_runs/vs02c-h03-closed-candle/   (previous slice: one 23-bar
      dataset whose re-fetch refreshed the manifest -> the known provenance nuance)
  data/foundation_runs/vs02c-h03-measurement/     (this slice's 23-bar attempt:
      acquisition succeeded, measurement impossible -> MEASUREMENT_WINDOW_TOO_SHORT)
  Neither is the Evidence Foundation; the foundation is vs02c-h03-foundation/.
```

---

## 4. Provenance Consistency

```text
ONE acquisition attempt produced, in the same root and instant chain:
    acquisition manifest  dataset/dataset_manifest.json -> "acquisition"
        observed_at_ms/_utc · observed_at_semantics = VENUE_SERVER_TIME ·
        acquisition_started_at_utc · acquisition_completed_at_utc ·
        requested_start/end_utc · window_semantics · closed_candle_policy(_version) ·
        provider / venue / market_type / source · normalization_version ·
        clock_semantics · accepted_bars · excluded_unclosed_tail ·
        missing_intervals
    DatasetTruth          acquisition_manifest_ref = dataset/dataset_manifest.json
                          closed_candle_policy = closed-candle-syntactic-inclusive-v1
    ResearchDataAdmission admitted = True · requirement_id = req-h03-direct-v2 ·
                          replay_manifest_ref = the run's replay_manifest_ref ·
                          dataset_identity_fingerprint == run's dataset identity
    ResearchRun           admission bound; classify_run_canonical_class =
                          CANONICAL_BOUND; verify_run_binding = PASS (no reasons)

Every observed_at / started_at / completed_at value in the root comes from this
single acquisition; the run file, the manifest and the admission were all written
by the same call (`run_closed_candle_acquisition` -> `persist_dataset` +
`build_entry_run` -> `build_canonical_research_run`). No second fetch, no manifest
refresh after the run: the previous slice's provenance nuance is NOT present here.
```

---

## 5. Real Measurement

```text
producers reused (nothing reimplemented):
    detect_crossover_events(closes, fast=20, slow=50)
    measure_event_direction_oos(bars, events, direction, horizon_bars=9)
observation      direction * (exit_close/entry_close - 1) * 10000   (GROSS bps)
                 entry = signal bar + 1 close · exit = entry + 9 close ·
                 signal-bar return excluded · tail fail-closed
semantics        EVENT (a per-bar STATE producer would have produced ~950 points)
events detected  30
usable           28 observations  (14 LONG / 14 SHORT)
recorded at      measurement/observations.json (content-fingerprinted; values
                 stored as canonical decimals because the HG-13 substrate rejects
                 floats in identity payloads)
```

---

## 6. AlphaEvidence

```text
producer   canonical_research_measurement.build_evidence(points, run=…,
               dataset_ref=…, hypothesis_id="H03", horizon_bars=9, cost_bps=17)
           -> compute_measured_edge (per-direction stats) + validate_alpha_evidence
artifact   evidence/alpha_evidence.json
values     gross_edge_bps 105.741 · tca_bps 17.0 · net_edge_bps 88.741
           ci_low -13.436 · ci_high 190.918 · sample_count 14
           evidence_type RESEARCH_OOS_EDGE · derivation oos_aligned_forward_returns_ci_v1.0
traceable  hypothesis H03 · dataset_ref binance-spot-btcusdt-1h-1787176800000-…
           · run b50a4cbc… · horizon 9 · sample n 14
note       the CI inside this canonical envelope is the existing producer's
           normal-approximation CI over the LONG window returns. It is the
           canonical EVIDENCE envelope, not the locked inference: the locked C1
           percentile interval is produced separately by the MBB stage (§9/§10)
           and is the one bound to contract v2.
```

---

## 7. EvidenceIdentity

```text
contract   EvidenceIdentityV1 (existing; no new identity was created)
artifact   evidence/evidence_identity.json
values     evidence_identity_fingerprint
               bc69f60d3ab42f54104d525fcae8dc03f381c2bc248f2fe5a11bc84c7cec33b2
           research_run_id b50a4cbc… · dataset_identity_fingerprint = dataset's
           logical identity · horizon 9 · sample_n 14 ·
           evidence_type RESEARCH_OOS_EDGE · validation_trace_ids (1 trace)
back-links EvidenceIdentity -> ResearchRun -> DatasetIdentity -> ReplayManifest
           are all carried as identity fields and were re-verified by
           verify_run_binding (PASS).
```

---

## 8. H03 Statistical Contract v2

```text
artifact    data/foundation_runs/vs02c-h03-foundation/statistical_contract/
                statistical_contract_v2.json
kind        h03-statistical-contract-v2
fingerprint c3dbf40df93eaa06f3c994071710eabac72a7915e90481c51107df72df0c25e2
bindings    research_run_id = b50a4cbc…   (NEW clean run)
            dataset_ref     = binance-spot-btcusdt-1h-1787176800000-1790773200000
            evidence_ref    = bc69f60d…   (the REAL EvidenceIdentityV1 fingerprint)

inherited unchanged: EVENT · EVENT_OPPORTUNITY · horizon 9 · ALLOW · UNDEFINED ·
  MOVING_BLOCK_BOOTSTRAP · L=3 · FIXED_PREDECLARED · R=5000 ·
  IDENTITY_DERIVED_DERIVE_EVENT_SEED · NONE · CENTRAL_95_TWO_SIDED_LOWER_ENDPOINT ·
  0.05 / 0.025 / 0.975 · PERCENTILE · CLAIM_PLANE / m=2 / HOLM_BONFERRONI ·
  22 bps · 17 bps · n>=50 · net floor 0

anti-copy guard (T3/T4/T5): `build_statistical_contract_v2` REFUSES any attempt to
re-label v1 — passing v1's research_run_id, dataset_ref or evidence_ref raises
STATISTICAL_CONTRACT_V2_MUST_REBIND, and malformed bindings raise
STATISTICAL_CONTRACT_V2_BINDING_INVALID. v2 therefore cannot be "v1 with a new
version string".
v1          UNCHANGED (fingerprint 366c93e4…, file sha unchanged); v1 remains the
            immutable description of the 50ce0726… chain.
```

---

## 9. LONG Inference

```text
artifact   statistical_contract/inference/long.json   (CREATED, verify on reload OK)
n 14 · gross 105.741182 · net 88.741182 · cost_applied_count 1 · cost 17 bps
ci_low 15.484059 · ci_high 166.233235     (PERCENTILE, 2.5 / 97.5)
L 3 · R 5000 · seed 14950144052046827600
bootstrap_means_fingerprint 84aa43298b3a…  · content_fingerprint 3cab374120eb…
contract_fingerprint c3dbf40d… (v2)
```

## 10. SHORT Inference

```text
artifact   statistical_contract/inference/short.json  (CREATED, verify on reload OK)
n 14 · gross 9.749105 · net -7.250895 · cost_applied_count 1 · cost 17 bps
ci_low -30.977157 · ci_high 33.922550     (PERCENTILE, 2.5 / 97.5)
L 3 · R 5000 · seed 14950144052046827600   (no direction axis — locked semantics)
bootstrap_means_fingerprint 428608a19747…  · content_fingerprint 533ce9c8b23d…
contract_fingerprint c3dbf40d… (v2)
```

```text
LONG and SHORT share the same seed because the locked `seed_material_definition`
has no direction axis; this is the locked contract's behaviour, not an
implementation defect, and the direction axis was NOT added (T17/T18 prove that
mutating the seed material is refused).
No 22 bps comparison, no claim verdict and no certification reading was produced.
```

---

## 11. Deterministic Replay

```text
replay source   the LOCAL dataset (dataset/bars.jsonl) — NO network access
procedure       replay_measurement_from_local_dataset(run_root, horizon_bars=9)
                -> run_direction_inference(..., contract=v2)
verified        observations identical to the stored set (timestamps and canonical
                decimal values, elementwise)
                LONG/SHORT seed identical · ci_low/ci_high identical ·
                bootstrap_means_fingerprint identical ·
                artifact content identical apart from created_at_utc and the
                fingerprint that binds it
=> same dataset bytes -> same identity -> same observations -> same seed ->
   same CI -> same artifact content (v2 fingerprint unchanged)
```

---

## 12. Tests

```text
Focused (extended)  tests/test_h03_real_measurement_locked_inference.py
                    = 27 passed, 8 skipped
                    (the 8 skips are the STOP-02 gate entries for the 2026-09-28
                     frozen run, which remain valid and are not this slice's object)
Contract            tests/test_statistical_contract.py · test_h03_statistical_inference.py
                    · test_h03_dataset_reproducibility.py · test_event_qualification_policy.py
                    · test_h03_closed_candle_acquisition.py            = 124 passed
L1/L2 admission     test_l1_eligibility · test_research_admission_contract ·
                    test_slice_b_admission · test_l1_replay_classification = 43 passed
Governance          tests/governance                                  = 137 passed
Real-data           YES — the integration test performs ONE real Binance
                    acquisition (400-bar window ending on a closed hour), then
                    measures, builds evidence, creates v2 and runs the locked MBB
                    in a temporary root. It is skipped only when the network/venue
                    is unavailable. NO AUTH · NO ORDER · NO TRADE.
Full pytest         NOT RUN
```

```text
Negative / integrity coverage added in this slice:
  T1 old run stays LEGACY_UNBOUND · T2 v1 fingerprint unchanged ·
  T3/T4/T5 wrong evidence_ref / run_id / dataset_ref refused by v2 creation ·
  T6 no synthetic/fixture provenance anywhere in the artifacts ·
  T7 disk tamper -> reload fails · T8 same content -> IDEMPOTENT ·
  T9 different content, same identity -> WRITE_CONFLICT ·
  T10/T11 cost applied exactly once (net == gross - 17) ·
  T12 STATE semantics refused · T13 horizon 6 refused · T14 L≠3 refused ·
  T15 R≠5000 refused · T16 non-percentile CI refused ·
  T17/T18 seed-material mutation (incl. adding a direction axis) refused ·
  plus provenance consistency, real measurement, evidence, v2, LONG/SHORT,
  persistence and deterministic replay.
```

---

## 13. Frozen Zone

```text
before and after: ZERO-DIFF over layer5_execution · core/config/binance_env.py ·
core/secrets · application/live_preflight.py · config/small_live · config/soak_demo
git diff --check -> exit 0
no reset / clean / stash / checkout / restore / rebase was executed
```

---

## 14. Boundary

```text
ResearchRun (new)        b50a4cbc… CANONICAL_BOUND  (verify_run_binding PASS)
AlphaEvidence            REAL (evidence/alpha_evidence.json)
EvidenceIdentity         REAL (evidence/evidence_identity.json)
H03 Contract v1          IMMUTABLE (366c93e4…, file unchanged)
H03 Contract v2          CREATED   (c3dbf40d…, kind h03-statistical-contract-v2)
LONG / SHORT inference   REAL, persisted, reload-verified
Inference artifacts      VERIFIED (write-once; IDEMPOTENT / WRITE_CONFLICT / tamper)
old run 50ce0726…        unchanged LEGACY_UNBOUND · old dataset bytes unchanged
Claim / Qualification / Candidate / EvidencePackage / Certification / Authority /
StrategyDecision / D7 / TradeIntent / C06 / C07 / C08 / OMS / ExecutionTruth /
EconomicSample / REAL_TRADING_ELIGIBLE            NOT RUN · UNCHANGED
22 / 17 / n>=50 / net>0 · EVENT · horizon 9 · MBB L=3 · R=5000 · percentile CI ·
Holm m=2 · seed material                         UNCHANGED
Orders                   ZERO (no auth, no demo, no testnet, no mainnet)
Identity                 NONE created (no new namespace; v2 is a new version of an
                         existing non-identity contract artifact)
Frozen Zone              ZERO-DIFF
Commit / Push            NOT DONE / NOT DONE
```

```text
Files changed/added by this slice
  src/sigforge/application/statistical_contract.py      (+v2 build/validate/persist/
                                                         load/dispatch; v1 untouched)
  src/sigforge/application/h03_statistical_inference.py (v1/v2 dispatch only)
  src/sigforge/application/h03_measurement_pipeline.py  (NEW)
  tests/test_h03_real_measurement_locked_inference.py   (extended)
  docs/system-reconstruction/21-h03-real-measurement-locked-inference/
      H03-REAL-MEASUREMENT-LOCKED-INFERENCE.md          (NEW)
  data/foundation_runs/vs02c-h03-foundation/**          (real run artifacts)
```

---

## 15. Remaining Blocker

```text
1. TWO SUPERSEDED SCRATCH ROOTS REMAIN ON DISK (deletion is blocked by the harness
   policy): data/foundation_runs/vs02c-h03-closed-candle/ (the previous slice's
   double-acquisition nuance) and data/foundation_runs/vs02c-h03-measurement/ (this
   slice's 23-bar attempt, whose window was structurally too short to measure).
   Neither is the Evidence Foundation; the foundation is
   data/foundation_runs/vs02c-h03-foundation/. A Human may delete the two scratch
   roots outside the sandbox if desired.

2. THE ALPHAEVIDENCE ENVELOPE CARRIES THE LEGACY NORMAL-APPROXIMATION CI over the
   LONG window returns (an existing canonical producer behaviour). The LOCKED
   inference interval is the MBB percentile interval bound to contract v2; the two
   coexist because the evidence envelope and the statistical contract serve
   different layers. No certification reading was taken from either (STOP as
   instructed).

3. LONG AND SHORT SHARE ONE SEED (no direction axis in the locked seed material).
   Changing that requires a contract amendment, not an implementation change.

4. STILL OPEN FROM EARLIER SLICES: consumer wiring of the inference artifacts,
   entry/exit semantics not being contract fields, the Holm p-value basis, the
   deferred Change Ledger row, and the requirement-v2 file-location decision.

5. NOTHING IS COMMITTED. All source/test/doc changes are working-tree changes and
   the run artifacts live in the gitignored data/ tree.
```

```text
STOP at REAL LONG + SHORT VERIFIED INFERENCE. No Claim, no Qualification, no
Certification, no candidate, no order, no commit, no push.
```
