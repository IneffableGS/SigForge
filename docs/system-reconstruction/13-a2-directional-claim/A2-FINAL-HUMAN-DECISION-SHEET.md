# A2 — Final Human Decision Sheet (Directional Return Claim)

> **Status:** `SIGNED — RECORDED` (2026-09-30). The four decisions below were
> supplied by the Human. **The contract is materialized but still NOT APPROVED.**
> **Baseline:** `master` @ `06692c9`, 2026-09-30. Frozen Zone ZERO-DIFF.
> **Provenance:** A1 materialization (`HG-A1-DIRECTIONAL-CLAIM-2026-09-30`,
> `CHG-2026-09-070`) · A2 boundary approval
> (`A2-DIRECTIONAL-CLAIM-APPROVAL.md`) · A2 pin resolution and final semantic
> re-check (`A2-P1-P7-PIN-RESOLUTION-AUDIT.md` §16, which is authoritative for
> this sheet).
> **Nature:** a signature form. It records facts and options; it does not decide.

---

## 1. Decision Request

```text
The four values below were chosen by the Human (2026-09-30) and are now recorded.
Codex did not and must not choose them.

A2 Contract        = MATERIALIZED, NOT APPROVED
Implementation Ready = NO
```

| Item | Current Fact | Human Decision | Why |
|---|---|---|---|
| **P4** | no canonical bps falsification band | **P4-A** — no band; falsification = `ci_upper < 0` | avoids creating new statistical semantics |
| **P5** | Holm correction closed; p-value construction open | **P5-A** — accept existing `one_sided_p_value` (i.i.d. normal approximation) | explicitly accepted rather than inventing a bootstrap p-value |
| **Q7** | `n = 10` is only a code default | **Q7-B** — no separate directional minimum `n` | no adopted governance basis for any number |
| **M1** | direction is absent from the attempt/family axes | **M1-A** — LONG + SHORT share one multiplicity family (`m ≥ 2` when both tested) | family boundary fixed at the declared attempt/hypothesis family |
| **R1** | no canonical directional robustness criterion | **DEFER** | criterion / producer definition missing |
| **R2** | no independent-replication contract | **DEFER** | independence undefined |

---

## 2. P4 — Directional falsification band

**Fact.** The only falsification artefact in the repository is the **IC-unit**
`falsifiable_ic_range` (per-hypothesis; `(-0.02, 0.02)` as the `evaluate_claim`
default, H03 registry `(-0.015, 0.015)`). `decide_falsified` =
`(ci_upper < 0) OR (lo ≤ mean ≤ hi)`. The first half is unit-agnostic and
reusable for bps returns; the second half needs a band that does not exist.
17 bps is the research `CONSERVATIVE_MODEL`; 22 bps is the Certification
`ci_low` bar. **Neither may be used as a noise band.**

| Option | Meaning | Consequence |
|---|---|---|
| **P4-A** | no bps noise band: Directional falsification = `ci_upper < 0` only | reuses existing unit-agnostic semantics; no new statistics |
| **P4-B** | define a new bps falsification band | **new statistical semantics**; requires the band definition, unit, scope, and its relation to 17 bps / 22 bps, plus later contract/governance materialization |

```text
Human decision:  [ ] P4-A   [ ] P4-B   (if B, attach the band definition)
```

---

## 3. P5 — Multiplicity p-value construction

**Fact.** `holm_step_down` / the Holm procedure is **closed** (RG-06, Human Gate
2026-09-17). The **p-value construction is not closed**: the only device,
`multiplicity_governance.one_sided_p_value(mean, std, n)`, is an **i.i.d. normal
approximation** — it has **no** production / Claim Plane consumer (only
`scripts/research/rg05_*`, `rg06_execute`, `tests/test_holm.py`), and there is
**no canonical bootstrap p-value** anywhere in the repository.

| Option | Meaning | Consequence |
|---|---|---|
| **P5-A** | accept `one_sided_p_value` as the Claim Plane multiplicity ordering device, and explicitly accept the i.i.d. normal approximation | reuse of an existing (RG-06-owned) device; the accepted approximation must be recorded in the contract |
| **P5-B** | require a dependence-consistent / bootstrap p-value | **new statistical semantics**; must separately define construction, bootstrap relationship, seed, R, family interaction and the Holm input — **must not be implemented by Codex** |

```text
Human decision:  [ ] P5-A   [ ] P5-B
```

> "Holm is closed" does **not** imply "the p-value is closed".

---

## 4. Q7 — Directional minimum sample size

**Fact.** `n ≥ 10` is a **code default only** (`_edge_stats(min_samples=10)`,
`validate_alpha_evidence(min_samples=10)`); governance explicitly records
`min_samples=10` as an **open documentation gap**
(`docs/governance/2026-09-16-certification-authority-consolidation.md` §12 item 16).
`n ≥ 50` is **Certification** (`config/governance.yaml certification_min_samples`).
`n ≥ 200 × 3` is the **IC Claim**. None of these may be carried into the
Directional Claim.

| Option | Meaning | Consequence |
|---|---|---|
| **Q7-A** | adopt a specific directional minimum `n` | requires the number **and** its derivation (criterion + dependence method + CI + effect size + power/stability) |
| **Q7-B** | no separate directional minimum `n` yet | must then state explicitly how claim validity is handled without it |
| **Q7-C** | adopt the code default `n = 10` | only becomes governance semantics if the Human explicitly approves it |

```text
Human decision:  [ ] Q7-A   [ ] Q7-B   [ ] Q7-C
```

---

## 5. M1 — Multiplicity attempt / direction family

**Fact.** Neither `ResearchAttempt` nor `DeclaredSearchSpace` carries a
direction axis (attempt identity = asset × family × feature_set ×
parameterization × transformation × conditioning × label_horizon ×
dataset_instance; the declared space enumerates families/assets/label_horizons/
transformations/conditioning/cells). Duplicate attempt identities are
**fail-closed**. No canonical producer computes `tests_conducted`. Therefore it
cannot be assumed that LONG + SHORT are one family, nor that they are two.

> M1 does **not** require a new identity namespace. Direction is a **Claim-level
> semantic dimension**, not an identity.

| Option | Meaning | Consequence |
|---|---|---|
| **M1-A** | LONG + SHORT belong to the **same** multiplicity family | `m ≥ 2` when both are tested; the family boundary must be recorded |
| **M1-B** | LONG / SHORT are **separate** families | each direction is corrected independently; the rationale must be recorded |
| **M1-C** | another explicit family boundary | must be stated precisely |

```text
Human decision:  [ ] M1-A   [ ] M1-B   [ ] M1-C   (if C, attach the definition)
```

---

## 6. R1 — Robustness (DEFERRED)

```text
DEFERRED — not solved, not decided.
```

No canonical directional robustness producer or criterion definition exists.
The existing `regime-sliced-edge-v1` artifact is **run-defined, LONG-only,
same-dataset, 22 bps-internal, and verified only by existence + sha256** — it is
**not** a canonical robustness criterion and must not be promoted to one.

Still to be defined by the Human (future phase): the robustness **criterion**,
its **producer**, **scope**, **independence** requirement, and **verification**.

---

## 7. R2 — Replication (DEFERRED)

```text
DEFERRED — not solved, not decided.
```

`cycle-agreement-v1` is the **same dataset split into thirds** and must not be
called independent replication. The genuine independent-replication precedent
(`scripts/h_xsec_4h_replication.py`) is **research-only, `AUTHORITY=NONE`**, and
must not be canonicalized on that basis.

Still to be defined by the Human (future phase): the **independent segment**
definition, **dataset separation**, **replication identity**, and **acceptance
criterion**.

---

## 8. Factual Corrections Recorded (documentation only)

These are corrections to documentation, not semantic changes. No source,
contract or governance file was modified.

| # | Correction | Basis |
|---|---|---|
| 1 | The canonical percentile rule is **`lower = q(1 − ci_level) = q(0.05)`** and **`upper = q(ci_level) = q(0.95)`** at `ci_level = 0.95` (single-sided) — **not** `q(0.025)/q(0.975)`. This is existing canonical Claim Plane semantics; changing it requires a Human decision. | `alpha/claim_stats._bootstrap_ci`; `docs/implementation/EP1_Phase11_Implementation_Plan.md` §I4 ("单侧 95% CI") |
| 2 | **P5 = HUMAN DECISION REQUIRED** (not canonical reuse). Holm procedure closed ≠ p-value construction closed. | `A2-P1-P7-PIN-RESOLUTION-AUDIT.md` §16 |
| 3 | `n ≥ 10` is a **code default only**, recorded by governance as a **documentation gap** — not a "measurement validity floor", not a governance minimum. | `2026-09-16-certification-authority-consolidation.md` §12 item 16 |
| 4 | R1 / R2 are **DEFERRED**, not resolved, and must not be presented as settled. | §6, §7 above |

---

## 9. Sign-Off (Human)

```text
P4  = [x] P4-A   [ ] P4-B
P5  = [x] P5-A   [ ] P5-B
Q7  = [ ] Q7-A   [x] Q7-B   [ ] Q7-C
M1  = [x] M1-A   [ ] M1-B   [ ] M1-C
R1  = DEFERRED
R2  = DEFERRED

A2 Contract = NOT APPROVED   (approval is a separate, later step)
Implementation Ready = NO

Decided by: Human (A2 decision handoff)     Date (UTC): 2026-09-30
Contract materialized at: A2-DIRECTIONAL-CLAIM-CONTRACT.md
```

After sign-off, the contract can be materialized and approved, and only then can
implementation begin.

---

## 10. Status

```text
A2 HUMAN DECISION SHEET = SIGNED / RECORDED (2026-09-30)

P4 = P4-A       P5 = P5-A       Q7 = Q7-B       M1 = M1-A
R1 = DEFERRED   R2 = DEFERRED

A2 Contract              = MATERIALIZED, NOT APPROVED
Implementation Ready     = NO
Source changes           = ZERO
Test changes             = ZERO
Contract changes         = ZERO
Governance semantic chg  = ZERO
Frozen Zone              = ZERO-DIFF
```
