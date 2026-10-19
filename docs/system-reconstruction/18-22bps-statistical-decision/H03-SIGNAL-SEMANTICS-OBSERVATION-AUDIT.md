# H03 Signal Semantics → Observation Unit Audit

> **Type:** read-only audit (`AUDIT ONLY — NON-CANONICAL`). No code, contract,
> governance, threshold, CI, identity or research change. Does not modify
> `22BPS-STATISTICAL-DECISION-AUDIT.md` or
> `22BPS-STATISTICAL-CONTRACT-DECISION.md`.
> **Baseline:** `master` @ `26130fa`, 2026-09-30. Frozen Zone ZERO-DIFF.
> **Question:** what signal / opportunity / observation does H03 v1 actually
> define? (Prerequisite for any CI / inference design.)

---

## 1. Baseline

| Item | Value |
|---|---|
| Branch / HEAD | `master` / `26130fa` |
| Frozen Zone | **ZERO-DIFF** |
| Working tree | pre-existing user WIP only (untouched) |
| Dataset used for comparison | `data/foundation_runs/vs02b-h03` (BTC/USDT 1h, 1000 real klines) |
| Artefact | `audit-h03-signal-semantics.json` (`AUDIT ONLY — NON-CANONICAL`) |

## 2. Authority Map

**Q1 — what is H03's canonical signal semantics? Evidence matrix:**

| Location | Semantic | Authority level | Consumer | Status |
|---|---|---|---|---|
| `CanonicalStrategyDefinition` | **n/a — none exists for H03** | contract level | `form_candidate` | **UNDEFINED** (established in earlier slices) |
| `config/research/requirements.jsonl` (`req-h03-direct-v1`) | data admission only (provider/replay/seal/ordering) | HEAD fact | canonical entry | silent on signal semantics |
| `hypothesis_registry.py` H03 entry | `source = "ma_crossover"`, `expected_direction = "long"`, `effective_regime = "trending"`, IC range, invalidation string | HEAD fact (the committed hypothesis definition) | research pipeline, claim path | **does not disambiguate event vs state** |
| `alpha/spec.py` `SourceSpec` | `ic_method`, `factor_id`, `signal_spec`, `horizon`, `window_days` | HEAD fact | alpha validation | no entry/exit/event semantics |
| `layer2_factor/ma_crossover.py` **docstring** | *"Frozen-contract mapping (H03 v1): SMA20/SMA50 + **EVENT** edge semantics"* | **module documentation** (implementation-level; the same docstring adds *"This module does not know H03"*) | readers | asserts EVENT |
| `detect_crossover_events` | EVENT (re-cross required) | HEAD implementation | tests; `measure_event_direction_oos` | EVENT |
| `measure_oos` | **STATE** (`fast > slow` on every bar) | HEAD implementation | **the canonical H03 run**, the A2 directional run, `tests/test_slice_c_measurement_evidence.py` | STATE |
| `measure_event_direction_oos` | EVENT (entry one bar after the event) | HEAD implementation | A2 directional evidence builder; tests | EVENT |
| canonical H03 run (`50ce0726…`) | STATE, horizon 6 | `FACT / VERIFIED` artefact | Claim/Qualification | STATE |
| `docs/governance/2026-09-29-h03-v1-contract-freeze.md` | EVENT, horizon **9**, entry after signal bar, `"semantics = EVENT (STATE historically only, not reusable)"` | **WORKTREE-ONLY / UNTRACKED — not git-tracked, no ledger row** | none | **not adopted authority** |
| adopted governance (constitution / roadmap / CHANGE-LEDGER / RUAC) | — | governance | — | **silent on H03 signal semantics** |

**Authority precedence (as this project actually defines it).** The Master
Context states the hierarchy explicitly:

```text
Human Governance / Adopted Decisions
  > Constitution / ADR / Canonical Contracts
  > Committed Repository HEAD
  > MASTER CONTEXT
  > Current Task / Vertical Slice
  > Worktree / WIP
  > Model inference
```

Applying it to H03 signal semantics:

```text
adopted governance on H03 signal semantics      = ABSENT
committed contract that would fix it            = ABSENT (no H03 StrategyDefinition)
committed HEAD artefacts                        = CONFLICT
    registry      (HEAD) : silent
    docstring     (HEAD) : EVENT
    measure_oos   (HEAD) : STATE   <-- used by the canonical run
worktree draft (untracked)                      : EVENT, horizon 9 -> NOT authority
```

```text
VERDICT: H03 signal semantics authority = UNRESOLVED AT THE GOVERNANCE LEVEL,
but the conflict itself is FULLY DETERMINABLE and is therefore a decision
problem, not an unknown.
  - the authority map is determinable (above), so STOP-1 does not apply;
  - what is missing is an ADOPTED definition, which is precisely Human decision H1;
  - a module docstring is below HEAD implementation in this hierarchy, so it cannot
    settle the question by itself.
```

## 3. EVENT Definition (exact, from code)

```text
trigger      detect_crossover_events(closes, fast, slow):
               LONG  fires where prev_fast <= prev_slow AND fast >  slow
               SHORT fires where prev_fast >= prev_slow AND fast <  slow
               flat equality never fires; a sustained state fires once
               (re-cross required) -> one event per crossing
signal bar   index t = the bar at which the crossing is detected
direction    fixed by the crossing direction (+1 / -1)
entry        the first usable bar AFTER the signal bar  (measure_event_direction_oos:
             entry = index + 1; the signal bar's own return is excluded)
exit         entry + horizon_bars   (close-to-close over the holding window)
horizon      a CALLER PARAMETER. The committed event helper is exercised with 9 in
             tests (test_event_direction_measurement); the untracked v1 draft states
             9; the canonical STATE run uses 6. No adopted value exists.
observation  one event -> one forward return (one observation)
PIT safety   structural: each candidate index only sees closes[:index+1]
```

```text
EVENT semantics are COMPLETE in structure (trigger, entry, exit, direction,
horizon parameter, observation mapping). What is NOT decided is (a) whether EVENT
is H03's canonical semantics at all, and (b) the horizon value.
=> STOP-6 does not apply.
```

## 4. STATE Definition (exact, from code)

```text
signal       fast_ma(t) > slow_ma(t)   -> raw_prob = 1.0 (LONG candidate)
             fast_ma(t) <= slow_ma(t)  -> raw_prob = 0.0 (SHORT candidate)
             evaluated at EVERY bar t from ma_slow to len(closes) - horizon
entry        bar t close (the denominator of the forward return)
exit         bar t + horizon close
horizon      6 (the canonical run's declared value)
direction    derived from the state at t (not from a crossing)
observation  one bar -> one forward return (one observation)
             timestamp = bar t open time
```

```text
There is no position, capital, exposure or holding-period concept anywhere in
`canonical_research_measurement.py` or `research_foundation_run.py`, and no
document defines the economic unit (the run binds only the string
`economic_unit_version = "hg09-economic-unit-v1"`; the BM-EDGE units bind a
different value, `hg09-n-v1`).
```

## 5. Comparative Evidence (same real dataset, same MA20/50)

`AUDIT ONLY — NON-CANONICAL`; 17 bps is used only as the existing comparison
baseline and was not modified.

| Metric | STATE (h = 6, canonical `measure_oos`) | EVENT (h = 6) | EVENT (h = 9, per the untracked draft) |
|---|---|---|---|
| observations (usable) | **944** | **26** (of 27 events) | 26 |
| LONG / SHORT | 497 / 447 | 13 / 13 | 13 / 13 |
| first signal ts | 1787180400000 | 1787450400000 | 1787450400000 |
| last signal ts | 1790575200000 | 1790470800000 | 1790470800000 |
| mean gross edge (bps) | **+1.872** | **+55.673** | **+67.819** |
| median gross edge (bps) | −5.300 | +30.124 | +12.073 |
| mean net edge (17 bps) | **−15.128** | **+38.673** | **+50.819** |
| adjacent over-lapping windows | **100%** | **0%** | 8% (one gap < 9) |
| max concurrent windows | **6** | **1** | 2 |
| mean gap between observations | 1 bar | 33.6 bars (median 30, min 8) | 33.6 bars |
| total window-bars consumed | 5664 | 156 | 234 |

**Event frequency:** 27 events / 1000 bars (27 per 1000 bars; 13 LONG / 14 SHORT);
mean 33.4 bars between events, median 30, minimum **8**.

**Signal persistence (STATE direction runs = "episodes"):**

| | episodes | mean length (bars) | median | p90 | max | min |
|---|---|---|---|---|---|---|
| LONG | 14 | 35.5 | 30.0 | 75 | 75 | 8 |
| SHORT | 14 | 31.9 | 33.5 | 47 | 53 | 1 |
| total | **28** | **33.71** | — | — | — | — |

**EVENT → STATE alignment (h = 6):**

```text
state observations inside one event's holding window [t+1, t+6]  : exactly 6
   (mean = median = max = 6 over all events; the windows are contiguous)
observations per episode (STATE)                                 : 33.71
STATE observations per EVENT                                      : 944 / 27 = 34.96
```

## 6. Observation / Opportunity / Statistical Unit

```text
OBSERVATION UNIT
  EVENT : one crossover event  -> one forward return over `horizon`
  STATE : one bar whose MA state holds -> one forward return over `horizon`

ECONOMIC OPPORTUNITY UNIT
  event-driven reading  : one opportunity per crossing (per episode)
  state-driven reading  : one opportunity at EVERY bar of an episode -> requires a
                          position/capital model that does not exist
  EVIDENCE              : ECONOMIC OPPORTUNITY SEMANTICS = UNDEFINED
                          (no position / capital / exposure / holding semantics in
                           the measurement layer; no economic-unit definition)

STATISTICAL UNIT
  follows from the observation unit, but its independence cannot be assumed from
  either semantics without a stated dependence treatment.

RELATION (as it currently stands)
  Observation  ->  Opportunity : UNDEFINED
  Opportunity  ->  Estimand    : E2/E3 unreachable while Opportunity is undefined
  Observation  ->  Estimand    : E1 is reachable today (it is literally what the
                                 canonical run computed: the mean of 944 bar-level
                                 observations)
```

```text
The decisive structural fact: over the same period the STATE measurement produces
~35 observations for every 1 event-based opportunity (944 / 27 = 34.96), and each
episode (mean 33.7 bars) is recorded once by EVENT and ~34 times by STATE.
Whether that is correct or incorrect is a Human decision; the arithmetic is a fact.
```

## 7. Overlap Analysis

| | STATE | EVENT (h = 6) | EVENT (h = 9) |
|---|---|---|---|
| forward-window overlap | **every adjacent pair overlaps** (gap = 1 bar < 6) | none (min gap 8 > 6) | one pair (min gap 8 < 9) |
| max concurrent windows | 6 | 1 | 2 |
| overlap ratio (adjacent pairs) | 100% | 0% | 8% |

```text
Note the explicit correction to a common assumption: "EVENT = no overlap" is NOT
true in general — with this dataset the minimum gap is 8 bars, which is > 6 but
< 9, so an event-based design at horizon 9 WOULD have one overlapping pair.
Overlap is a property of (spacing vs horizon), not of the word "event".
```

## 8. Contract Alignment Matrix

| Layer | EVENT | STATE | Current canonical |
|---|---|---|---|
| StrategyDefinition | n/a (none exists) | n/a | **UNDEFINED** |
| Signal generator | defined (`detect_crossover_events`) | defined (`measure_oos`) | **CONFLICT** (both exist in HEAD) |
| Observation generator | `measure_event_direction_oos` (tests / A2 path) | `measure_oos` (**canonical run**) | **CONFLICT** |
| Observation unit | 1 event per crossing | 1 bar per state | CANONICAL = STATE (the run used `measure_oos`) |
| Opportunity semantics | implied (1 per crossing) but never declared | requires position/capital semantics | **UNDEFINED** |
| Estimand | E2-flavoured | E1 (as computed) | **CONFLICT** (E1 computed; E2 implied by the EVENT reading) |

```text
Summary: the H03 chain is ALIGNED end-to-end only in the STATE reading (registry
silent -> measure_oos -> canonical run). The EVENT reading is documented, has a
complete implementation, and is the only one with a stated H03 v1 contract mapping
— but that mapping lives in an UNTRACKED file plus a module docstring.
Every layer from "signal generator" down is therefore CONFLICTED or UNDEFINED
relative to the other reading.
```

## 9. Human Decision Pack

```text
H1  H03 canonical signal semantics
      EVENT  (one crossing = one opportunity; entry after the signal bar)
      STATE  (every bar in the MA state = one observation)
      Evidence note: the only *committed* contract-shaped statement (the generic
      primitive's H03 v1 mapping) says EVENT; the only *executed* measurement says
      STATE. Evidence favors EVENT as the documented intent and STATE as the
      historical practice. Neither is chosen here.

H2  Observation unit
      EVENT opportunity   |   STATE bar-level observation   |   OTHER

H3  Economic opportunity semantics
      DEFINED      (a position/capital/exposure model exists or is to be defined)
      UNDEFINED    (current fact)
      If UNDEFINED: no "independent opportunity" claim may be made, and E2 may not
      be selected by default.

H4  Overlap policy
      ALLOW   |   REMOVE   |   MODEL   |   UNDECIDED

H5  Certification estimand
      E1   |   E2   |   E3   |   OTHER
      (may be decided after H1/H2/H4)
```

```text
Dependency:  H1 -> H2 -> H4 -> H5 -> Inference design
             H3 (UNDEFINED) independently blocks any E2/E3 claim
```

## 10. Recommendation

```text
RECOMMENDATION ≠ APPROVAL — two paths described, none ranked
```

| | Path A (event-based) | Path B (state-based) |
|---|---|---|
| H1 / H2 | EVENT semantics; one observation per crossing, entry one bar after the signal bar | STATE semantics; one observation per bar, keep the canonical run's existing evidence |
| Consequences | removes the mechanical artefact at its source; ~26 observations for this dataset; requires a decided horizon (the untracked draft says 9, the committed run says 6) and an explicit overlap check at that horizon | keeps the existing 944-observation evidence and E1; the dependence must be handled later by the inference contract (the prior audit measured the cost of not handling it) |
| What it costs | loses the existing evidence's interpretation (it would be re-read, not merely re-estimated); very small sample (n≈26) makes any CI very wide and the `n >= 50` Certification criterion unreachable on a single window | keeps the measured coverage failure unless the inference family changes; and the "one bar = one opportunity" reading needs H3 to be DEFINED for any E2/E3 claim |
| Depends on | H1, H2, H3, horizon decision, then H4/H5 | H1, H2 (H3 for opportunity claims), then H4/H5 |
| Does not change | 22 bps, 17 bps, n>=50, net>0, Certification, any code | same |

```text
Explicitly NOT proposed here: choosing EVENT or STATE; choosing an inference
method (HAC / MBB / stationary / IID / non-overlap); creating position or capital
semantics; re-running canonical research; changing H03 in any way.
```

## 11. STOP Checks and Boundary

```text
STOP-1  H03 semantics authority not determinable      : NOT TRIGGERED (the map is
        determinable; what is missing is an ADOPTED definition = decision H1)
STOP-2  would need a governance change to determine    : NOT TRIGGERED (no change made)
STOP-3  new identity required                          : NOT TRIGGERED
STOP-4  new Human Gate required                        : NOT TRIGGERED
STOP-5  StrategyDefinition vs ResearchRequirement clash: NOT TRIGGERED (no H03
        StrategyDefinition exists at all)
STOP-6  EVENT semantics incomplete (entry/exit/... )   : NOT TRIGGERED (complete in
        code; only the horizon VALUE is undecided)
STOP-7  economic opportunity needs new position/capital: REPORTED as H3 = UNDEFINED;
        nothing created
STOP-8  cannot compare EVENT vs STATE without changing : NOT TRIGGERED (compared
        read-only on the same dataset)
STOP-9  would need to change 22/17/n>=50/net>0         : NOT TRIGGERED
STOP-10 Frozen Zone not ZERO-DIFF                      : NOT TRIGGERED

Code changes        : NONE        Contract changes  : NONE
Governance changes  : NONE        Threshold changes : NONE
CI changes          : NONE        Research changes  : NONE
Identity created    : NONE
Orders              : ZERO (real / demo / testnet / mainnet)
Frozen Zone         : ZERO-DIFF
Commit              : NOT DONE    Push              : NOT DONE

Artefacts (AUDIT ONLY — NON-CANONICAL)
  H03-SIGNAL-SEMANTICS-OBSERVATION-AUDIT.md   (this report)
  audit-h03-signal-semantics.json             (comparative measurements)
  prior audits left unchanged: 22BPS-STATISTICAL-DECISION-AUDIT.md,
                              22BPS-STATISTICAL-CONTRACT-DECISION.md
```

## 12. Final Verdict

```text
DECISION-READY
```

```text
The EVENT and STATE semantics are each fully and precisely defined from code, the
authority precedence is established, the conflict is localised (registry silent;
docstring says EVENT; the executed measurement says STATE; the only document that
decides it is untracked), and both readings have been compared on the same real
dataset. H1-H5 can now be decided by the Human without further investigation.

The single fact that should inform the decision most strongly: over this dataset
the STATE measurement records ~35 observations per event-defined opportunity
(944 / 27 = 34.96), and each MA episode (mean 33.7 bars) is counted once by EVENT
and ~34 times by STATE.
```
