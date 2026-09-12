# ADR-0516: P5 / I4 / R7 — Phase13 Decoupling (D) and P5 Semantic Truth (C)

* **Status: APPROVED — 2026-09-12 (Human Gate)**
* Date (UTC): 2026-09-12 · Baseline: `master @ 369216f`
* Type: **Governance Decision Record** (documentation only). Derived from the
  read-only audit `docs/audits/2026-09-12-p5-i4-r7-governance-decision.md`.
* This ADR changes **no** production code, config, tests, thresholds or runtime
  state. It records an already-approved governance decision.

## 1. Decision

```text
D = ADOPTED   Phase13 is decoupled from P5 (and from I4 / R7 / Candidate /
              Certification / Layer5 / OMS)
C = RECORDED  Under the current P5 definition, P5 cannot be completed without
              the Certification preconditions; that is a governance-semantic
              outcome, not a bug to bypass
A = REJECTED  Weakening / bypassing / modifying the I4-R7 fail-closed
              semantics to make a P5 Day-0 pass is not permitted
B = DEFERRED  Wiring R7's 33 capabilities to real evidence sources is future
              Production Readiness / Certification architecture work
```

## 2. Rationale (evidence)

Audit: `docs/audits/2026-09-12-p5-i4-r7-governance-decision.md`.

1. **Phase13 has no code coupling** to P5 / I4 / R7 / Candidate / Certification
   / Layer5 / OMS. A read-only scan of `scripts/research/microstructure/**` and
   `src/sigforge/research_data/**` for
   `p5|readiness|certified_candidate|layer5|oms` returns only the isolation
   statement in `src/sigforge/research_data/__init__.py`:
   *"No module in this package imports layer5_execution, application, core,
   risk/oms/approval, or any production trading path."*
2. **Phase13 is an independent research-only public-market-data chain**: it uses
   only `wss://fstream.binance.com/public/stream` (`@bookTicker` + `@trade`,
   BTC/ETH/SOL), no API key, no order endpoint.
3. **P5's only sanctioned daily-check path reuses the LIVE startup invariant**:
   `scripts/pilot_soak_daily_check.py` → `build_live_app(MAINNET)` →
   `application/trading_runtime.py::ensure_live_startup_truth_and_risk()` →
   `evaluate_runtime_invariants_for()` → I4. Therefore P5 stays BLOCKED under the
   current R7 semantics.
4. **`current_readiness_verdict()` currently constructs an empty
   `SmallLiveReadinessState()`** (`application/readiness/small_live_readiness.py`),
   so LIVE readiness is today fail-closed in aggregate (all 33 capabilities
   False), independent of any individual blocker.
5. **`CERTIFIED_CANDIDATE = NONE` is the first blocker, not the only blocker.**
6. **A is rejected** because it would change/weaken the fail-closed execution
   safety semantics; I4 is currently the only aggregate LIVE gate
   (`cross_state_invariant.py` + `trading_runtime.py`).
7. **B is deferred** to Production Readiness / Certification architecture work
   (`small_live_readiness.py` currently never reads live facts).
8. **C is a semantic fact** of the current P5 definition
   (`docs/ops/pilot-p5-soak-plan.md` + Master Execution Guide M1: continuity
   evidence with precondition P4 PASS and ≥3 sanctioned round-trips, each with
   its own authorization).

## 3. Hard governance invariants

```text
Phase13 PASS != P5 PASS                Phase13 PASS != R7 READY
Phase13 PASS != Candidate              Phase13 PASS != Certification
Phase13 PASS != Production Authority   Phase13 PASS != REAL_TRADING_ELIGIBLE
Phase13 PASS != Live Authorization

Phase13 PASS cannot authorize trading.
Phase13 evidence cannot create Candidate.
Phase13 evidence cannot satisfy Certification.
Phase13 evidence cannot make R7 READY.
Phase13 cannot bypass P5 / I4 / R7.
```

Decoupling must never be implemented as `if phase13: ignore readiness`, as a
readiness override, or as any P5 / I4 / R7 bypass. If a future change makes D
require such a change, that is a STOP condition (`D REQUIRES GOVERNANCE CHANGE`).

## 4. P5 semantic status

```text
P5 remains P5_FAIL_CLOSED / BLOCKED.
No P5 bypass is authorized.
No change is authorized to: I4 / R7 / P5 runtime / Layer5 / OMS /
Candidate authority / Certification / Production Authority /
REAL_TRADING_ELIGIBLE.
```

The fact that P5 cannot be completed without a candidate does **not** mean P5
should be modified to accommodate Phase13. P5 is not a mechanism for forcing
Candidate creation, and Phase13 is not readiness evidence.

## 5. Phase13 semantic status

```text
research-only · public-market-data · no API key · no order endpoint
no Layer5 · no OMS · no Candidate · no Certification
no Production Authority · no Live Authorization
```

Independent lifecycle:

```text
48h collection -> continuity / gap accounting -> append-only raw evidence
   -> final audit -> freeze -> Human Gate
```

On completion Phase13 may claim only:
`Phase13 research-data evidence chain complete` — with **no** production-readiness
implication of any kind.

## 6. B — registered future work (not started)

```text
Future scope (Production Readiness / Certification architecture):
  - real evidence sources for the 33 R7 capabilities
  - candidate qualification evidence
  - certification evidence
  - readiness provenance
  - authoritative promotion state
```

Explicitly **not** started here; no edits to `small_live_readiness.py`,
`cross_state_invariant.py`, `trading_runtime.py`, P5 scripts, or
Candidate / Certification implementations.

## 7. Consequences

- Phase13 may proceed to completion, audit and freeze on its own schedule, with
  a Human Gate at the freeze point.
- P5 stays BLOCKED; the production mainline is unchanged and remains gated by
  R7 → Certification → Candidate.
- Every sanctioned mainnet round-trip still requires its own Human
  Authorization.
- No threshold (22 bps, n ≥ 50), Candidate, Certification, Production Authority
  or `REAL_TRADING_ELIGIBLE` semantic is affected.

## 8. Evidence / source locations

`docs/audits/2026-09-12-p5-i4-r7-governance-decision.md`;
`src/sigforge/application/cross_state_invariant.py`;
`src/sigforge/application/readiness/small_live_readiness.py`;
`src/sigforge/application/trading_runtime.py`;
`scripts/pilot_soak_daily_check.py`; `scripts/p5_continuity_supervisor.py`;
`scripts/research/microstructure/{collector,supervisor,watchdog}.py`;
`src/sigforge/research_data/__init__.py`; `docs/ops/pilot-p5-soak-plan.md`;
`docs/superpowers/specs/2026-08-29-sigforge-master-execution-guide.md`;
`docs/audits/2026-09-02-wave-d-t2-cross-state-invariant.md`;
`docs/audits/2026-09-02-wave-e-t2-invariant-enforcement.md`;
`docs/adr/0515-t1-t2-t6-truth-invariant-provenance-contracts.md`;
`config/governance.yaml`.

## 9. Non-goals

No change to P5, I4, R7, thresholds, Candidate, Certification, Production
Authority, `REAL_TRADING_ELIGIBLE`, Layer5/OMS, Frozen Zone or Phase13 runtime;
no phase13-as-readiness-evidence mapping; no commit/push/PR/merge as part of
this record's authoring.
