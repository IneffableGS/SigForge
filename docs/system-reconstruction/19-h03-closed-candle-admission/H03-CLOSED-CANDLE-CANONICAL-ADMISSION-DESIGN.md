# H03 — Closed-Candle Policy + Canonical Research Admission (DESIGN)

> **Type:** read-only audit → semantic design → Human decision package.
> **No implementation.** No production code, no data fetch, no dataset / run
> regeneration, no MBB, no Claim / Qualification / Certification, no new identity,
> no new Human Gate, no commit, no push, no orders.
> **Baseline:** `master` @ `35a784f`, 2026-09-30.
> Human decision in force: **Option 2 (closed-candle policy) + Option 3 (re-run
> VS-02B)**, of which this slice designs only the **pre-implementation contract**.

---

## 1. Executive Result

```text
H03 CLOSED-CANDLE + CANONICAL ADMISSION:
DESIGN COMPLETE — HUMAN DECISION REQUIRED

Implementation            NOT STARTED
Real data fetch           NOT DONE
Dataset / Run regeneration NOT DONE
MBB / Claim / Qualification / Certification  NOT RUN
Orders                    ZERO
Commit / Push             NOT DONE / NOT DONE
```

```text
THE THREE CENTRAL FINDINGS OF THIS DESIGN

1. The canonical admission chain already EXISTS and needs NO new identity.
   `build_canonical_research_run(request, admission=..., requirement=...,
   replay_manifest=...)` binds an admitted `ResearchDataAdmission` plus
   `admission_dataset_ref` / `admission_requirement_id` / `replay_manifest_ref`
   onto the run, and `verify_run_references()` re-checks every binding.
   H03 is `LEGACY_UNBOUND` only because the VS-02B entry path
   (`canonical_research_entry.build_entry_run`) writes no admission at all
   (`ADMISSION_STATUS = "NOT_BOUND (Slice B)"`).

2. The closed-candle policy has NO owner today.
   `DataQuery` cannot express a bounded historical window (no end/until),
   `CcxtOHLCVSource` carries no closed-ness, `OHLCVBar.is_closed` defaults to
   True with no consumer, and no acquisition instant is recorded anywhere in the
   acquisition chain (the only `observed_at_utc` in the repository belongs to
   `DatasetStateRecord` — a reference, produced as wall-clock time, not part of
   any identity). => DESIGN GAP, not a wiring bug alone.

3. A `ResearchRequirement` is an ELIGIBILITY constraint, not an acquisition
   instruction. `produce_admission(dataset_truth, requirement)` only evaluates the
   `DatasetTruth` a producer already assembled; nothing in the acquisition path
   reads the requirement. Therefore a closed-candle rule written only into a
   requirement would never change what is fetched — it must be enforced at
   acquisition AND declared for verification, with the acquisition instant
   recorded so the verification is possible.
```

---

## 2. Baseline

```text
HEAD          35a784f919e12e124e17dbb15c7141bb11b0bd47
branch        master
working tree  12 pre-existing WIP tracked files (untouched) + the untracked files
              of the preceding H03 slices + this slice's document
git diff --check -> exit 0
Frozen Zone   layer5_execution · core/config/binance_env.py · core/secrets ·
              application/live_preflight.py · config/small_live · config/soak_demo
              -> EMPTY = ZERO-DIFF
no reset / clean / stash / checkout / restore
```

```text
Relevant existing state (all read-only, all unchanged by this slice):
  H03 statistical contract v1   LOCKED   366c93e4…  (binds run 50ce0726…, dataset_ref, evidence_ref)
  multiplicity declaration      m = 2 HOLM_BONFERRONI
  H03 dataset                   frozen, immutable, byte-verified (8484801b…)
  H03 ReplayManifest            local replay authority, binds that dataset (f0c87c50…)
  H03 ResearchRun 50ce0726…     LEGACY_UNBOUND (no admission binding)
  H03 MBB inference             2 verification artifacts only; NOT a real-measurement run
```

---

## 3. Existing Architecture (traced, EXISTING only)

```text
layer1_data/sources/ohlcv.py :: CcxtOHLCVSource.fetch(query)
    -> exchange.fetch_ohlcv(symbol, timeframe, query.since, query.limit)
    -> [{timestamp, open, high, low, close, volume}]        (6 fields only)

application/canonical_research_entry.py
    fetch_bars(intent)            DataQuery(symbol, kind, timeframe, limit)   [NO since]
    persist_dataset(bars, ...)    writes dataset/bars.jsonl + dataset/dataset_manifest.json
    build_entry_run(...)          build_dataset_identity -> ReplayManifest -> ResearchRun
                                  ADMISSION_STATUS = "NOT_BOUND (Slice B)"

application/research_foundation_run.py :: producer_identity "vs02b-foundation-run-v1"
    the VS-02B orchestration that produced the frozen H03 chain
    (uses fetch_bars / persist_dataset / build_entry_run)

contracts/dataset_identity.py :: DatasetIdentity
    dataset_sha256              = fingerprint(manifest_version + files[path, sha256, bytes])
    dataset_identity_fingerprint= fingerprint(target, version, dataset_ref,
                                              dataset_sha256, lock_sha256)
application/dataset_manifest.py :: build_dataset_identity / verify_dataset_identity

contracts/l1_replay_manifest.py :: ReplayManifest
    local-only replay_source (any "://" entry raises REPLAY_SOURCE_MUST_BE_LOCAL)
    binds dataset_ref, dataset_byte_identity, dataset_logical_identity, provider,
    normalization_version, clock_semantics, produced_at_utc

contracts/l1_eligibility.py :: ResearchDataAdmission   ("the single object L1 hands to L2")
    dataset_ref · requirement_id · verdict · dataset_truth · replay_manifest_ref ·
    produced_at_utc · producer_identity      (frozen; consistency-validated)
application/l1_eligibility.py :: produce_admission(dataset_truth, requirement)
    -> EligibilityVerdict -> ResearchDataAdmission        (pure, fail-closed)

contracts/research_run.py :: ResearchRun
    research_run_id = fingerprint(run_kind, research_unit_ref, lock_sha256,
                                  dataset_identity_fingerprint,
                                  hypothesis_identity_fingerprint,
                                  economic_unit_version, execution_model_ref)
    admission + admission_dataset_ref + admission_requirement_id +
    replay_manifest_ref  (populated ONLY by build_canonical_research_run)
application/hg13_research_run_builder.py :: build_canonical_research_run(
        request, *, admission, mapping_store, requirement, replay_manifest, ...)
application/research_run_store.py :: verify_run_binding / verify_run_references /
        classify_run_canonical_class   -> CANONICAL_BOUND | LEGACY_UNBOUND

contracts/l1_dataset_truth.py :: DatasetTruth  (reference aggregation, mints nothing)
    FACT_FIELDS include window_start_utc / window_end_utc / clock_semantics /
    normalization_version / observed_completeness / gap_status / ordering_status /
    replay_binding_ref;  PROVENANCE_FIELDS include provider_id /
    acquisition_method / acquisition_manifest_ref.  NO acquisition-instant field.
contracts/l1_dataset_state.py :: DatasetStateRecord.observed_at_utc   (wall-clock,
    produced by application/l1_dataset_state.build_day_state_record; a reference,
    never identity-bearing)
config/research/requirements.jsonl :: req-h03-direct-v1  (declares byte identity,
    replay semantics, provider, seal, ordering, gap tolerance)
experiments/data_adapter.py :: the ONLY closed-candle rule in the repository
    (Experiment-0 plane, 5m-only, drop when open_time + interval > observed_at_ms)
```

---

## 4. Closed-Candle Semantic Audit

### 4.1 Q1 — what is the "acquisition snapshot time" today?

| Candidate | Appears in the repository? | Verdict |
|---|---|---|
| A. Binance server time | never requested (`CcxtOHLCVSource` calls only `fetch_ohlcv`; no `fetchTime`, no server-time call anywhere in the research path) | **NOT IMPLEMENTED** |
| B. local fetch time | not recorded in the dataset, manifest, identity or replay manifest; only indirectly visible as file mtimes | **NOT IMPLEMENTED as a contract value** |
| C. `observed_at_ms` | exists **only** as `DatasetStateRecord.observed_at_utc`, produced by `build_day_state_record(observed_at_utc=_utc_now())` at state-assembly time; "records are references, not identities" | **EXISTS elsewhere, not an acquisition value** |
| D. query end time | `DataQuery` has no end/until field; `CcxtOHLCVSource` passes only `since` + `limit` | **NOT EXPRESSIBLE** |
| E. last fully closed candle time | not computed anywhere in the research path | **NOT IMPLEMENTED** |
| F. other existing contract | none found (dataset manifest carries only first_ts_ms / last_ts_ms / bars / source / venue / symbol / timeframe / auth) | **NONE** |

```text
=> DESIGN GAP: the canonical research acquisition path has NO defined snapshot
   time. This is a Human Decision (not a wiring detail).
```

### 4.2 Syntactic closed vs venue-confirmed closed

```text
syntactic closed      bar.close_time <= observed_at, where close_time is DERIVED
                      as open_time + interval (the definition the only existing
                      precedent uses; the stored klines carry only the OPEN
                      timestamp, so no venue close timestamp exists in the data)
venue-confirmed closed the venue itself asserts the interval is finished — e.g.
                      the NEXT candle exists, or a venue server time >= close_time
                      at request time

The repository today has NEITHER:
  * no derived close_time is computed anywhere in the research path;
  * no venue confirmation is requested (no server-time call, no next-candle check);
  * `OHLCVBar.is_closed` defaults to True with no consumer, and
    `public_binance.py:42` hard-codes "is_closed": True — i.e. closed-ness is
    ASSERTED, never DETERMINED.
=> the two semantics differ and only the syntactic one is even expressible today.
   Which one the contract must carry is a Human Decision.
```

### 4.3 CAPABILITY GAP (recorded, not fixed)

```text
CAPABILITY GAP 1  no closed-candle determination in CcxtOHLCVSource or any
                  research-plane source (6-field mapping only)
CAPABILITY GAP 2  no acquisition instant recorded in the dataset / manifest /
                  DatasetIdentity / ReplayManifest / ResearchRun chain
CAPABILITY GAP 3  no bounded historical window expressible in DataQuery
                  (no end/until; `limit` is a count, capped at 1000)
CAPABILITY GAP 4  closed-ness is asserted (is_closed defaults / hard-coded True)
                  rather than determined — a value that can never be False today
```

---

## 5. Acquisition Snapshot Design

```text
Goal: make "which candles may enter the dataset" deterministic and provable.
This section states the DESIGN SPACE and the constraints; the choice is the
Human's (section 13).
```

```text
THE ACQUISITION INSTANT (observed_at) — candidate sources, with consequences

  S1  venue server time at request end        strongest evidence, requires a new
                                              venue call (fetch_time) in the source
  S2  local clock at request end              no new venue dependency, but the
                                              instant is local-clock based and must
                                              be recorded to be auditable
  S3  local clock at request start            conservative (never admits a candle
                                              that may have closed mid-request),
                                              but under-admits near the boundary
  S4  derived: (last candle's open_time)      "trust the tip": keeps whatever the
                                              venue returned last — this is the
                                              CURRENT (implicit, undocumented)
                                              behaviour, and it is exactly what
                                              produced the partial final candle

  DETERMINISM REQUIREMENT (Q11): the same historical query executed at different
  times must not produce different datasets. S1/S2/S3 all make the instant an
  INPUT of the dataset, so it must be recorded (otherwise two runs with the same
  declared inputs can differ). S4 does not record it, which is why three attempts
  on 2026-09-28 produced three different byte identities under ONE dataset_ref.

  BOUNDARY (Q22 B): `close_time <= observed_at` (admit at the exact boundary) vs
  `close_time < observed_at` (require strict inequality). The only existing
  precedent (`experiments/data_adapter.py`) drops when `close_time > observed_at`,
  i.e. it uses the inclusive form. This is a Human Decision; it must be stated
  because it decides the fate of a candle closing exactly at the observation
  instant.

  LATENCY (Q22 D): with request_start < request_end and a venue clock that can run
  ahead of the local clock, a candle can be closed by venue time yet appear "open"
  to a local-clock rule (and vice versa). Recording BOTH the request window and the
  instant (S1-S3) makes the ambiguity visible rather than silent.
```

```text
PROPOSED OWNER (to be approved): the acquisition instant belongs to the
ACQUISITION RECORD, not to DatasetIdentity (section 8). The repository already has
the shape for it: `DatasetTruth` PROVENANCE_FIELDS carry how the data was
produced, and `DatasetStateRecord.observed_at_utc` already holds an observation
instant — but neither is fed by acquisition today. Minimal design options are in
section 7 (requirement) and section 9 (replay metadata); the choice is the Human's.
```

---

## 6. Query Window Design

```text
EXISTING  layer1_data/models.py :: DataQuery
              symbol · kind · timeframe · limit (1..1000) · since
EXISTING  CcxtOHLCVSource.fetch() passes (since, limit) to the venue
FACT      there is NO end/until bound and no "closed only" switch
FACT      canonical_research_entry.fetch_bars() omits `since` entirely
          -> "latest N bars", i.e. the window is DEFINED BY THE FETCH INSTANT
```

```text
CONSEQUENCE (proved by the frozen run root): three fetches 86 seconds apart
produced ONE dataset_ref (…-1787000400000-1790596800000) with THREE different
byte identities (070329f9… / 653e7b51… / 5607e4b1…), because the "latest N"
window's last candle was the in-progress candle and kept changing.

=> A canonical historical research acquisition must be able to express a PINNED
   window. The design question is where that window lives, not whether it is
   needed.
```

| Design element | Factual position today | Design consequence (for the Human to approve) |
|---|---|---|
| `start` | available (`DataQuery.since`) | can be pinned today without a contract change |
| `end` | **not expressible** | needed: either a new query field or a pinned derivation ("start + limit bars, minus the in-progress tail") |
| `limit` | 1000 max | a bounded window of > 1000 bars needs pagination (none exists in the research path) |
| `observed_at` | not present | required for a closed-candle rule (section 5) |
| `closed_only` | not present | required to make the rule explicit rather than implicit |

```text
MINIMAL DESIGN OPTIONS (no implementation in this slice)
  W1  pin the window with `since` + a fixed bar count and DROP the in-progress
      tail after fetching (the filter is applied by the acquisition producer)
  W2  add an explicit end bound and request only [start, end) closed intervals
  W3  keep "latest N" and record the observed_at so the resulting window is at
      least reproducible-by-declaration (bytes still differ per instant)
  W1/W2 make the dataset a function of (symbol, interval, start, end, policy);
  W3 makes it a function of (…, instant). The difference is exactly the STOP-02
  class of defect, and the choice is a Human Decision.
```

---

## 7. ResearchRequirement Design

```text
EXISTING  contracts/l1_research_requirement.py :: ResearchRequirement
          gaps_tolerated · required_byte_identity · required_clock_semantics ·
          required_completeness · required_normalization_version ·
          required_ordering · required_provenance · required_provider ·
          required_replay_semantics · required_schema_ref · required_seal ·
          requirement_id · research_unit_ref · tolerance_constraints
EXISTING  application/l1_eligibility.py :: produce_admission(dataset_truth, requirement)
          evaluates the requirement AGAINST an already-assembled DatasetTruth
FACT      the acquisition path (fetch_bars / persist_dataset / foundation run)
          never reads a requirement — it is passed an intent only
          => today the requirement is an ELIGIBILITY CONSTRAINT (post-hoc), NOT an
             ACQUISITION INSTRUCTION
```

```text
§15 ANSWER (the relationship the design must make explicit):
    ResearchRequirement        declaration of what must be true of the data
            v
    Producer behaviour         must actually satisfy it at acquisition
            v
    Eligibility verification   must be able to PROVE it from DatasetTruth

If the policy is written ONLY into the requirement:
    - acquisition behaviour does not change (the frozen defect would repeat);
    - and the eligibility layer cannot verify it either, because DatasetTruth
      carries no acquisition instant and no closed-candle evidence.
=> a closed-candle policy therefore needs BOTH a producer-side rule AND a
   requirement-side declaration plus the evidence that makes the two checkable.
```

| Proposed element | Type / values | Default semantics | Scope | Validation | Producer enforcement |
|---|---|---|---|---|---|
| closed-candle requirement | enum, proposed name `required_closed_candles` (or an existing-field extension) | not present today => no behaviour change for existing requirements | per requirement (H03 only) if a requirement field; all runs if hard-coded in the shared producer | must be checkable from `DatasetTruth` at admission time | must be enforced at acquisition (drop the not-yet-closed candle) |
| acquisition instant evidence | timestamp carried through acquisition into the dataset provenance | absent today | per dataset | must be present when the requirement asks for closed candles | recorded by the producer at fetch time |
| versioning | a new requirement version (e.g. `req-h03-direct-v2`) with a fresh `requirement_id` | current `req-h03-direct-v1` stays untouched as history | H03 | the existing requirement model already validates unknown/missing keys by construction | n/a |

```text
EXPLICIT: this slice does NOT modify config/research/requirements.jsonl, does not
add a field to ResearchRequirement, and does not choose between the options above.
```

---

## 8. DatasetIdentity Boundary

```text
EXISTING (unchanged, and this design keeps it that way):
    Acquisition Policy -> dataset bytes -> DatasetIdentity
NOT ACCEPTABLE:
    DatasetIdentity -> closed-candle logic   (identity must never decide selection)

Rationale (repository evidence): DatasetIdentity is defined as
"what bytes were actually produced" — dataset_sha256 hashes file bytes and nothing
else; verify_dataset_identity() re-hashes those bytes. Selection semantics
(why these bytes) belong to the producer/requirement, not to the identity.

Consequence for the design: a closed-candle policy changes WHICH bytes exist
(fewer rows, or a different tail) and therefore produces a NEW dataset identity —
it must never be expressed as a filter inside identity computation.
```

---

## 9. ReplayManifest Boundary

```text
EXISTING (unchanged): ReplayManifest binds a LOCAL `replay_source` path list plus
the dataset byte/logical identity. Any network-style entry is refused
(REPLAY_SOURCE_MUST_BE_LOCAL); the docstring states a replay "can never silently
re-acquire data". This design keeps that authority exactly as is — a closed-candle
policy is an ACQUISITION rule, never a replay rule.
```

```text
OPEN DESIGN QUESTION (Human Decision): should the ReplayManifest also record
acquisition metadata — the observed_at instant, the requested window, the
closed-candle policy version, provider and normalization? Facts:
  * today it records provider_id, normalization_version, clock_semantics,
    produced_at_utc and the two identities — but NOT the window and NOT an
    observation instant;
  * the run's dataset identity payload already carries dataset_window (first/last)
    as metadata, so the window is partially visible one layer up;
  * recording the policy version at replay time would make "which rule produced
    these bytes" auditable at the replay layer too.
No model change is made here; this is a design option for section 12/13.
```

---

## 10. ResearchRun Admission Design

```text
The existing canonical admission chain (all EXISTING, no new identity):

  DatasetTruth (reference aggregation)              <- assembled by the producer
        +
  ResearchRequirement (req-h03-direct-v1 …)         <- declared per hypothesis
        |
        v  produce_admission()            (pure, fail-closed)
  EligibilityVerdict -> ResearchDataAdmission       (C-L1-10, the single L1->L2 object)
        |
        v  build_canonical_research_run(request, admission=…, requirement=…,
                                        replay_manifest=…)
  ResearchRun  with  admission + admission_dataset_ref + admission_requirement_id
                     + replay_manifest_ref
        |
        v  verify_run_binding() -> verify_run_references()
  CANONICAL_BOUND   (else LEGACY_UNBOUND)
```

| # | Question | Existing answer (traced) |
|---|---|---|
| 1 | Who creates the admission binding? | `application/l1_eligibility.py :: produce_admission(dataset_truth, requirement)`; it is attached by `build_canonical_research_run(...)`. The VS-02B path (`build_entry_run`) never does this. |
| 2 | What is the binding identity? | No new id: the binding IS the frozen `ResearchDataAdmission` object plus three reference fields on the run (`admission_dataset_ref`, `admission_requirement_id`, `replay_manifest_ref`). |
| 3 | How is the requirement bound? | `admission.requirement_id == run.admission_requirement_id == requirement.requirement_id`, and `requirement.research_unit_ref == run.research_unit_ref` (checked in `verify_run_references`). |
| 4 | How is the DatasetIdentity bound? | `admission.dataset_truth.dataset_identity_fingerprint == run.dataset_identity.dataset_identity_fingerprint` (checked in both the run model validator and `verify_run_references`). |
| 5 | How is the ReplayManifest bound? | `admission.replay_manifest_ref == run.replay_manifest_ref == replay_manifest.replay_ref`, and `replay_manifest.dataset_ref == run.dataset_identity.dataset_ref`. |
| 6 | How is the hypothesis bound? | through the run identity inputs (`hypothesis_identity_fingerprint`) plus the hypothesis mapping store (`mapping_store` argument of the builder). |
| 7 | How is the run fingerprint computed? | `fingerprint(run_kind, research_unit_ref, lock_sha256, dataset_identity_fingerprint, hypothesis_identity_fingerprint, economic_unit_version, execution_model_ref)` — metadata (`produced_at_utc`, `producer_identity`) is explicitly NOT identity-bearing. |
| 8 | How is the canonical class decided? | `classify_run_canonical_class()` → `CANONICAL_BOUND` iff the run carries an admission binding, else `LEGACY_UNBOUND` ("readable and auditable, but not a canonical consumption input"). |
| 9 | Why is the current H03 run `LEGACY_UNBOUND`? | because it was built by the VS-02B entry path, which writes `no_unit_lock.json` and a research run but **no admission** (`ADMISSION_STATUS = "NOT_BOUND (Slice B)"`). Verified: `has_admission_binding = False`. |
| 10 | How does a new run become `CANONICAL_BOUND`? | assemble an admitted `ResearchDataAdmission` (requirement satisfied by the assembled `DatasetTruth`), then create the run through `build_canonical_research_run(...)` so the admission + three refs are bound and `verify_run_binding` passes. |

```text
FACT: the H03 requirement already declares everything the admission needs to be
admitted for the EXISTING dataset (byte identity present, replay semantics
resolvable, provider ccxt_ohlcv, sealed, monotonic, no gaps) — so the admission
chain is not the blocker. The blocker for a NEW run is that the new dataset must
first EXIST (sections 5-7) and then satisfy the same requirement.
NO new identity is needed and none is created (STOP-2 / STOP-7 not triggered).
```

---

## 11. H03 Statistical Contract Rebinding

```text
EXISTING  H03 statistical contract v1 (LOCKED, fingerprint 366c93e4…) binds:
              research_run_id 50ce0726…
              dataset_ref      binance-spot-btcusdt-1h-1787000400000-1790596800000
              evidence_ref     32396bbb…
          It also carries the 17 HD-2…HD-7 + multiplicity decisions and the
          drift registration (AMB-004/AMB-005).
```

```text
FACT (confirmed by this audit, no new analysis needed):
    research_run_id = fingerprint(… dataset_identity_fingerprint …)
  => a re-run over NEW dataset bytes yields a NEW dataset identity, therefore a
     NEW research_run_id, therefore a NEW evidence chain.

CONSEQUENCE
    the locked contract v1 CANNOT describe a run bound to new bytes: its run id,
    dataset_ref and evidence_ref would all be false. It must not be edited
    (that would destroy its own lock semantics). The correct shape is a NEW
    contract version (v2) bound to the new run, leaving v1 as the immutable
    description of the earlier chain.

WHAT v2 WOULD RE-STATE (identical values, new bindings):
    inference_family MOVING_BLOCK_BOOTSTRAP · block_length 3 ·
    block_length_rule FIXED_PREDECLARED · bootstrap_R 5000 ·
    seed_discipline IDENTITY_DERIVED_DERIVE_EVENT_SEED ·
    small_sample_correction NONE · tail_convention CENTRAL_95_TWO_SIDED_LOWER_ENDPOINT ·
    lower 0.025 / upper 0.975 · ci_construction PERCENTILE · cost 17 bps ·
    hurdle 22 bps · n >= 50 · net floor 0 · multiplicity CLAIM_PLANE m=2
    HOLM_BONFERRONI — plus the NEW research_run_id / dataset_ref / evidence_ref.

WHAT v2 WOULD NOT CHANGE
    22 bps · 17 bps · n >= 50 · net > 0 · HD-1 EVENT semantics · horizon 9 ·
    overlap ALLOW · the MBB parameters · the percentile construction ·
    the seed discipline (still no direction axis) · the multiplicity method.
```

---

## 12. Option / Design Alternatives

### 12.1 Policy scope (Q13)

| Owner option | Ownership | Blast radius | Reusability | Auditability | Consequence |
|---|---|---|---|---|---|
| **A. global research acquisition** | the shared producer (`fetch_bars` / `persist_dataset`) | every future research dataset | highest (one rule everywhere) | one place to verify | changes behaviour for all hypotheses at once; needs a governance decision covering all of Research |
| **B. per requirement (ResearchRequirement)** | L1 requirement contract | only hypotheses that adopt it (H03 first) | good, opt-in | the requirement is already versioned per hypothesis | additionally needs the acquisition instant + evidence in `DatasetTruth`, otherwise it is unverifiable at admission |
| **C. per source class (OHLCV historical source)** | `CcxtOHLCVSource` / OHLCV acquisition | every OHLCV consumer of that source | high for OHLCV, none for other kinds | the rule dies with the source | the source currently carries no closed-ness at all, so this is where the CAPABILITY GAP lives; it does not by itself declare anything per hypothesis |
| **D. another existing owner** | — | — | — | — | none identified: `DataQuery` has no such field, `DatasetIdentity`/`ReplayManifest` must not own selection, `ResearchRun` consumes |

### 12.2 Boundary condition (Q22 B)

```text
  B1  admit when close_time <= observed_at          (inclusive; matches the only
                                                    existing precedent)
  B2  admit when close_time <  observed_at          (strict; one interval more
                                                    conservative at the boundary)
Both are implementable; they differ only for the candle closing exactly at the
observation instant. Human Decision.
```

### 12.3 Observation instant source (Q22 C/D)

```text
  S1 venue server time at request end   ·  S2 local clock at request end
  S3 local clock at request start       ·  S4 no recorded instant (status quo)
See section 5 for the consequences of each. Human Decision.
```

### 12.4 Design Matrix (required)

| Topic | Existing Fact | Gap | Proposed Contract | Owner | Human Decision |
|---|---|---|---|---|---|
| `observed_at_ms` | exists only as `DatasetStateRecord.observed_at_utc` (wall-clock, a reference) | no acquisition instant anywhere in the acquisition/identity/replay chain | record an acquisition instant and carry it into dataset provenance | acquisition producer (record) + `DatasetTruth` provenance (carry) | which source (S1/S2/S3) and whether it must be identity-bearing |
| closed candle | only `experiments/data_adapter.py` (5m, drop when open+interval > observed_at); research path asserts `is_closed = True` | no determination, no rule, no enforcement in research | a declared closed-candle rule + producer enforcement + verifiable evidence | requirement (declare) + producer (enforce) | syntactic vs venue-confirmed; inclusive vs strict boundary |
| query window | `DataQuery(since, limit)`; `fetch_bars()` omits `since` | no end bound; "latest N" is instant-defined | pinned window (start + end or start + fixed count with tail drop) | `DataQuery` extension **or** producer-level pinning | W1 / W2 / W3 (section 6) |
| `since` / `end` | `since` supported; `end` absent | 1000-bar limit; no pagination | explicit bounded window | same as above | whether to add a query field or pin in the producer |
| ResearchRequirement | declares byte identity, replay, provider, seal, ordering, gaps; evaluated post-hoc only | no closed-candle field; not read by acquisition | add a versioned requirement field + acquisition evidence | L1 requirement + producer | whether to adopt it, name/version, and scope (A/B) |
| DatasetIdentity | byte + logical identity over produced bytes | none (by design) | unchanged: selection happens BEFORE identity | DatasetIdentity (unchanged) | confirm "no selection semantics in identity" |
| ReplayManifest | local immutable replay authority; binds identities + provider | no window / no acquisition instant / no policy version | unchanged authority; optional acquisition metadata | ReplayManifest | whether to record acquisition metadata (section 9) |
| ResearchRun admission | `build_canonical_research_run` + `ResearchDataAdmission` + `verify_run_references` exist | VS-02B entry path binds no admission | use the EXISTING canonical entry for the new run | L2 canonical entry | approve using the existing mechanism (no new identity) |
| H03 contract rebinding | v1 locked and bound to run 50ce0726… | v1 cannot describe a new run | new contract version v2 bound to the new run, same statistical parameters | statistical contract | approve v2 creation when the new run exists |

---

## 13. Human Decision Pack

| ID | Decision | Options (no recommendation) | Why it is needed |
|---|---|---|---|
| H1 | closed-candle semantics | syntactic (`open_time + interval <= observed_at`) vs venue-confirmed (next candle exists / venue server time) | decides what "closed" means; the two are not equivalent |
| H2 | boundary condition | inclusive `<=` vs strict `<` | decides the candle closing exactly at the observation instant |
| H3 | acquisition instant source | S1 venue server time / S2 local clock at request end / S3 local clock at request start | decides determinism and auditability of the snapshot |
| H4 | acquisition instant ownership | record on the dataset manifest / in `DatasetTruth` provenance / in `ReplayManifest` / in a requirement-level structure | decides which contract must change |
| H5 | query window model | W1 pinned start+count with tail drop / W2 explicit end bound / W3 record-only | decides whether a dataset is a function of a window or of an instant |
| H6 | policy scope | A global / B per requirement / C per source class | decides blast radius and ownership |
| H7 | requirement versioning | new `req-h03-direct-v2` vs new field on v1 (v1 must stay immutable) | decides the declaration mechanics for H03 |
| H8 | replay acquisition metadata | record / do not record (policy version, window, observed_at) | decides replay-layer auditability |
| H9 | admission mechanism | reuse the EXISTING canonical entry + `ResearchDataAdmission` (no new identity) | required before the re-run; confirms STOP-2/STOP-7 are avoided |
| H10 | H03 contract rebinding | create v2 bound to the new run when it exists (v1 stays immutable) | required to keep v1 truthful |

```text
No new Human Gate name is proposed and none is created. All ten items are ordinary
governance decisions of existing classes (constitution §F TYPE C for contract /
requirement artifacts, TYPE D for implementation). If the Human considers any of
them outside the existing gate classes, STOP and report (section 18).
```

```text
STOP CONDITIONS RE-CHECKED (none triggered by this design)
  STOP-1 replay authority unchanged · STOP-2 no new identity namespace ·
  STOP-3 closed-candle semantics: DESIGNED as options H1/H2 (a decision, not a
  blocker) · STOP-4 observed_at: DESIGNED as options H3/H4 · STOP-5
  DatasetIdentity unchanged · STOP-6 replay stays local-only · STOP-7 admission
  binding: the EXISTING mechanism suffices · STOP-8 contract v1 untouched ·
  STOP-9 thresholds untouched · STOP-10 EVENT semantics untouched ·
  STOP-11 no synthetic data · STOP-12 no orders · STOP-13/14 untouched ·
  STOP-15 Frozen Zone ZERO-DIFF.
```

---

## 14. Implementation Plan (future slices; NOT executed here)

```text
STEP 1   Human approves the closed-candle contract (H1…H10)
STEP 2   implement acquisition semantics (closed-candle rule + observed_at +
         pinned window) in the acquisition producer
STEP 3   implement the admission binding path (use the EXISTING canonical entry)
STEP 4   run the real Binance historical acquisition (data-only, no orders)
STEP 5   verify the closed-candle dataset (tail candle closed by the declared rule)
STEP 6   persist the DatasetIdentity
STEP 7   persist the ReplayManifest
STEP 8   create the CANONICAL_BOUND ResearchRun
STEP 9   run the VS-02B foundation measurement
STEP 10  generate the new Evidence / criterion artifacts
STEP 11  create the H03 statistical contract v2 bound to the new run
STEP 12  run the locked MBB
STEP 13  STOP
No step may be skipped or merged; each step carries its own verification.
```

---

## 15. Tests Design (future; NOT executed here)

| ID | Test | Design note |
|---|---|---|
| T1 | closed candle accepted | a candle whose derived close_time is at/before the declared instant enters the dataset |
| T2 | open candle rejected | the in-progress tail candle never enters the dataset |
| T3 | exact boundary condition | asserts the H2 choice (`<=` or `<`) at the exact instant |
| T4 | observed_at determinism | same inputs + same declared instant -> same dataset identity |
| T5 | explicit query window | the dataset covers exactly the declared window |
| T6 | latest-N rejected for canonical historical research | an unpinned query cannot produce a canonical dataset |
| T7 | dataset byte identity | recompute + verify (`build_dataset_identity` / `verify_dataset_identity`) |
| T8 | replay from local artifact | replay resolves through the local `replay_source` |
| T9 | replay does not network fetch | no `://` entry; validator rejects one |
| T10 | ResearchRequirement admission | `produce_admission` returns admitted for a conforming dataset |
| T11 | CANONICAL_BOUND ResearchRun | `classify_run_canonical_class` = CANONICAL_BOUND |
| T12 | LEGACY_UNBOUND rejected from canonical consumption | `verify_run_references` fails closed on a run without admission |
| T13 | wrong dataset binding rejected | admission dataset identity vs run dataset identity mismatch |
| T14 | wrong replay binding rejected | `REASON_REPLAY_MISMATCH` / `REASON_REPLAY_DATASET_MISMATCH` |
| T15 | wrong hypothesis binding rejected | `REASON_REFERENCE_DRIFT` on research_unit/hypothesis |
| T16 | new run produces a new identity | new dataset bytes -> new run id (content-addressed) |
| T17 | old dataset remains immutable | the frozen H03 dataset bytes/identity unchanged |
| T18 | H03 contract v2 binds the new run | v1 untouched; v2 names the new run/dataset/evidence |

```text
Constraint for the future integration test: it must exercise the REAL Binance
historical source (data-only). Mocking the whole canonical path is forbidden.
```

---

## 16. Provenance Model

```text
ResearchRequirement            EXISTING (req-h03-direct-v1)      — unchanged
        |
Acquisition Policy             PROPOSED (H1/H2/H3/H5/H6)         — Human Decision Required
        |
Observation Snapshot           PROPOSED (observed_at recorded)   — Human Decision Required
        |
Closed-Candle Filter           PROPOSED                          — Human Decision Required
        |
Dataset Artifact               EXISTING shape (bars.jsonl)       — unchanged mechanism
        |
DatasetIdentity                EXISTING (byte + logical)         — unchanged, must not own selection
        |
ReplayManifest                 EXISTING authority                — unchanged; optional metadata = H8
        |
ResearchRun Admission          EXISTING mechanism               — reuse (H9)
        |
ResearchRun                    EXISTING shape; new run would be CANONICAL_BOUND
        |
Evidence                       EXISTING shape (per run)
        |
H03 Statistical Contract       v1 EXISTING/LOCKED · v2 PROPOSED (H10)
```

---

## 17. Boundary

```text
production code            UNCHANGED (no file under src/ or config/ touched)
DatasetIdentity semantics  UNCHANGED
ReplayManifest semantics   UNCHANGED
ResearchRun semantics      UNCHANGED
ResearchRequirement        UNCHANGED (requirements.jsonl untouched)
H03 statistical contract   UNCHANGED (v1 locked, fingerprint 366c93e4…)
H03 inference / MBB        UNCHANGED, NOT RUN
Claim / Qualification / Candidate / Certification / Authority = NOT RUN
D7 / C06 / C07 / C08 / OMS / ExecutionTruth / EconomicSample /
REAL_TRADING_ELIGIBLE      = UNCHANGED
22 bps / 17 bps / n >= 50 / net > 0 = UNCHANGED
data / dataset / ReplayManifest / ResearchRun artifacts = NOT REGENERATED
real Binance fetch         NOT PERFORMED
Frozen Zone                ZERO-DIFF
Identity                   NONE created (no namespace, no admission id, no gate)
Orders                     ZERO
Commit / Push              NOT DONE / NOT DONE
diff --check               exit 0
```

```text
Artefact added by this slice (design only):
    docs/system-reconstruction/19-h03-closed-candle-admission/
        H03-CLOSED-CANDLE-CANONICAL-ADMISSION-DESIGN.md
No test file was added: this slice designs tests (section 15) and executes none,
because executing them would require the acquisition semantics it must not build.
```

---

## 18. Remaining Blocker

```text
1. HUMAN DECISIONS H1…H10 ARE OPEN. Nothing can be implemented before they are
   answered, because each of them changes what a dataset IS (semantics), not how
   it is coded.

2. THE CLOSED-CANDLE RULE IS NOT DETERMINABLE FROM THE VENUE TODAY without new
   acquisition evidence: the research path records neither the fetch instant nor
   the query, and no venue server time is requested. Designing the evidence is
   exactly what H3/H4/H5 decide.

3. A NEW RUN REQUIRES NEW DATASET BYTES. Because `research_run_id` is
   content-addressed over the dataset identity, re-running VS-02B against the
   SAME bytes reproduces the SAME run id — so "Option 3 re-run" cannot create a
   new canonical run without a genuinely new (closed-candle) dataset.

4. THE H03 REQUIREMENT MAY NEED A NEW VERSION (`req-h03-direct-v2`) to declare the
   closed-candle demand; the current v1 must remain immutable history.

5. THE H03 STATISTICAL CONTRACT MUST BE RE-LOCKED AS v2 once the new run exists
   (v1 remains the immutable description of the 50ce0726… chain).

6. OUT OF SCOPE AND STILL OPEN FROM EARLIER SLICES: consumer wiring of the
   inference artifacts, the direction-absent seed material, entry/exit semantics
   not being contract fields, the Holm p-value basis, and the deferred Change
   Ledger row.
```

---

## 19. Final Verdict

```text
H03 CLOSED-CANDLE + CANONICAL ADMISSION:
DESIGN COMPLETE — HUMAN DECISION REQUIRED
```

```text
Current H03:
    historical dataset     = immutable (byte-verified, 8484801b…)
    current run            = LEGACY_UNBOUND (50ce0726…, no admission binding)
    statistical contract   = v1 LOCKED (366c93e4…)
    MBB                    = NOT RUN

Design:
    closed-candle policy   = DESIGNED, owner + boundary + semantics = H1/H2/H6 (open)
    observed_at            = DESIGNED, source + ownership = H3/H4 (open)
    query window           = DESIGNED, model = H5 (open)
    admission binding      = REUSE the existing canonical entry + ResearchDataAdmission (H9)
    future ResearchRun     = CANONICAL_BOUND once a conforming dataset exists

Human Decisions:  H1 · H2 · H3 · H4 · H5 · H6 · H7 · H8 · H9 · H10   (all OPEN)
Implementation:   NOT STARTED
Real Data:        NOT FETCHED
Orders:           ZERO
Commit:           NOT DONE
Push:             NOT DONE
```

```text
STOP at DESIGN COMPLETE -> HUMAN DECISION REQUIRED.
No implementation, no data fetch, no dataset/run regeneration, no MBB, no Claim,
no Qualification, no Certification, no order, no commit, no push.
```

---

# Semantic Lock Status, Final Decision Matrix, Implementation Readiness

> Appended by the **H03 CLOSED-CANDLE SEMANTIC LOCK** slice. No implementation,
> no fetch, no regeneration. Two FACTS from sections 5 and 10 of the earlier part
> of this document are **corrected** here; the corrections are marked
> `CORRECTION` and supersede the earlier wording.

## 20. Semantic Lock Status

### 20.1 FIXED — decided, not open for re-decision

```text
Option 2  build a Closed-Candle Policy                       FIXED (Human approved)
Option 3  re-run VS-02B to produce a new dataset / run       FIXED (Human approved)
DatasetIdentity semantics = byte identity over produced bytes FIXED (unchanged)
ReplayManifest authority  = immutable LOCAL replay            FIXED (unchanged)
ResearchDataAdmission     = the existing canonical admission object (C-L1-10)
                                                              FIXED (reuse, no new identity)
ResearchRun               = content-addressed over dataset identity + hypothesis +
                            unit + lock + economic unit + execution model
                                                              FIXED (unchanged)
H03 statistical contract v1 immutability                      FIXED
22 / 17 / n >= 50 / net > 0 · EVENT · horizon 9 · overlap ALLOW · MBB L=3 ·
R=5000 · percentile CI · Holm m=2 · CONSERVATIVE_MODEL cost   FIXED
no new identity namespace · no new binding namespace · no new Human Gate ·
no new ReplayManifest authority                               FIXED
```

```text
CORRECTION 1 (supersedes section 1 finding 1 and section 10 row 1/9 wording):
  the earlier part of this document said "the VS-02B entry path writes no
  admission at all". That is true of the FROZEN 2026-09-28 run, but it is NOT
  true of the code at HEAD. `build_entry_run` now:
      resolve_research_requirement(intent, requirements_path)
        -> produce_admission(truth, requirement, replay_manifest_ref=…)
        -> refuses to continue unless admission.admitted
        -> build_canonical_research_run(request, admission=…, requirement=…,
                                        replay_manifest=…, run_store=…)
        -> raises ENTRY_BINDING_MISSING if the saved run has no admission binding
  (`ADMISSION_STATUS = "NOT_BOUND (Slice B)"` still exists as a module constant but
  is no longer referenced anywhere; the frozen run simply predates this wiring.)
  CONSEQUENCE FOR OPTION 3: the admission-binding gap is ALREADY CLOSED in code;
  a re-run through the canonical entry today would produce a CANONICAL_BOUND run
  provided the requirement resolves and the assembled DatasetTruth is admitted.
  What is NOT closed is the closed-candle acquisition semantics (section 5).
```

```text
CORRECTION 2 (constrains the requirement-versioning option):
  `resolve_research_requirement()` selects by `kind == "registry_research_requirement"`
  AND `hypothesis_id`, and FAILS CLOSED when more than one record matches
  (REQUIREMENT_AMBIGUOUS). Therefore adding a `req-h03-direct-v2` record for H03
  while the v1 record stays in the same file makes requirement resolution
  ambiguous and the canonical entry will refuse to run. A v2 requirement is
  therefore only viable together with a resolution rule that can select by
  requirement_id (or with an explicit "superseded" mechanism), which is a
  contract/entry change — a consequence the earlier part of this document did not
  state.
```

### 20.2 Collapsed decision set (H1–H10 → the true semantic decisions)

| Earlier ID | Collapsed into | Status |
|---|---|---|
| H1 closed semantics | Decision 1 | OPEN |
| H2 boundary condition | Decision 2 | OPEN |
| H3 observed_at source | Decision 3 | OPEN |
| H4 observed_at ownership | Decision 7 (acquisition evidence location) | OPEN (merged) |
| H5 query window model | Decision 4 | OPEN |
| H6 policy scope | Decision 5 | OPEN |
| H7 requirement versioning | Decision 6 (and see CORRECTION 2) | OPEN |
| H8 replay acquisition metadata | Decision 8 | OPEN |
| H9 admission mechanism | FIXED — reuse the existing mechanism; **no Human decision** | CLOSED |
| H10 contract rebinding | FIXED FACT — v2 must be created once the new run exists (content-addressing makes it unavoidable); no alternative to choose | CLOSED |

### 20.3 Contract capability verification (the six questions)

| # | Question | Answer (traced) |
|---|---|---|
| 1 | Which contracts must minimally change? | **Possibly none of the identity contracts.** The minimum is: (a) a producer-side closed-candle rule, (b) a place to DECLARE it, (c) a place to RECORD the acquisition instant. (b) and (c) are the only places where a contract change might be required. |
| 2 | What can go into existing provenance fields? | `DatasetTruth.PROVENANCE_FIELDS` already carry reference-only slots (`provider_id`, `provider_version`, `acquisition_method`, `source_tag`, `acquisition_manifest_ref`, `entitlement_ref`); the dataset manifest (`dataset/dataset_manifest.json`) is a **plain dict with no contract model** and already carries source / venue / auth / bars / first_ts_ms / last_ts_ms, and is referenced by `DatasetTruth.acquisition_manifest_ref` as a PATH (never hashed by any identity); `ReplayManifest` already carries provider / normalization / clock / produced_at. |
| 3 | What genuinely needs a new field? | the **acquisition instant** (no existing contract value carries it — the only `observed_at_utc` is `DatasetStateRecord`'s, produced as wall-clock at state assembly and explicitly a reference) and the **closed-candle declaration / policy version**. Location is Decision 7. |
| 4 | Can a producer-level policy suffice without changing DatasetIdentity? | **YES — FACT.** `DatasetIdentity` hashes whatever bytes exist; filtering happens before identity computation. Section 8's boundary is preserved. |
| 5 | Can a new ResearchRequirement version declare the H03 policy? | Mechanically the model supports versioned records, but see **CORRECTION 2**: the current resolver fails closed on two records for the same hypothesis, so v2 additionally requires a resolution-by-id (or supersession) change. |
| 6 | Can acquisition metadata be added without changing ReplayManifest authority? | **YES**, if it lives in the dataset manifest and/or `DatasetTruth` provenance; the replay authority (local immutable bytes, no `://` source) is untouched either way. Adding a field TO the `ReplayManifest` model is a contract change (TYPE C) but would still not alter its authority. |

```text
STOP conditions re-checked: no new identity is required, no ReplayManifest
authority change is required, no DatasetIdentity semantic change is required, and
no new Human Gate is required => none of section 4's STOP triggers fires.
```

## 21. Final Decision Matrix

Open items (only canonical-semantics questions):

| # | Decision | Options | Engineering consequence | Current status |
|---|---|---|---|---|
| 1 | Closed semantics | A syntactic (`open_time + interval <= observed_at`) / B venue-confirmed (venue server time, or next candle observed) | decides whether the producer needs a venue time call or a next-candle check; A is computable from data already fetched, B needs new venue evidence | **OPEN** |
| 2 | Boundary | `close_time <= observed_at` / `close_time < observed_at` | one-edge candle inclusion only | **OPEN** |
| 3 | `observed_at` source | venue server time / local clock at request end / local clock at request start | provenance + determinism of the dataset | **OPEN** |
| 4 | Window | W1 pinned `start + count` with closed-tail filtering / W2 explicit `start + end` | W1 is producer-local (no shared-contract change); W2 adds a field to the shared `DataQuery` (used by OHLCV, news, coingecko, public_binance, web_scrape sources) and needs pagination beyond 1000 bars | **OPEN** |
| 5 | Scope | H03 requirement only / per source class (OHLCV source) / global research acquisition | blast radius: H03 only vs every OHLCV dataset vs all research | **OPEN** |
| 6 | Requirement declaration | new `req-h03-direct-v2` (+ resolver change per CORRECTION 2) / another existing mechanism | contract versioning + resolution mechanics | **OPEN** |
| 7 | Acquisition evidence location | dataset manifest / `DatasetTruth` provenance / `ReplayManifest` metadata | which artifact carries the instant + policy version, and which layer must be changed | **OPEN** |
| 8 | Replay metadata | record the policy version + window + instant on the replay side / do not record | replay-layer auditability only (authority unchanged) | **OPEN** |

```text
FIXED (not re-submitted as Human decisions):
  Option 2 · Option 3 · DatasetIdentity semantics · ReplayManifest authority ·
  ResearchDataAdmission mechanism · ResearchRun content-addressing ·
  H03 statistical contract v1 immutability · all frozen thresholds and the H03
  statistical semantics listed in section 20.1.

IMPLEMENTATION DETAIL (not Human decisions):
  field naming · serialization of the recorded instant · where the producer
  applies the tail filter · logging · test file names · the exact pagination
  mechanics if W2 is chosen.
```

## 22. Implementation Readiness

```text
Implementation-ready = NO

Blocking semantic decisions (all eight, final matrix):
    1 closed semantics · 2 boundary · 3 observed_at source · 4 window model ·
    5 scope · 6 requirement declaration · 7 acquisition evidence location ·
    8 replay metadata

Everything else needed for implementation is already in place or is an
implementation detail:
    * the canonical admission mechanism exists and is already wired into the
      canonical entry (CORRECTION 1) — no work needed;
    * DatasetIdentity / ReplayManifest / ResearchRun semantics need no change;
    * the producer-level closed-candle filter needs no identity contract change;
    * the requirement-side declaration needs Decision 6 (plus the resolver
      consequence in CORRECTION 2);
    * the future run is CANONICAL_BOUND by construction if it goes through
      `canonical_research_entry()`.

When the eight decisions are answered, the next slice can be:
    H03 CLOSED-CANDLE ACQUISITION IMPLEMENTATION
which would then execute the 13-step sequence in section 14 (no step skipped).
This slice performs NO implementation.
```

```text
FINAL STATUS OF THE SEMANTIC-LOCK SLICE

H03 CLOSED-CANDLE SEMANTIC LOCK:
HUMAN DECISION REQUIRED

production code / dataset / DatasetIdentity / ReplayManifest / ResearchRun /
ResearchRequirement / H03 contract v1 = ZERO-DIFF
MBB / Claim / Qualification / Certification = NOT RUN
Orders = ZERO · Frozen Zone = ZERO-DIFF · Commit = NOT DONE · Push = NOT DONE
```

---

# H03 CLOSED-CANDLE SEMANTIC DECISION LOCK

> Appended by the **semantic decision lock** slice. Read-only verification plus the
> formal lock of H1-H8. No implementation, no fetch, no regeneration.

## Verification at HEAD (before locking)

```text
CORRECTION 1 — RE-VERIFIED at HEAD 35a784f
  src/sigforge/application/canonical_research_entry.py
      :28  from sigforge.application.l1_eligibility import produce_admission
      :377 admission = produce_admission(truth, requirement, …, replay_manifest_ref=…)
      :393 result = build_canonical_research_run(request, admission=admission,
                                                requirement=requirement,
                                                replay_manifest=manifest, …)
      :411 raise AdmissionBindingError("ENTRY_BINDING_MISSING")
  src/sigforge/contracts/research_run.py:243   def has_admission_binding
  src/sigforge/application/research_run_store.py:96   uses run.has_admission_binding
  => the admission binding IS implemented and fail-closed at HEAD; it is NOT an
     implementation gap. Only the 2026-09-28 frozen run predates the wiring and
     remains LEGACY_UNBOUND (historical, never to be upgraded).

CORRECTION 2 — RE-VERIFIED at HEAD
  src/sigforge/application/canonical_research_entry.py:165
      raise RequirementResolutionError("REQUIREMENT_AMBIGUOUS")
  => the resolver selects by (kind, hypothesis_id) and fails closed when more than
     one record matches, so a v2 requirement cannot simply be appended next to v1.
```

---

## Semantic Lock

```text
H1 = SYNTACTIC CLOSED
H2 = INCLUSIVE (close_time <= observed_at)
H3 = VENUE SERVER TIME (observed_at)
H4 = ACQUISITION MANIFEST, owned by DatasetTruth (acquisition_manifest_ref)
H5 = W2 — EXPLICIT END BOUND ([start, end))
H6 = PER RESEARCH REQUIREMENT (opt-in, required_closed_candles = true)
H7 = req-h03-direct-v2 (v1 permanently immutable; resolver needs exact-id selection)
H8 = RECORD acquisition metadata (metadata only — replay authority unchanged)
```

### H1 — Closed-candle semantics = SYNTACTIC CLOSED

```text
definition   close_time = open_time + timeframe_duration
             a candle is closed iff  close_time <= observed_at
properties   deterministic · auditable · independent of "next candle exists"
             independent of any extra venue state · consistent with the single
             existing in-repo precedent (experiments/data_adapter.py)
scope note   this is the SigForge RESEARCH ACQUISITION admission condition
             (derived interval closure). It is NOT a claim about how the venue
             itself defines closure.
venue-confirmed closure (venue server time >= close_time, or next candle observed)
             is NOT adopted as the admission condition. The repository has no such
             capability wired today (see H3 capability evidence).
```

### H2 — Boundary = INCLUSIVE

```text
            admit the candle iff  close_time <= observed_at
            (a candle closing exactly at the observation instant is ADMITTED)
basis       the only existing in-repo rule drops when
            `open_time + interval > observed_at`, i.e. it admits at equality
consequence exactly one edge candle; recorded here so the implementation cannot
            drift to the strict form silently
```

### H3 — Acquisition instant = VENUE SERVER TIME

```text
semantics   observed_at = venue-authoritative time captured at (or immediately
            associated with) the acquisition request
```

**Capability evidence (offline, static — no network call was made, per the slice boundary):**

```text
ccxt 4.5.59 binance exchange (the object `create_binance_exchange()` builds):
    has['fetchTime']   = True
    has['fetchStatus'] = True
    hasattr(ex, 'fetch_time') = True
    timeframes include 1h / 5m / 15m / 4h
existing in-repo precedent for consuming venue time:
    src/sigforge/application/binance_funding_income.py:284 server_time_ms()
        reads payload["serverTime"] and raises ("serverTime missing") when absent
        -> the project already treats venue time as authoritative AND fail-closed,
           for a different (futures funding-income) path
NOT present today:
    no `fetch_time` / server-time call anywhere in src/ or scripts/ (the research
    acquisition path never obtains venue time), and `CcxtOHLCVSource` exposes only
    `fetch()`.
```

```text
VERDICT: venue server time IS obtainable through the canonical exchange object —
the capability exists in the library and the project already has a fail-closed
pattern for it. It is therefore an IMPLEMENTATION OBLIGATION for the next slice,
not a blocker:
    * the acquisition path must obtain the venue time and record it;
    * if the venue time cannot be obtained, acquisition must FAIL CLOSED —
      silent fall-back to the local clock is forbidden by this lock.
No STOP condition is triggered (STOP would require the capability to be
unobtainable, which it is not).
```

### H4 — Acquisition instant ownership = acquisition manifest via DatasetTruth

```text
canonical owner   DatasetTruth (the existing reference-aggregation layer)
evidence carrier  the dataset acquisition manifest, referenced by the existing
                  field `DatasetTruth.acquisition_manifest_ref`
                    acquisition producer -> dataset acquisition manifest
                                        -> DatasetTruth.acquisition_manifest_ref
manifest records  observed_at · acquisition start · acquisition end ·
                  source/provider · query window · closed-candle policy ·
                  policy version
```

```text
IDENTITY RULE (locked, see also "Critical Identity Rule")
    observed_at must NOT enter  DatasetIdentity
    observed_at must NOT enter  the ResearchRun identity fingerprint
DatasetIdentity continues to describe only the produced bytes / logical identity.
The dataset manifest has no contract model and is referenced BY PATH
(`acquisition_manifest_ref`) — it hashes no identity, so recording extra keys there
does not disturb any identity.
```

### H5 — Query window = W2 (explicit end bound)

```text
canonical historical acquisition must express an explicit interval boundary
    [start, end)   (or an equivalent explicit interval boundary)
FORBIDDEN as canonical historical research acquisition semantics:
    "latest N"
        -> depends on the fetch instant
        -> admits a partial tail candle
        -> byte-identity drift under one dataset_ref   (exactly the STOP-02 root cause)
implementation may internally use pagination / start+limit / client-side filtering,
but the DATASET WINDOW must be defined by an explicit start/end.
known consequence (recorded, not solved here): `DataQuery` has no `end` field and is
shared by OHLCV, news, coingecko, public_binance and web_scrape sources; the 1000-bar
`limit` also needs pagination for longer windows.
```

### H6 — Policy scope = PER RESEARCH REQUIREMENT

```text
opt-in per requirement: H03 declares
    required_closed_candles = true
future research may opt in; no global change to all historical acquisition.

the three-part relationship is locked explicitly:
    ResearchRequirement   declares the requirement
    Producer              enforces it at acquisition
    DatasetTruth          PROVES it (via the acquisition manifest)
    produce_admission     verifies it
=> a requirement-only change that the producer does not execute is NOT sufficient,
   and a producer rule with no recorded evidence is NOT verifiable.
```

### H7 — Requirement versioning = req-h03-direct-v2 (v1 immutable)

```text
locked direction
    req-h03-direct-v2 is the new declaration for H03
    req-h03-direct-v1 stays permanently IMMUTABLE (historical semantics preserved)
required precursor (see CORRECTION 2)
    the resolver must gain exact `requirement_id` selection, or an explicit
    supersede mechanism, BEFORE v2 can be added — otherwise two matching records
    make resolution fail closed with REQUIREMENT_AMBIGUOUS.
preference recorded  exact `requirement_id` selection (most direct; does not alter
                     v1's historical semantics); no new identity namespace is
                     created either way.
this slice locks the DIRECTION only and implements no resolver change.
```

### H8 — ReplayManifest acquisition metadata = RECORD

```text
locked   record acquisition metadata for auditability / provenance / reconstruction
record   acquisition policy + version · query window · observed_at · provider ·
         normalization · clock semantics
unchanged (locked)
    ReplayManifest identity semantics
    ReplayManifest replay authority (LOCAL ONLY, IMMUTABLE, NO NETWORK RE-ACQUISITION)
    DatasetIdentity semantics
    metadata != authority: the manifest still replays local bytes; it never
    re-acquires data over the network.
```

---

## Fixed Decisions

```text
H9 = FIXED — reuse the EXISTING ResearchDataAdmission + canonical entry.
     Evidence: canonical_research_entry.py:377 produce_admission ->
     :393 build_canonical_research_run(admission=...) -> :411 ENTRY_BINDING_MISSING
     fail-closed guard; research_run.py:243 has_admission_binding;
     research_run_store.py:96 classify/verify.
     No new admission object, no new id, no new gate, no new wiring is required.

H10 = FIXED FACT — new bytes force a new chain, by content-addressing:
     new dataset bytes -> new DatasetIdentity -> new research_run_id
       (research_run_id = fingerprint(run_kind, research_unit_ref, lock_sha256,
        dataset_identity_fingerprint, hypothesis_identity_fingerprint,
        economic_unit_version, execution_model_ref))
     -> new EvidenceIdentity -> H03 statistical contract v2 bound to the new
        run/dataset/evidence. Contract v1 remains immutable as the description of
        the 50ce0726… chain. This is unavoidable, not a choice.
```

## Critical Identity Rule

```text
observed_at  !=  DatasetIdentity
observed_at  !=  ResearchRun identity

the same final dataset bytes, acquired at different instants, have the SAME dataset
identity; dataset identity describes WHAT, provenance describes HOW / WHEN / WHY.
```

## Implementation Readiness

```text
Implementation Readiness = READY
    (READY != IMPLEMENTATION STARTED; this slice performs no implementation)

Preconditions
    [x] H1 locked  SYNTACTIC CLOSED
    [x] H2 locked  INCLUSIVE (<=)
    [x] H3 locked  VENUE SERVER TIME (capability verified offline; acquisition must
                   fail closed if venue time is unavailable — no silent local-clock
                   fall-back)
    [x] H4 locked  acquisition manifest, owned by DatasetTruth.acquisition_manifest_ref
    [x] H5 locked  W2 explicit end bound [start, end)
    [x] H6 locked  per ResearchRequirement (required_closed_candles = true)
    [x] H7 locked  req-h03-direct-v2 (v1 immutable) + exact-id selection required first
    [x] H8 locked  record acquisition metadata (authority unchanged)
    [x] H9 fixed   existing admission mechanism reused
    [x] H10 fixed  rebinding semantics (new run -> contract v2)
    [x] req-h03-direct-v1 immutable          (requirements.jsonl untouched)
    [x] H03 statistical contract v1 immutable (fingerprint 366c93e4… re-verified)
    [x] DatasetIdentity unchanged
    [x] ReplayManifest authority unchanged
    [x] ResearchRun identity unchanged

Implementation obligations carried into the next slice (from the locks above)
    1. obtain + record the venue acquisition instant; fail closed if unavailable
    2. filter unclosed candles by the syntactic inclusive rule
    3. enforce an explicit [start, end) window (with pagination if > 1000 bars)
    4. record the acquisition manifest (instant, request window, provider, query
       window, policy + version) and reference it from DatasetTruth
    5. resolve the requirement by exact requirement_id before adding v2
    6. route the new run through the EXISTING canonical entry (never the legacy path)
    7. create H03 statistical contract v2 only after the new run + evidence exist

Next Slice:  H03 CLOSED-CANDLE ACQUISITION IMPLEMENTATION
             (real Binance historical data ONLY for the research foundation;
              still NO orders, NO demo, NO mainnet, NO MBB, NO claim, NO
              qualification, NO certification)
```

## Boundary (semantic-lock slice)

```text
production code = ZERO-DIFF      requirements.jsonl = ZERO-DIFF
dataset = ZERO-DIFF              DatasetIdentity = ZERO-DIFF
ReplayManifest = ZERO-DIFF       ResearchRun = ZERO-DIFF
H03 contract v1 = ZERO-DIFF      research data fetch = NOT PERFORMED
MBB / Claim / Qualification / Certification = NOT RUN
Orders = ZERO · Frozen Zone = ZERO-DIFF · Commit = NOT DONE · Push = NOT DONE
```

```text
H03 CLOSED-CANDLE SEMANTIC LOCK = READY
```
