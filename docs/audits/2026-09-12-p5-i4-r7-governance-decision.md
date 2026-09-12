# P5 / I4 / R7 — Governance Decision Audit (READ-ONLY)

- Date (UTC): 2026-09-12 · HEAD `369216f` · branch `master`
- Read-only: no production code, config, tests, governance or runtime state
  changed; no commit / push / PR / merge.

## 1. Current State

```text
P5                   = P5_FAIL_CLOSED (docs/audits/2026-08-28-p5-continuity/p5_continuity_state.json)
P5 Day-0 (new chain) = BLOCKED — sanctioned read-only daily check fails closed
R7                   = NOT ELIGIBLE (eligible=False, 33/33 blockers, first = certified_candidate)
CERTIFIED_CANDIDATE  = NONE (only docs/audits/2026-08-27-h-xsec-official-evidence/certification_decision.json, false)
Production Authority = NONE · REAL_TRADING_ELIGIBLE = FALSE · Live Authorization = NONE
Phase13              = RUNNING (phase13-20260912T063744Z, research-only, continuous=true, gap=0)
Frozen Zone diff     = 0
```

## 2. I4 semantics

Q1 — precise requirement (source: `src/sigforge/application/cross_state_invariant.py`):

```text
I4: LIVE => readiness ready (R7 consumer)
readiness_ready = current_readiness_verdict().eligible      # snapshot_from_app / snapshot_from_pipeline
if snapshot.readiness_ready is not True: violated.append("I4")
```

Enforcement (source: `src/sigforge/application/trading_runtime.py`):

```text
ensure_live_startup_truth_and_risk(): recovery(truth/reconciliation) -> risk halting (must be noop)
  -> verdict = evaluate_runtime_invariants_for(sf)
  -> if not verdict.ok: raise LiveStartupTruthError("cross-state invariants not satisfied: ...")
```

Q2 — why CERTIFIED_CANDIDATE = NONE blocks P5 Day-0:

```text
CERTIFIED_CANDIDATE = NONE
   -> current_readiness_verdict() = evaluate_small_live_readiness(SmallLiveReadinessState())
      = all 33 required capabilities False (incl. certified_candidate)
   -> readiness_ready False -> I4 violated -> LiveStartupTruthError
   -> scripts/pilot_soak_daily_check.py (calls the helper) fails -> no Day-0 evidence -> P5 cannot start
```

Runtime evidence 2026-09-12: the check reached `risk_halting kind=noop/ALLOW`
(credentials fine) and then raised `LiveStartupTruthError` — the failure is the
invariant step, not the venue call.

Q3 — intentional design, not a bug:

```text
src/sigforge/application/readiness/small_live_readiness.py
  docstring: "Current system state: no candidate, no promotion passes -> NOT ELIGIBLE"
  current_readiness_verdict() constructs an EMPTY state -> a constant, never reads live facts
docs/audits/2026-09-02-wave-d-t2-cross-state-invariant.md (Known Limitations):
  "snapshot_from_app ... LIVE 下恒 fail-closed（安全但保守）"
docs/audits/2026-09-02-wave-e-t2-invariant-enforcement.md (gate in pipeline.propose/confirm for LIVE)
docs/adr/0515-t1-t2-t6-truth-invariant-provenance-contracts.md (approved I1-I6 contract)
```

Stronger fact: because `current_readiness_verdict()` is a constant, LIVE is
currently fail-closed **regardless** of candidate state; "no candidate" is the
first blocker, not the only one.

## 3. R7 semantics

- Contract: `small_live_readiness.py` — 33 required booleans, every blocker
  reported, `eligible = not blockers`.
- Consumers: `cross_state_invariant.py` (I4) → `trading_runtime.py` live startup
  → P5 daily check; plus `governance/checks/governance_state.py`
  (`real_trading_eligible: true` without a certified candidate is a FAIL).
- R7 is a capability/qualification gate, not a continuity mechanism; it stays
  NOT ELIGIBLE until a certification chain produces a candidate.

## 4. P5 semantics

- Stated purpose: production soak / continuity verification
  (`docs/ops/pilot-p5-soak-plan.md`; Master Guide M1: "real, continuous,
  independently verifiable 7x24h production soak evidence"; any missing day ->
  FAIL-CLOSED, no auto new chain; precondition >=3 sanctioned round-trips, each
  needing its own approval).
- Implemented path: `scripts/p5_continuity_supervisor.py` ->
  `scripts/pilot_soak_daily_check.py` -> `build_live_app(MAINNET)` ->
  `ensure_live_startup_truth_and_risk(app)`.
- Conclusion: **mixed by construction** — purpose is continuity, but the only
  implemented daily-check path shares the LIVE startup helper that also enforces
  the execution invariants (I4/R7). P5 creates no candidate and performs no
  certification (verified: no such references in the P5 scripts), but it cannot
  produce evidence while R7 is not READY.

## 5. Phase13 semantics

Dependency scan (read-only) — all NO:

```text
Candidate / Certification / Production Authority / R7 / P5 / Layer5 / OMS / Live Authorization
```

- `scripts/research/microstructure/{collector,supervisor,watchdog}.py` use only
  `wss://fstream.binance.com/public/stream` (`@bookTicker` + `@trade`,
  BTC/ETH/SOL), no API key, no order endpoints.
- `src/sigforge/research_data/__init__.py` states the isolation explicitly:
  "No module in this package imports layer5_execution, application, core,
  risk/oms/approval, or any production trading path."
- Lifecycle is self-contained: `48h collection -> continuity/gap accounting ->
  append-only raw evidence -> (planned) final audit + freeze -> Human Gate`.

## 6. A / B / C / D comparison

| Option | Changes I4 | Changes R7 | Changes P5 | Layer5 | Candidate | Phase13 | Recommendation |
|---|---|---|---|---|---|---|---|
| A observation path skips execution invariants | yes (applicability/semantics of `ensure_live_startup_truth_and_risk` call + what the P5 evidence asserts) | no | makes Day-0 possible | no | no | no | REJECT — weakens the fail-closed readiness semantics; I4 is currently the only aggregate live gate |
| B wire R7's 33 capabilities to real evidence | no | yes (implementation of `current_readiness_verdict`) | indirectly | no | depends on candidate evidence | no | DEFER — Production Readiness / Certification architecture work |
| C accept P5 is uncompletable without a candidate | no | no | cognition/sequencing only | no | no | no | ACCEPT as semantic truth (no change) |
| D decouple Phase13 from P5 | no | no | no (P5 stays BLOCKED) | no | no | governance sequencing only | PRIMARY |

Source locations: `src/sigforge/application/cross_state_invariant.py`;
`src/sigforge/application/readiness/small_live_readiness.py`;
`src/sigforge/application/trading_runtime.py`; `scripts/pilot_soak_daily_check.py`;
`scripts/p5_continuity_supervisor.py`; `docs/ops/pilot-p5-soak-plan.md`;
`docs/superpowers/specs/2026-08-29-sigforge-master-execution-guide.md`;
`docs/audits/2026-09-02-wave-d-t2-cross-state-invariant.md`;
`docs/audits/2026-09-02-wave-e-t2-invariant-enforcement.md`;
`docs/adr/0515-t1-t2-t6-truth-invariant-provenance-contracts.md`;
`config/governance.yaml`.

## 7. Hidden coupling scan

```text
Phase13 -> P5 / R7 / Candidate / Layer5 / OMS : none found
P5 -> Candidate creation / Certification      : none found
R7 -> research qualification (creating candidates) : none found
```

## 8. Recommended route

```text
PRIMARY   = D  (Phase13 orthogonal to P5)
SECONDARY = C  (semantic truth of the current P5 definition)
A = REJECT      B = DEFER
```

D needs **no** change to I4 / R7 / P5 / Layer5 / Candidate / Phase13 — it is a
governance sequencing clarification, because Phase13 already has zero coupling.

## 9. Governance invariants

```text
Phase13 PASS != P5 PASS                 Phase13 PASS != R7 READY
Phase13 PASS != Candidate               Phase13 PASS != Certification
Phase13 PASS != Production Authority    Phase13 PASS != REAL_TRADING_ELIGIBLE
Phase13 PASS != Live Authorization

Phase13 is orthogonal to P5.  Phase13 does not make P5 pass.
P5 is NOT a mechanism for forcing Candidate creation.
```

D must never be implemented as `if phase13: ignore readiness`, nor as any
P5 / I4 / R7 bypass or readiness override. If D later requires such a change
that is a STOP condition (`D REQUIRES GOVERNANCE CHANGE`).

## 10. Implementation scope if D is approved

```text
Code / config changes: NONE (no coupling exists to remove)
Documentation only: record the D decision; state that the Phase13
  freeze / Human Gate path is independent of P5.
Unchanged: P5 remains P5_FAIL_CLOSED / BLOCKED; every sanctioned mainnet
  round-trip keeps its own Human Authorization.
```

## 11. Human Gate required

1. Adopt D as the governance position (Phase13 orthogonal to P5)?
2. Record C as the semantic truth of the current P5 definition?
3. Decide whether B becomes future work when Production Readiness /
   Certification architecture is next addressed?

## 12. Explicit non-goals

No change to P5, I4, R7, thresholds (22 bps / n >= 50), Candidate,
Certification, Production Authority, REAL_TRADING_ELIGIBLE, Layer5/OMS, Frozen
Zone or Phase13 runtime; no phase13-as-readiness-evidence mapping; no commit,
push, PR or merge.
