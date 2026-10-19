# H03 — Closed-Candle Acquisition Implementation

> **Type:** implementation + real-data acquisition + canonical admission.
> **Result:** `PASS` (no MBB, no Claim, no Qualification, no Certification, no
> orders, no commit, no push).
> **Baseline:** `master` @ `35a784f`, 2026-09-30.
> Implements the locked semantics H1-H8 from
> `docs/system-reconstruction/19-h03-closed-candle-admission/`.

---

## 1. Result

```text
H03 CLOSED-CANDLE ACQUISITION = PASS

REAL Binance historical data
    -> VENUE-TIMED acquisition          (venue server time, fail closed)
    -> CLOSED-CANDLE filter             (syntactic, inclusive boundary)
    -> EXPLICIT [start, end) window     (no "latest N")
    -> ACQUISITION MANIFEST             (provenance, never identity)
    -> DatasetIdentity                  (bytes only)
    -> ReplayManifest                   (local immutable replay)
    -> DatasetTruth + ResearchDataAdmission
    -> CANONICAL_BOUND ResearchRun      (run 48762ef2…, verify_run_binding PASS)

MBB / Claim / Qualification / Certification = NOT RUN
Orders = ZERO · Commit = NOT DONE · Push = NOT DONE
```

---

## 2. Baseline

```text
HEAD          35a784f919e12e124e17dbb15c7141bb11b0bd47
branch        master
Frozen Zone   layer5_execution · core/config/binance_env.py · core/secrets ·
              application/live_preflight.py · config/small_live · config/soak_demo
              -> ZERO-DIFF before and after
git diff --check -> exit 0
pre-existing WIP: 12 modified tracked files + untracked files owned by the user,
                  untouched and not attributed to this slice
```

---

## 3. Changes

| File | Change |
|---|---|
| `src/sigforge/contracts/l1_research_requirement.py` | `+ required_closed_candles: bool = False` (default keeps v1 semantics) |
| `src/sigforge/contracts/l1_dataset_truth.py` | `+ closed_candle_policy: str \| None` (FACT + `_TEXT_FIELDS`) |
| `src/sigforge/application/l1_eligibility.py` | `+ REASON_CLOSED_CANDLES_UNPROVEN` check (required but unproven -> INELIGIBLE) |
| `src/sigforge/layer1_data/sources/ohlcv.py` | `+ CcxtOHLCVSource.fetch_server_time_ms()` and `ServerTimeUnavailableError` (no local-clock fallback) |
| `src/sigforge/application/closed_candle_acquisition.py` | **NEW** — closure predicate, [start,end) filter, pagination, window verification, acquisition manifest, full chain runner |
| `src/sigforge/application/canonical_research_entry.py` | `persist_dataset(..., acquisition=…)`; `resolve_research_requirement(..., requirement_id=…)`; `assemble_dataset_truth(..., closed_candle_policy=…)`; `build_entry_run(..., requirement_id=…, closed_candle_policy=…)` |
| `config/research/requirements-h03-v2.jsonl` | **NEW** — `req-h03-direct-v2` with `required_closed_candles: true` |
| `tests/test_h03_closed_candle_acquisition.py` | **NEW** — T1-T28 |
| (untouched) `config/research/requirements.jsonl` | `req-h03-direct-v1` left byte-identical; v2 lives in a separate file so v1 resolution semantics do not change (see §12/§18) |

```text
No change was made to: DatasetIdentity semantics, ReplayManifest authority/model,
ResearchRun identity, ResearchDataAdmission, the H03 statistical contract v1, any
threshold (22 / 17 / n>=50 / net>0), the EVENT semantics or horizon, and no new
identity / namespace / Human Gate was created.
```

---

## 4. Acquisition Semantics

```text
H1 SYNTACTIC CLOSED   close_time = open_time + timeframe_duration
                      (the klines carry only the open timestamp; no venue close
                       timestamp and no next-candle dependency is used)
H2 INCLUSIVE          closed iff close_time <= observed_at
H3 VENUE SERVER TIME  observed_at = CcxtOHLCVSource.fetch_server_time_ms()
                      -> any venue failure raises ServerTimeUnavailableError and
                         aborts the acquisition (NO local-clock fallback exists in
                         the module — asserted by a source scan in T4/T5)
H5 EXPLICIT WINDOW    the canonical dataset window is [start, end); the shared
                      DataQuery has no `end` field, so the window is realised at
                      the producer level: `since=start` + pagination + explicit
                      `ts < end` filtering + closed-candle filtering. Implementation
                      detail; the SEMANTICS is the explicit interval.
H6 PER REQUIREMENT    req-h03-direct-v2 declares required_closed_candles = true;
                      the producer enforces it; DatasetTruth proves it via
                      closed_candle_policy; produce_admission verifies it and
                      returns INELIGIBLE when it is missing.
```

```text
Rejected by construction (fail-closed): empty/inverted window, unsupported
timeframe, duplicate timestamps, non-monotonic order, out-of-window bar, any
unclosed bar inside the accepted set, and no accepted bars at all.
```

---

## 5. Venue Time Evidence

```text
capability   ccxt 4.5.59 binance: has['fetchTime'] = True (verified offline;
             no network call was used for the capability check)
wiring       CcxtOHLCVSource.fetch_server_time_ms()  -> exchange.fetch_time()
failure mode returns int(ms) or raises ServerTimeUnavailableError
             ("VENUE_SERVER_TIME_UNAVAILABLE:<ExceptionType>") — never a fallback
precedent    application/binance_funding_income.py server_time_ms() already treats
             the venue clock as authoritative and fails closed when absent
recorded     the value is written to the acquisition manifest as
             observed_at_ms / observed_at_utc / observed_at_semantics
             = "VENUE_SERVER_TIME"
REAL RUN     observed_at = 2026-09-30T15:08:36.172000Z  (venue server time)
```

---

## 6. Closed-Candle Evidence

```text
REAL RUN (BTC/USDT 1h, requested window 2026-09-29T16:00:00Z → 2026-09-30T16:00:00Z)
    bars fetched ............ 24
    accepted (closed) ....... 23
    excluded unclosed tail .. 1     (the venue's in-progress 15:00Z candle, whose
                                     derived close 16:00Z is after observed_at)
    excluded out of window .. 0
    missing intervals ....... 0
    first accepted .......... 2026-09-29T16:00:00Z
    last accepted ........... 2026-09-30T14:00:00Z  (close 15:00Z <= 15:08:36Z)
    dataset bars.jsonl ...... sha256 c85346422466c0d47aab237e9107702a6349f2dff2c953244cd2d4ae7262e9ba
```

```text
The tail exclusion is the exact behaviour the policy exists for: the in-progress
candle was REQUESTED (it is inside [start,end)) and EXCLUDED (not force-accepted),
so the dataset carries only candles that were closed at the venue instant.
```

---

## 7. Dataset Window

```text
requested   [2026-09-29T16:00:00Z, 2026-09-30T16:00:00Z)      ("[start, end)")
accepted    [2026-09-29T16:00:00Z, 2026-09-30T15:00:00Z)      (last closed candle)
excluded    1 unclosed tail candle (its open time is inside the requested window)
dataset_ref binance-spot-btcusdt-1h-1790697600000-1790776800000
```

```text
"latest N" is not used anywhere in the new path: the window comes from explicit
start/end values, and the fetch is `since=start` + pagination + client-side end
filtering (T7/T8 assert that an empty window is refused and that pagination is
actually exercised: T9/T10/T11 over 2500 bars / 3 pages).
```

---

## 8. Acquisition Manifest

```text
carrier   data/foundation_runs/vs02c-h03-closed-candle/dataset/dataset_manifest.json
          (the EXISTING dataset manifest dict — no new contract, no new identity)
          referenced by DatasetTruth.acquisition_manifest_ref
          = "dataset/dataset_manifest.json"   (unchanged reference)
keys      manifest_version · producer · source · provider · venue · market_type ·
          symbol · timeframe · requested_start_ms/_utc · requested_end_ms/_utc ·
          window_semantics · acquisition_started_at_utc ·
          acquisition_completed_at_utc · observed_at_ms · observed_at_utc ·
          observed_at_semantics · closed_candle_policy ·
          closed_candle_policy_version · normalization_version · clock_semantics ·
          raw_bars_fetched · accepted_bars · first/last_accepted_ts_ms ·
          last_accepted_close_time_ms · missing_intervals ·
          excluded_unclosed_tail · excluded_out_of_window · dataset_artifact
values    closed_candle_policy = SYNTACTIC_INCLUSIVE
          closed_candle_policy_version = closed-candle-syntactic-inclusive-v1
          window_semantics = HALF_OPEN_START_INCLUSIVE_END_EXCLUSIVE
          clock_semantics = venue-ms-utc · normalization_version = none-raw-klines-v1
```

---

## 9. DatasetIdentity

```text
built with the EXISTING producer  build_dataset_identity(files=["bars.jsonl"], …)
verified with                     verify_dataset_identity(...) -> ok, no reasons
dataset_sha256 (byte identity)    b4796dca54f34f47…
dataset_identity_fingerprint      06db2dba9cab1ac083a8d67aa190e207cb7c376368c37bc4d72d6c1d726fb6d9
rows                              23
```

```text
IDENTITY RULE PRESERVED (T15): observed_at appears nowhere in the dataset identity
payload — the identity hashes the produced bytes only (the file entry sha256 equals
sha256(bars.jsonl) exactly). observed_at lives in the acquisition manifest, i.e.
provenance (HOW/WHEN/WHY), never identity (WHAT).
```

---

## 10. ReplayManifest

```text
replay_ref        binance-spot-btcusdt-1h-1790697600000-1790776800000-replay
replay_source     ("dataset/bars.jsonl",)          LOCAL ONLY, no "://"
dataset_byte_identity    b4796dca…  (binds the produced bytes)
dataset_logical_identity 06db2dba…  (binds the identity payload)
provider_id       ccxt-binance-spot-public
normalization_version none-raw-klines-v1 · clock_semantics venue-ms-utc
authority         UNCHANGED — the ReplayManifest model and its local-only validator
                  were not modified; T26/T27 assert replay stays local and that a
                  network source is rejected.
```

```text
Resolved decision (H8): acquisition metadata is recorded in the ACQUISITION
MANIFEST (`DatasetTruth.acquisition_manifest_ref`) rather than by extending the
frozen ReplayManifest model, which avoids any compatibility risk for existing replay
artifacts. The ReplayManifest therefore keeps its authority and its shape.
```

---

## 11. ResearchDataAdmission

```text
mechanism REUSED (no redesign, no new identity):
    resolve_research_requirement(intent, requirements_path=…, requirement_id="req-h03-direct-v2")
      -> assemble_dataset_truth(...)  (now also carries closed_candle_policy)
      -> produce_admission(truth=…, requirement=…, replay_manifest_ref=…)
      -> build_entry_run(...)  -> build_canonical_research_run(admission=…, requirement=…,
                                                               replay_manifest=…)
      -> verify_run_binding(...) -> save_run(...)
admitted          True
requirement_id    req-h03-direct-v2  (== run.admission_requirement_id)
replay ref        == run.replay_manifest_ref == replay_manifest.replay_ref
dataset binding   admission.dataset_truth.dataset_identity_fingerprint
                  == run.dataset_identity.dataset_identity_fingerprint  (06db2dba…)
closed candles    admission.dataset_truth.closed_candle_policy
                  = closed-candle-syntactic-inclusive-v1   (required by v2, proven by
                  the producer, verified by eligibility)
```

---

## 12. ResearchRun

```text
created through the canonical entry path (build_entry_run -> build_canonical_research_run)
— no hand-built ResearchRun, no admission bypass.

research_run_id                  48762ef21e31be5f8aec3e49d02fd648285ccf176dbbb5d0d72cb8dbd0c08f11
research_run class               CANONICAL_BOUND   (was LEGACY_UNBOUND before this slice
                                 for the 2026-09-28 run only)
verify_run_binding               PASS (no reasons)
run root                         data/foundation_runs/vs02c-h03-closed-candle/
legacy run 50ce0726…             unchanged, still LEGACY_UNBOUND, never upgraded
                                 (T22 asserts it; T16 asserts the old dataset bytes and
                                  contract v1 fingerprint are untouched)
```

---

## 13. H03 v2 Status

```text
H03 statistical contract v2 = PENDING EVIDENCE

reason   v2 must bind new research_run_id + dataset_ref + evidence_ref, and this
         slice deliberately stops BEFORE research measurement (no measured edge,
         no AlphaEvidence, no criterion artifacts), so no evidence_ref exists yet.
         Fabricating one is forbidden, and creating v2 early would be a lie.

recorded so the next slice can complete it:
    new research_run_id  48762ef2… (CANONICAL_BOUND)
    new dataset_ref      binance-spot-btcusdt-1h-1790697600000-1790776800000
    evidence_ref         (to be produced by the foundation measurement slice)
    unchanged semantics  MBB L=3 / R=5000 / percentile CI / cost 17 / hurdle 22 /
                         n>=50 / net>0 / EVENT / horizon 9 / multiplicity m=2 Holm

contract v1 remains LOCKED and untouched (fingerprint 366c93e4…, re-verified).
```

---

## 14. Tests

```text
Focused:      rtk pytest tests/test_h03_closed_candle_acquisition.py -q  = 15 passed
               (T1-T28 mapped; includes the REAL-DATA integration test, which ran
                against the live Binance public endpoint: real venue time, real
                OHLCV, 1 unclosed tail candle excluded, CANONICAL_BOUND run)
Contract:     tests/test_statistical_contract.py + test_h03_statistical_inference.py +
              test_h03_dataset_reproducibility.py + test_event_qualification_policy.py
                                                                        = 109 passed
L1/L2:        tests/test_l1_eligibility.py + test_l1_replay_classification.py +
              test_research_admission_contract.py + test_slice_b_admission.py
                                                                        = 43 passed
Governance:   rtk pytest tests/governance -q                            = 137 passed
Real-data:    REAL DATA = YES (inside the focused run above; data-only, no auth,
              no order)
Full pytest:  NOT RUN
```

```text
BASELINE BREAKAGE (not caused by this slice, reported as-is):
    tests/test_l2_canonical_entry.py + tests/test_l2_reference_immutability.py
        -> 14 failed / 0 passed
    both files are UNTRACKED user-WIP tests; they call
    `build_canonical_research_run(...)` without the `requirement` / `replay_manifest`
    keyword arguments that the function ALREADY requires at HEAD
    (`git show HEAD:src/sigforge/application/hg13_research_run_builder.py` shows the
    required kwargs). None of the code paths they exercise was modified by this
    slice. Recorded as pre-existing WIP breakage.
```

---

## 15. Provenance

| Layer | what / where / when / why | producer | identity |
|---|---|---|---|
| ResearchRequirement v2 | `config/research/requirements-h03-v2.jsonl` — declares `required_closed_candles = true` | registry-owner declaration (this slice) | `req-h03-direct-v2` (requirement_id) |
| Acquisition Policy | `closed-candle-syntactic-inclusive-v1` (H1/H2/H5/H6) | `application/closed_candle_acquisition.py` | policy id + version (manifest fields) |
| Venue Server Time | `observed_at = 2026-09-30T15:08:36.172Z`, from the Binance venue clock | `CcxtOHLCVSource.fetch_server_time_ms()` | recorded value (provenance) |
| Acquisition Manifest | `dataset/dataset_manifest.json → acquisition` | same module | none (never identity) |
| Dataset Artifact | `dataset/bars.jsonl` (23 rows, sha256 `c8534642…`) | `persist_dataset` | — |
| DatasetIdentity | `b4796dca…` (byte) / `06db2dba…` (logical) | `build_dataset_identity` | existing identity (WHAT) |
| ReplayManifest | `replay_manifest.json`, local `dataset/bars.jsonl` | `build_entry_run` | binds the two identities (replay authority) |
| DatasetTruth | references the manifest + `closed_candle_policy` | `assemble_dataset_truth` | reference aggregation (no identity) |
| ResearchDataAdmission | `admitted = True`, requirement `req-h03-direct-v2` | `produce_admission` | existing C-L1-10 object |
| CANONICAL_BOUND ResearchRun | `research_runs/48762ef2….json` | `build_canonical_research_run` | `research_run_id` (content-addressed) |
| H03 statistical contract | v1 LOCKED (untouched) · v2 PENDING EVIDENCE | — | contract fingerprint |

---

## 16. Frozen Zone

```text
before and after: ZERO-DIFF over
    src/sigforge/layer5_execution · src/sigforge/core/config/binance_env.py ·
    src/sigforge/core/secrets · src/sigforge/application/live_preflight.py ·
    config/small_live · config/soak_demo
git diff --check -> exit 0
no reset / clean / stash / checkout / rebase was executed
```

---

## 17. Boundary

```text
old H03 dataset (vs02b-h03)      UNCHANGED  (bars.jsonl sha 5607e4b1…, T16)
old H03 run 50ce0726…            UNCHANGED, still LEGACY_UNBOUND (T22)
H03 statistical contract v1      UNCHANGED  (fingerprint 366c93e4…)
DatasetIdentity semantics        UNCHANGED (byte + logical identity only)
ReplayManifest authority/model   UNCHANGED (local only, no network re-acquisition)
ResearchRun identity             UNCHANGED (content-addressed)
ResearchDataAdmission            UNCHANGED (reused)
22 / 17 / n>=50 / net>0          UNCHANGED
EVENT semantics · horizon 9      UNCHANGED
MBB / Claim / Qualification / Candidate / EvidencePackage / Certification /
Authority / TradeIntent / OMS / D7 / C06 / C07 / C08 / ExecutionTruth /
EconomicSample / REAL_TRADING_ELIGIBLE            NOT RUN · UNCHANGED
Orders                           ZERO (no auth, no demo, no testnet, no mainnet)
Identity                         NONE created (no new namespace, no new gate)
Commit / Push                    NOT DONE / NOT DONE
```

```text
Files added by this slice:
    src/sigforge/application/closed_candle_acquisition.py
    config/research/requirements-h03-v2.jsonl
    tests/test_h03_closed_candle_acquisition.py
    docs/system-reconstruction/20-h03-closed-candle-acquisition/H03-CLOSED-CANDLE-ACQUISITION.md
Run artifacts added (gitignored data/ tree):
    data/foundation_runs/vs02c-h03-closed-candle/**   (dataset, manifest, replay,
                                                      run, registry mapping, lock doc)
```

---

## 18. Remaining Blocker

```text
1. H03 STATISTICAL CONTRACT v2 IS PENDING EVIDENCE. It can only be created after the
   next slice produces the measured evidence for run 48762ef2…; fabricating an
   evidence_ref is forbidden.

2. ACQUISITION-INSTANT PROVENANCE, ONE RECORDED NUANCE (fully documented, no
   verifier impact). During smoke testing the same [start,end) window was fetched
   twice. Both attempts produced IDENTICAL dataset bytes and the identical
   dataset_ref/identity, but the run file is content-addressed, so the second
   attempt was refused as an overwrite (append-only store) while its
   `persist_dataset` call refreshed the dataset manifest. The manifest therefore
   records the LATER acquisition instant (2026-09-30T15:08:36Z) while the run's
   admission object carries the earlier attempt's `produced_at_utc`
   (2026-09-30T15:08:06Z). Every binding the verifier checks is consistent
   (`verify_run_binding` = PASS) and the bytes are identical; the difference is a
   metadata instant only. The harness blocks file deletion, so the earlier scratch
   state could not be removed; the next slice should perform its own clean,
   single-attempt acquisition into a fresh run root.

3. THE EXPLICIT `end` BOUND IS REALISED AT THE PRODUCER LEVEL, not by extending the
   shared `DataQuery` contract (which has no `end` field and is used by OHLCV, news,
   coingecko, public_binance and web_scrape sources). H5 explicitly allows internal
   `start + limit` / pagination / client-side filtering; a shared-contract `end`
   field remains an open design option for the Human.

4. REQUIREMENT v2 LIVES IN A SEPARATE FILE (`requirements-h03-v2.jsonl`). Appending
   it to the shared `config/research/requirements.jsonl` would make the default
   `(kind, hypothesis_id)` resolution ambiguous for H03 and thus change the
   behaviour of the existing requirement path (forbidden by the semantic lock's
   §14). The new file plus explicit `requirement_id` selection keeps v1
   byte-identical and its resolution semantics unchanged. Whether the project
   prefers a single file with an explicit supersede mechanism is a governance
   decision for the Human.

5. OUT OF SCOPE AND STILL OPEN FROM EARLIER SLICES: consumer wiring of the
   inference artifacts, the direction-absent seed material, entry/exit semantics not
   being contract fields, the Holm p-value basis, and the deferred Change Ledger row.
```

```text
STOP at CANONICAL_BOUND ResearchRun. No MBB, no Claim, no Qualification, no
Certification, no order, no commit, no push.
```
