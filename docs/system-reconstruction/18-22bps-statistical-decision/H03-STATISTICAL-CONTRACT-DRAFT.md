# H03 Statistical Contract — DRAFT

> **Status:** `DRAFT / NON-CANONICAL / NOT LOCKED`. Nothing here is adopted; no
> code, contract, governance, threshold, CI or research change was made.
> **Baseline:** `master` @ `26130fa`, 2026-09-30. Frozen Zone ZERO-DIFF.
> **Inputs (all unchanged):** `22BPS-STATISTICAL-DECISION-AUDIT.md`,
> `22BPS-STATISTICAL-CONTRACT-DECISION.md`,
> `H03-SIGNAL-SEMANTICS-OBSERVATION-AUDIT.md`,
> `H03-H1-H5-TECHNICAL-RECOMMENDATION.md`.
> **Blocking gap inside this draft:** `horizon = UNRESOLVED` (section 4). The
> contract cannot be locked until it is decided by the Human.
> **Horizon analysis reference:** `H03-HORIZON-CANDIDATE-RANGE-ANALYSIS.md`
> (supported candidate set `{6, 9}`). The horizon stays `UNRESOLVED` and this
> draft stays unlocked; nothing else in this draft was changed.

---

## 1. Phase A — Decision Consistency Check

Checked set (the technical recommendation, not an approval):

```text
H1 = EVENT · H2 = EVENT_OPPORTUNITY · H3 = UNDEFINED · H4 = ALLOW · H5 = E1
```

| Pair | Check | Result |
|---|---|---|
| H1 ↔ H2 | EVENT signal semantics mapped to one observation per crossing event | **CONSISTENT** (`measure_event_direction_oos` implements exactly that) |
| H2 ↔ H3 | the observation unit is a *declared observation event*; H3 = UNDEFINED means it is **not** an economic opportunity | **CONSISTENT**, with the mandatory disclaimer below |
| H3 ↔ H5 | H3 = UNDEFINED excludes E2 (opportunity-level mean); E1 claims nothing about opportunities | **CONSISTENT** |
| H4 ↔ H5 | ALLOW keeps the declared observation population; E1 is the mean of that population, with dependence handled by inference | **CONSISTENT** |
| H1/H2/H4 ↔ statistical reading | EVENT ≠ independence; ALLOW ≠ independence; overlap must be *measured* per horizon | **CONSISTENT and explicitly non-independent** |

```text
MANDATORY DISCLAIMER carried by this draft:
    EVENT            != independent opportunity
    EVENT_OPPORTUNITY = "one crossover event corresponds to one research
                        observation" — a naming convention for the observation
                        unit, NOT an economic claim.
    ALLOW            != INDEPENDENT
    H3 = UNDEFINED forbids reading any observation as an economic opportunity,
    and forbids E2/E3.
```

```text
DECISION CONSISTENCY = PASS (no conflict in the recommended set)
```

## 2. Event Observation Semantics (precise)

```text
signal          detect_crossover_events(closes, fast=20, slow=50)
                  LONG  : prev_fast <= prev_slow AND fast >  slow
                  SHORT : prev_fast >= prev_slow AND fast <  slow
                  flat equality never fires; a sustained state fires once
                  (re-cross required) -> one observation per crossing
signal bar      t (the bar at which the crossing is detected)
direction       fixed by the crossing direction (+1 LONG / -1 SHORT)
entry           t + 1, at that bar's close (the signal bar's own return is
                excluded — structural PIT safety)
exit            t + 1 + horizon, at that bar's close
observation     exactly one per usable event; events without a full forward
                window are dropped fail-closed (not truncated)
PIT             every detection sees closes[:t+1] only; no future information
```

## 3. Consistency of Both Candidate Horizons with H1–H5

```text
EVENT + h=6  : conforms to H1/H2/H3/H4/H5 (26 usable observations; 0 overlapping
               pairs; max concurrency 1)                       -> CONFORMS
EVENT + h=9  : conforms to H1/H2/H3/H4/H5 (26 usable observations; 2 overlapping
               pairs; max concurrency 2)                       -> CONFORMS

Both horizons produce the SAME usable observation count (26) on this dataset,
because the minimum gap between events is 8 bars and no event sits within 8 bars
of the dataset end. The choice therefore does not change n here — it changes only
the forward window and hence the overlap structure.
```

## 4. Horizon Decision Analysis

**HORIZON = `UNRESOLVED`** (no adopted evidence selects a value).

| Horizon | Where it appears | Authority |
|---|---|---|
| 6 | the current canonical measurement config (`research_foundation_run` rules, `build_production_evidence_provider(app, horizon=6)`), i.e. the STATE reading | HEAD code/config, not an H03-v1 decision |
| 9 | the only horizon ever written **for the event path**: `tests/test_event_direction_measurement.py` exercises `horizon_bars=9`; the untracked v1 draft states `horizon = 9 bars` | test-level + **untracked** (not authority) |
| 12 | `config/*.yaml` → `default_horizon: 12` (forecast-plane default) | unrelated plane; not H03 |

Measured horizon comparison (same 27 events, `AUDIT ONLY — NON-CANONICAL`;
artefact `audit-h03-horizon-analysis.json`):

| h | usable | LONG/SHORT | overlap pairs | max concurrency | mean gross (bps) | median gross (bps) | stdev (bps) | n ≥ 50 |
|---|---|---|---|---|---|---|---|---|
| 6 | 26 | 13 / 13 | 0 | 1 | +55.67 | +30.12 | 129.5 | no |
| 9 | 26 | 13 / 13 | 2 | 2 | +67.82 | +12.07 | 153.2 | no |
| 12 | 26 | 13 / 13 | 3 | 2 | +61.97 | +10.21 | 159.0 | no |

Event-spacing statistics (horizon-independent): min 8, p10 10, median 30, mean
33.4, p90 53 bars.

```text
HORIZON RATIONALE (what the evidence does and does not support):
  • no adopted governance fixes an H03 horizon, so neither 6 nor 9 may be
    promoted to canonical by this draft;
  • 6 belongs to the STATE measurement config and 9 is the only value ever
    written for the EVENT path (tests + an untracked draft) — the provenance
    points to 9 for EVENT but at a non-authoritative level;
  • the mean/median/stdev differ per horizon, but those are RESULTS and were
    explicitly excluded as selection criteria;
  • n ≥ 50 is unreachable for every candidate horizon on this dataset (26 usable
    events); that is a consequence of the existing Certification parameter, not a
    reason to prefer any horizon;
  • one structural (non-performance) interaction worth recording: the measured
    minimum event gap is 8 bars, so any horizon ≤ 8 yields a fully
    non-overlapping event set while ≥ 9 introduces overlap pairs. This is a
    property of the dataset's spacing, reported as a contract-design fact — NOT a
    proposal of a new horizon value (no value other than the ones already present
    in the repository may be proposed).
=> Human decision required: H-HORIZON.
```

### 4.1 What `horizon` means (critical question)

```text
provable meaning today : a forward MEASUREMENT window (entry close -> exit close)
not provable           : a production holding period, a signal evaluation window,
                         or any position/exposure semantics
reason                 : H3 = UNDEFINED — there is no position/capital/holding
                         model; the untracked v1 draft itself labels its horizon
                         "a measurement window (NOT a production holding period)"
This draft therefore fixes the SEMANTIC TYPE of horizon as
    horizon = forward measurement window
and leaves its VALUE unresolved.
```

## 5. Estimand (E1) — exact statement

```text
E1 = the mean net edge of the DECLARED OBSERVATION POPULATION, where the
     population is the set of usable crossover events of the declared run,
     each carrying one forward return over `horizon`, net of the research
     modelled cost.

Precisely NOT claimed:
  not realized trading performance            (that is ExecutionTruth)
  not a realized economic sample              (that is EconomicSample)
  not an independent-opportunity mean         (H3 = UNDEFINED)
  not a long-run strategy-cell expectation    (no stationarity/dependence model)
  not a predictive interval for future P&L    (it is inference about a historical
                                               observation population)
```

## 6. Contract Dimensions (draft values)

| # | Dimension | Draft value | Status |
|---|---|---|---|
| 1 | `signal_semantics` | `EVENT` (MA20/MA50 crossover, re-cross required) | recommended |
| 2 | `observation_unit` | `EVENT_OPPORTUNITY` (one event → one observation; **not** an economic claim) | recommended |
| 3 | `horizon` | **`UNRESOLVED`** — candidates 6 / 9 | **BLOCKING** |
| 4 | `entry_semantics` | `t + 1` close, signal bar's return excluded | recommended |
| 5 | `exit_semantics` | `t + 1 + horizon` close | recommended |
| 6 | `economic_opportunity` | **`UNDEFINED`** (no position/capital/exposure/holding semantics exist) | **fixed by evidence** |
| 7 | `estimand` | `E1` (research observation-population mean, net of modelled cost) | recommended |
| 8 | `overlap_policy` | `ALLOW` — keep every declared observation; `ALLOW ≠ INDEPENDENT` | recommended |
| 9 | `dependence_policy` | must be handled by inference; overlap, if any, is a property of `spacing vs horizon` | not yet designed |
| 10 | `inference_family` | **candidate set only** (see section 8) | not selected |
| 11 | `confidence_semantics` | 95% nominal, unchanged in meaning; implementation pending | not yet designed |
| 12 | `tail_semantics` | **`C1` unchanged** — two-sided central 95%, lower endpoint, effective α = 2.5% | fixed (no change) |
| 13 | `cost_basis` | 17 bps research `CONSERVATIVE_MODEL`; never realized execution cost | fixed (no change) |
| 14 | `hurdle_reference` | the existing 22 bps governance hurdle, referenced only | fixed (no change) |
| 15 | `PIT_policy` | detection at `t` uses `closes[:t+1]`; entry `t+1`; no signal-bar future information; unusable tail events dropped | recommended |
| 16 | `reproducibility_policy` | deterministic detection; horizon, cost basis, hurdle reference and later the inference parameters must be declared in the evaluation contract; same inputs + same contract ⇒ same observation set | recommended |

## 7. Research Unit LOCK (proposal only)

```text
When H03 is eventually admitted as a Research Unit, its LOCK-time
`evaluation_contract` should freeze at least:
    signal_semantics · observation_unit · horizon · entry/exit semantics ·
    overlap_policy · estimand · inference_family · confidence/tail semantics ·
    cost_basis · hurdle_reference
This draft does NOT change any existing LOCK implementation.
Nothing in RUAC v1 currently enumerates these items (recorded gap).
```

## 8. Inference Family — Candidate Set Only (not selected)

```text
EXCLUDED by the prior audit (evidence, not preference):
  - plain I.I.D. normal  : coverage 0.47-0.59 on the relevant DGPs (type-I 18-24%)
  - Student-t            : numerically identical to normal at n ≈ 500

CANDIDATE FAMILIES (to be compared in STATISTICAL DESIGN, not here):
  - HAC / Newey-West (long-run variance; bandwidth rule to be justified)
  - Moving-block bootstrap (block length to be justified)
  - Stationary bootstrap (mean block length to be justified)
  - Overlap-specific analytic variance (formulation to be stated)

NOT inheritable by default:
  - the Claim Plane's circular block bootstrap with block = floor(sqrt(n)):
    the block rule has no recorded rationale and under-covered even i.i.d. data
    in the prior audit; it may only be adopted if the design justifies its rule
    for THIS estimand.

No kernel, bandwidth, block length, R or seed is chosen here.
```

## 9. Existing Evidence Assessment (run `50ce0726…`) — read-only

| Dimension | Run's recorded value | New draft | Verdict |
|---|---|---|---|
| signal semantics | STATE | EVENT | **mismatch** |
| observation unit | bar-level | event-level | **mismatch** |
| horizon | 6 | UNRESOLVED | **undetermined** |
| entry | bar `t` close (state at `t`) | `t + 1` close after a crossing at `t` | **mismatch** |
| exit | `t + 6` | `t + 1 + horizon` | **mismatch** |
| estimand | E1 over 944 bar-level observations | E1 over event observations (26) | **same family, different population** |

```text
EXISTING EVIDENCE = REINTERPRETATION_REQUIRED
  - it stays valid as the historical record of what was measured;
  - it is NOT evidence for an EVENT-based contract;
  - it is neither deleted nor overwritten; a version/compatibility marker is the
    applicable remedy (and that marker itself is a separate, later step).
```

## 10. Boundary

```text
Code changes        : NONE        Contract changes  : NONE
Governance changes  : NONE        Threshold changes : NONE (22 / 17 / n>=50 / net>0)
CI changes          : NONE        Research changes  : NONE
Identity created    : NONE        Human Gate created: NONE
Economic semantics created : NONE (H3 stays UNDEFINED)
Claim / Candidate / Certification / EconomicSample created : NONE
Orders              : ZERO (real / demo / testnet / mainnet)
Frozen Zone         : ZERO-DIFF
Commit              : NOT DONE    Push              : NOT DONE

Artefacts added    : H03-STATISTICAL-CONTRACT-DRAFT.md (this file)
                     audit-h03-horizon-analysis.json (AUDIT ONLY - NON-CANONICAL)
Left unchanged     : 22BPS-STATISTICAL-DECISION-AUDIT.md,
                     22BPS-STATISTICAL-CONTRACT-DECISION.md,
                     H03-SIGNAL-SEMANTICS-OBSERVATION-AUDIT.md,
                     H03-H1-H5-TECHNICAL-RECOMMENDATION.md
```

## 11. Final Report

```text
DECISION CONSISTENCY : PASS

H1 : EVENT
H2 : EVENT_OPPORTUNITY
H3 : UNDEFINED
H4 : ALLOW
H5 : E1

HORIZON : UNRESOLVED  (candidates 6 / 9; blocking)
HORIZON RATIONALE :
  no adopted governance fixes an H03 horizon; 6 belongs to the STATE measurement
  config, 9 is the only value ever written for the EVENT path (tests + an
  untracked draft, non-authoritative); results were excluded as selection
  criteria; n>=50 is unreachable at every candidate horizon on this dataset;
  structurally, a horizon <= 8 gives zero overlap for this dataset's spacing
  (min gap 8 bars) while >= 9 introduces overlap pairs.

STATISTICAL FAMILY : CANDIDATE SET ONLY (HAC / MBB / stationary bootstrap /
                     overlap-specific analytic variance);
                     plain IID normal and Student-t excluded;
                     Claim Plane's sqrt(n) circular bootstrap not inherited.

TAIL SEMANTICS : C1 (unchanged: two-sided central 95%, lower endpoint, alpha 2.5%)

EXISTING EVIDENCE : REINTERPRETATION_REQUIRED

CONTRACT DRAFT : CREATED (DRAFT / NON-CANONICAL / NOT LOCKED)

CODE CHANGES     : NONE
RESEARCH CHANGES : NONE
FROZEN ZONE      : ZERO-DIFF
ORDERS           : ZERO
COMMIT           : NOT DONE
PUSH             : NOT DONE
```
