# Directional Claim / H03 — Human Decision Package

> **Type:** Read-only reconciliation + Human decision packaging. Not a governance
> decision, not an implementation plan, not a contract.
> **Baseline:** `master` @ `1c2b07bc8df15120452469f19beca3a50f01e157` (short
> `1c2b07b`), HEAD commit time 2026-09-30 00:36:55 +0800.
> **Written:** 2026-09-30. **Author:** Codex (read-only takeover session).
> **Zero-diff guarantee:** this task added exactly one file (this document). No
> source, test, governance, contract, config, or Frozen Zone file was modified.
> `docs/system-reconstruction/00-project-master/SIGFORGE-PROJECT-MASTER-CONTEXT.md`
> was **not** touched.

Purpose: turn the current SigForge mainline gate — "Human decision on Directional
Claim semantics + H03 canonical contract/identity/LOCK" — from a vague blocker
into a **set of explicitly selectable questions**. This document analyses,
compares, and lists options. It does **not** choose.

---

## 0. Final Report

```text
PROJECT TAKEOVER        = PASS
MASTER CONTEXT          = ALIGNED (navigation-only staleness outside the gate;
                          two minor label items — see §2.3)

MAINLINE ALIGNMENT      = PASS

CURRENT FRONTIER:
  Research Admission/ResearchRun binding is closed at HEAD (1c2b07b).
  Research Evidence → Claim → Qualification boundary is on HOLD.
  A committed (but governance-unauthorized) Event Qualification code path
  exists at HEAD and is NOT a promotion authority.
  The separate R8 measurement-only campaign ended NOT_QUALIFIED and its
  bounded authorization expired 2026-09-27T09:00:00Z.

PRIMARY BLOCKER:
  (1) No adopted Directional Claim semantics for Research OOS directional
      return (`RESEARCH_OOS_EDGE`); and
  (2) Unresolved canonical H03 contract / Research Unit identity / LOCK /
      lineage.
  (3) [secondary, blocking promotion only] EVQ's referenced Human policy
      decision does not exist in adopted governance.

NEXT AUTHORIZED ACTION:
  HUMAN DECISION

IMPLEMENTATION:
  NOT STARTED

SOURCE CODE DIFF:   ZERO
TEST CODE DIFF:     ZERO
GOVERNANCE DIFF:    ZERO
CONTRACTS DIFF:     ZERO
FROZEN ZONE:        ZERO-DIFF
```

---

## 1. Phase A — Project Takeover (read-only)

| Item | Verified value |
|---|---|
| `git rev-parse HEAD` | `1c2b07bc8df15120452469f19beca3a50f01e157` |
| Branch | `master` |
| Staged changes | none |
| Tracked WIP | 12 files modified, +407 / −24 (pre-existing, user-owned) |
| Untracked WIP | large (`docs/system-reconstruction/**`, new tests, new `src/sigforge/application/*.py`, several `docs/governance/2026-09-2x-*.md`, `docs/superpowers/analysis/`, `.codex/`, `.vscode/`) |
| Frozen Zone (`config/governance.yaml` → `frozen_paths`) | **ZERO-DIFF** (`git status --short -- <frozen paths>` empty; exit 0) |
| HEAD commit | `1c2b07b feat(research): close canonical research admission binding` |

Tracked modifications (user-owned; not classified, not touched):
`docs/governance/2026-09-19-dec-certauth-section-10-evidence-package-canonical-binding-spec.md`,
`docs/governance/CHANGE-LEDGER.md`, `src/sigforge/application/hg13_research_run_builder.py`,
`src/sigforge/application/production_strategy_decision.py`, `src/sigforge/cli/alpha.py`,
`src/sigforge/contracts/research_run.py`, `src/sigforge/layer7_evolution/alpha/{canonical,draft,hypothesis_registry,regime_label,spec}.py`,
`src/sigforge/layer7_evolution/research/evaluator.py`.

No `reset / clean / stash / checkout / rebase / commit / push` was run. No WIP was
deleted, overwritten, reordered, or re-attributed.

---

## 2. Master Context Integrity

### 2.1 Recorded navigation

| Master Context field | Recorded value | Verified against HEAD |
|---|---|---|
| Last verified HEAD / branch | `1c2b07b` / `master` | **match** |
| Current Phase | Research Admission closed; Research Evidence/Claim/Qualification on HOLD; R8 campaign ended `NOT_QUALIFIED` | **match** |
| Current Proven Boundary | scoped Research Admission/Run binding + IC Claim/Qualification contracts; R8 measurement result | **match** |
| Current Unproven Boundary | canonical evidence producer in master; Directional Claim route; valid H03 RU Admission/LOCK; real production order/fill; canonical Evaluation loop | **match** |
| Current Authorized Frontier | Human decision + bounded read-only audit | **match** |
| Current Primary Blocker | Directional Claim semantics + H03 canonical contract/identity/LOCK | **match** |
| Next Authorized Action | `HUMAN DECISION` | **match** |
| Forbidden Next Actions | no Directional Claim/EVQ/H03 promotion; no R8 resumption; no inferred production authority; no Frozen Zone change | **match** |
| Frozen Zone | six paths, baseline zero-diff | **match** |

### 2.2 Source-of-truth reconciliation

```text
Human Governance / Adopted Decisions
        ↓
Constitution / ADR / Canonical Contracts
        ↓
Committed Repository HEAD (1c2b07b)
        ↓
MASTER CONTEXT
        ↓
Current Task / Vertical Slice
```

Master Context does not contradict adopted governance, ADRs, canonical
contracts, or HEAD architecture on any item that affects the current frontier.
It is consistent with the committed `CHANGE-LEDGER` reachable set
(`CHG-2026-09-001 … CHG-2026-09-065`, latest committed row 2026-09-27 D-1).

### 2.3 Navigation-only observations (non-blocking; no edit made)

1. `docs/system-knowledge/README.md` header still cites `VERIFIED_AT_HEAD = 6068a87`,
   which predates HEAD `1c2b07b`. This is ordinary **STALE NAVIGATION**; the
   Master Context already scopes it. No semantic boundary is affected.
2. Master Context §9 rows for `HG-D-1`, `STOP-7`, `HG-C1-1` are correctly labelled
   `WORKTREE-ONLY / DRAFT` (their decision texts and `CHANGE-LEDGER` rows are
   uncommitted). However the `HG-MOM-1-IC-FALSIFIABILITY` row is labelled
   `ADOPTED` while its decision artifact
   (`docs/governance/2026-09-27-mom-1-ic-falsifiability-design-decision.md`), its
   JSON, its ledger row `CHG-2026-09-064`, and its code changes are **worktree-only**.
   This is a label/evidence-level inconsistency rather than a new semantic conflict
   (MOM-1 does not gate the current frontier). Recommend a future Master Context
   navigation update to re-label MOM-1 as `WORKTREE-ONLY / DRAFT` or record the
   adopted-commit SHA if one exists. `HG-L2-13` (`CHG-2026-09-063`) is likewise
   worktree-only and absent from §9.

```text
MASTER CONTEXT = ALIGNED
MASTER CONTEXT UPDATE REQUIRED (navigation/label only) = YES (see §2.3)
```

---

## 3. Mainline Alignment Check

Canonical mainline:

```text
Research → Evidence → Claim → Qualification → Candidate → EvidencePackage
→ Certification → Production Strategy Authority → StrategyDecision
→ Production Execution Authorization (D7) → TradeIntent → Policy/Risk/HITL
→ C06/C07/C08 → OMS → Binance → ExecutionTruth → EconomicSample
→ Evaluation/Evolution → future ResearchIntent
```

Answers:

| Question | Answer at `1c2b07b` |
|---|---|
| How far does HEAD actually prove? | Through Research data admission + ResearchRun binding (`1c2b07b`), the measured IC Claim route (`load_claim_evidence` / `evaluate_claim`), claim-bearing Qualification (`build_qualification_result` + verifier/store), a separate measurement-only Qualification plane, and the Production *contracts/seams* exercised only offline/fixture. |
| What is genuinely unproven? | A canonical Research Evidence producer/store in this master baseline; a Directional Return Claim route; a valid H03 RU Admission/LOCK; a positive H03 promotion through Candidate → Certification → Authority; a real production OMS/venue order and production EconomicSample; and the canonical post-execution Evaluation → ResearchIntent feedback edge. |
| Where on the mainline should this task sit? | `Research Evidence → Claim → Qualification` (the HOLD node). |
| Why can development not continue downstream? | `Next Authorized Action = HUMAN DECISION`. The next real objects (a Directional Claim type, H03 RU/LOCK, EVQ authority) are Human-owned semantics that Codex must not invent. |

```text
Current Frontier == Next Authorized Action ?  YES (both = HUMAN DECISION)
IMPLEMENT = FORBIDDEN
ALIGNED   = YES
```

---

## 4. Primary Blocker — Independently Re-verified

### 4.A Directional Claim

**Question:** does a canonical, governed path exist for
`Research OOS Evidence → Directional Claim → Claim Verdict → Qualification`?

**Answer: NO.**

| Symbol / artifact | Current fact | Source |
|---|---|---|
| `RESEARCH_OOS_EDGE` | Declared research evidence type of a measured directional-return envelope (`AlphaEvidence` + `EvidenceIdentityV1`) carrying `window_returns`, horizon, `sample_n`, trace fingerprint. | `canonical_research_measurement.py:44`; `research_foundation_run.py:84` |
| `ClaimMeasurement` | **Does not exist as a contract or class in HEAD.** The token appears only as a provenance-stage label in the VS-02C report. Do not invent it. | `12-vs02c/VS-02C-claim-plane-qualification.md:67` (only occurrence) |
| `ClaimSubmission` | Frozen dataclass: `hypothesis_id`, `claim_type ∈ {per_regime, all, cross_regime, falsified}`, `data_cutoff`, `window_end`, `universe_version`, `fingerprint`, `panel_db`, label fields, `cycle_db`, `window_days=210`, `seed`. | `layer7_evolution/alpha/claim_evidence.py:36-60` |
| `load_claim_evidence` | Reads measured `kind='alpha_validation'` rows; requires resolvable trace IDs, universe contract + fingerprint match, panel ≥ 10 symbols / ≥ 210 timestamps (4h), `factor_id` present, regime label provenance. | `claim_evidence.py:89-222` |
| `EvaluationLedger` / `ValidationEvidence` | Ledger kind `alpha_validation`; `ValidationEvidence.ic_series` is the claim input. | `layer7_evolution/alpha/memory.py:41-45` |
| `evaluate_claim` | Pure READ-ONLY `ClaimSubmission + EvaluationLedger → ClaimVerdict`; resolves real cycle boundaries, partitions, checks cross-cycle window independence, computes IC window statistics. | `layer7_evolution/alpha/claim_verdict.py:92-328` |
| `ClaimVerdict` | Dataclass with `status ∈ {CLAIMED, NOT_CLAIMED, INSUFFICIENT, FALSIFIED}`, cycles, windows, `provenance_fingerprint`, submission. | `claim_verdict.py:61-89` |

**Semantic comparison (does the existing canonical Claim cover directional return?):**

| Existing canonical Claim input | `RESEARCH_OOS_EDGE` |
|---|---|
| Statistic: cross-sectional / signal **IC** (`ic_series`) | Statistic: direction-adjusted **forward return** mean & CI |
| `n` = `len(ic_series)` (D-1: factor IC point = panel timestamp; signal IC point = daily bucket) | `n` = number of included `window_returns` (event/observation count; overlap not removed) |
| Proof: measured `ValidationEvidence` + universe/panel/factor + real cycle boundaries | Proof: run-owned measurement + `EvidenceIdentityV1`; no IC panel/cycle provenance |
| Threshold: ≥ 200 IC observations per OOS cycle × ≥ 3 cycles | No adopted threshold |
| Direction: `normalize_ics` per expected direction | Long/Short directional return legs |

The current Claim loader does **not** consume `window_returns`. Renaming
`window_returns → ic_series` is an explicitly forbidden transformation, as are an
invented `factor_id`, fake panel/universe, or padded timestamps. A theoretical
compatibility exists **only** if a Human approves a new/changed claim-input
contract — not under the current IC contract.

```text
NO CURRENT CANONICAL DIRECTIONAL CLAIM
```

### 4.B H03

See the full audit table in §7. Summary of the raw relationship at HEAD:

```text
H03 requirement  : req-h03-direct-v1  (config/research/requirements.jsonl:1, TRACKED)
                   → research_unit_ref = "H03-direct-no-unit"
                   scope = data admission only (provider ccxt_ohlcv, replay,
                   provenance, ordering, seal, byte identity, no gaps)
H03 registry     : HEAD hypothesis_registry.py → name "Trend Following MA Crossover",
                   source "ma_crossover", expected_direction "long",
                   effective_regime "trending", falsifiable_ic_range (-0.015, 0.015)
H03 RU Admission : ABSENT (no tracked artifact)
H03 LOCK         : ABSENT (local data/foundation_runs/h03*/no_unit_lock.json explicitly
                   states no Research Unit LOCK exists and the carried hash must NOT be
                   read as a LOCK)
H03 ResearchRun  : local h03-v1 and h03-v1b manifests REUSE the same run ID
                   204d74ee… while changing measurement/regime semantics (ignored/untracked)
ReplayManifest   : bound through the admitted run for data admission only
lineage          : CONFLICTED (v1 vs v1b, no adopted version/freeze)
```

```text
H03 = HOLD / CONFLICTED
```

No new H03 identity, Research Unit, LOCK, or amendment was created by this task.

---

## 5. Claim Plane — Read-Only Facts

### 5.1 Contract inventory

| Item | What it is | Owner / location |
|---|---|---|
| `ClaimSubmission` | Frozen claim request: hypothesis, claim type, cutoff/window, universe + fingerprint, panel DB, label provenance, cycle DB, window length, seed. | `claim_evidence.py:36-60` |
| `ClaimVerdict` | Immutable audit verdict of one hypothesis-level claim: status, reason, detail, evidence count, cycles, windows, provenance fingerprint, submission. | `claim_verdict.py:61-89` |
| `EvaluationLedger` (`alpha_validation` rows) | Append-only measured validation evidence store fed by `load_claim_evidence`. | `ledger.py` / `memory.py:41-45` |
| `evaluate_claim` | READ-ONLY decision function producing the `ClaimVerdict`; never writes the ledger. | `claim_verdict.py:92` |
| `claim_plane_adapter` | VS-02C run-scoped orchestration: builds a run-owned ledger/panel and calls `evaluate_claim` unchanged. | `application/claim_plane_adapter.py` |
| `ClaimMeasurement` | **Not a HEAD symbol** (see §4.A). | — |

### 5.2 The only canonical Claim today

The single adopted, implemented Claim is the **IC Claim** (factor IC / signal IC),
with the adopted B2/B3 relationship and the D-1 point semantics
(`KNOWN-AMBIGUITIES.md` → *Canonical IC Point Semantics*; `CHANGE-LEDGER`
`CHG-2026-09-004`, `CHG-2026-09-065`). Its thresholds are ≥ 200 valid IC
observations per qualifying OOS cycle and ≥ 3 cycles.

`RESEARCH_OOS_EDGE` (directional return) is **not the same semantic object** as IC;
it is not `DIRECTIONAL_TRADE_EDGE` either (that is a Certification-stage economic
evidence type). It is a measured research edge, not a claim, not realized economic
truth.

### 5.3 Conclusion

```text
IC Claim         = CANONICAL / ADOPTED / GOVERNED
Directional Claim = NOT CANONICAL / NOT ADOPTED / NOT GOVERNED
```

---

## 6. EVQ Status (code exists ≠ governance adopted)

**CODE EXISTS — as committed HEAD FACT.** Commits `0d1e13c`, `660f12e`, `599bb34`,
`513d738`, `da74a1f` (2026-09-29) added `event_qualification_policy.py`,
`event_qualification_statistics.py`, `event_qualification_verdict.py`,
`event_qualification_producer.py` and tests. These files are tracked at
`1c2b07b`.

**GOVERNANCE ADOPTED — NO.**

| Required governance evidence | Status |
|---|---|
| `governance decision reference` | Code declares `HUMAN_DECISION_REF = "event-qualification-human-policy-decision-2026-09-29"` (`event_qualification_policy.py:27`). |
| Does that decision artifact exist? | **NO.** `rg "event-qualification-human-policy-decision"` returns only the code constant and two local analysis docs. No file under `docs/governance/`; no matching artifact anywhere. |
| `decision artifact` | absent |
| `CHANGE-LEDGER` entry | **absent** (no `CHG-*` row mentions event qualification; grep of ledger found none) |
| `ADR` | absent |
| `Master Context` | records EVQ authority as `CONFLICTED / UNKNOWN` |
| Local design draft | `docs/superpowers/analysis/2026-09-29-generic-event-qualification-contract-v0.md` is **WORKTREE-ONLY / DRAFT / NOT APPROVED** and states verbatim: *"Human policy values (HD-01..HD-08) all UNSET."* |

```text
CODE REFERENCE ≠ HUMAN APPROVAL
EVQ = PROTOTYPE (HEAD FACT code) / UNRESOLVED (governance) / CONFLICTED (authority)
EVQ MUST NOT BE PROMOTED
```

Additional EVQ findings relevant to any future decision (not defects to fix in
this task):

- `produce_event_qualification` builds a `QualificationResult` directly with
  `claim_status="NOT_APPLICABLE"` and an **empty** `claim_verdict_fingerprint`
  (`event_qualification_producer.py:264-286`).
- Its inputs are caller-provided identity strings + raw Long/Short return arrays;
  it does not resolve a canonical `ResearchEvidence` / `ResearchRun` /
  `DatasetIdentity` / LOCK.
- Its criterion mapping is not equivalence to the named properties:
  `oos ← Long verdict`, `replication ← Short verdict`, `robustness ← a diagnostic
  was recorded`, `multiplicity ← both directions ran`. These are not independent
  OOS/replication, blocking robustness, or a multiplicity correction.
- It bypasses the normal producer's Claim-state restriction while the generic
  verifier tolerates `NOT_APPLICABLE` (see §8).

---

## 7. H03 Canonical Contract Audit

| 项目 | 当前事实 | 来源 | 状态 |
|---|---|---|---|
| H03 requirement | `req-h03-direct-v1`; data-admission only (ccxt_ohlcv, replay, provenance, ordering, seal, byte identity, no gaps); `research_unit_ref = H03-direct-no-unit` | `config/research/requirements.jsonl:1` (tracked) | `HEAD FACT` |
| H03 identity | No Research Unit identity exists; only the literal `H03-direct-no-unit` | `canonical_research_entry.py:64`; `research_foundation_run.py:80` | `HUMAN-DECISION-REQUIRED` |
| H03 semantics (registry) | HEAD blob: `Trend Following MA Crossover`, `ma_crossover`, `long`, `trending`, IC range (−0.015, 0.015) | `HEAD:layer7_evolution/alpha/hypothesis_registry.py` | `HEAD FACT` |
| Research Unit | None admitted for H03 | tracked sources (no H03 RU artifact) | `HUMAN-DECISION-REQUIRED` |
| RU Admission | None tracked | `git ls-files` (H03 filter) → only tests | `HUMAN-DECISION-REQUIRED` |
| LOCK | None; local `no_unit_lock.json` states no LOCK exists and the carried hash must not be read as one | `data/foundation_runs/h03-v1{,b}/no_unit_lock.json` | `IGNORED-LOCAL` (declares absence) |
| ResearchRun binding | local `h03-v1` and `h03-v1b` manifests reuse run ID `204d74ee…` with changed measurement/regime semantics; `sequence.samples=[]` | `data/foundation_runs/h03*/run_manifest.json` | `IGNORED-LOCAL` / `CONFLICTED` |
| ReplayManifest binding | bound through the admitted run for data admission only | `13-research-admission/RESEARCH-RUN-BINDING-CONTRACT.md` | `HEAD FACT` (data admission scope) |
| lineage | v1 vs v1b unreconciled; worktree freeze draft untracked without matching ledger provenance | `docs/governance/2026-09-29-h03-v1-contract-freeze.md` (untracked) | `CONFLICTED` |

### 7.1 `req-h03-direct-v1` / `H03-direct-no-unit` vs HEAD / WIP / ignored

| Layer | State |
|---|---|
| HEAD | `req-h03-direct-v1` tracked and reachable; no H03 RU/LOCK artifact |
| WIP (tracked-dirty) | `hypothesis_registry.py` dirty only from the unrelated MOM-1 `both`-direction vocabulary change; H03 entry itself unchanged |
| WIP (untracked) | `docs/governance/2026-09-29-h03-v1-contract-freeze.md`, H03 tests, reconstruction reports — **not adopted** |
| Ignored-local (`data/`) | `h03-v1`, `h03-v1b` run manifests + `no_unit_lock.json` — **not adopted facts** |

No ignored/local manifest may be presented as an adopted fact or a LOCK.

---

## 8. Qualification Boundary

**Existing IC Claim → Qualification: SUPPORTED.**
`build_qualification_result` accepts `claim_status ∈ {CLAIMED, NOT_CLAIMED,
INSUFFICIENT, FALSIFIED}` and yields `QUALIFIED` only when `CLAIMED ∧ all four
criteria PASS ∧ unit locked` (`qualification_result_producer.py:88-99`).

**A future Directional Claim → Qualification: NOT SUPPORTED today.**

| Requirement | Status |
|---|---|
| 现有支持 | Existing IC route only (`ClaimVerdict` + fingerprint → `QualificationResult`) |
| 需要 adapter | A typed Claim → Qualification adapter, using existing plane machinery only |
| 需要 contract change | `QualificationResult` has **no Claim-type/plane discriminator** — only a status + one fingerprint. A typed modality field or an explicit immutable Claim reference is required. |
| 需要 Human decision | Claim type admission, proposition/statistic, and the Qualification mapping — all Human-owned |

**Contract drift that must be resolved before any promotion:** the
`QualificationResult` docstring says `QUALIFIED` requires Claim `CLAIMED`, the
normal producer enforces that set, but the generic verifier accepts
`claim_status in ("CLAIMED", "NOT_APPLICABLE")` for `QUALIFIED`
(`qualification_result_verifier.py:59-69`). EVQ relies on this tolerance
(`claim_status="NOT_APPLICABLE"`). The adopted measurement-only decision defines
`NOT_APPLICABLE` only as a per-criterion applicability state inside the separate
`MeasurementQualificationResult` contract — there is **no adopted interpretation**
of `QualificationResult.claim_status="NOT_APPLICABLE"` on a claim-bearing unit.
Treat that as `UNKNOWN / CONTRACT DRIFT`.

```text
If a new Qualification semantic is required → STOP (Human-owned).
```

---

## 9. R8 Status (read-only)

| Item | Verified value | Source |
|---|---|---|
| Authorization | `HG-MQ-MEASUREMENT-2026-09-26-R8` | `docs/audits/2026-09-26-r8-attempt8-execution-report.md:35` |
| Scope | account `FUT-ACCT-SCOPE-1`, `attempt_cap = 55`, `valid_sample_target = 49` | same |
| Window | `2026-09-26T09:00:00Z → 2026-09-27T09:00:00Z` | same :39 |
| Result | `NOT_QUALIFIED` — **9 / 50** samples, aggregate **−10.645309 bps** | same :252 |
| Report decisions | `D1 = B`, `D14 = FAIL_CLOSED`, `D15 = APPROVE` (attempt #8 only) | same :5 |
| `REAL_TRADING_ELIGIBLE` | `FALSE` (unchanged) | same :213 |

As of the current date (2026-09-30) the window is closed. **No new authorization
exists in HEAD governance after 2026-09-27.** No measurement decision or
authorization dated 2026-09-28/29/30 was found. The untracked
`docs/research/BM-EDGE-FUTURES-ROUNDTRIP-1/declarations/hg1-solusdt-roundtrip-7.json`
is a declaration artifact, not a new authorization.

```text
R8 still authorized?           NO (window ended 2026-09-27T09:00:00Z)
Further measurement allowed?   NO
New authorization present?     NO
NO NEW MEASUREMENT
```

This task performed no measurement and placed no order.

---

## 10. Human Decision Package

### DECISION GROUP A — Directional Claim

#### A1. May Research OOS directional return enter the canonical Claim Plane?

This is a **scope/authority** decision. It is not a default; the current default
(absent a decision) is Option A.

| Option | Meaning | Consequences / what must then hold |
|---|---|---|
| **A — keep the current IC-only Claim Plane** | `RESEARCH_OOS_EDGE` stays Research measurement evidence. A claim-bearing Qualification continues to reference the authoritative IC Claim Plane. | Smallest footprint; consistent with adopted B2/B3 and the roadmap. H03-style single-symbol directional evidence **cannot** become an alpha Qualification by this route; it stays research/measurement evidence or is held. No new contract needed. |
| **B — add a formal Directional Claim type** | One Human-authorized directional proposition routed to Qualification separately from IC. | Narrow scope for the immediate non-IC need. Cost: risks a second parallel Claim/Qualification lifecycle with duplicated identity/status/downstream rules unless it reuses shared plane machinery; needs an explicit type-aware Qualification/Certification boundary. |
| **C — minimal typed Claim Plane (IC + Directional Return)** | One shared submission/verdict lifecycle and provenance envelope, with exactly two type-owned statistical contracts (IC and Directional Return). No speculative types. | Best fit for one `Research → Qualification → Candidate` chain across factor and directional strategies; preserves type-specific statistics while avoiding per-strategy pipelines. Requires an explicit Human decision extending B2's scope plus a careful type-aware Qualification/Certification boundary. No such approval exists at HEAD. |
| **C′ — other** | Any other Human-specified arrangement. | Must state the proposition, statistics, and compatibility boundaries in the same terms as A2. |

Option A is the **only currently authorized** route. The analysis document's
architectural preference is Option C **if** directional claims are wanted — but
that is a recommendation, not an approval.

#### A2. If a Directional Claim is allowed, Human must freeze each item below

For each row: current contract, current code, current ambiguity, decision required.

| # | Item | Current contract | Current code | Current ambiguity | Decision required |
|---|---|---|---|---|---|
| A2.1 | Claim proposition | none | EVQ implicitly uses "net mean > 0 AND CI lower bound > 0" | gross mean vs cost-adjusted mean vs CI lower bound | Choose the proposition that must hold for a directional claim to be valid |
| A2.2 | Statistic | IC-based (`ic_series`, IC mean/IR/hit-rate/stability, bootstrap CI) | EVQ: directional net-edge mean + circular block bootstrap CI | normal-approx vs bootstrap; which estimator | Freeze the statistic and interval method |
| A2.3 | Sample unit | IC point (D-1) | `len(gross_returns_bps)` = observation/event count | event vs trade vs non-overlapping outcome vs independent sample | Admissible sample unit |
| A2.4 | Sample size | ≥ 200 IC/cycle × ≥ 3 cycles | EVQ `min_n_per_direction = 50` (code constant, not adopted) | which minimum, per what unit | Freeze `n` minimum and its semantics |
| A2.5 | Dependence / overlap | IC cycle independence checks | forward horizons can overlap; no overlap removal | dependents vs effective `n` | Overlap treatment and inferential method |
| A2.6 | OOS boundary | real cycle boundaries from `CycleLedger`/lifecycle | EVQ takes raw arrays without OOS boundaries | one held-out window vs multiple disjoint cycles vs walk-forward/rolling | OOS/cycle contract, or an explicitly distinct type-owned boundary |
| A2.7 | Direction handling | IC direction normalization | EVQ aggregates Long **AND** Short; local draft calls directions independent | separate claims vs AND vs OR vs separate units | How Long/Short combine and what a one-direction failure claims |
| A2.8 | Cost treatment | research `17.0 bps` conservative model; Certification `22 bps` gate; realized `EconomicSample` | EVQ `conservative_tca` (modeled) | which cost owner/basis enters the claim | Cost basis and its owner; keep planes distinct |
| A2.9 | Robustness | criterion artifact existence/integrity | EVQ records non-blocking split-half/regime diagnostics | what counts as blocking robustness | Named robustness tests + thresholds |
| A2.10 | Replication | criterion artifact | EVQ maps Short → replication | what is independent replication | Definition of independent replication |
| A2.11 | Multiplicity | `multiplicity_governance` requires correction beyond one test | EVQ's "both directions evaluated" flag is not a correction | test family enumeration + correction method | Required enumeration and correction method |
| A2.12 | Qualification mapping | `QualificationResult` = status + fingerprint, no type field | EVQ writes `NOT_APPLICABLE`, empty claim fingerprint | how a typed verdict enters one unit-level aggregate | Contract shape for type/plane provenance |

#### A3. Factual input (must not be tuned)

The measured directional result is a **factual input**, not a target:

```text
net_edge_bps = -3.933
ci_low_bps   = -14.895
n            = 497        (long leg, type RESEARCH_OOS_EDGE)
```

Source: real VS-02B run, recorded in
`docs/system-reconstruction/11-vs02b/03-real-data-run.md:7` and reused by
`12-vs02c/VS-02C-claim-plane-qualification.md:47`. The raw run root is not tracked
in HEAD.

Additional ignored-local directional measurement (`h03-v1b`): Long `n=42`,
net `9.001 bps`, CI `[−52.742, 70.745]`; Short `n=49`, net `18.389 bps`,
CI `[−50.133, 86.911]`; modeled `tca_bps = 17.0`. These are local artifacts, not
adopted facts.

Rules for these inputs:

```text
Do NOT adjust the input values, thresholds, windows, or cost to make a result pass.
Do NOT lower any Claim / Qualification / Certification threshold.
These numbers are evidence to be judged, not a bar to be cleared by redefinition.
```

### DECISION GROUP B — H03

#### B1. Which of these is H03?

| Option | Meaning | What it implies |
|---|---|---|
| **B1-a — continue revising the existing H03 requirement** | Keep the committed registry hypothesis + `req-h03-direct-v1`, and revise H03's contract in place. | No new Research Unit identity. Requires that the revised semantics are still the *same* hypothesis; any changed SMA/regime/return semantics must be declared as a governed amendment with a legitimate lineage (and the local freeze draft, being untracked, does not supply it). |
| **B1-b — create a new Research Unit / requirement** | Treat the changed directional semantics as a new unit with its own admission boundary. | Requires a full Tier-1 Admission → Tier-2 LOCK, a new requirement, and a fresh governed run. The old `H03-direct-no-unit` artifacts do not carry over. |
| **B1-c — keep H03 as-is but add the canonical LOCK** | Keep the committed H03 definition and only supply the missing canonical Research Unit Admission + LOCK. | Requires H03's hypothesis identity triple, timeframes, dataset refs/fingerprint and evaluation contract to be frozen at LOCK; the current `H03-direct-no-unit`/`no_unit_lock.json` is insufficient. |

All three options require a Human-approved Research Unit boundary because the
current artifacts have no valid unit identity/LOCK.

#### B2. What exists, what is missing, what the Human must decide

| Element | Exists? | Missing? | Must the Human decide? |
|---|---|---|---|
| H03 identity | No (only `H03-direct-no-unit`) | Research Unit identity triple | YES — which hypothesis identity is canonical |
| Research Unit identity | No | Tier-1 admission / Tier-2 LOCK | YES — new unit vs in-place amendment |
| ResearchRun binding | Local only (v1/v1b share one run ID — conflicted) | A governed run bound to a single frozen contract | YES — whether a new run is required |
| ReplayManifest binding | Data-admission binding exists | A run/unit-bound contract for a claim path | YES — which replay/admission semantics belong to the canonical run |
| LOCK | No (`no_unit_lock.json` states none) | Tier-2 LOCK identity | YES — confirm the approved amendment/LOCK path |
| lineage | Conflicted (v1 vs v1b) | A single authoritative lineage | YES — resolve the version conflict |

#### B3. `req-h03-direct-v1` / `H03-direct-no-unit` vs HEAD / WIP / ignored

- `req-h03-direct-v1` is **HEAD FACT** (tracked, data-admission scope only). It is
  not a strategy/Claim freeze and not a Research Unit LOCK.
- `H03-direct-no-unit` is a literal marker in tracked code; there is no tracked
  H03 Research Unit Admission/LOCK artifact.
- The worktree-only `2026-09-29-h03-v1-contract-freeze.md` is **not adopted**.
- The ignored `data/foundation_runs/h03-v1` and `h03-v1b` manifests are **runtime
  artifacts**, not adopted facts; they must not be promoted, and their shared run
  ID must not be reused across changed semantics.
- The carried document hash in `no_unit_lock.json` must **not** be reinterpreted as
  a LOCK.

---

## 11. Recommended Human Decision Sequence

This is a **decision order**, not a decision. An absent decision at any step is a
hold, not a default PASS.

1. **A1 — Directional Claim scope.** Decide whether Research OOS directional
   return may enter the canonical Claim Plane at all
   (A: IC-only / B: separate type / C: minimal typed Claim Plane / C′: other).
   If the answer is A, stop here: H03 directional evidence stays Research
   evidence and no Claim/Qualification work follows.
2. **A2 — Directional Claim contract (only if A1 ≠ A).** Freeze, in one place,
   the proposition, statistic/interval, sample unit, `n` minimum, dependence/overlap
   treatment, OOS/cycle boundary, direction aggregation, cost owner/basis,
   robustness, replication, multiplicity, and the Qualification mapping.
   EVQ's code constants are not a substitute for this record.
3. **B — H03 canonical contract / identity / LOCK.**
   Choose B1-a vs B1-b vs B1-c; name the canonical H03 version; state whether a
   new Research Unit + LOCK (and a new governed run) is required; resolve the
   v1/v1b lineage conflict.
4. **EVQ — disposition.** Decide whether EVQ is a prototype (keep as research
   code, do not promote) or intended to be canonical; if the latter, the dangling
   `event-qualification-human-policy-decision-2026-09-29` reference must be replaced
   by a real adopted decision artifact and Change Ledger row, and the
   `NOT_APPLICABLE` / criterion-mapping issues in §6 and §8 must be resolved by
   contract, not by code comments.
5. **R8 — measurement continuation disposition.** Decide whether to stop the
   measurement-only campaign or to issue a **new** authorization; the prior window
   ended 2026-09-27 and D15 was not standing permission. Resolve D14/P5 continuity
   and the D16 final live predicate before any further real measurement.
6. **Only after steps 1–5 are recorded:** proceed to
   `CONTRACT → IMPLEMENT → VERIFY → COMMIT` for the smallest slice the decisions
   explicitly authorize. Until then, the authorized action remains read-only
   audit or Human decision.

---

## 12. Explicit Non-Actions and Boundaries

This task did **not**:

- choose the Directional Claim semantics, H03 canonical definition, H03 identity,
  Research Unit, or LOCK;
- create any identity, LOCK, Human Gate, contract, threshold, or governance decision;
- change any Claim / Qualification / Certification threshold or rule;
- implement Directional Claim, H03, or EVQ work;
- run any R8 measurement or place any order;
- enter VS-01D, VS-02C implementation, or any downstream slice;
- modify source, tests, governance, contracts, config, or Frozen Zone;
- edit the Master Context.

Recommended follow-up (Human-owned, not performed here): a Master Context
navigation update to correct the two label items in §2.3. That is a navigation
change only and must not be used to resolve any semantic conflict.

---

## 13. Source Index (all verified at `1c2b07b`)

| Topic | Source |
|---|---|
| Master context / navigation | `docs/system-reconstruction/00-project-master/SIGFORGE-PROJECT-MASTER-CONTEXT.md` |
| IC Claim plane | `src/sigforge/layer7_evolution/alpha/{claim_evidence,claim_verdict,memory}.py`; `application/claim_plane_adapter.py` |
| Claim evidence type | `src/sigforge/application/canonical_research_measurement.py`; `research_foundation_run.py` |
| EVQ code | `src/sigforge/application/event_qualification_{policy,statistics,verdict,producer}.py` |
| EVQ design draft (unapproved) | `docs/superpowers/analysis/2026-09-29-generic-event-qualification-contract-v0.md` |
| Qualification | `src/sigforge/application/{qualification_result_producer,qualification_result_verifier}.py`; `contracts/qualification_result.py` |
| H03 requirement | `config/research/requirements.jsonl:1` |
| H03 registry (HEAD blob) | `src/sigforge/layer7_evolution/alpha/hypothesis_registry.py` |
| H03 ignored-local runs | `data/foundation_runs/h03-v1{,-b}/{run_manifest,no_unit_lock}.json` |
| R8 authorization / result | `docs/audits/2026-09-26-r8-attempt8-execution-report.md`; `docs/governance/2026-09-26-r8-canonical-measurement-decision.md` |
| Real directional measurement (factual input) | `docs/system-reconstruction/11-vs02b/03-real-data-run.md`; `12-vs02c/VS-02C-claim-plane-qualification.md` |
| Prior local analysis (worktree-only) | `docs/system-reconstruction/{16,17,18}-*/` |
| Adopted registers | `docs/governance/{CHANGE-LEDGER.md,KNOWN-AMBIGUITIES.md,FORBIDDEN-SHORTCUTS.md,2026-09-*}.md` |

---

```text
READ → RECONCILE → AUDIT → PACKAGE HUMAN DECISIONS → STOP
```
