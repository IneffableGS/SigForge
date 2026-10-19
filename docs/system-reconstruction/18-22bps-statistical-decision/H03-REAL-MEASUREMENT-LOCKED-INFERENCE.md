# H03 — Real Measurement → Locked Statistical Inference

> **Type:** real-data measurement attempt + provenance verification.
> **Outcome:** `BLOCKED` at the dataset-identity gate (STOP-02). No inference was
> run on the mismatched dataset. No Claim / Qualification / Certification. No
> commit / push. No orders.
> **Baseline:** `master` @ `35a784f`, 2026-09-30.

---

## 1. Result

```text
H03 Real Measurement:
BLOCKED            (STOP-02: real dataset byte identity != locked dataset)

Frozen Observation Reconciliation:
PASS               (26 observations · 13 LONG / 13 SHORT · gross returns
                    elementwise max |difference| = 0.0 · timestamps exact)

Locked MBB:
NOT RUN            (deliberately stopped before inference)

LONG:
NOT RUN

SHORT:
NOT RUN

Inference Artifacts (real measurement):
NOT CREATED

Provenance:
PARTIAL            (Binance -> window ref -> run binding verified;
                    dataset BYTE identity does not reproduce)

Claim / Qualification / Certification:
NOT RUN

Orders:
ZERO

Real data used (network, data-only): YES
  source   CcxtOHLCVSource (ccxt 4.5.59), Binance spot public, no auth
  query    BTC/USDT - 1h - limit 1000 - since 1787000400000
  orders   0 (no order endpoint contacted; no credentials used)
```

---

## 2. Baseline

```text
HEAD          35a784f919e12e124e17dbb15c7141bb11b0bd47
branch        master
working tree  12 pre-existing WIP tracked files (untouched) + the untracked files
              added by the two preceding H03 slices + this slice
git diff --check -> exit 0
Frozen Zone   layer5_execution · core/config/binance_env.py · core/secrets ·
              application/live_preflight.py · config/small_live · config/soak_demo
              -> EMPTY = ZERO-DIFF (before and after)
no reset / clean / stash / checkout; no user WIP overwritten
```

---

## 3. Locked Contract Verification

```text
statistical_contract.json      stored == recomputed content_fingerprint
                               366c93e4f94037a0c8b80fd005c554b3b0614b6602eb9ef6af87c3de2ea45e64 (MATCH)
multiplicity_declaration.json  0737a765… · m = 2 · HOLM_BONFERRONI (unchanged)

contract_version = 1 · observation_semantics = EVENT · observation_unit = EVENT_OPPORTUNITY
horizon_bars = 9 · overlap_policy = ALLOW · inference_family = MOVING_BLOCK_BOOTSTRAP
block_length = 3 · block_length_rule = FIXED_PREDECLARED · bootstrap_R = 5000
seed_discipline = IDENTITY_DERIVED_DERIVE_EVENT_SEED · small_sample_correction = NONE
tail_convention = CENTRAL_95_TWO_SIDED_LOWER_ENDPOINT · lower 0.025 · upper 0.975
ci_construction = PERCENTILE
dataset_ref = binance-spot-btcusdt-1h-1787000400000-1790596800000
```

```text
All values match the locked set. STOP-01 / STOP-07 not triggered; the contract was
NOT modified.
```

---

## 4. Real Data Source

```text
canonical source  sigforge.layer1_data.sources.ohlcv.CcxtOHLCVSource
                  (source_id = "ccxt_ohlcv"; create_binance_exchange(testnet=False,
                   market_type="spot"))
transport         ccxt 4.5.59, HTTPS to the public Binance spot endpoint
window pinning    `since = 1787000400000` passed in DataQuery, which
                  CcxtOHLCVSource.fetch already supports
prohibited inputs fixtures · mocks · synthetic data · hard-coded observations ·
                  previous inference artifacts · previous audit artifacts ·
                  legacy analyze output        -> none used
```

```text
FACT (gap, not patched): canonical_research_entry.fetch_bars() builds its DataQuery
WITHOUT `since`, so it returns the most recent N bars instead of the locked window.
The locked window was therefore pinned by constructing the DataQuery directly and
calling the same canonical source. No production code was changed for this.

Fetched result: 1000 bars, first ts 1787000400000, last ts 1790596800000
                (exactly the locked dataset window).
```

---

## 5. Dataset / Replay / ResearchRun Binding

```text
DATASET (logical window identity)
  expected (locked contract / run)  binance-spot-btcusdt-1h-1787000400000-1790596800000
  actual   (real fetch)             binance-spot-btcusdt-1h-1787000400000-1790596800000
  -> MATCH

DATASET (byte identity recomputed from the STORED frozen file)
  sha256(bars.jsonl on disk)       5607e4b13ff8af458d849d4c1eac12235965382715eaf55aa9eb53518a94531d
  bytes                            121,923
  dataset_sha256 (recomputed)      8484801bb3d9045f6dd03297ea12b6d591ceeb662ca1a5c332b9898495643cff
  recorded in replay_manifest.json 8484801bb3d9045f6dd03297ea12b6d591ceeb662ca1a5c332b9898495643cff  MATCH
  dataset_identity_fingerprint     f0c87c50f7c929e81040e9b5644249e38dd003ae7a649b5a7e45445a103f599b
  recorded in replay_manifest.json f0c87c50f7c929e81040e9b5644249e38dd003ae7a649b5a7e45445a103f599b  MATCH
  => the frozen file IS the dataset the run is bound to

DATASET (byte identity from the REAL fetch, canonical serialization)
  dataset_sha256                   95af65c2467686aa97ff51c12db35a1248970dc01afb82ae0e6d14240781aa66
  dataset_identity_fingerprint     4eaf15f1d740e2e8e5281c4c4e91d51c5a69db0e2ab6da814cf267ecd9a6516a
  -> MISMATCH with the locked dataset  (STOP-02)

REPLAY / RUN
  replay_ref        binance-spot-btcusdt-1h-1787000400000-1790596800000-replay
  provider_id       ccxt-binance-spot-public · normalization_version none-raw-klines-v1
  research_run_id   50ce072688d4a9319e01de7fb09e058b35a03136d56d695d3918d33dc6202736
  run_fingerprint   b04cedb7e01bf17433487560164b95acbcf18b1c9c0036b284cea47887f051e5
  evidence_ref      32396bbb32ba01ca9529b7c35f0b8097fa57de71f825a23138befa978c38c3c5
  -> the frozen ReplayManifest binds dataset_byte_identity 8484801b…, which the real
     fetch cannot reproduce (95af65c2…) => the pipeline
     DatasetIdentity -> ReplayManifest -> ResearchRun does NOT reproduce end to end.
```

### 5.1 The mismatch, precisely (required STOP-02 report)

```text
EXPECTED DATASET
  bars.jsonl byte-identical to the frozen dataset
  dataset_sha256 8484801bb3…  · logical identity f0c87c50…

ACTUAL DATASET
  999 of 1000 serialized lines are byte-identical to the frozen dataset
  the SINGLE differing line is index 999 (the LAST bar, ts 1790596800000)
  dataset_sha256 95af65c246…  · logical identity 4eaf15f1…

FIRST MISMATCH
  line 999 only
    frozen  : open 83082.53 · high 83500.0  · low 83011.48 · close 83327.11  · volume   571.17886
    spot now: open 83082.53 · high 83631.43 · low 83011.48 · close 83579.75  · volume  1210.60365
  open and low are IDENTICAL while high / close / volume are strictly LOWER in the
  frozen copy => the frozen final candle is a MID-FORMATION snapshot taken before
  the hour closed (volume can only grow: 571.17886 -> 1210.60365).

  cross-check: Binance USD-M futures at the same timestamp returns a completely
  different candle (open 83054.5 · volume 10260.889) => no venue mix-up; the frozen
  dataset is spot, matching the locked provider_id.

MAX DIFFERENCE (dataset level)
  1 of 1000 bars differs; dataset byte identity and logical identity differ as a
  consequence.

IMPACT (measured, not assumed)
  the differing bar is index 999, and the last exit bar used by any observation is
  974 (max over the 26 usable events) => the differing bar lies outside EVERY
  observation window, so the observation population is unaffected.
```

```text
Per STOP-02 the slice stops here: no inference was executed on the fetched data.
```

---

## 6. H03 EVENT Measurement

```text
producers reused (nothing reimplemented):
  detect_crossover_events(closes, fast=20, slow=50)                  event detector
  measure_event_direction_oos(bars, events, direction, horizon_bars=9)
                                                                     canonical EVENT subset
  observation value = direction * (exit_close/entry_close - 1) * 10000   (GROSS bps)
  entry = signal_bar + 1 close · exit = entry + 9 close · signal-bar return excluded
  tail  = fail-closed skip when exit >= len(bars)   (no truncation, no padding)
```

```text
REAL measurement over the fetched bars:
  events detected       27
  usable observations   26     (1 dropped fail-closed at the tail)
  LONG                  13
  SHORT                 13
  no STATE semantics    (a per-bar producer would have produced ~950 observations)
  no pooling            (LONG and SHORT vectors are separate)
  measurement output    GROSS (the 17 bps cost is NOT applied here)
```

---

## 7. Frozen Observation Reconciliation

```text
quantity                real measurement      frozen audit          result
usable observations     26                    26                    MATCH
LONG                    13                    13                    MATCH
SHORT                   13                    13                    MATCH
first signal ts         2026-08-23T02:00:00Z  2026-08-23T02:00:00Z  EXACT
last signal ts          2026-09-27T01:00:00Z  2026-09-27T01:00:00Z  EXACT
overlap-pair anchors    4/4 signal bars, directions, entry and exit bars
                        (328/336 and 605/613 with entries 329/337/606/614 and
                         exits 338/346/615/623)                       EXACT
ordered gross returns   elementwise comparison over all 26 values
                        MAX |DIFFERENCE| = 0.0                      EXACT
gap statistics          8 / 30.0 / 33.384615 / 75  (min/median/mean/max) EXACT
```

```text
Conventions found while reconciling (recorded, not silently aligned):
  * the canonical EVENT subset returns the RAW unsigned forward return, so the
    direction sign must be applied to obtain the frozen observation value;
  * the frozen audit's gap statistics are computed over ALL 27 detected events
    (26 gaps), not over the 26 usable events (25 gaps). Using all 27 reproduces
    min 8 / median 30.0 / mean 33.384615 / max 75 exactly;
  * the frozen audit artifact does not store the full 26-row timestamp vector, so
    timestamps are compared against first/last signal timestamps, the four
    overlap-pair signal timestamps, and the ordered return vector (reproduced both
    by anchor rows and by sorting the real observations by timestamp).
```

```text
FROZEN OBSERVATION RECONCILIATION = PASS
All 26 real observations are identical to the frozen H03 observation population.
```

---

## 8. Locked MBB Inference

```text
NOT RUN.

Reason: the slice's own gate conditions the inference call on
    REAL MEASUREMENT = PASS  AND  FROZEN OBSERVATION RECONCILIATION = PASS,
and the earlier dataset gate failed (STOP-02). The canonical entry point
`h03_statistical_inference.run_direction_inference` was therefore NOT called for
this measurement, no new inference artifact was produced, and the lower-level
`moving_block_bootstrap_means` was not called either (no contract bypass).

The implementation itself remains verified: the previous slice's artifacts
(`statistical_contract/inference/{long,short}.json`) are byte-unchanged and still
carry valid content fingerprints bound to the locked contract.
```

---

## 9. LONG / SHORT Results

```text
NOT RUN (blocked before inference).

For reference only, the previously verified IMPLEMENTATION VERIFICATION artifacts
remain (unchanged by this slice):
  long.json   n 13 · gross 118.120425 · net 101.120425 · CI [28.904499, 180.966279]
  short.json  n 13 · gross  17.518500 · net   0.518500 · CI [-27.453489, 37.760280]

No comparison against the 22 bps hurdle was performed anywhere in this slice.
```

---

## 10. Provenance

| Layer | Identity / reference | Producer | Input | Artifact | Fingerprint |
|---|---|---|---|---|---|
| Binance historical data | BTC/USDT 1h · limit 1000 · since 1787000400000 | `CcxtOHLCVSource` (ccxt 4.5.59) | public spot endpoint (no auth) | in-memory (staged copy only for identity computation) | n/a |
| Dataset (logical) | `binance-spot-btcusdt-1h-1787000400000-1790596800000` | `build_dataset_identity` | fetched bars | — | reproduces YES |
| Dataset (byte) | `8484801b…` locked vs `95af65c2…` real | `build_dataset_identity` | `bars.jsonl` | frozen `dataset/bars.jsonl` | **does NOT reproduce** |
| ReplayManifest | `…-replay` · provider `ccxt-binance-spot-public` | `ReplayManifest` (frozen run) | dataset byte identity | `replay_manifest.json` | bound to `8484801b…` (a real run would differ) |
| ResearchRun | `50ce0726…` · run fingerprint `b04cedb7…` | frozen VS-02B run | dataset + replay + mapping | `run_manifest.json` | unchanged |
| H03 EVENT measurement | 26 usable events (13/13) | `detect_crossover_events` + `measure_event_direction_oos` | real fetched bars | none persisted (slice blocked) | matches the frozen population |
| Locked statistical contract | `h03-statistical-contract-v1` | `statistical_contract.py` | HD-2…HD-7 decision | `statistical_contract/statistical_contract.json` | `366c93e4…` |
| Locked MBB inference | — | — | — | — | **NOT PRODUCED (blocked)** |

```text
Every layer reproduces exactly EXCEPT the dataset byte-identity link, which is the
blocker.
```

---

## 11. Tests

```text
Unit:        rtk pytest tests/test_h03_statistical_inference.py
                          tests/test_statistical_contract.py
                          tests/test_event_qualification_policy.py -q  = 102 passed
Integration: rtk pytest tests/test_h03_real_measurement_locked_inference.py -q
                                                                      = 18 passed · 7 skipped
Real-data:   included in the integration run above — the fetch is a REAL public
             Binance call (1000 bars).
               REAL DATA = YES · SOURCE = canonical Binance historical source
               NETWORK = data-only · ORDERS = ZERO
Regression:  rtk pytest tests/governance -q                          = 137 passed
Full pytest: NOT RUN
```

| Requirement | Test |
|---|---|
| T1 canonical real-data source resolves | `test_t1_canonical_real_data_source_resolves` |
| T2 DatasetIdentity window matches the locked contract | `test_t2_dataset_ref_window_matches_locked_contract` |
| T3 frozen identity recomputes / real fetch mismatches | `test_t3_frozen_dataset_identity_recomputes_from_the_stored_bytes`, `test_t3_real_fetch_detects_dataset_byte_identity_mismatch`, `test_t3_differing_bar_is_outside_every_observation_window` |
| T4 EVENT semantics | `test_t4_event_semantics_verified` |
| T5 entry/exit semantics | `test_t5_entry_exit_semantics_match_the_frozen_anchors` |
| T6 / T7 / T8 counts | `test_t6_t8_observation_counts_match` |
| T9 timestamps | `test_t9_observation_timestamps_exact_match` |
| T10 gross returns and gap stats | `test_t10_gross_returns_exact_match_elementwise`, `test_t10_gap_statistics_match_the_frozen_audit` |
| T11 no STATE contamination | `test_t11_no_state_contamination` |
| T12 no pooled directions | `test_t12_directions_are_separate_never_pooled` |
| T13 gross preserved | `test_t13_measurement_output_is_gross` |
| T14 cost applied once, only at inference | `test_t14_cost_is_applied_exactly_once_and_only_at_inference` |
| T15–T18 locked MBB on real observations | **NOT RUN — BLOCKED** (skipped with the STOP-02 reason) |
| T19 contract fingerprint unchanged | `test_t19_contract_fingerprint_unchanged` |
| T20 / T21 artifact fingerprint and provenance | `test_t21_previous_verification_artifacts_are_unchanged` (T20 blocked with T15–T18) |
| T22–T25 no Claim / Qualification / Certification / orders | `test_t22_to_t25_no_claim_qualification_certification_or_orders` |

```text
No test was faked. Every BLOCKED item is reported as NOT RUN with its reason; the
7 skips are exactly the inference steps STOP-02 forbids executing.
```

---

## 12. Boundary

```text
22 bps                   = UNCHANGED (referenced only; never compared)
17 bps                   = UNCHANGED
n >= 50                  = UNCHANGED
net > 0                  = UNCHANGED
Locked Contract          = UNCHANGED (fingerprint re-verified)
Multiplicity declaration = UNCHANGED (m = 2)
HD-1 … HD-7              = UNCHANGED (read only)
Claim / Qualification / Certification / Candidate / EvidencePackage / Authority
                         = UNCHANGED and NOT RUN
D7 / C06 / C07 / C08 / OMS = UNCHANGED
ExecutionTruth / EconomicSample / REAL_TRADING_ELIGIBLE = UNCHANGED
Identity                 = NONE created (no namespace, no gate, no new run/dataset id)
Historical artifacts     = UNCHANGED (frozen dataset, replay manifest, qualification
                           results, criterion artifacts and the previous inference
                           artifacts are all byte-unchanged; nothing overwritten)
Frozen Zone              = ZERO-DIFF
Orders                   = ZERO · Binance order endpoints NOT CONTACTED
Commit                   = NOT DONE (forbidden) · Push = NOT DONE
```

```text
Files added by this slice:
    tests/test_h03_real_measurement_locked_inference.py
    docs/system-reconstruction/18-22bps-statistical-decision/H03-REAL-MEASUREMENT-LOCKED-INFERENCE.md
No production code was added or modified, and no artifact was written under the
run root.
```

---

## 13. Remaining Blocker

```text
THE BLOCKER
  The locked H03 run's dataset contains a partially-formed FINAL candle (index 999,
  ts 1790596800000). Its frozen values are a mid-formation snapshot (volume
  571.17886 vs the final 1210.60365; high 83500.0 vs 83631.43; close 83327.11 vs
  83579.75), so a fresh canonical fetch reproduces 999/1000 lines but can never
  reproduce the dataset byte identity (8484801b…) or the logical identity
  (f0c87c50…) that the frozen ResearchRun is bound to.
  Consequence: DatasetIdentity -> ReplayManifest -> ResearchRun cannot be
  reproduced by a new real measurement, so no conforming real-measurement run can
  be produced today.

WHAT IS NOT THE PROBLEM (evidence)
  the measurement path and the observation population: 26 real observations,
  13 LONG + 13 SHORT, timestamps exact, gross returns elementwise max |diff| = 0.0,
  entry/exit anchors exact. The H03 EVENT population reproduces perfectly.
  The differing bar lies outside every observation window (max exit bar 974 < 999).

HUMAN DECISIONS (choose one)
  (1) WAIVE the dataset byte-identity gate for H03, recording explicitly that the
      frozen dataset's final candle is a partial snapshot and that the observation
      population was reconciled exactly; then re-enter measurement + locked MBB
      against a re-fetched (finalised) dataset.
  (2) AMEND the measurement contract to exclude a not-yet-closed final candle
      (a closed-candle rule) — a contract change requiring a new contract version.
  (3) RE-RUN the upstream VS-02B foundation run under a closed-candle policy so the
      frozen dataset, replay manifest and run identity are regenerated consistently
      (a new run identity -> requires a Human Gate).
  (4) Keep the current dataset as the only admissible one and record H03 real
      measurement as permanently non-reproducible from the public source.

CARRIED-OVER BLOCKERS (unchanged from earlier slices, not addressed here)
  * consumer wiring of the inference artifacts = NOT DONE (it would change
    Qualification / Certification semantics);
  * the seed material has no direction axis (LONG seed == SHORT seed);
  * entry/exit semantics are not contract fields (recorded as provenance only);
  * the Holm p-value basis is not declared, so no real multiplicity record exists;
  * the Change Ledger row for the contract lock is still deferred.

NEXT VERTICAL SLICE (not executed here)
  the H03 real-measurement slice can only be re-entered after the Human chooses one
  of (1)…(4). Once a conforming real measurement exists, the natural next step is
  H03 REAL EVIDENCE -> CLAIM PLANE — which this slice did NOT start.
```

---

## 14. Final Verdict

```text
H03 Real Measurement:
BLOCKED

Frozen Observation Reconciliation:
PASS

Locked MBB:
NOT RUN

LONG:
NOT RUN

SHORT:
NOT RUN

Inference Artifacts:
NOT CREATED

Provenance:
PARTIAL (the dataset byte-identity link fails; all other layers verified)

Claim:
NOT RUN

Qualification:
NOT RUN

Certification:
NOT RUN

Orders:
ZERO
```

```text
STOP.
No Claim / Qualification / Certification was produced. No 22 bps verdict was
computed. The locked statistical contract and the H03 EVENT semantics were not
modified. No order was generated. Nothing was committed or pushed.
```
