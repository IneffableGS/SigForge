# VS-02T1 — Replication Window Decision Gate

> **Type:** additive Human-decision materialization (window selection). It records a decision
> already taken by the Human Owner and deletes, relaxes or rewrites no existing rule. No data
> download; no DatasetIdentity; no ResearchRun; no ReplayManifest; no EvidenceIdentity; no source;
> no test; no verifier; no replication artifact; no contract/schema/identity/fingerprint/replay
> change; no commit. This document is the only file created.
> **Decision ID:** `DEC-VS02T1-REPLICATION-WINDOW-2026-10-01`
> **Status:** `APPROVED — replication window frozen`
> **Date (UTC):** 2026-10-01
> **Approved by:** `HUMAN_GOVERNANCE_DECISION` (the decision text names no person; none inferred)
> **Baseline:** `master` @ `f0c116e`, 2026-10-01. Frozen Zone ZERO-DIFF · `git diff --check` clean.
> **Inputs read (read-only):** `VS-02S-replication-data-scope-approval.md` ·
> `VS-02R-replication-data-scope-decision-gate.md` · `DEC-VS02D-QUAL-CRITERIA-2026-10-01` ·
> `DEC-VS02I-CRITERION-WIRING-POLICY-2026-10-01`.
> **Position in the chain:** VS-02S approved the replication *scope* and left the concrete window
> open (VS-02S §5 item O1). This document closes that item and nothing else.
> **Not a new Human Gate / authority / identity:** this document records a decision; it creates no
> Gate, no authority, no identity, no binding, no namespace, no status token and no vocabulary.
> **Precedence:** unchanged — Accepted ADR > `docs/architecture/constitution.md` >
> `docs/governance/2026-09-sigforge-development-constitution.md` >
> `docs/governance/2026-09-research-qualification-and-planes.md` >
> `DEC-VS02H-QUAL-SEMANTIC-BOUNDARY-2026-10-01` >
> `DEC-VS02I-CRITERION-WIRING-POLICY-2026-10-01` >
> `DEC-VS02D-QUAL-CRITERIA-2026-10-01` > this document > working/reconstruction documents.

---

## 1. Frozen decision (recorded verbatim)

```text
Replication Window

symbol:    BTC/USDT
market:    spot
interval:  1h

Primary forbidden overlap:
  2026-08-19T22:00Z ~ 2026-09-30T13:00Z

Decision:
  Replication window:
    2026-10-01T00:00Z ~ 2026-11-12T16:00Z
```

| field | frozen value |
|---|---|
| symbol | `BTC/USDT` |
| market | `spot` |
| interval | `1h` |
| interval semantics | `HALF_OPEN_START_INCLUSIVE_END_EXCLUSIVE` — `[2026-10-01T00:00:00Z, 2026-11-12T16:00:00Z)` |
| forbidden overlap | `2026-08-19T22:00Z ~ 2026-09-30T13:00Z` (the primary canonical H03 window) |
| window start (bar-0 open time) | `2026-10-01T00:00:00Z` |
| window end (exclusive) | `2026-11-12T16:00:00Z` |
| start epoch ms | `1790812800000` |
| end epoch ms (exclusive) | `1794441600000` |
| derived dataset_ref (NOT created) | `binance-spot-btcusdt-1h-1790812800000-1794438000000` |

```text
the half-open reading is the one the repository already uses: the primary canonical acquisition
manifest records  requested_start_utc 2026-08-19T22:00:00Z · requested_end_utc 2026-09-30T14:00:00Z ·
window_semantics HALF_OPEN_START_INCLUSIVE_END_EXCLUSIVE · accepted_bars 1000 · first_ts_ms
1787176800000 (22:00Z) · last_ts_ms 1790773200000 (13:00Z = end - 1h). The replication window is
declared under the same convention so the two are directly comparable.
```

---

## 2. Non-overlap proof

```text
(a) against the PRIMARY FORBIDDEN OVERLAP named above

  primary window, by value (data/foundation_runs/vs02c-h03-foundation/dataset/dataset_manifest.json)
    requested_start_utc 2026-08-19T22:00:00Z
    requested_end_utc   2026-09-30T14:00:00Z      (exclusive)
    first_ts_ms         1787176800000             (2026-08-19T22:00:00Z, bar open)
    last_ts_ms          1790773200000             (2026-09-30T13:00:00Z, bar open; close 14:00Z)

  replication window start = 2026-10-01T00:00:00Z

  2026-10-01T00:00:00Z  >  2026-09-30T14:00:00Z    (both absolute instants, UTC)
  separation = 10 h  (to the primary requested end / last bar close)
               11 h  (to the primary last bar open, the boundary the decision text names)

  => strictly disjoint; the replication window lies entirely AFTER the primary window.
     no interval of the replication window intersects the primary window.
```

```text
(b) against EVERY local research window in the repository (evidence, not assumption)

  scanned: every data/foundation_runs/*/dataset/dataset_manifest.json

  run                        bars  first_ts_ms      last_ts_ms       requested_end_utc
  vs02b-h03                  1000  1787000400000    1790596800000    2026-09-28T12:00:00Z
  e2e-real-1                  500  1788814800000    1790611200000    2026-09-28T16:00:00Z
  slice-b-verify              120  1790179200000    1790607600000    2026-09-30T13:00:00Z
  vs02c-h03-foundation       1000  1787176800000    1790773200000    2026-09-30T14:00:00Z
  vs02c-h03-closed-candle      23  1790697600000    1790776800000    2026-09-30T16:00:00Z
  vs02c-h03-measurement        22  1790697600000    1790773200000    2026-09-30T14:00:00Z
  data/experiment1b_research/raw/BTCUSDT-1h.csv   2020-09-14T07:00Z -> 2026-08-20T22:00Z

  latest requested_end_utc anywhere = 2026-09-30T16:00:00Z  (vs02c-h03-closed-candle)
  replication window start          = 2026-10-01T00:00:00Z
  separation                        = 8 h

  => the replication window is disjoint from every dataset that exists locally, and the repository
     holds NO data inside the replication window at all.
```

---

## 3. Window length

```text
2026-10-01T00:00:00Z  ->  2026-11-12T16:00:00Z

  2026-10-01T00:00:00Z -> 2026-11-01T00:00:00Z   = 31 days  =  744 h
  2026-11-01T00:00:00Z -> 2026-11-12T16:00:00Z   = 11 d 16 h = 280 h
  ----------------------------------------------------------------
  total                                             42 d 16 h = 1024 h

  42 days x 24 h = 1008 h  +  16 h  =  1024 h
```

```text
1024 h = 1024 x 1h candles  (interval = 1h, uniform, no calendar gap in the window:
the window contains no DST boundary — the whole span is UTC and the venue trades 24/7)
```

---

## 4. Expected closed candle count

```text
expected closed 1h candles = 1024

  first bar open time  = 2026-10-01T00:00:00Z      (1790812800000)
  last  bar open time  = 2026-11-12T15:00:00Z      (1794438000000)
  last  bar close time = 2026-11-12T16:00:00Z      (= window end, exclusive)

  count = (window end - window start) / interval = 1024 h / 1 h = 1024

  cross-check against the primary run (same convention):
    primary (2026-08-19T22:00Z -> 2026-09-30T14:00Z) / 1h = 1000 h -> accepted_bars = 1000  [MATCH]
```

```text
sensitivity note (recorded, not silently resolved)
  if the stated end 2026-11-12T16:00Z were read as an INCLUSIVE last-bar boundary instead of an
  exclusive window end, the count would be 1025 rather than 1024. This document freezes the
  half-open reading (1024), matching the repository's existing `window_semantics`. The acquisition
  must record `requested_start_ms` / `requested_end_ms` exactly as the primary manifest does, so the
  accepted bar count is machine-derived and cannot drift by hand.
```

```text
realizability (recorded fact, not an authorization)
  this window is FORWARD-LOOKING relative to the decision date (2026-10-01):
    * closed bars inside the window as of 2026-10-01 ......... 0 (the window opens at 2026-10-01T00:00Z)
    * earliest instant at which the full 1024-bar dataset can exist = 2026-11-12T16:00:00Z, because the
      last bar (open 15:00Z) is closed only when close_time = 2026-11-12T16:00:00Z <= observed_at
      (closed_candle_policy SYNTACTIC_INCLUSIVE, DEC-level policy unchanged)
  => no acquisition can produce this dataset before that instant. This document does NOT authorize
     that acquisition (see section 8).
```

```text
sample vs data
  the criterion's minimum sample (DEC-VS02D R2-4: Temporal >= 10) applies to the REPLICATION EDGE
  STATISTIC's sample (signal events), not to the bar count. 1024 bars is a data-availability fact;
  the event count is produced by the replication run and is unknown until measured.
```

---

## 5. Compatibility with the canonical identity types

```text
capability statement, unchanged from VS-02Q Stage 1 / VS-02R Stage 1:
DatasetIdentity · ReplayManifest · ResearchRun · EvidenceIdentityV1 are per-instance
content-addressed types. A replication window is a NEW INSTANCE of the same types: no new namespace,
no new identity type, no new contract field, no fingerprint-semantics change.
```

| type | compatibility | how the replication window lands on it |
|---|---|---|
| `DatasetIdentity` | **COMPATIBLE — new instance** | a new dataset_ref/window produces a new dataset identity fingerprint. The ref follows the existing shape `<venue>-<symbol>-<tf>-<first_ts_ms>-<last_ts_ms>`; for this window that would be `binance-spot-btcusdt-1h-1790812800000-1794438000000` (**DERIVED — not created**). `observed_at` still does not enter DatasetIdentity. |
| `ReplayManifest` | **COMPATIBLE — new instance** | same authority and semantics (LOCAL ONLY · IMMUTABLE REPLAY AUTHORITY · NO NETWORK RE-ACQUISITION). `provider_id = ccxt-binance-spot-public` (VS-02S/R2-7 provider identity binding), `clock_semantics = venue-ms-utc`, `normalization = none-raw-klines-v1`. Replay authority and manifest identity semantics unchanged. |
| `ResearchRun` | **COMPATIBLE — new instance** | a new run root with its own `run_kind` / `research_unit_ref` / `lock_sha256` / `dataset_identity_fingerprint`. The existing run (VS-02R Stage 1) is untouched; identity semantics unchanged. |
| `EvidenceIdentityV1` | **COMPATIBLE — new instance** | a new evidence identity binds the replication run id + lock + dataset identity fingerprint + hypothesis identity + horizon/sample. The existing H03 evidence identity is untouched. |

```text
requirements-side compatibility
  symbol/interval/market match `req-h03-direct-v2` (BTC/USDT · 1h · spot, required_provider
  ccxt_ohlcv, required_closed_candles true, required_replay_semantics true). Whether the replication
  acquisition is bound to that requirement or to a separately declared requirement is VS-02S §5
  item O3 — still OPEN and NOT decided here.
```

---

## 6. Consistency check against the read inputs

| adopted item | VS-02S | VS-02R | DEC-VS02D | DEC-VS02I | consistent? |
|---|---|---|---|---|---|
| Temporal scope (same symbol / market / interval) | `Scope = Temporal replication` | `Option A` | `R2-1` same strategy/symbol/interval | `B5` | **YES** |
| non-overlapping window | "window declared later, MUST NOT overlap" | Stage 3 item 3 (window = open) | `R2-1` non-overlapping | `B5/C1` | **YES — this document supplies the window** |
| `BTC/USDT` · spot · 1h | approved | `Option A` | `R2-1` | — | **YES** |
| later window | — | "realistically: a later window, since none exists locally" | `R2-1` | — | **YES** |
| minimum sample / acceptance | approved (delegated to DEC-VS02D) | "already decided" | `R2-3` same sign · `R2-4` >= 10 · `R2-5` n<10 -> NOT_RUN | — | **YES — not re-opened here** |

---

## 7. Consistency note — `R2-1` "no window may be invented" (recorded, NOT silently resolved)

```text
the tension, stated plainly

  DEC-VS02D §R2-1 requires a replication window that "must already be a legitimate pre-declared,
  non result-driven research scope in the repository. No window may be invented."

  VS-02R Stage 1 established that NO local scope satisfying this exists (every BTCUSDT spot 1h
  window overlaps the primary window), and DEC-VS02D §4 itself records:
    "R2-1 temporal acquisition scope cannot be materialized without a new human data-scope decision
     ... A later explicit Human data-scope decision is required before any temporal replication can
     be measured."
  VS-02R Stage 3 then listed the window as an open Human decision item, and VS-02S approved the
  scope while explicitly deferring the window ("MUST be explicitly declared later").

two readings

  R-a (literal): the window must ALREADY exist in the repository as a pre-declared research scope.
      Under R-a the window frozen here (2026-10-01T00:00Z -> 2026-11-12T16:00Z, a forward window that
      exists nowhere in the repository) does not literally satisfy R2-1, and an explicit
      confirmation or an amendment row would be required.

  R-b (mechanism, per DEC-VS02D §4 + VS-02R Stage 3 + VS-02S): R2-1's binding intent is that no AGENT
      invents a window and that the window be PRE-DECLARED and NON-RESULT-DRIVEN — and DEC-VS02D §4
      names the Human data-scope decision as the sanctioned way to materialize the scope. Under R-b a
      window declared by Human decision, before any replication measurement, on a period not used for
      selection / refinement / threshold tuning, satisfies R2-1.

this document does NOT resolve the reading. It records the decision under R-b (the reading the chain
VS-02R -> VS-02S has been operating under) and flags that a strict R-a reading would require an
explicit Human confirmation or a superseding governance row before the window may be treated as
canonical. Nothing irreversible follows: no acquisition is authorized, no artifact exists, and the
window is not realizable before 2026-11-12T16:00:00Z.
```

---

## 8. Authorization scope

```text
this document authorizes WINDOW SELECTION ONLY.

it does NOT authorize:
  * data acquisition        (DEC-VS02D R2-1 "NO DATA ACQUISITION" remains in force;
                             no Binance fetch, no new dataset bytes, no acquisition manifest)
  * implementation          (no replication producer, no verifier, no verification record, no
                             consumer branch — the implementation authorization is still outstanding)
  * criterion wiring        (DEC-VS02I B5/C1: canonical wiring is NOT ALLOWED while R2 is BLOCKED;
                             `replication` continues to read NOT_RUN in the consumer)

no DatasetIdentity · no ReplayManifest · no ResearchRun · no EvidenceIdentityV1 · no dataset was
created. No data was downloaded. No code was written.
```

---

## 9. Explicit non-changes

```text
source / tests / contracts / schema / config / data .......................... ZERO-DIFF
QualificationResult schema · CriterionArtifactRef · CRITERION_STATUSES ........ UNCHANGED
fingerprint semantics · identity (DatasetIdentity · ResearchRun · EvidenceIdentityV1) . UNCHANGED
replay (ReplayManifest authority · replay semantics) ......................... UNCHANGED
H03 statistical contract v1 (immutable) / v2 (locked) ........................ UNCHANGED
H03 EVENT semantics · horizon 9 · MBB L=3 R=5000 .............................. UNCHANGED
thresholds (22 bps · 17 bps · n >= 50 · net > 0) .............................. UNCHANGED
Claim / Qualification / Certification / Candidate / Production authority ...... UNCHANGED
Frozen Zone .................................................................. ZERO-DIFF
new status vocabulary · new Human Gate · new identity/binding namespace ........ NONE
VS-02Q / VS-02R / VS-02S / DEC-VS02D / DEC-VS02I / ADR-0517 ................... UNCHANGED
```

---

## 10. Open items (not decided here)

```text
U1  R2-1 reading confirmation (section 7) — literal "already in repository" vs the Human
    data-scope-decision mechanism.
U2  acquisition authorization — who may acquire, under which bounded authorization (VS-02S §5 O2).
U3  provider / requirement binding — `req-h03-direct-v2` (required_provider ccxt_ohlcv) or a
    separately declared requirement for the replication acquisition (VS-02S §5 O3).
U4  implementation authorization — the replication producer/verifier/consumer slice (VS-02S §5 O4).
U5  realizability window — the dataset cannot exist before 2026-11-12T16:00:00Z; the acquisition
    must be scheduled at or after that instant.
```

---

## Result

```text
VS-02T1 = COMPLETE

Replication window frozen:
  BTC/USDT · spot · 1h · [2026-10-01T00:00:00Z, 2026-11-12T16:00:00Z)
  length = 1024 h = 42 d 16 h     expected closed 1h candles = 1024
  must NOT overlap 2026-08-19T22:00Z ~ 2026-09-30T13:00Z

non-overlap:  PROVEN   (10 h / 11 h clear of the primary window; 8 h clear of the latest local
                       scope; disjoint from every local dataset; zero local data inside the window)
identity:     COMPATIBLE as a NEW INSTANCE of DatasetIdentity / ReplayManifest / ResearchRun /
              EvidenceIdentityV1 — no contract, identity, fingerprint or replay change
recorded:     R2-1 "no window may be invented" reading — NOT resolved here (section 7)
authorizes:   WINDOW SELECTION ONLY
not authorized: data acquisition · implementation · criterion wiring

Source diff: ZERO (this document is the only file created)
Frozen Zone: ZERO-DIFF
Commit:      NOT DONE
Push:        NOT DONE
Next Authorized Action: HUMAN DECISION (U1 R2-1 reading · U2 acquisition authorization ·
                                       U3 provider/requirement binding · U4 implementation authorization)
```

```text
STOP.
```
