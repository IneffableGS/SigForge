# H03 — Horizon Family / Range Decision Analysis

> **Type:** read-only analysis (`AUDIT ONLY — NON-CANONICAL`). Horizon is **not
> selected and not locked**; no code, contract, governance, threshold, CI or
> research change.
> **Baseline:** `master` @ `26130fa`, 2026-09-30. Frozen Zone ZERO-DIFF.
> **Frozen inputs (unchanged):** `H1=EVENT`, `H2=EVENT_OPPORTUNITY`,
> `H3=UNDEFINED`, `H4=ALLOW`, `H5=E1`; `HORIZON=UNRESOLVED`;
> `SUPPORTED CANDIDATES={6,9}`; `STATISTICAL DESIGN = NOT STARTED`.
> This document does not redo the horizon value audit and does not touch
> `H03-HORIZON-CANDIDATE-RANGE-ANALYSIS.md`,
> `H03-STATISTICAL-CONTRACT-DRAFT.md`, or any prior audit.

---

## 1. Current State

```text
HORIZON = UNRESOLVED
supported candidate values (not ranked) = {6, 9}
the open question of THIS document   = single value  vs  predeclared horizon family
```

## 2. Single Horizon Model

```text
contract shape: one horizon per declared evaluation contract
```

| Question | Finding |
|---|---|
| advantages | one estimand, one observation population, one evidence object, one decision rule; nothing to correct for horizon multiplicity; the contract is trivially auditable and LOCK-able |
| where the statistical reading is cleanest | with a single, pre-declared `h`, `E1` is unambiguous and the inference problem is exactly one mean over one declared population |
| does it create a researcher degree of freedom? | **not by itself** — but only if `h` is fixed *before* the evidence is measured. If `h` is chosen after seeing results, the freedom moves from "which member of the family" to "which single value", i.e. the same problem. The exposure is *timing of the declaration*, not the cardinality |
| how should its provenance/rationale be recorded? | as a declared field of the evaluation contract (today the run's `evaluation_contract.json` already carries `"horizon_bars"`, and `EvidenceIdentityV1.horizon` is a single `int`), together with the source that justified the value |

```text
Contract-level fact that constrains this model: the evidence identity binds ONE
horizon per evidence object
    EvidenceIdentityV1.horizon : int        (single value, part of the identity)
    AlphaEvidence record       : "horizon": str(horizon_bars)
    run evaluation contract    : {"horizon_bars": <single int>, ...}
So "one horizon" is not merely the current data — it is the shape of the identity.
```

## 3. Horizon Family Model

```text
contract shape: a pre-declared finite set H = {h1, h2, ...} of measurement windows
```

| Question | Finding |
|---|---|
| is a family precedented in this repository? | **yes, at the research-line / preregistration level** — `docs/research/2026-09-08-experiment-1-1h-core-alpha-preregistration.md` fixes `H ∈ {1,4,12}` with declared fallbacks `{2,6,24}`, and prescribes non-overlap sampling `step = H`. That line declares the family *before* running |
| does the current per-run contract admit a family? | **no, not as one object** — the run's evaluation contract carries a single `horizon_bars`, and `EvidenceIdentityV1.horizon` is a single `int`. A family therefore materialises as **one evidence object per horizon** (N objects, N identities — no *new* identity namespace is needed, but the family is not a single artifact) |
| what does a family buy? | explicit, pre-registered coverage of the time-scale axis instead of one possibly-arbitrary window; it also makes the "was h chosen after the fact?" question impossible to dodge |
| what does it cost? | N estimands, N observation populations, and an explicit multiplicity question (sections 5–6); plus the need to state which member (if any) is confirmatory |
| member values available without inventing anything | the values already present in the repository: `{1, 2, 4, 6, 9, 12, 24}` (provenance classes in section 4). No new numeric horizon may be created by this analysis |

### 3.1 Four conceptual family semantics (no option selected)

| Model | Meaning | Statistical implication | Governance implication |
|---|---|---|---|
| **A** | family = **descriptive sensitivity analysis only** (no member is a claim) | no confirmatory test is performed; no multiplicity correction is required because nothing is asserted; the family is reported as robustness context | weakest governance claim; cannot by itself support a Claim/Qualification; a single value would still be needed for any formal claim |
| **B** | family = **multiple formally evaluated estimands** (each member tested) | `E1(h)` for each `h` are **different estimands** (section 5); the family becomes a multiplicity family: m = number of members evaluated | strongest governance demand: the contract must declare the family up front, and a correction is required under the existing multiplicity semantics |
| **C** | family = **one primary horizon + secondary sensitivity horizons** | one confirmatory estimand (the primary) + descriptive others; multiplicity applies only to the confirmatory member (m = 1 *for the claim*), but the declaration of the primary must precede the results | requires the contract to name the primary and to state that the others are non-confirmatory; otherwise C collapses into B |
| **D** | family = **one horizon selected by a pre-declared non-performance rule** | the rule (e.g. a structural criterion such as event spacing vs overlap, or a fixed domain argument) selects a single value before measurement; the family is a *selection pool*, not a set of estimands | the rule itself must be declared and must not depend on the measured results; the outcome is then a single estimand as in section 2 |

```text
Common requirement of every model: the family (or the rule, or the single value)
must be declared BEFORE the evidence that will be judged is measured. Otherwise
the model is post-hoc selection wearing a contract's clothes.
```

## 4. Candidate Provenance Classes (not ranked)

| Value | Class | Provenance |
|---|---|---|
| **9** | **CATEGORY A — H03 EVENT provenance** | the only horizon ever written for the EVENT path: committed test `tests/test_event_direction_measurement.py` (`horizon_bars=9`) and the **untracked** `docs/governance/2026-09-29-h03-v1-contract-freeze.md` |
| **6** | **STATE research-measurement provenance** (must NOT be called H03 EVENT provenance) | committed alpha measurement defaults: `measure_oos` / `measure_admitted_run` / `FoundationRunConfig.horizon_bars` / `signal_store` / `orderbook_alpha` / `bandit_horizon_bars` / `build_production_evidence_provider(horizon=6)` / `scripts/r3_window_evaluation.py` |
| 1, 2, 4, 12 | CATEGORY B — research-line provenance, not H03 | `docs/research/2026-09-08-experiment-1-…` (`H ∈ {1,4,12}`, fallbacks `{2,6,24}`) |
| 12, 24 | CATEGORY B — research-line provenance, not H03 | `scripts/h_xsec_4h_discovery.py` `HORIZON_GRID = (6, 12, 24)`; `scripts/oi_unit_discovery.py horizon=24` |
| 12 | CATEGORY C — other-plane provenance | `config/*.yaml default_horizon: 12` + `research/hypotheses.py prediction_horizon=12` (forecast plane) |
| 256 | CATEGORY C — other-plane | forecast-plane `max_horizon` (a cap, not a horizon) |
| "4h" | CATEGORY C — other-plane | `alpha/spec.py SourceSpec.horizon` (IC/factor plane, a duration string) |
| 3, 18, 36, 48, 72 | CATEGORY D — no provenance | no code, contract, test or document in the repository uses them |

```text
Two classification rules that must hold in any later draft:
  • 9 is the only H03-EVENT-provenance value, and its provenance is test-level plus
    an untracked file (see the range analysis) — it is a candidate, not an authority;
  • 6 is a research-measurement default whose provenance is the STATE path. It may
    be a candidate on "existing measurement-window default" grounds, but it must
    never be presented as evidence about the EVENT path.
```

## 5. Multiple Estimand Implication

```text
E1 := the mean net edge of the DECLARED OBSERVATION POPULATION
```

Changing `h` changes each observation's value (the forward window changes), hence
it changes the **population**, not merely a computation parameter:

```text
E1(h=6)  = mean net edge over the h=6 event observations
E1(h=9)  = mean net edge over the h=9 event observations
```

```text
Therefore:
  E1(h) is a FAMILY OF DISTINCT ESTIMANDS, not "one E1 with several parameter
  settings". Two consequences follow directly:
    - a claim that cites "E1" without a horizon is underspecified;
    - the members cannot be pooled into one number without a declared aggregation
      rule (which does not exist), so a family cannot be collapsed post hoc.
```

## 6. Multiple Testing / Multiplicity Implication (conceptual only)

```text
existing contract facts (read-only):
  multiplicity_governance:  correction_required = tests_conducted > 1
                            (status NOT_REQUIRED / BLOCKED / DECLARED / COMPUTED / VERIFIED;
                             the correction METHOD is OPEN — never invented by code)
  family precedent:         A2 M1-A — related claims of one unit share ONE family
                            (LONG + SHORT -> m >= 2)
  current H03 artifact:     the VS-02B run declares m = 1 (single hypothesis)
```

If H03 formally evaluates `k` horizons under model **B** (or under C without a
declared primary), then:

```text
multiple estimands          : YES (section 5)
multiple hypothesis tests   : YES, if each member is tested against the hurdle
researcher degrees of freedom: YES, unless the family is declared beforehand
multiplicity adjustment     : required by the EXISTING semantics
                              (tests_conducted > 1 -> correction_required)
primary horizon needed      : only if the Human wants one confirmatory member
                              (model C); otherwise every member is confirmatory
```

```text
Three consequences worth stating explicitly:
  1. a horizon family does NOT require new multiplicity governance — the existing
     contract already says "more than one test needs a declared correction";
  2. what it DOES require is a declared family boundary and a Human-approved
     correction method (both currently OPEN for this unit);
  3. the existing m = 1 declaration in the H03 artifacts would become false if a
     family were formally evaluated — it would have to be re-declared, not edited.
No correction method is designed here.
```

## 7. Overlap / Dependence Implication (structure only)

From `audit-h03-horizon-structure.json` (observation structure, no returns):

| h | usable n | tail exclusions | overlap pairs | max concurrency | overlap rate |
|---:|---:|---:|---:|---:|---:|
| 3 | 27 | 0 | 0 | 1 | 0% |
| 4 | 27 | 0 | 0 | 1 | 0% |
| 6 | 26 | 1 | 0 | 1 | 0% |
| 9 | 26 | 1 | 2 | 2 | 7.7% |
| 12 | 26 | 1 | 3 | 2 | 11.5% |
| 18 | 26 | 1 | 4 | 2 | 15.4% |
| 24 | 26 | 1 | 6 | 2 | 23.1% |
| 36 | 25 | 2 | 13 | 3 | 52.0% |
| 48 | 25 | 2 | 20 | 3 | 80.0% |
| 72 | 24 | 3 | 22 | 4 | 91.7% |

```text
why h <= 8 has no overlap here : the minimum observed gap between events is 8 bars,
                                 so a window shorter than 9 bars cannot reach the
                                 next event's entry bar;
why h >= 9 starts to overlap   : the same 8-bar gap is shorter than 9, so the first
                                 overlapping pair appears at h = 9 (2 pairs), and the
                                 count grows with h.

overlap != invalid, because H4 = ALLOW. The open question is not "is overlap
permitted" but "can the later Statistical Design build a legitimate inference for
the chosen observation structure". That question is out of scope here: no CI,
bandwidth, block length, R or seed is discussed or selected.

Note for contract shape only: a single value per contract means one overlap
structure; a family means several, and any correction declared for the family
must be valid for the *worst* structure inside it (a family member with 92%
overlap and one with 0% do not share the same dependence profile).
```

## 8. H3 Boundary

```text
H3 remains UNDEFINED. Therefore a horizon family is, and can only be,

    a family of FORWARD MEASUREMENT WINDOWS

and must never be read as or derived from

    holding period · position duration · capital exposure duration ·
    production trade duration · economic opportunity duration

None of those semantics exists in the repository, and none may be created here.
```

## 9. Human Decision Surface

```text
Decision A  single horizon  vs  predeclared horizon family
Decision B  if a family: the exact member set
            (members must come from values with existing provenance;
             code may not invent a new numeric horizon)
Decision C  if a family: whether one member is PRIMARY (confirmatory) and the
            others secondary (descriptive) — i.e. model C rather than model B
Decision D  if multiple horizons are formally evaluated: how the contract
            distinguishes sensitivity analysis from confirmatory evaluation,
            and (consequently) how the existing multiplicity semantics are
            satisfied — including the declared family boundary and the
            correction method, both of which are OPEN for this unit
```

```text
Is "declare a horizon family" a plain contract parameter, or a governance
decision?
    evidence: a family is not currently expressible in one run's evaluation
              contract (single `horizon_bars`; `EvidenceIdentityV1.horizon` is a
              single int), it changes how many evidence objects exist, and it
              activates the multiplicity contract.
    => it is a CONTRACT + GOVERNANCE decision, not a routine parameter fill-in.
       Codex = ANALYSIS ONLY. Human = DECISION.
No family is adopted, no member is chosen, no primary is designated.
```

## 10. Boundary and Verification

```text
Code changes         : NONE        Research changes  : NONE
Contract changes     : NONE        Governance changes: NONE
Threshold changes    : NONE        CI changes        : NONE
Identity created     : NONE        Human Gate created: NONE
H1-H5                : UNCHANGED   H3                : still UNDEFINED
Horizon              : still UNRESOLVED (not locked, not selected)
Orders               : ZERO (real / demo / testnet / mainnet)
Frozen Zone          : ZERO-DIFF
Commit               : NOT DONE    Push              : NOT DONE

Artefact added       : H03-HORIZON-FAMILY-DECISION-ANALYSIS.md (this file)
Left unchanged       : H03-STATISTICAL-CONTRACT-DRAFT.md,
                       H03-HORIZON-CANDIDATE-RANGE-ANALYSIS.md and all prior audits
```
