# H03 — Dataset Reproducibility → Human Decision

> **Type:** read-only audit + Human decision package. No fix, no selection, no
> contract change, no re-run, no measurement, no MBB, no Claim / Qualification /
> Certification, no commit, no push, no orders.
> **Baseline:** `master` @ `35a784f`, 2026-09-30.
> **Outcome:** `HUMAN DECISION REQUIRED` (`H03-DATASET-REPRODUCIBILITY`).

---

## 1. Baseline

```text
HEAD          35a784f919e12e124e17dbb15c7141bb11b0bd47
branch        master
working tree  12 pre-existing WIP tracked files (untouched) + the untracked files
              of the preceding H03 slices + this slice's two files
git diff --check -> exit 0
Frozen Zone   layer5_execution · core/config/binance_env.py · core/secrets ·
              application/live_preflight.py · config/small_live · config/soak_demo
              -> EMPTY = ZERO-DIFF
no reset / clean / stash / checkout; nothing overwritten
```

```text
Read-only sources traced (file → symbol → producer → validator → contract → test):
  contracts/dataset_identity.py            DatasetIdentity, DatasetFileEntry
  application/dataset_manifest.py          build_dataset_identity, verify_dataset_identity
  contracts/l1_replay_manifest.py          ReplayManifest (+ local-only validator)
  contracts/research_run.py                ResearchRun
  application/research_run_store.py        ResearchRunStore, verify_run_binding,
                                           classify_run_canonical_class
  application/l1_eligibility.py            requirement-based eligibility checks
  config/research/requirements.jsonl       H03 ResearchRequirement (req-h03-direct-v1)
  application/canonical_research_entry.py  persist_dataset, fetch_bars, build_entry_run
  application/research_foundation_run.py   VS-02B producer (producer_identity vs02b-foundation-run-v1)
  layer1_data/sources/ohlcv.py             CcxtOHLCVSource
  layer1_data/models.py                    OHLCVBar.is_closed
  experiments/data_adapter.py              the only closed-candle rule in the repo
  data/foundation_runs/vs02b-h03/**        frozen artifacts
```

---

## 2. STOP-02 Fact Pattern

```text
LOCKED DATASET (frozen, on disk, intact)
  dataset_ref            binance-spot-btcusdt-1h-1787000400000-1790596800000
  window                 first 2026-08-17T21:00:00Z  last 2026-09-28T12:00:00Z
  rows                   1000   ·   bars.jsonl bytes 121,923
  file sha256            5607e4b13ff8af458d849d4c1eac12235965382715eaf55aa9eb53518a94531d
  dataset_sha256         8484801bb3d9045f6dd03297ea12b6d591ceeb662ca1a5c332b9898495643cff
  logical identity       f0c87c50f7c929e81040e9b5644249e38dd003ae7a649b5a7e45445a103f599b
  lock_sha256            ac8f51f47d0ec0e35f864ea46e959199e5ea393e937472dff5618b644d4df0aa

FRESH DATASET (real Binance spot fetch of the same window)
  dataset_ref            SAME (logical window match)
  dataset_sha256         95af65c2467686aa97ff51c12db35a1248970dc01afb82ae0e6d14240781aa66
  logical identity       4eaf15f1d740e2e8e5281c4c4e91d51c5a69db0e2ab6da814cf267ecd9a6516a
  byte-identical lines   999 / 1000   ·   differing line index 999 (the LAST row)

FIRST / ONLY MISMATCH — the final candle
  frozen   open 83082.53 · high 83500.0  · low 83011.48 · close 83327.11  · volume   571.17886
  live     open 83082.53 · high 83631.43 · low 83011.48 · close 83579.75  · volume  1210.60365
  open and low IDENTICAL; high / close / volume strictly lower in the frozen copy

MAX DIFFERENCE
  1 of 1000 bars; dataset byte identity and logical identity differ as a consequence.
```

```text
REQUIRED CORRECTION to the previous slice's document (documentation-only):
  `H03-REAL-MEASUREMENT-LOCKED-INFERENCE.md` labels the frozen final candle as
  "2026-09-28T06:00:00Z" and the window as "2026-08-19T23:00Z .. 2026-09-28T06:00Z".
  Those UTC LABELS ARE WRONG.  Authoritative conversion:
      1787000400000 ms -> 2026-08-17T21:00:00Z     (not 2026-08-19T23:00Z)
      1790596800000 ms -> 2026-09-28T12:00:00Z     (not 2026-09-28T06:00:00Z)
  Every NUMERIC statement in that document (byte identities, indices, counts,
  reconciliation, max |diff| = 0.0) remains correct; only the human-readable UTC
  labels were mis-converted. This slice's §20 scope allowed one main document only,
  so the correction is recorded here rather than edited in place.
```

---

## 3. Dataset Identity Analysis

```text
byte identity (dataset_sha256)
  contracts/dataset_identity.py :: DatasetIdentity.dataset_sha256
      fingerprint({ "manifest_version": "dataset-manifest-v1",
                    "files": [ {path, sha256, bytes}, ... ] })
  built by application/dataset_manifest.py :: build_dataset_identity()
      -> per-file sha256_file() over the ACTUAL bytes + file size
  => it binds FILE BYTES. Changing one row changes it.

logical identity (dataset_identity_fingerprint)
  DatasetIdentity.dataset_identity_fingerprint
      fingerprint({ fingerprint_target: "dataset_identity_v1",
                    version: "dataset-identity-v1",
                    dataset_ref, dataset_sha256, lock_sha256 })
  => a window REF plus the byte identity plus the lock document hash. Because it
     embeds dataset_sha256, a single changed row changes the logical identity too.

verifier
  verify_dataset_identity(identity, root) -> (ok, reasons)
      re-hashes the stored bytes and compares size + sha256; mismatch =
      DATASET_BYTES_MISMATCH (a run-level integrity failure -> BLOCK).
```

```text
FACT — dataset_ref does NOT determine the bytes.
  The run root holds THREE run payloads, all with the SAME dataset_ref and the
  same 1000 rows / 121,923 bytes, but THREE different file hashes:
      a99176f2…  written 2026-09-28T12:21:54.902Z   file sha 070329f92f2c…
      58b19dbc…  written 2026-09-28T12:22:53.897Z   file sha 653e7b51bb81…
      50ce0726…  written 2026-09-28T12:23:20.331Z   file sha 5607e4b13ff8…  (surviving)
  All three identity payloads report the same dataset_window
  {first 2026-08-17T21:00:00Z, last 2026-09-28T12:00:00Z}.
  => the window/ref is stable; the BYTES are a snapshot of a live feed.
```

---

## 4. ReplayManifest Analysis

```text
authority  contracts/l1_replay_manifest.py :: ReplayManifest (frozen pydantic model)
fields     replay_ref · dataset_ref · dataset_byte_identity · dataset_logical_identity ·
           provider_id · normalization_version · clock_semantics · replay_source ·
           produced_at_utc · producer_identity · (optional state_ref, requirement_ref)
producer   the run builder sets dataset_byte_identity / dataset_logical_identity from
           the DatasetIdentity it just computed (canonical_research_entry.build_entry_run)
validator  the model itself: ids must be canonical identifiers, the two identity
           fields must be 64-char hex, and — decisively —
               REASON_REPLAY_SOURCE_NOT_LOCAL: any replay_source entry containing
               "://" raises. Docstring: "A replay source is a LOCAL artifact path
               list -- never a network address, so a replay can never silently
               re-acquire data."
frozen     dataset_byte_identity 8484801b… · dataset_logical_identity f0c87c50… ·
           replay_source ["dataset/bars.jsonl"] · produced_at_utc 2026-09-28T12:23:20.327884Z
           provider_id ccxt-binance-spot-public · normalization none-raw-klines-v1
```

```text
FACT (the architectural answer to "archive vs re-fetch"):
  the canonical contract makes replay a LOCAL, byte-bound operation and explicitly
  forbids re-acquisition over the network. The system is therefore designed as
      B: the canonical dataset artifact is the immutable replay authority
and NOT as
      A: "re-fetch from the public source and obtain identical bytes".
  Evidence: the model validator above + the fact that replay_source is a local
  relative path list + verify_dataset_identity() re-verifying stored bytes.

INFERENCE: a public-source re-fetch that differs from the frozen bytes does not, by
  itself, violate the ReplayManifest design. What it does violate is any flow that
  would bind NEW bytes while presenting the OLD identity (forbidden by §14 of this
  slice's order), or that would claim a re-fetch reproduces the frozen dataset.
```

---

## 5. ResearchRun Analysis

```text
binding    ResearchRunRequest carries research_unit_ref, lock_sha256, dataset_ref,
           dataset_files; the run payload carries the full dataset_identity
           (files + window + rows) and the run fingerprint.
state      application/research_run_store.py: append-only. "the same
           research_run_id is idempotent when the payload is identical, and refused
           when it differs"; locating requires exactly one canonical match.
class      classify_run_canonical_class() -> CANONICAL_BOUND if the run has an
           admission binding, else LEGACY_UNBOUND ("stays readable and auditable,
           but it is not a canonical consumption input").
           FACT: the H03 run 50ce0726… has has_admission_binding = False
                 => H03's ResearchRun is LEGACY_UNBOUND today.
requirement config/research/requirements.jsonl :: req-h03-direct-v1
           (declared 2026-09-28 by "registry-owner (Human Gate Q2; Slice B review)")
               gaps_tolerated            = false
               required_byte_identity    = BYTE_IDENTITY_REQUIRED
               required_clock_semantics  = null
               required_completeness     = null
               required_normalization_version = null
               required_ordering         = MONOTONIC_REQUIRED
               required_provenance       = true
               required_provider         = ccxt_ohlcv
               required_replay_semantics = true
               required_schema_ref       = null
               required_seal             = SEALED_REQUIRED
           enforced by application/l1_eligibility.py:
               BYTE_IDENTITY_REQUIRED + not truth.has_byte_identity  -> INELIGIBLE
               required_replay_semantics + no replay_binding_ref     -> INELIGIBLE
               provider mismatch / gaps not tolerated / ordering     -> INELIGIBLE
```

```text
FACT: the H03 requirement demands (a) a byte identity on the dataset and (b) a
resolvable replay binding — i.e. it demands exactly the "archive + replay" shape of
§4, and it does NOT demand that a public re-fetch reproduce the bytes.
FACT: it also pins the provider to "ccxt_ohlcv" (so switching to another mirror is
not a free choice) and forbids gaps / requires monotonic ordering.
```

---

## 6. Partial Candle Analysis

```text
frozen final candle
  open time   2026-09-28T12:00:00Z
  close time  2026-09-28T13:00:00Z        (1h interval)
  interval    1h

snapshot instant (from stored metadata ONLY — no current-clock reasoning)
  run attempts written at  12:21:54.902Z · 12:22:53.897Z · 12:23:20.331Z
  replay_manifest.produced_at_utc = 2026-09-28T12:23:20.327884Z
  => the surviving dataset was written 23 min 20 s INTO the 12:00Z candle, i.e.
     while that candle was still open.
  volume evidence: frozen 571.17886 vs final 1210.60365 (47.2 % of the final hour)
```

```text
CAPABILITY GAP (recorded, not fixed)
  layer1_data/sources/ohlcv.py :: CcxtOHLCVSource.fetch()
      maps raw ccxt rows to {timestamp, open, high, low, close, volume} ONLY.
      It carries no is_closed flag and performs no closed/half-closed check; it
      cannot deterministically tell whether the last bar is closed (that would
      require the venue's server time or the existence of the NEXT bar).
  layer1_data/models.py :: OHLCVBar.is_closed: bool = True
      the field exists but DEFAULTS TO TRUE and has no consumer anywhere in src/
      outside its own declaration.
  layer1_data/sources/public_binance.py:42
      hard-codes "is_closed": True for every parsed candle — a second, independent
      place where closed-ness is asserted rather than determined.
  => the research/canonical path has NO deterministic closed-candle determination
     and no policy that excludes an in-progress final candle.

PRECEDENT (different plane, not reachable from research)
  experiments/data_adapter.py :: build_snapshot_from_raw(...)
      "A single observed_at_ms is frozen for the whole evaluation. Bars whose
       close_time > observed_at_ms are in-progress and dropped; remaining bars must
       be contiguous 5-minute closed candles."
      rule: _bar_close_ms(bar) = bar.timestamp + interval_ms; drop if > observed_at
      limits: INTERVAL_MS_BY_TIMEFRAME = {"5m": 300_000} — 1h is NOT supported, and
              this is the Experiment-0 plane, not the research acquisition path.
```

```text
FACT — the pattern is SYSTEMIC, not H03-specific. Every persisted foundation
dataset was fetched as "latest N bars" (the canonical fetch_bars() builds its
DataQuery WITHOUT `since`) and therefore ends on an in-progress candle:

  run            rows   last candle (open time)      frozen volume   live volume
  vs02b-h03      1000   2026-09-28T12:00:00Z             571.17886    1210.60365
  e2e-real-1      500   2026-09-28T16:00:00Z             469.38112    1107.71891
  h03-v1         8000   2026-09-29T05:00:00Z          473043.17      585826.75
  h03-v1b        8000   2026-09-29T05:00:00Z          473043.17      585826.75
  (in every case open and low match the final values while high / close / volume
   are the in-progress values captured at that run's fetch instant)
```

```text
§5 answer: the missing `since` in canonical_research_entry.fetch_bars() is a
QUERY-WIRING fact (it fetches "latest N" rather than a pinned window), and it is
also the mechanism that guarantees an in-progress final candle. Separately and
independently, the research source lacks closed-candle SEMANTICS (§6 capability
gap). Both facts are reported; neither was changed.
```

---

## 7. Observation Impact

```text
Verified on the frozen bytes (deterministic, no network):

  events detected        1000 bars -> 27   |  999 bars -> 27    IDENTICAL set
  usable observations    26                |  26               IDENTICAL
  LONG / SHORT           13 / 13           |  13 / 13          IDENTICAL
  observation returns    identical elementwise (max |diff| = 0)
  last event index       993 (dropped either way: exit 1003 exceeds both tails)
  max observation exit   974   <  999 (the differing bar)
  max signal index       964   -> MA20 / MA50 at indices <= 964 are unchanged
```

```text
=> the in-progress final candle has NO effect on the H03 historical observation
   population: it lies beyond every signal bar and beyond every exit bar.

DISTINCTION the decision must keep:
  * the CURRENT H03 historical population (26 observations) is unaffected by a
    closed-candle filter;
  * a FUTURE research population is affected by WHICH candle is last: with the
    present acquisition path the window always ends on an in-progress candle, so
    the next run's window/bytes/identity will differ again (the three attempts
    above are three such snapshots). The difference is in the DATASET, not in the
    H03 observation rule.
```

---

## 8. Option 1 — WAIVE DATASET BYTE IDENTITY

```text
meaning: allow H03 to run measurement on a freshly fetched (finalised) dataset,
         recording explicitly that the locked dataset's final candle is a partial
         snapshot, and accepting "logical window + exact observation
         reconciliation" as the basis.
```

| Question | Factual consequence (no recommendation) |
|---|---|
| **A. does it violate ReplayManifest authority / DatasetIdentity semantics / ResearchRun reproducibility?** | **ReplayManifest**: the frozen manifest is untouched and still verifies against its own bytes (`verify_dataset_identity` = ok), so nothing existing is invalidated. **DatasetIdentity**: its semantics are unchanged — any NEW dataset simply carries its own new byte identity. **ResearchRun reproducibility**: the design is replay-from-local-bytes (section 4: "a replay can never silently re-acquire data"), so new bytes mean a new run binding rather than a broken one — but the H03 statistical contract currently names `research_run_id 50ce0726…` and `dataset_ref …1790596800000`, so a waiver cannot keep those bindings truthful while measuring different bytes. |
| **B. keep the frozen identity, or produce a new one?** | Two mutually exclusive branches; the choice is the Human's. **(i) keep the frozen identity** -> the measurement would consume bytes whose sha256 is not the recorded one, i.e. exactly the identity/bytes inconsistency this slice's §14 forbids. **(ii) produce a new dataset identity** -> new byte identity -> new logical identity -> consequently a new ReplayManifest and a new ResearchRun (see C). No third branch is both truthful and non-inventive. |
| **C. new ResearchRun / ReplayManifest needed?** | If a new dataset identity is adopted: **yes** — the ReplayManifest binds `dataset_byte_identity` and the ResearchRun binds the dataset identity and window, so both must exist for the new bytes (the store is append-only; the existing run and manifest remain as history). If the frozen identity is kept, no new objects are needed — but the binding is then false. |
| **D. Human Gate / Change Ledger?** | **Yes** for either branch: the H03 ResearchRequirement (`req-h03-direct-v1`) already declares `required_byte_identity = BYTE_IDENTITY_REQUIRED` and `required_replay_semantics = true`, so relaxing or re-binding them is a governance-artifact change (constitution §C/§F TYPE C; §H requires a Change Ledger entry). |

```text
Additional FACT shaping this option: the H03 run is LEGACY_UNBOUND today (no
admission binding). A new run produced by the same path would also be
LEGACY_UNBOUND unless an admission binding is created — so a waiver alone does not
make the result a canonical consumption input either.
```

---

## 9. Option 2 — AMEND CLOSED-CANDLE POLICY

```text
meaning: "the final, not-yet-closed candle does not enter the Research dataset".
```

| # | Question | Factual finding |
|---|---|---|
| 1 | Which contract owner should own the semantic? | The acquisition boundary: the dataset producer (`application/canonical_research_entry.py` :: `fetch_bars` / `persist_dataset`) decides what enters `bars.jsonl`; `DatasetIdentity` then binds whatever bytes exist. A second candidate is a new L1 requirement field (see 2). |
| 2 | Which layer? | `DataQuery` carries only symbol / kind / timeframe / limit / since -> not DataQuery. `DatasetIdentity` and `ReplayManifest` bind bytes, they do not filter them. `ResearchRun` consumes. `ResearchRequirement` is the only layer that already expresses data-quality demands (`required_seal`, `gaps_tolerated`, `required_ordering`, `required_byte_identity`) -> the semantic fits a requirement-level field (e.g. an only-closed-bars requirement) plus enforcement at acquisition. |
| 3 | Does it change DatasetIdentity semantics? | No — the identity still hashes the bytes it is given. It changes WHICH bytes exist. |
| 4 | Contract version bump? | Yes for the requirement contract if a new field is added (the requirement is a versioned governance artifact with a `requirement_id`), and for any producer behaviour change. |
| 5 | Human Gate? | Yes (TYPE C governance artifact + acquisition behaviour). |
| 6 | All research, or only H03? | Depends on placement: as a requirement field -> per hypothesis (H03 only); as hard-coded behaviour in the shared acquisition path -> all research runs. No existing switch for this exists. |
| 7 | Existing closed-candle precedent? | Only `experiments/data_adapter.py` (Experiment-0 plane, 5m-only: "Bars whose close_time > observed_at_ms are in-progress and dropped"). It is NOT reachable from the research path and does not support 1h. No research-plane precedent. |
| 8 | Historical frozen datasets? | Unaffected: artifact bytes are immutable and no existing identity is recomputed. But the **frozen H03 dataset stays partial**, so this option alone does NOT resolve STOP-02 — the current run's bytes would still differ from any newly acquired dataset. |

```text
Additional FACT: a closed-candle filter needs a deterministic "now" (the
experiments precedent freezes an `observed_at_ms`). The research acquisition path
records neither the fetch instant nor the query, so the filter would need a newly
recorded input — a contract/engineering addition, not a one-line fix.
```

---

## 10. Option 3 — RE-RUN VS-02B FOUNDATION

```text
meaning: closed-candle policy -> new dataset -> new ReplayManifest -> new
         ResearchRun -> new Evidence -> new criterion artifacts -> new Qualification
```

| # | Question | Factual finding |
|---|---|---|
| 1 | May VS-02B be re-run? | Nothing forbids it: `application/research_foundation_run.py` is a re-runnable producer (`FoundationRunConfig`), and the store is append-only rather than single-run. The existing run root already holds three attempts from the same day. |
| 2 | Must a new ResearchRun have a new identity? | Yes: the run identity is computed from the run payload (dataset identity, sequence, bindings). Different bytes -> different dataset identity -> different run id. A re-run ADDS a run; it cannot overwrite 50ce0726… (store: same id with a different payload is refused). |
| 3 | What happens to the old ResearchRun / Evidence / criterion artifacts / Qualification? | They remain as history (append-only store + separate immutable artifacts). The old run stays `LEGACY_UNBOUND`; nothing is deleted or rewritten. |
| 4 | Does it affect `statistical_contract.research_run_id`? | Yes. The locked contract names `research_run_id = 50ce0726…`, `dataset_ref = …1790596800000` and `evidence_ref`. A new run carries a new run id (and the same dataset_ref only if the window happens to be identical, which a fresh fetch will not be). Changing those fields changes the contract CONTENT -> new contract fingerprint -> a new contract artifact and a new lock decision; the existing locked contract cannot be edited without destroying its own lock semantics. |
| 5 | Must EvidenceIdentity / criterion artifacts / Qualification be regenerated? | Yes for the new run: they are per-run artifacts derived from that run's measurement. |
| 6 | Which existing artifacts remain usable? | All historical artifacts remain readable and auditable: the frozen dataset, its replay manifest, criterion artifacts, qualification results, the H03 statistical contract (version 1), the multiplicity declaration and the inference verification artifacts. They describe an earlier dataset snapshot. |
| 7 | Which must lapse? | None silently. What lapses is the ability to claim that a new measurement reproduced the old dataset bytes; the new run must carry its own identity chain. |
| 8 | Human Gate? | Yes — a new run identity plus a new dataset acquisition policy is governance-relevant (constitution §F TYPE C/D; §H Change Ledger). |
| 9 | Change Ledger? | Yes, for the policy/decision; the resulting code+data changes would be a later implementation slice. |

```text
CAUTION recorded for this option (FACT, not a recommendation): the closed-candle
policy that motivates Option 3 IS Option 2, so Option 3 = Option 2 + a full
re-derivation of the run/evidence chain, with the additional consequence that the
H03 statistical contract would need a NEW version bound to the new run. Repeating
the acquisition WITHOUT that policy would simply produce another in-progress-tipped
dataset and the same mismatch.
```

---

## 11. Option 4 — ACCEPT NON-REPRODUCIBLE DATASET (frozen-only)

```text
meaning: the current frozen dataset is the ONLY admissible dataset for H03, i.e.
         H03's data cannot be re-acquired byte-identically from the public source.
```

| # | Question | Factual finding |
|---|---|---|
| 1 | Does it violate ReplayManifest replay authority? | **No.** The contract is explicitly local-artifact based and forbids network re-acquisition (section 4). The frozen manifest still verifies against its own bytes (checked). |
| 2 | Does it violate a reproducibility contract? | Not the replay one. No repository requirement says a public re-fetch must reproduce stored bytes: `required_byte_identity` demands a byte identity (present) and `required_replay_semantics` demands a resolvable replay binding (present). |
| 3 | If not violated, what semantics allow it? | "Reproducibility = replay the immutable local artifact" plus the L1 requirement set `req-h03-direct-v1` (byte identity + replay semantics + sealed + monotonic + no gaps + provider pinned). |
| 4 | Must it be recorded, and as what? | It must be recorded, but the repository has NO existing status such as `REPRODUCIBILITY_EXCEPTION`, and inventing one is forbidden. The available existing mechanisms are a governance register entry (`docs/governance/KNOWN-AMBIGUITIES.md`, AMB-00x series) and/or a Change Ledger row. |
| 5 | Effect on future research runs? | None mechanically: each run pins its own dataset bytes. But the acquisition pattern (latest-N, in-progress tip, unpinned `since`) recurs for every new run unless Option 2 is adopted. |
| 6 | Does the ResearchRun then depend on the archived frozen dataset? | Yes: replay and verification of H03 must read the stored `dataset/bars.jsonl` (as the manifest specifies) rather than the network. |
| 7 | Does immutable archive / artifact storage already support this? | The run root `data/foundation_runs/vs02b-h03/` holds the artifact plus a recorded byte identity, and `verify_dataset_identity()` can re-verify the stored bytes against it at any time. FACT: `data/` is gitignored (.gitignore:9) and no artifact under `data/foundation_runs/` is tracked in git, so archive durability depends on the local disk / out-of-band backup rather than on version control. |

---

## 12. Decision Matrix

| Option | Contract compatibility | Replay impact | ResearchRun impact | Historical artifact impact | Human Gate | Engineering scope |
|---|---|---|---|---|---|---|
| 1 Waive byte identity | needs a recorded waiver/exception (the requirement demands byte identity today); the locked contract's run/dataset binding must be answered either way | no change to the frozen manifest; a new measurement needs its own manifest binding | new run + manifest if a new identity is adopted; none if the frozen identity is kept (binding then false) | none deleted; frozen artifacts stay as history | YES (TYPE C) | small if waived; small-to-medium if a new binding is produced |
| 2 Closed-candle policy | requirement/producer semantics change -> version bump | none on existing manifests | none directly | none | YES (TYPE C) | acquisition filter + a deterministic observation instant + a requirements field; affects all runs if placed in the shared path |
| 3 Re-run VS-02B | implies Option 2; the H03 statistical contract would need a NEW version bound to the new run | new manifest for the new dataset; the old manifest is retained | new run id + new evidence + new criterion artifacts + new qualification | all existing artifacts retained, none rewritten | YES (TYPE C/D) | largest: policy + full re-derivation of the run/evidence chain + contract re-lock |
| 4 Accept frozen-only | compatible with the existing replay and requirement semantics | replay stays local-only, exactly as designed | H03's run stays LEGACY_UNBOUND as today | none | YES to record the decision (register/ledger) | minimal: documentation/registration only |

```text
Factual consequences only. This is not a ranking: no option is labelled best,
worst, recommended or preferred.
```

---

## 13. Human Decision Pack

```text
DECISION H03-DATASET-REPRODUCIBILITY

Problem:
  the locked H03 dataset contains an in-progress (partial) final candle, so a fresh
  canonical fetch reproduces the logical window but not the byte identity.

Verified:
  999/1000 bars byte-identical         (only line 999 differs)
  26/26 observations identical         (gross returns, max |diff| = 0.0)
  13 LONG / 13 SHORT
  timestamps and entry/exit anchors exact
  the differing bar lies outside every observation window (max exit 974 < 999)
  the frozen dataset is byte-intact and its identity still verifies
  the partial-final-candle pattern is systemic across every foundation dataset

Unresolved:
  which canonical reproducibility semantics should govern H03 —
  "replay the immutable local artifact" (already the implemented design and the
  only shape the ReplayManifest contract permits) versus
  "a public re-fetch must reproduce the frozen bytes" (never implemented, and
  explicitly excluded as a replay mechanism).
```

| Option | what changes | what remains unchanged | identity impact | replay impact | research impact | governance impact |
|---|---|---|---|---|---|---|
| 1 Waive | a recorded exception/waiver for H03's byte identity plus a decision on which identity a new measurement binds | frozen dataset, frozen manifest, locked contract text, all history | none (frozen identity kept — untruthful binding) or a new dataset identity | none on the frozen manifest | measurement could proceed on re-fetched bytes | TYPE C gate + Change Ledger entry |
| 2 Closed-candle | acquisition/producer semantics (+ a recorded observation instant); a requirement field if scoped per hypothesis | all existing datasets and identities | none on existing data; new datasets get their own | none | future runs stop persisting an in-progress candle; H03's existing mismatch is NOT resolved by this alone | TYPE C gate + Change Ledger entry |
| 3 Re-run VS-02B | dataset, manifest, run, evidence, criterion artifacts, qualification, and the contract version binding them | all historical artifacts (append-only store, immutable files) | new dataset identity + new run identity | new manifest; the old one retained | a fully consistent new chain; the old chain remains as history | TYPE C/D gate + Change Ledger entry |
| 4 Accept frozen-only | a recorded decision that H03's dataset is archived-only and not re-acquirable | everything (no code, artifact or identity change) | none | replay stays local-only, as designed | H03 remains tied to the archived dataset; future runs keep their own snapshots | register entry and/or Change Ledger row |

---

## 14. Boundary

```text
Locked Statistical Contract   = ZERO-DIFF (fingerprint 366c93e4… re-verified)
Multiplicity declaration      = ZERO-DIFF (m = 2)
Dataset artifact              = ZERO-DIFF (bars.jsonl sha 5607e4b1… unchanged)
ReplayManifest                = ZERO-DIFF
ResearchRun                   = ZERO-DIFF (all three run payloads unchanged)
H03 EVENT semantics           = ZERO-DIFF (horizon 9, overlap ALLOW — read only)
22 bps / 17 bps / n>=50 / net>0 = UNCHANGED (referenced, never compared)
Claim / Qualification / Certification / Candidate / EvidencePackage / Authority
                              = UNCHANGED and NOT RUN
D7 / C06 / C07 / C08 / OMS / ExecutionTruth / EconomicSample /
REAL_TRADING_ELIGIBLE         = UNCHANGED
Frozen Zone                   = ZERO-DIFF
Orders                        = ZERO (no venue endpoint contacted)
Commit / Push                 = NOT DONE / NOT DONE
```

```text
Files added by this slice (read-only audit):
    tests/test_h03_dataset_reproducibility.py
    docs/system-reconstruction/18-22bps-statistical-decision/H03-DATASET-REPRODUCIBILITY-HUMAN-DECISION.md
No production code was modified, and no contract, artifact, identity or governance
file was changed. The one required documentation correction (section 2) is recorded
here and NOT applied to the previous slice's document, because this slice's scope
permitted one main document only.

Tests run (read-only, no network):
    rtk pytest tests/test_h03_dataset_reproducibility.py -q   = 7 passed
```

---

## 15. Final STOP

```text
H03 Dataset Reproducibility:
HUMAN DECISION REQUIRED

STOP-02:
CONFIRMED

Locked Dataset:
PARTIAL FINAL CANDLE

Fresh Dataset:
LOGICAL WINDOW MATCH
BYTE IDENTITY MISMATCH

Observation Population:
26 / 26 EXACT MATCH

LONG:
13 / 13

SHORT:
13 / 13

Inference:
NOT RUN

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
Human Decision Required:
H03-DATASET-REPRODUCIBILITY

  Option 1  Waive dataset byte identity
  Option 2  Amend closed-candle policy
  Option 3  Re-run VS-02B foundation
  Option 4  Accept frozen-only (archived) dataset

Factual consequences for each are in sections 8-12. No option is recommended.
```

```text
STOP. Waiting for the Human Decision. No measurement, no MBB, no Claim, no
Qualification, no Certification, no order, no commit, no push.
```
