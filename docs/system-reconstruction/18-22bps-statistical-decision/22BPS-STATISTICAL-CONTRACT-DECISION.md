# 22 bps — CI Statistical Contract Decision Analysis

> **Type:** read-only decision analysis. No code, contract, threshold, CI,
> governance or research change. Companion to (and does not modify)
> `22BPS-STATISTICAL-DECISION-AUDIT.md`.
> **Baseline:** `master` @ `26130fa`, 2026-09-30. Frozen Zone ZERO-DIFF.
> **This document does not re-prove that the current CI fails**; that is settled.
> It decides *what should be estimated, from what observation unit, with what
> uncertainty semantics*.

---

## 1. Executive Summary

1. **Before any inference method can be chosen, one contradiction in the
   codebase must be resolved.** HEAD contains **two incompatible signal
   semantics for H03**:
   - `layer2_factor/ma_crossover.py` documents itself as the *frozen H03 v1
     mapping* with **"EVENT edge semantics"** and `detect_crossover_events`
     "fires once (re-cross required)" — i.e. **one event per crossing**;
   - `measure_oos` — the producer the H03 canonical run and the A2 directional
     claim actually use — applies **state semantics** (`fast_ma > slow_ma` is true
     on *every* bar), producing **one observation per bar** and therefore the
     mechanical 6-bar overlap.
2. **This makes the overlap's status undecided, not merely unwanted.** On the
   available evidence the per-bar construction is **(B) a measurement
   implementation convenience**, not a modelled economic opportunity: the
   measurement module contains **no position, capital or holding semantics at
   all**. Whether H03 is *meant* to allow overlapping positions (case C) is a
   Human decision, and the committed H03 v1 contract mapping argues for event
   semantics instead.
3. Consequently the decision chain is **D2 (observation unit) → D1 (estimand) →
   D3/D4 (overlap and dependence) → D5 (inference family) → D6 (tail
   convention) → D7 (LOCK-time freezing)**, and only D6/D5 are "CI questions" in
   the narrow sense.
4. **Switching to a one-sided 95% lower bound would make Certification *less*
   strict** (critical value 1.645 instead of 1.96 at the same nominal level; the
   current two-sided lower endpoint is effectively an α = 2.5% test). That is a
   governance-relevant loosening and must be an explicit decision, not a "fix".
5. **No method choice changes H03's verdicts** (measured in the prior audit and
   re-stated in section 17): LONG stays below the hurdle, SHORT stays negative.
6. The Human decision surface compresses to **five questions** (section 15).

## 2. Scope / Boundary

```text
IN : estimand (D1) · observation unit (D2) · overlap classification · overlap
     handling (D3) · residual dependence (D4) · inference family (D5) ·
     one-sided/two-sided semantics (D6) · LOCK implications (D7) · Human
     decision compression · recommendation
OUT: 22 bps · 17 bps · n>=50 · net>0 · AlphaEvidence · Certification ·
     Qualification · Claim · ResearchRun · Research Unit · ReplayManifest ·
     any code change · any CI change
```

```text
READ-ONLY · ZERO-WRITE · no orders of any kind · NO COMMIT · NO PUSH
```

## 3. Prior Audit (reference only)

```text
current CI     : edge ± 1.96 · stdev(returns)/√n   (ddof = 1, two-sided central 95%)
H03 structure  : horizon 6, one observation per bar, mechanical overlap
ACF(1)         : 0.815 LONG (n = 497) / 0.711 SHORT (n = 447)
N_eff          : ≈ 61-73 LONG / 123-143 SHORT
coverage       : 0.47-0.59 on relevant DGPs vs nominal 0.95; type-I 18-24% vs 2.5%
22 bps         : FROZEN GOVERNANCE HURDLE
```

Not re-audited here. Everything below builds on it.

## 4. Decision D1 — Certification Estimand

| Estimand | Observation unit | Overlap | Interpretation | Sample size | Main assumption |
|---|---|---|---|---|---|
| **E1** measurement-population mean | bar-level OOS point (`measure_oos`) | YES | "the average edge of this population of bar-level observations, net of modelled cost" | 497 | dependence-aware inference |
| **E2** independent-opportunity mean | one point per independent opportunity (e.g. every `h`-th bar, or per crossing event) | NO (by construction) | "the average edge per independent opportunity under the declared signal semantics" | ~83 (per-horizon) or ~#events | the spacing/event rule removes the dependence *and* still represents the strategy |
| **E3** long-run strategy-cell mean | the cell's ongoing opportunity process | depends | "the long-run average edge of this Research Unit / StrategyDefinition" | depends | stationarity + an explicit dependence model |

```text
Estimand alignment check:
  E1 is EXACTLY what the code computes today, and its point estimate is a valid
  estimator of E1. Certification's own wording ("Research Statistical Evidence",
  STOP-7 FINDING-1: not historical realized performance) is compatible with E1.
  E2 is what a trading reading of the strategy would suggest — but only if the
  signal semantics really produce one opportunity per horizon/event.
  E3 is the strongest claim and requires stationarity that nothing currently
  establishes (regime variation is present; the H03 registry conditions on
  `trending`).
No estimand is labelled "best": the choice is the Human's, and it determines
everything downstream.
```

## 5. Decision D2 — Observation Unit

**Question: why does `measure_oos` emit one observation per bar, and does that
observation represent a genuinely independent, repeatable research
opportunity?**

The answer has two layers, and the first layer is a **contradiction in HEAD**:

| Evidence | What it says |
|---|---|
| `src/sigforge/layer2_factor/ma_crossover.py` (module docstring) | *"Generic SMA / event-crossover capability (research/factor layer)."* **"Frozen-contract mapping (H03 v1): SMA20/SMA50 + EVENT edge semantics"** |
| `detect_crossover_events` in the same file | *"Detect discrete MA crossover events (**edge semantics, not state**). … A sustained state above/below fires once (re-cross required)."* |
| `measure_oos` (`canonical_research_measurement.py`) | `long_signal = fast_value > slow_value` → **state** semantics; a point for **every** bar from `ma_slow` to `len − horizon` |
| `measure_event_direction_oos` (same module, used by the A2 directional builder) | selects **crossover events**, enters at the bar **after** the event → **event** semantics |
| Usage | the H03 canonical run (`measure_admitted_run` → `measure_oos`) and my A2 directional run use **state**; `detect_crossover_events` / `measure_event_direction_oos` are exercised by tests only |

```text
CONFLICT (decision-blocking):
  the committed H03 v1 contract mapping says EVENT/EDGE semantics;
  the canonical measurement that produced H03's evidence uses STATE semantics.
These produce different observation sets, different n, different overlap
structure and different estimands. Until this is resolved, "what is one
observation" has no single answer, and no inference method can be judged
against it.
```

Second layer — **is the unit an economic opportunity?**

```text
searched: canonical_research_measurement.py and research_foundation_run.py
  -> NO position, capital, notional or holding-period semantics anywhere
searched: economic unit semantics
  -> the run binds `economic_unit_version = "hg09-economic-unit-v1"` into its
     identity, but NO document or code defines what that economic unit is
     (the BM-EDGE units bind a different value, "hg09-n-v1")
```

## 6. Nature of the Mechanical Overlap

| Case | Meaning | Verdict on current evidence |
|---|---|---|
| **A** — the strategy's own economics: consecutive bars are independent opportunities | would justify per-bar observations | **not supported**: nothing states that consecutive bars are separate opportunities, and 6-bar forward windows cannot be consecutive independent trades on the same capital |
| **B** — a measurement implementation convenience: one point per bar, while the real opportunity is per horizon (or per event) | the overlap is an artefact | **supported by evidence**: no position/capital model exists, and the committed H03 v1 mapping is *event*, not state |
| **C** — the strategy explicitly allows overlapping positions (new exposure at every bar) | would make overlap economic | **requires a decision plus a position/capital semantics that does not currently exist** |

```text
Because case A is unsupported and case C has no supporting semantics, the
overlap is, on the evidence, a MECHANICAL ARTEFACT of the state-based
`measure_oos` implementation — but confirming that (and choosing B over C) is a
Human decision, since it changes what H03 is measuring.
```

## 7. Decision D3 — Overlap Handling

| Option | Meaning | Consequences | Evidence-based notes |
|---|---|---|---|
| **O1 preserve overlap** | keep one observation per bar and use a dependence-aware inference | keeps the existing evidence and the existing `n`; requires a justified dependence treatment | coherent with E1; the current CI is not dependence-aware, so O1 forces an inference change |
| **O2 remove mechanical overlap** | one observation every `h` bars (or per event) | removes the overlap by construction; `n` falls to ≈83 (per-horizon) or to the event count; the estimand becomes E2 | matches the committed H03 v1 **event** mapping if events are used; the per-horizon variant is simpler but still an arbitrary phase choice |
| **O3 model the overlap explicitly** | an overlapping-return variance formulation (e.g. a horizon-aware long-run variance / block structure tied to `h = 6`) | keeps E1 and `n`; requires a formulation with a stated theory and a declared tuning rule | conceptually available (HAC with bandwidth ≥ h, or a block method with block ≥ h) but **not** something Codex may invent or adopt |

```text
Not permitted as a selection criterion: which option makes H03 pass (none do),
or which yields the widest/narrowest interval.
```

## 8. Decision D4 — Residual Dependence

```text
If E2 + non-overlap is chosen, residual dependence must STILL be measured.
Evidence from the prior audit: subsampling every 6th point restored coverage to
0.940 on a pure-overlap DGP — i.e. the spacing removed the mechanical component —
but the H03 series also shows regime/volatility variation, so "non-overlap =
independent" is an assumption to verify, not a fact to assume.
If E1/O1 or E1/O3 is chosen, residual dependence is the whole problem.

Required diagnostics after any decision: ACF(1..k), N_eff, and (if the mean is
used at all) a coverage check under the chosen dependence treatment.
```

## 9. Decision D5 — Inference Candidate

Inference families are compared **only after** D1/D2/D3 are fixed.

| Method | E1 | E2 | E3 | Overlap | Residual dependence | Tuning | Theory grounding |
|---|---|---|---|---|---|---|---|
| IID normal (current) | weak | possible | weak | NO | NO | none | fails whenever observations are dependent (measured 0.47–0.62 coverage) |
| Student-t | weak | possible | weak | NO | NO | none | numerically identical to normal at n ≈ 500 → see section 10 |
| **HAC / Newey-West** | YES | YES | possible | approximates | YES | bandwidth (data-dependent rule exists: `4(n/100)^{2/9}`) | standard long-run-variance estimator for a serially dependent mean |
| **Non-overlap + IID** | NO (changes the estimand) | **YES** | possible | **removed** | maybe (must be verified) | spacing = `h` | valid only if the spacing truly removes dependence |
| Non-overlap + HAC | possible | YES | possible | removed | YES | spacing + bandwidth | belt-and-braces; more tuning surface |
| **MBB** | YES | YES | YES | preserves | YES | block length | classical moving-block bootstrap; requires block ≥ dependence length |
| Stationary BB | YES | YES | YES | preserves | YES | mean block length | removes fixed-block boundary artefacts |
| Circular BB (claim plane) | YES | YES | YES | preserves | YES | block length — **currently `⌊√n⌋` with no rationale** | valid in principle; the *rule* is unjustified and under-covers in the audit's small-sample test (0.86 on i.i.d.) |
| Overlap-specific analytic variance | YES | YES | possible | **explicit** | depends | method-specific | the only family that models `h`-period overlap directly; needs a stated formulation (not invented here) |

```text
Reading of the matrix (no winner declared):
  - if O2 (E2) is chosen, the inference problem becomes small and the
    dependence treatment becomes a verification question;
  - if O1 (E1) is chosen, only HAC, a block method with block >= h, or an
    overlap-specific estimator are coherent;
  - if E3 is chosen, a dependence model (not just an estimator) is required.
The `Tuning` column is the reason the Human should decide WHAT (estimand, unit,
family) and leave HOW MANY (bandwidth, block length, R, seed) to a statistical
design step after the contract is approved.
```

## 10. Student-t — REJECTED AS PRIMARY REMEDY

```text
at n = 497 the 97.5% t quantile is 1.9648 vs the normal 1.96;
the prior audit measured IDENTICAL coverage for t and normal on every DGP
(e.g. 0.620 vs 0.620 on AR(0.7)).
Student-t addresses small-sample normal approximation error, NOT serial
dependence or overlap. It is not a remedy for this problem and needs no further
study here.
```

## 11. Block Bootstrap — Not Inheritable From the Claim Plane

```text
Claim Plane today : circular block bootstrap, block = floor(sqrt(n)), R = 5000,
                    q(0.05)/q(0.95).
The prior audit established: (a) sqrt(n) has NO recorded rationale; (b) the
resulting interval is highly sensitive to the block length (18.2 -> 45.2 bps
across blocks 1..22 for H03 LONG); (c) it under-covered even i.i.d. data (0.86)
in the small-sample test.

Therefore the Certification CI may NOT be set equal to the Claim Plane's method
without answering three questions:
  What is the estimand?        (E1 / E2 / E3 — section 4)
  What must the block preserve? (the h = 6 forward-window dependence, if E1/O1)
  What is the block-length rule, and why that rule?
If those cannot be answered, the Claim Plane's method is not adoptable for
Certification merely because it already exists.
```

## 12. Decision D6 — One-sided vs Two-sided

```text
Certification's rule is `ci_low >= 22`, i.e. a test of
    H0: mu_net <= 22 bps        H1: mu_net > 22 bps
using the LOWER endpoint of an interval as the test statistic.
```

| Option | Quantity | Critical value (normal) | Effective size of the test | Strictness |
|---|---|---|---|---|
| **C1 (current)** two-sided central 95% | `mean − 1.96·se` | 1.96 | **α = 2.5%** (2.5% left tail) | strictest of the three |
| **C2** one-sided 95% lower bound | `mean − 1.645·se` | 1.645 | α = 5% | **looser** than today |
| **C3** other (e.g. one-sided 99%, or a two-sided 90%) | configurable | 2.326 / 1.645 | α = 1% / 5% | must be stated explicitly |

```text
Mathematical point the report must make explicit:
  a one-sided 95% lower CONFIDENCE BOUND is NOT the lower endpoint of a
  two-sided 95% CI. They use different critical values (1.645 vs 1.96) and imply
  different error rates (5% vs 2.5%).
Consequence for governance: moving from C1 to C2 would make Certification
EASIER to pass at the same nominal "95%". That is a loosening of the gate, so it
must be an explicit Human choice with its own justification — never presented as
a correction of the current rule.
Conversely, keeping C1 while fixing the variance estimator is a strictness-
preserving change.
```

## 13. Decision D7 — Research Unit LOCK Implications

```text
CURRENT
  no unit LOCK exists for H03, so nothing freezes the inference contract.
  RUAC v1 requires a per-unit `evaluation_contract` at LOCK / immutable, but
  neither that contract nor any code enumerates:
      estimand · observation unit · horizon · overlap policy · inference method
      · CI level · tail convention · bandwidth · block length · bootstrap R ·
      seed · cost basis · hurdle reference
  today the hurdle sits in config, the CI method in code defaults, and the run
  carries an `evaluation_contract.json` that is a run artefact, not a LOCK.

GAP
  the mechanism that would prevent "look at the result, then choose the method"
  is therefore procedural only.

RECOMMENDATION (advisory, not implemented)
  when the next unit is admitted, its LOCK-time evaluation contract should name
  the items above. This document does not change LOCK semantics.
```

## 14. Method Selection Criteria (composite, no single criterion)

```text
1  estimand alignment            7  type-I error at the hurdle
2  observation-unit validity     8  tuning transparency
3  overlap treatment             9  reproducibility
4  dependence treatment         10  auditability
5  finite-sample behaviour      11  interpretability
6  coverage                     12  LOCK-ability
Explicitly excluded as standalone criteria: "largest coverage", "narrowest
interval", "widest interval", "makes H03 pass".
```

## 15. Human Decision Pack (five questions)

```text
H1  What is Certification's statistical estimand?
      E1 measurement-population mean (bar-level, overlapping)
      E2 independent-opportunity mean
      E3 long-run strategy-cell mean

H2  Is the mechanical overlap treated as a measurement artefact to be removed?
      yes (move to E2, per-horizon or per-event sampling)
      no  (keep E1 and handle dependence)
      (this question subsumes: is H03's canonical signal semantics EVENT
       — as the committed H03 v1 mapping says — or STATE, as `measure_oos` does?)

H3  If overlap or residual dependence is kept, which inference FAMILY?
      HAC / Newey-West
      an overlap-specific analytic estimator
      a block bootstrap (with a justified block rule)

H4  What uncertainty semantic does Certification use?
      two-sided central 95% (current; effective alpha = 2.5%)
      one-sided 95% lower bound (effective alpha = 5% — a loosening)
      other (state it explicitly)

H5  Must the full inference contract be frozen at Research Unit LOCK?
      yes / no
```

```text
Deliberately NOT asked of the Human (these follow from H1-H3 and belong to a
statistical design step): kernel, bandwidth, block length, bootstrap R, seed,
rounding, estimator internals.
```

## 16. Recommendation

```text
RECOMMENDATION ≠ APPROVAL — conceptual paths only, no implementation
```

| Path | Content | Why it is coherent | What it costs |
|---|---|---|---|
| **Path A — preserve the observation unit** | H1 = E1; H2 = no; H3 = a dependence-aware family (HAC or a block method with block ≥ `h = 6`); H4 = keep C1 so strictness is unchanged | keeps the existing evidence, the existing `n`, and the existing estimand reading; fixes the measured coverage failure without changing what is claimed | requires a stated bandwidth/block rule (an implementation decision with statistical justification), and a re-run of the H03 intervals |
| **Path B — redefine the observation unit** | H1 = E2; H2 = yes; base the observation on the **event semantics already documented for H03 v1** (a crossover event), or on non-overlapping per-horizon sampling; then use a simple (and, if needed, mildly dependence-aware) interval | removes the artefact at its source instead of correcting for it; is *contract-faithful* if the H03 v1 mapping really is event-based; reduces tuning surface | changes what H03 has measured so far (the existing evidence would be re-interpreted, not merely re-estimated); reduces `n`; requires resolving the event-vs-state conflict first |

```text
Both paths are evidence-supported; both leave 22 bps untouched; neither changes
H03's verdicts (section 17). Path B starts with the conflict identified in
section 5 — which is currently the single largest unresolved fact.
Explicitly NOT proposed: implementing HAC(20) or any specific parameter set,
adopting the Claim Plane's sqrt(n) rule, or changing the CI before the contract
is approved.
```

## 17. H03 Sensitivity — Does the Method Change the Decision?

```text
LONG  (n = 497): canonical i.i.d. net [-14.89, +7.03]; HAC(20) [-31.71, +23.84];
                 non-overlap [-33.34, +19.35]; circular BB(sqrt n) [-25.41, +18.88]
  -> every method keeps the estimate negative and no lower bound approaches
     22 bps: NOT_CLAIMED under all of them.
SHORT (n = 447): canonical i.i.d. net [-34.10, -21.05]; HAC(20) [-39.51, -15.63];
                 non-overlap [-42.29, -10.81]; circular BB [-37.34, -17.56]
  -> every method yields an entirely negative interval: FALSIFIED under all.

Answer: the method changes ONLY the uncertainty width (by a factor ≈1.5-2.4x),
not the decision. No tuning is required for H03's sake.
```

## 18. Final Decision Category

```text
DECISION-READY
```

```text
Rationale: the estimand options, the observation-unit options, the overlap
classification, the inference families, the tail semantics and the LOCK
implications are now each stated with evidence and trade-offs, and the decision
surface has been compressed to five questions. What remains is a Human choice —
not further investigation.

The one item that must be resolved FIRST is factual, not statistical: the
event-vs-state signal-semantics conflict for H03 (section 5). It determines the
observation unit and therefore every later choice.

Boundary of this document
  Code changes        : NONE        Semantic changes : NONE
  Governance changes  : NONE        Identity changes : NONE
  Threshold changes   : NONE        CI changes       : NONE
  Research changes    : NONE (H03 untouched; no new cell)
  Real/Demo/Testnet orders : ZERO
  Frozen Zone         : ZERO-DIFF
  Commit              : NOT DONE    Push : NOT DONE

Artefacts
  this document (new)                     : 22BPS-STATISTICAL-CONTRACT-DECISION.md
  prior audit (unchanged)                 : 22BPS-STATISTICAL-DECISION-AUDIT.md
  audit-only evidence (unchanged)         : audit-coverage-simulation.json,
                                            audit-h03-methods.json
```
