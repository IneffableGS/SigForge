# AMB-001 — OOS Contract Semantics Audit (read-only)

> **Type:** TYPE B read-only audit (facts / evidence / semantic reconstruction / risk / recommendation)
> **Date (UTC):** 2026-09-14
> **Baseline HEAD:** f47a7441064492a7911cb4374d98afd8e902f13f
> **Scope:** 35d / sample_n_min=200 / min_oos_cycles=3 / bucket_width=1d semantics.
> No production code, config, tests, thresholds or governance contracts were modified.

## Executive Result

**Classification: RESULT A — FALSE ALARM** (with a secondary documentation-gap
component, RESULT B).

The four values do **not** conflict in the authoritative runtime path. The
original AMB-001 premise — "a 35-day window can contain at most 35 daily IC
points, therefore sample_n >= 200 is unreachable" — was derived from two
mistaken assumptions:

1. that sample_n / sample_counts counts IC points *falling inside* a 35-day
   window; the implementation counts the **IC-series length of the evidence run
   attributed to that window or cycle**; and
2. that the 35-day calendar partition is the authoritative cycle identity; in
   the current implementation it is a **legacy sampling utility** (module
   docstring and implementation log both say so) with **no production caller**.

The authoritative claim path requires **>= 200 IC points per real OOS cycle**,
for **>= 3 cycles**, where one IC point is one **daily bucket** aggregating the
underlying signals of that day.

## Classification

~~~text
A — FALSE ALARM   (primary: no arithmetic conflict in the authoritative path)
B — DOCUMENTATION AMBIGUITY (secondary: legacy-vs-authoritative paths, and the
    complete_windows field name, are not documented clearly enough)
~~~

No CONTRACT DRIFT (C) and no real governance blocker (D) was found: the
pre-existing implementation documentation already states the correct semantics.

## Baseline

~~~text
BASELINE_HEAD   = f47a7441064492a7911cb4374d98afd8e902f13f
BASELINE_BRANCH = master
BASELINE_STATUS = 80 lines (7 tracked WIP + 73 untracked, unchanged)
~~~

## FACTS

| # | Fact | Evidence |
|---|---|---|
| F1 | One bucket = one calendar day; a bucket contains N underlying signals | `alpha/measure.py:154-167` (`_signal_buckets`, key = ISO date prefix of `created_at`) |
| F2 | One IC point per bucket; buckets with fewer than 2 valid observations are skipped | `alpha/measure.py:169-196` (`information_coefficient(bucket)`; `if ic is None: continue`) |
| F3 | `sample_n` on a scorecard = number of IC points | `alpha/measure.py:141-149` (`save_ic(..., sample_n=len(ics))`); `alpha/validation_runner.py` (`sample_n=card.sample_n`) |
| F4 | `sample_counts[i]` = length of run `i` IC series | `alpha/claim_verdict.py:145` (`sample_counts = [len(e.ic_series or []) for e in evidence]`) |
| F5 | The authoritative claim path uses real cycle identity, not calendar windows | `alpha/claim_verdict.py:147-175` (`resolve_cycle_boundaries` then `partition_by_boundaries`) |
| F6 | Cycle sufficiency = count of cycles whose `sample_n >= min_samples`, compared with `min_oos_cycles` | `alpha/cycle_boundary.py:392-393`; defaults `min_samples=200`, `min_oos_cycles=3` at `cycle_boundary.py:65-66` |
| F7 | The verdict field `complete_windows` is populated with the number of cycles | `alpha/claim_verdict.py:268`, `:324` (`complete_windows=len(partition.cycles)`) |
| F8 | `OOS_WINDOW_DAYS = 35` lives only in the legacy calendar utility | `alpha/oos_split.py:26`; `oos_split.py:114-150` (`partition_oos`) |
| F9 | `partition_oos` has no production caller - tests only | repository-wide search: callers are `tests/test_oos_split.py`; `docs/implementation/EP1_Phase11_Implementation_Log.md:71` and `EP1_Phase11_CycleBoundary_Design.md:91` state it is retained as a **legacy sampling utility** |
| F10 | Even in the legacy utility the window count is the **sum of runs IC-series lengths**, not points inside the window | `alpha/oos_split.py:135-141` (`count = sum(sample_counts[i] for i in indices)`) |
| F11 | Per-run production gate: a cutoff-filtered run fails closed below 200 IC points | `alpha/validation_runner.py:267`, `:338-356` (`insufficient_oos_samples:<n><200`, zero writes) |
| F12 | Claim policy thresholds are frozen and self-validating | `alpha/claim_policy.py:18` (`sample_n_min=200`), `:24` (`min_oos_cycles=3`), `:35-36` (`ValueError` when `< 3`) |

## Semantic Truth Table

| Concept | Actual code meaning | Producer | Consumer | Unit | Evidence | Contract status |
|---|---|---|---|---|---|---|
| `35d` | calendar length of a non-overlapping **legacy partition window** (sampling utility, not cycle identity) | `alpha/oos_split.py:26` | `split_oos_windows` then `partition_oos` (tests only) | calendar days | `oos_split.py:72-112`, `:114-150` | retained, non-authoritative |
| `sample_n` | number of IC points of one validation run | `alpha/validation_runner.py` (`build_scorecard`) | `research_evaluation.has_sufficient_evidence(min_samples=50)`, claim gate | IC points (= daily buckets) | `measure.py:141-149`; `validation_runner.py:421-422` | authoritative |
| `sample_counts` | per-evidence-run IC-series length | `alpha/claim_verdict.py:145` | `oos_split.partition_oos`, `cycle_boundary.partition_by_boundaries` | IC points (per run) | `claim_verdict.py:145`; `cycle_boundary.py:64-75` | authoritative |
| `1d` bucket | grouping key for signals; one bucket becomes one IC point aggregating N signals | `measure.py:_signal_buckets` | `signal_ic_series(_with_returns)` | calendar day | `measure.py:154-196` | authoritative (only supported width) |
| OOS cycle | real research cycle identity from CycleLedger `ADVANCED` (fallback: hypothesis terminal event) | `alpha/cycle_ledger.py`, `alpha/cycle_boundary.py` | `claim_verdict.evaluate_claim` | cycle | `cycle_boundary.py:246-399` | authoritative |
| complete window | a cycle whose `sample_n >= 200`; surfaced as `complete_windows` | `cycle_boundary.partition_by_boundaries` | `ClaimVerdict.complete_windows` | cycles counted | `cycle_boundary.py:392-393`; `claim_verdict.py:268,324` | authoritative (name is legacy) |

## Actual Call Chain

~~~text
signals (with created_at + return_pct)
  -> measure._signal_buckets                        (one bucket per calendar day)
  -> measure.signal_ic_series_with_returns
        -> one IcPoint per bucket (bucket skipped when < 2 valid observations)
  -> factor_store.save_ic(sample_n=len(ics)) / validation evidence record
  -----------------------------------------------------------------
  sf alpha claim assess                              (cli/alpha.py:1302)
  -> claim_verdict.evaluate_claim
        -> claim_evidence.load_claim_evidence        (measured-only provenance gates)
        -> check_freeze_conflict                     (submission overlap guard)
        -> sample_counts = [len(e.ic_series) ...]    (claim_verdict.py:145)
        -> cycle_boundary.resolve_cycle_boundaries(
               sample_counts, min_samples=200, min_oos_cycles=3)
        -> cycle_boundary.partition_by_boundaries(...)   (per-cycle sample_n)
        -> claim_stats (per-window statistics + bootstrap CI)
        -> ClaimVerdict { CLAIMED | NOT_CLAIMED | INSUFFICIENT | FALSIFIED }
~~~

Legacy branch (not reachable from production code):

~~~text
oos_split.split_oos_windows(35d) -> partition_oos(..., sample_counts=None or [...])
   sample_counts=None -> count = number of evidence timestamps in the window (<= 35)
   sample_counts=[..] -> count = sum of the runs IC-series lengths attributed to the window
~~~

## Evidence Chain

| Arrow | Evidence |
|---|---|
| signals to daily bucket | `measure.py:154-167` |
| bucket to IC point | `measure.py:169-196` |
| IC points to run `sample_n` | `measure.py:141-149`; `validation_runner.py:421-422` |
| run to `sample_counts` | `claim_verdict.py:145` |
| `sample_counts` to cycle sample totals | `cycle_boundary.py:64-75`, `:392-393` |
| cycle totals to `min_oos_cycles` decision | `cycle_boundary.py:392-393`; `claim_policy.py:24` |
| decision to `ClaimVerdict` | `claim_verdict.py:268`, `:324` |
| 35-day window to production | **UNKNOWN/NONE** - no production caller found (tests only) |

## sample_n / sample_counts Semantics

~~~text
sample_n         = number of IC points of a run            (NOT trades, NOT rows)
IC point         = one daily bucket information coefficient over that day signals
sample_counts[i] = len(IC series of evidence run i)        (NOT points inside a window)
min_samples=200  = per-cycle minimum IC-point count
~~~

The claim threshold is therefore a **statistical sample-size requirement on the
IC series**, evaluated per cycle. It is not a per-calendar-window point count.

Derived constraint (FACT, arithmetic): because one IC point = one calendar day,
obtaining 200 IC points requires **>= 200 calendar days of qualifying signal
evidence** (days with fewer than 2 valid observations produce no IC point), per
cycle; three cycles therefore imply on the order of **>= 600 days** of
qualifying evidence unless cycles overlap in calendar time.

## OOS Cycle Semantics

~~~text
min_oos_cycles = 3  ->  require >= 3 cycles whose own sample_n >= 200
cycle identity      ->  CycleLedger ADVANCED boundaries, or hypothesis terminal
                        fallback; never the 35-day calendar windows
~~~

Evidence: `cycle_boundary.py:246-399`; `claim_verdict.py:147-175`; and the
authoritative statements in `docs/implementation/EP1_Phase11_Implementation_Log.md:71`
(calendar utilities no longer carry cycle identity) plus
`docs/implementation/EP1_Phase11_CycleBoundary_Design.md:91`.

## Test Semantics

| Test | What it actually proves |
|---|---|
| `tests/test_oos_split.py:56,79,89` | the legacy calendar partition is deterministic and order-independent; `:74` asserts `complete_windows(min_samples=200) == ()`, i.e. **the legacy path without `sample_counts` cannot reach 200** (this observation seeded AMB-001) |
| `tests/test_claim_verdict.py:304-330` | the authoritative path reaches `CLAIMED` with **210 IC points per run x 3 runs**, and `complete_windows == 3` means **3 cycles** |
| `tests/test_cycle_boundary.py:134,147` | cycle partitioning uses `sample_counts=[210, 210, 210]`, confirming the unit is IC points per run |

What the tests **do not** prove:

~~~text
that the 35-day calendar windows are production-active (they are not)
that sample_n equals daily IC points inside a window (it does not)
that >= 200 IC points is reachable from any particular dataset volume
~~~

## Documentation vs Runtime

| Item | Class |
|---|---|
| `docs/implementation/EP1_Phase11_Implementation_Log.md:24` (window completeness = sum of IC-series points, not run count) | DOCUMENTATION - accurate |
| `docs/implementation/EP1_Phase11_Implementation_Log.md:71`, `EP1_Phase11_CycleBoundary_Design.md:91` (calendar utilities are legacy, not cycle identity) | DOCUMENTATION - accurate |
| `docs/governance/KNOWN-AMBIGUITIES.md` AMB-001 statement (treats the 35-day rule as active and `sample_n` as in-window points) | DOCUMENTATION - **inaccurate** (created 2026-09-14 by this agent) |
| runtime behaviour | IMPLEMENTATION - consistent with the EP1 documentation |

No CONTRACT DRIFT against a pre-existing frozen contract was found; the
inaccuracy is confined to the newly created governance register entry.

## AMB-001 Assessment

~~~text
RESULT A — FALSE ALARM (primary)
  no arithmetic conflict exists in the authoritative path
RESULT B — DOCUMENTATION AMBIGUITY (secondary)
  legacy vs authoritative paths, and the complete_windows naming, are unclear

AMB-001 recommendation: CLOSE as a governance blocker,
                        RETARGET as a documentation clarification item.
~~~

Latent risks worth registering (not blockers):

~~~text
R1 (LOW)    the legacy calendar utility remains importable; a future caller
            could resurrect an unreachable 200-in-35-days path
R2 (LOW)    ClaimVerdict.complete_windows counts cycles; the field name invites
            the misreading that produced AMB-001
R3 (MEDIUM) the real data-volume implication (>= 200 qualifying days per cycle,
            >= 3 cycles) is not stated anywhere as a planning constraint
~~~

## Governance Impact

~~~text
thresholds changed        = 0 (35 / 200 / 3 / 1d untouched)
claim policy changed      = 0
governance contracts      = NOT modified by this audit
AMB-001 status in KNOWN-AMBIGUITIES.md = unchanged (requires the Human decision below)
~~~

## Architecture Impact

~~~text
production code changed = 0
config changed          = 0
tests changed           = 0
new code / classes      = 0
~~~

## Frozen Zone Impact

~~~text
Frozen Zone diff = 0
  src/sigforge/layer5_execution / config/small_live / config/soak_demo /
  src/sigforge/core/secrets / src/sigforge/application/live_preflight.py /
  src/sigforge/core/config/binance_env.py  -- all untouched
~~~

## Changes

~~~text
created : docs/audits/2026-09-14-amb-001-oos-contract-semantics-audit.md (this file)
modified: none
~~~

## Tests / Verification

~~~text
pytest tests/test_oos_split.py tests/test_claim_verdict.py tests/test_cycle_boundary.py
       tests/test_claim_policy.py tests/test_claim_evidence.py tests/test_claim_stats.py
       tests/test_cli_claim.py tests/test_validation_oos_guard.py
  -> 84 passed, 9 skipped

git diff --check                                    -> clean
src / config / tests / Frozen Zone diff vs baseline -> 0
~~~

## Remaining Unknowns

~~~text
U1 whether the 200-per-cycle figure is intended as a sample-size requirement on
   daily IC points (implementation) or on underlying observations (alternative
   reading). The code counts IC points; the statistical intent is a governance
   question, not a code question.
U2 whether the legacy 35-day utility should be retained, deprecated or deleted.
U3 whether cycles are expected to be non-overlapping in calendar time (the
   >= 600-day estimate assumes so).
~~~

## Human Decision Required

~~~text
D1 AMB-001 status: CLOSE (false alarm) / DOWNGRADE to documentation item / KEEP OPEN
D2 whether to record the derived planning constraint (>= 200 qualifying days per
   cycle, >= 3 cycles) in the roadmap and Research Unit admission guidance
D3 whether to rename or explicitly deprecate ClaimVerdict.complete_windows and the
   legacy oos_split calendar utilities (code work, Phase 2)
D4 whether the 200-per-cycle threshold is statistically intended on daily IC
   points; if not, the change requires a Human Gate threshold decision, not an audit
~~~

## Commit

~~~text
Commit: the audit report is created as a docs-only change and committed locally
        (see the session report for the SHA). No production file is touched.
~~~

## Push

~~~text
Push: NOT PERFORMED
~~~
