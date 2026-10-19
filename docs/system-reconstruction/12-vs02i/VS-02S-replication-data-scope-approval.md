# VS-02S — Replication Data Scope Approval Gate

> **Type:** additive Human-decision materialization (approval record). It records a decision
> already taken by the Human Owner and deletes, relaxes or rewrites no existing rule. No source,
> test, contract, schema, fingerprint, identity, replay, threshold, config, data or Frozen Zone
> change; no replication artifact; no data acquisition; no verifier; no roadmap/Wave; no commit;
> no push. This document is the only file created.
> **Decision ID:** `DEC-VS02S-REPLICATION-DATA-SCOPE-2026-10-01`
> **Status:** `APPROVED — Human data-scope approval recorded`
> **Date (UTC):** 2026-10-01
> **Approved by:** `HUMAN_GOVERNANCE_DECISION` (the decision text names no person; none inferred)
> **Baseline:** `master` @ `f0c116e`, 2026-10-01. Frozen Zone ZERO-DIFF · `git diff --check` clean.
> **Inputs read (read-only):** `VS-02Q-replication-reality-audit.md` ·
> `VS-02R-replication-data-scope-decision-gate.md` · `DEC-VS02D-QUAL-CRITERIA-2026-10-01` ·
> `DEC-VS02I-CRITERION-WIRING-POLICY-2026-10-01`.
> **Position in the chain:** this closes the data-scope decision that only leaves two unresolved
> items (the concrete window and any acquisition/implementation authorization). It is the missing
> ingredient VS-02Q and VS-02R identified as the sole blocker to restoring `QUALIFIED` reachability.
> **Not a new Human Gate / authority / identity:** this document records a decision; it creates no
> Gate, no authority, no identity, no binding, no namespace, no status token and no vocabulary.
> **Precedence:** unchanged — Accepted ADR > `docs/architecture/constitution.md` >
> `docs/governance/2026-09-sigforge-development-constitution.md` >
> `docs/governance/2026-09-research-qualification-and-planes.md` >
> `DEC-VS02H-QUAL-SEMANTIC-BOUNDARY-2026-10-01` >
> `DEC-VS02I-CRITERION-WIRING-POLICY-2026-10-01` >
> `DEC-VS02D-QUAL-CRITERIA-2026-10-01` > this document > working/reconstruction documents.

---

## 1. Approved decision (recorded verbatim)

```text
Decision:      APPROVED

Scope:         Temporal replication
Symbol:        BTC/USDT
Market:        Spot
Interval:      1h
Composition:   Temporal only
Acceptance:    same sign
Minimum sample: >=10
Compatibility: spot <-> spot, same quote asset
Provider:      ccxt-binance-spot-public compatible

Window:        MUST be explicitly declared later
               MUST NOT overlap 2026-08-19T22:00Z -> 2026-09-30T13:00Z
```

| field | recorded value | meaning |
|---|---|---|
| Decision | `APPROVED` | the Human Owner approves this replication data scope |
| Scope | Temporal replication | the canonical `replication` criterion is the temporal definition (`R2-8 = Temporal only`) |
| Symbol | BTC/USDT | same symbol as the primary H03 run; no symbol change |
| Market | Spot | the replication window is a spot market window |
| Interval | 1h | same interval as the primary H03 run; no interval change |
| Composition | Temporal only | no cross-market component enters the criterion |
| Acceptance | same sign | primary edge > 0 AND replication edge > 0 (existing direction semantics) |
| Minimum sample | `>= 10` | per-window minimum; under-populated -> `NOT_RUN` (never `FAIL`, never vacuous `PASS`) |
| Compatibility | spot <-> spot AND same quote asset | the only admitted cross-source compatibility (`R2-6`) |
| Provider | `ccxt-binance-spot-public` compatible | provider identity binding is required and auditable (`R2-7`) |
| Window | declared later, non-overlapping | the concrete `[start, end)` is a separate, still-open item |

```text
primary window that MUST NOT be overlapped (VS-02R Stage 1)
  dataset_ref : binance-spot-btcusdt-1h-1787176800000-1790773200000
  window      : 2026-08-19T22:00:00Z -> 2026-09-30T13:00:00Z   (1,000 closed 1h bars)
  provider    : ccxt-binance-spot-public · spot · BTC/USDT · 1h
```

```text
the approved scope selects OPTION A of VS-02R (same symbol, same market, later non-overlapping
temporal window) and adopts its acceptance parameters verbatim from DEC-VS02D §R2. It does NOT
select the window, the acquisition authorization or the implementation authorization.
```

---

## 2. Consistency check against the read inputs

| adopted item | DEC-VS02D | DEC-VS02I | VS-02Q / VS-02R | consistent? |
|---|---|---|---|---|
| `Scope = Temporal replication` | `R2-1` Temporal Replication only · `R2-8` Temporal only | `B5` replication covered but blocked while R2 blocked | VS-02Q Stage 4 `Option A`; VS-02R `Option A` | **YES** |
| `Symbol = BTC/USDT` | `R2-1` same symbol | `B5/C3` artifact enters under the General rule once it exists | VS-02R Stage 2 `Option A` | **YES** |
| `Interval = 1h` | `R2-1` same interval | — | VS-02R Stage 2 `Option A` | **YES** |
| `Composition = Temporal only` | `R2-8` Temporal only | `B5` no cross-market artifact | VS-02Q Stage 4 `Option C` (boundary redefinition) not taken | **YES** |
| `Acceptance = same sign` | `R2-3` same sign | — | VS-02R "metrics/acceptance decided" | **YES** |
| `Minimum sample >= 10` | `R2-4` Temporal = 10 · `R2-5` n < 10 -> NOT_RUN | — | VS-02R "already decided" | **YES** |
| `Compatibility = spot<->spot + same quote` | `R2-6` | — | VS-02R "already decided" | **YES** |
| `Provider = ccxt-binance-spot-public compatible` | `R2-7` provider identity binding YES, same provider NO | — | VS-02R Stage 1 provider `ccxt-binance-spot-public` | **YES** |
| `Window declared later, non-overlapping` | `R2-1` non-overlapping pre-declared window; no window invented; NO DATA ACQUISITION in DEC-VS02D | `B5/C1` wiring not allowed while R2 blocked | VS-02R Stage 3 items 3/4/5 explicitly left open | **CONSISTENT — left open by design** |

```text
no conflict found: every adopted value maps to a rule that already exists, and the two items
VS-02S deliberately does not decide (the concrete window, the authorizations) are exactly the items
VS-02R Stage 3 recorded as still needing a Human decision.
```

---

## 3. Explicit statements required by this gate

```text
legacy replication artifact .......... NOT PROMOTED
no cross-market replication .......... CONFIRMED
no qualification boundary change ..... CONFIRMED
no contract change ................... CONFIRMED
no implementation authorization ...... NOT GRANTED
```

```text
details

legacy replication artifact NOT promoted
  * the run-defined artifacts (data/foundation_runs/vs02b-h03/criterion/replication.json,
    data/foundation_runs/e2e-real-1/criterion/replication.json, method cycle-agreement-v1) and the
    research-only h-xsec precedent remain HISTORICAL EVIDENCE ONLY (VS-02I B6/L2; VS-02Q Stage 1).
  * no legacy artifact is renamed, re-hashed, re-bound or supplied as a canonical replication
    criterion artifact. No historical artifact, fingerprint or result identity is rewritten (L5).

no cross-market replication
  * R2-8 = Temporal only. No ETH or other symbol/market replication artifact may be created and no
    cross-market acquisition may be performed (DEC-VS02D §3). Market portability is not claimed.
  * a cross-market design would require a new governance decision changing R2-8, which this
    document does not make.

no qualification boundary change
  * the four-criterion contract, the `replication` criterion slot, the consumer mapping and the
    `QUALIFIED` precondition (all four PASS) are untouched.
  * this document does not remove, re-weight, add or replace any criterion and does not introduce a
    "not applicable" state (that would be VS-02Q Option C, not taken here).

no contract change
  * QualificationResult schema · CriterionArtifactRef · CRITERION_STATUSES · fingerprint semantics ·
    DatasetIdentity / ReplayManifest / ResearchRun / EvidenceIdentityV1 · replay authority ·
    thresholds (22 bps · 17 bps · n >= 50 · net > 0) are all UNCHANGED.
  * a replication dataset is a new INSTANCE of the existing identity types (new dataset_ref/window
    -> new DatasetIdentity fingerprint, new ReplayManifest, new ResearchRun, new
    EvidenceIdentityV1): no new namespace and no new identity type (VS-02R Stage 1).

no implementation authorization
  * this document authorizes no producer, no verifier, no verification record, no consumer branch,
    no criterion artifact assembly, no criterion wiring and no acquisition.
  * writing a replication producer/verifier/consumer branch still requires a separate, explicit
    implementation authorization (DEC-VS02D §7; DEC-VS02L authorizes only the M1-M3 slice, not
    replication).
```

---

## 4. Companion non-changes

```text
Frozen Zone (layer5_execution · core/config/binance_env.py · core/secrets ·
application/live_preflight.py · config/small_live · config/soak_demo) ......... ZERO-DIFF
H03 statistical contract v1 (immutable) / v2 (locked) ......................... UNCHANGED
H03 EVENT semantics · horizon 9 · MBB L=3 R=5000 ............................... UNCHANGED
Claim / Certification / Candidate / Production Strategy Authority ............. UNCHANGED
ExecutionTruth · EconomicSample · REAL_TRADING_ELIGIBLE ........................ UNCHANGED
multiplicity status vocabulary ................................................. UNCHANGED
governance documents (VS-02Q · VS-02R · DEC-VS02D · DEC-VS02I · ADR-0517) ....... UNCHANGED
```

```text
Artifacts: no replication artifact, no criterion artifact, no dataset, no research run, no
evidence, no claim, no qualification result, no candidate, no certification decision and no order
was produced. No data was downloaded.
```

---

## 5. What remains open (not decided here)

```text
O1  the concrete window — an explicit [start, end) that does NOT overlap
    2026-08-19T22:00Z -> 2026-09-30T13:00Z. No local dataset qualifies today; a later window
    requires a new acquisition. MUST be declared before any replication measurement.
O2  acquisition authorization — who may acquire the replication dataset, under which bounded
    authorization. DEC-VS02D R2-1 recorded NO DATA ACQUISITION; a separate authorization is needed.
O3  provider-family confirmation — `provider = ccxt-binance-spot-public compatible` is approved as
    the replication provider scope; `req-h03-direct-v2` declares `required_provider = ccxt_ohlcv`
    (R2-7 keeps provider identity binding = YES, same provider = NO). If the replication
    acquisition is to be bound to that requirement, the binding must be declared; if a different
    requirement is intended, it must be declared explicitly.
O4  implementation authorization — the replication producer/verifier/consumer slice itself
    (separate from this data-scope approval).
O5  DEC-VS02I / ADR-0517 follow-ups F1-F5 (ADR status is Accepted; F5 legacy handling is decided
    as "no allowance").
```

---

## Result

```text
VS-02S = COMPLETE

Decision:      APPROVED  (Temporal replication · BTC/USDT · Spot · 1h · Temporal only ·
                          same sign · >= 10 · spot<->spot + same quote ·
                          ccxt-binance-spot-public compatible · window declared later,
                          non-overlapping 2026-08-19T22:00Z -> 2026-09-30T13:00Z)
Consistency:   PASS against DEC-VS02D / DEC-VS02I / VS-02Q / VS-02R
Legacy:        NOT promoted (historical evidence only)
Cross-market:  NOT adopted (R2-8 Temporal only)
Boundary:      UNCHANGED · Contract: UNCHANGED
Authorization: no acquisition · no implementation

Source diff: ZERO (this document is the only file created)
Frozen Zone: ZERO-DIFF
Commit:      NOT DONE
Push:        NOT DONE
Next Authorized Action: HUMAN DECISION (O1 window · O2/O4 authorizations · O3 provider binding)
```

```text
STOP.
```
