# HG-BM-07 — Research Binding Governance Decision (Bootstrap Measurement)

> **Type:** Governance decision record (Human Gate) — no runtime, no code, no threshold change
> **Date (UTC):** 2026-09-20
> **gate_id:** HG-BM-07
> **Change Ledger:** CHG-2026-09-035
> **Status:** **APPROVED** — Human approval recorded in this task's context
> **Baseline HEAD:** `87f9eb2ee4e1c7671d41ccee1e54e124075758c7`
> **Implementation:** NOT INCLUDED — this record authorizes ONLY the next design stage
> **Precedence:** Accepted ADR > `docs/architecture/constitution.md` >
> `docs/governance/2026-09-sigforge-development-constitution.md` >
> `docs/governance/2026-09-sigforge-development-roadmap.md` > this record

## 1. Purpose

Decide the Research Binding semantics that Bootstrap Measurement must obey before it
may ever produce an Economic Sample:

~~~text
C1             Measurement Dataset freeze semantics
C2             Research Unit ownership
C2-extension   Economic Edge Hypothesis ownership
~~~

This Gate creates no Research Unit, no Hypothesis, no Hypothesis Mapping, no
Measurement Dataset, no ResearchRun, no Measurement Authorization and no Economic
Sample. It records a **decision**, not an implementation.

## 2. Facts verified at this Gate (read-only)

| # | Fact | Evidence |
|---|---|---|
| F1 | A LOCKED Research Unit exists and its own lock hash is intact | `docs/research/rg-05/research_unit_lock.json`; `lock_sha256` recomputed per artifact-schema §5.1 (S3/S4/S5) = `0a3c18a60619…` = recorded value |
| F2 | RG-05 `identity_sha256` is **not reproducible** from the documented §5.5 rule | documented 5-field payload recomputes to `037458abd2d265b9…`; recorded value is `b09fba7ec7d755d6…`; ~450 documented-rule variants tried, none matched → recorded below as a historical provenance issue |
| F3 | `preregistration_fingerprint` is a canonical-payload hash, not a raw-bytes hash | raw sha256 of `preregistration_v2.json` = `c89429b75a4025ff…` ≠ recorded `81f0f9dda8823558…` |
| F4 | RG-05 is a historical research / Claim line and is closed | `dataset_refs[].evidence_role = ALPHA_EVIDENCE` (historical OHLCV + funding CSVs); results doc records `NO CERTIFIED CANDIDATE` and `RANGE POSITION = CLOSED / EXCLUDED` |
| F5 | `H-BBO-CD-BTCUSDT-H6` is not usable as a lock source | `admission.json`: `identity_state=BOUNDARY_ONLY`, `lock_state=NOT_LOCKED` |
| F6 | H06/H07 are IC Claim Plane hypotheses and are killed | `data/alpha_lifecycle.db` events 8–11 (`IC_BELOW_RANGE`); contracts use `falsifiable_ic_range` / `source_type=factor` |
| F7 | No registry / run substrate exists yet | `docs/registries` absent; `data/research_runs` absent; `data/bootstrap_measurement` absent |
| F8 | No code auto-binds Bootstrap to RG-05 | `rg -i "rg-05\|rg05"` across the six Bootstrap modules = 0 hits; `rg "research_unit_ref\|lock_sha256\|dataset_identity_fingerprint\|hypothesis_identity_fingerprint"` across those modules = 0 hits |
| F9 | Bootstrap can already express scope/universe/window/procedure and fill inclusion | `contracts/bootstrap_measurement.py` (`MeasurementAuthorization.scope`, `measurement_procedure_identity`); append-only `fill_binding` in `application/bootstrap_measurement_store.py` |
| F10 | Dataset identity is byte-level and fail-closed | `application/dataset_manifest.build_dataset_identity` / `verify_dataset_identity` (missing file or byte mismatch ⇒ BLOCK) |

## 3. C1 — Measurement Dataset freeze semantics

**DECISION: APPROVED — PRE-MEASUREMENT DATASET FREEZE (Option A), two-stage form.**

Approved semantics (normative):

~~~text
1. Before ANY real Measurement starts, the following must be frozen:
     measurement procedure identity
     lifecycle / fill inclusion contract
     lifecycle / fill exclusion contract
     economic measurement contract
     candidate universe / binding semantics
     any other rule that decides "what may become a Measurement Sample"

2. Measurement Authorization fixes the ACTUAL authorized scope:
     window_start, window_end, symbol_allowlist, maximum_notional, maximum_capital

3. The final Measurement Dataset Identity must commit to BOTH:
     the frozen measurement procedure / inclusion contract
     AND this measurement's approved scope / authorization parameters

4. Dataset Identity MUST be fixed BEFORE any real Measurement and before any real Fill.

5. Real Fill / Lifecycle / EconomicSample / DIRECTIONAL_TRADE_EDGE must never
   retroactively change the Dataset Identity.

6. Post-hoc selection using real outcomes is forbidden for:
     symbol, window, inclusion rule, lifecycle, fill, hypothesis, Research Unit.
~~~

Consequence: the previous "T2 vs T4 ordering" ambiguity is resolved in favour of a
**two-stage** model — procedure/inclusion contract frozen first, authorization
parameters bound afterwards, and the FINAL dataset identity materialized only after
authorization and strictly before the first real measurement.

## 4. C2 — Research Unit ownership

**DECISION: APPROVED — Bootstrap uses an INDEPENDENT Research Unit.**

~~~text
Bootstrap Measurement MUST NOT reuse RG-05-SEQDIR-SOL-BTC-ETH.
Forbidden: reopen / revive / modify RG-05; append Bootstrap evidence to it; bind a
Bootstrap EconomicSample to it; reach it through alias, fallback or synthetic mapping.

RG-05 remains: Historical Research / Claim Line · LOCKED · CLOSED · IMMUTABLE.

Bootstrap establishes its own "Bootstrap Economic Edge Research Unit" carrying its own
research_unit identity, lock, lock_sha256, identity/provenance, research scope,
hypothesis binding and measurement contract. It inherits nothing from RG-05: not the
research conclusion, not the Claim conclusion, not the CLOSED/revival state, not the
historical evidence semantics.
~~~

## 5. C2-extension — Economic Edge Hypothesis

**DECISION: APPROVED — Bootstrap uses an INDEPENDENT Economic Edge Hypothesis.**

~~~text
evidence semantics MUST be:
  REAL_EXCHANGE_FILL -> ROUND_TRIP -> NET ECONOMIC RETURN / BPS -> DIRECTIONAL_TRADE_EDGE

MUST NOT be expressed as: IC, IC-IR, factor IC, hit-rate-only.
MUST NOT reuse H06 / H07 or any IC hypothesis as the Bootstrap Economic Edge Hypothesis.

The binding between research_hypothesis_ref and production_hypothesis_id must be
auditable, verifiable and must NOT be decided ex post by real fill outcomes.
~~~

## 6. Temporal / Causality invariant (normative)

~~~text
T0  Research Unit LOCK
T1  Economic Edge Hypothesis identity fixed
T2  Measurement Procedure / Inclusion Contract frozen
T3  Measurement Authorization
T4  Final Measurement Dataset materialized + fingerprint frozen
T5  ResearchRun
T6  Measurement
T7  Real Exchange Fill
T8  EconomicSample
T9  DIRECTIONAL_TRADE_EDGE
~~~

Invariant: T4 MUST precede any real Measurement / Real Fill. No later real outcome may
retroactively change the Research Binding, Hypothesis Identity, Measurement Procedure,
Inclusion Contract or Dataset Identity.

## 7. RG-05 protection

The `identity_sha256` discrepancy (F2) is recorded as a **historical provenance issue**.
It is NOT repaired by this Gate; RG-05 is NOT modified, NOT reopened, and the
discrepancy does NOT affect this Gate's approval of an independent Bootstrap Research
Unit. Any future reuse of a legacy unit's LOCK identity must resolve its own
reproducibility question first.

## 8. Explicit non-decisions (still BLOCKED)

~~~text
HG-BM-08  Account Scope                     UNPROVEN, no authority path
HG-BM-09  Fee Unit                          DECLARED, no venue unit verification
HG-BM-10  Normal Exit Profile               auto_close_reduce defaults to true, no profile sets false
HG-BM-11  Arrival BBO runtime deployment    0 observations, continuous capture not deployed
HG-BM-12  Funding Truth                     reader exists, sign convention UNVERIFIED
BM-04     runtime authorization values      maximum_notional / maximum_capital / window / symbol allowlist
Qualification / Certification / Candidate / Strategy Registry / StrategyDecision /
Strategy TradeIntent / Real Measurement     NOT approved by this Gate
~~~

## 9. Implementation authorization

~~~text
HG-BM-07 does NOT authorize implementing any of the objects above.

Authorized next stage ONLY:
  Measurement Dataset Contract Design
    Bootstrap Research Unit
      -> Economic Edge Hypothesis
      -> Measurement Procedure
      -> Inclusion Contract
      -> Measurement Scope binding
      -> Measurement Dataset
      -> Dataset Identity

Still forbidden: create ResearchRun; create Measurement Authorization; start Binance;
start Collector; execute real Measurement; create EconomicSample; produce
DIRECTIONAL_TRADE_EDGE; create Candidate; enter Certification; modify Frozen Zone.
HG-BM-08 and later Gates must be handled independently.
~~~

## 10. Downstream dependencies

~~~text
Next stage consumes:  this record (C1 two-stage freeze, C2 independent unit,
                      C2-extension independent hypothesis, T0-T9 invariant)
Next stage produces:  a Measurement Dataset Contract design (no artifact creation)
Blocking later:       HG-BM-08/09/10/11/12 + BM-04 values + Qualification / Certification
~~~

## 11. Risks / ambiguities carried forward

| # | Risk | Status |
|---|---|---|
| R1 | RG-05 `identity_sha256` reproducibility | recorded as historical provenance issue; not fixed here; must be resolved before any legacy-unit reuse |
| R2 | Concrete form of the Measurement Dataset artifact (file set vs declaration artifact) | to be designed in the authorized next stage |
| R3 | Minimal legal structure/fields of the Bootstrap Research Unit and who LOCKs it | to be designed in the authorized next stage |
| R4 | Who selects the Economic Edge Hypothesis identity (Human vs research process) | must be explicit in the next stage design |
| R5 | Unified dataset-level commitment of the inclusion contract | today it is spread across authorization + append-only store; the next stage must define the single commitment object |

## 12. Human approval status

~~~text
HG-BM-07 = APPROVED
Scope approved: C1 (pre-measurement dataset freeze, two-stage), C2 (independent
Research Unit, RG-05 untouched), C2-extension (independent Economic Edge Hypothesis),
temporal/causality invariant, RG-05 protection, explicit non-decisions and the
"Measurement Dataset Contract Design only" implementation boundary.
~~~

## 13. Evidence references

* `docs/research/rg-05/research_unit_lock.json`, `preregistration_v2.json`, `2026-09-18-rg05-v2-sequential-research-results.md`
* `docs/research/H-BBO-CD-BTCUSDT-H6/admission.json`
* `docs/governance/2026-09-research-unit-artifact-schema-v1.md` (§5.1, §5.5)
* `docs/governance/2026-09-research-unit-admission-contract-v1.md` (R1–R5)
* `src/sigforge/contracts/bootstrap_measurement.py`
* `src/sigforge/application/bootstrap_measurement_store.py`
* `src/sigforge/application/dataset_manifest.py`
* Prior audit record: Bootstrap Measurement — Measurement Truth & Research Binding Closure Audit (2026-09-20)
