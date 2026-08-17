# Production Alpha Provider Boundary — Design Freeze

- Date: 2026-08-17
- Branch: `codex/production-alpha-first-order`
- Baseline HEAD: `aa2a92a`
- Status: DESIGN FREEZE — pending human review before implementation
- Scope: Wave A–D only

## 1. Purpose

Turn the existing implicit Alpha seam into an explicit, auditable, fail-closed
production boundary:

```text
AlphaProvider
    -> AlphaSignal
    -> Evidence Validation
    -> AlphaEvidence
    -> Alpha Authority
    -> AlphaGate
    -> RiskGuard
    -> OMS
```

The goal is not to make Alpha pass. The goal is to guarantee that:

- Alpha not proven => the system keeps refusing trading.
- Alpha proven => the system validates it through one canonical evidence path,
  then Authority/Gate/Risk/OMS apply in order.

## 2. Frozen Hard Invariants

1. `AlphaProvider` may only produce provider-owned `AlphaSignal`.
2. `AlphaSignal` cannot declare `certified`.
3. `AlphaProvider` cannot create `ENHANCE_ACTIVE`.
4. `AlphaProvider` cannot create `FIRST_ORDER_READY`.
5. Provider-owned expected/predicted edge must never be treated as certified
   measured edge.
6. `AlphaEvidence` must be produced by system Evidence Validation.
7. `certified` must be computed only by canonical Evidence Validation.
8. `Alpha Authority` remains the single authority.
9. No second authority is introduced.
10. Frozen Zone is unchanged.
11. `FIRST_ORDER_AUTHORIZATION` stays `BLOCKED` without certified evidence.

Canonical production constants:

```text
PRODUCTION_MIN_EDGE_BPS = 22.0
PRODUCTION_CONSERVATIVE_TCA_BPS = 17.0
```

Certification criterion is unchanged:

```text
locked-OOS 95% CI lower >= 22.0 bps
```

Also unchanged:

```text
purge = 26 bars
embargo = 6 bars
primary horizon = 6h
24h excluded
```

## 3. Approved Decisions

The human operator approved these three decisions:

### 3.1 `resolve_measured_edge`

- Downgrade the point-estimate `resolve_measured_edge()` to legacy/deprecated.
- Stop using it as the canonical production certification source.
- Do not delete it in Wave D; delete only after all consumers migrate.
- Build one canonical reusable Evidence Validation seam that reuses
  `evidence_pipeline.compute_measured_edge` / `_edge_stats` CI-lower semantics.
- Record every `resolve_measured_edge` caller and verify no production
  certification path still depends on the point-estimate resolver.
- Do not allow a third measured-edge semantics.

### 3.2 `ProductionAlphaSignal`

- Short-term compatibility, long-term retirement.
- `AlphaProvider -> AlphaSignal` is the target.
- `ProductionAlphaSignal` is migration compatibility only.
- The compatibility layer must not allow provider self-certification via field
  passthrough.

### 3.3 AlphaGate

- `live + alpha_gate is None => DENY`.
- Non-live keeps the necessary legacy advisory behavior.
- No non-live path may produce production `FIRST_ORDER_AUTHORIZATION`.
- Audit both existing fail-open `run_alpha_gate` branches, not only one.

## 4. Verified Current State

### 4.1 Legacy `8.0` defaults

Confirmed in:

- `authority.evaluate_alpha_authority`
- `readiness_authority.evaluate_authority_readiness`
- `measured_edge.resolve_measured_edge`

Current production callers pass `PRODUCTION_MIN_EDGE_BPS`. The defaults are a
future-assembly risk, not a current production bypass.

### 4.2 `run_alpha_gate` fail-open branches

Confirmed two branches:

- `decision_pipeline.py` live branch (`no_alpha_gate`, `allowed=True`)
- `decision_pipeline.py` generic `gate is None` branch (`no_alpha_gate`,
  `allowed=True`)

The factory currently always mounts `AlphaGate`, so neither is exercised in the
current factory path. Wave B removes the live fail-open path for both.

### 4.3 Point-estimate vs CI-lower evidence

`resolve_measured_edge` computes:

```text
edge_bps = mean(window_returns) * 10000
passes if edge_bps >= min_edge_bps
```

It does not subtract TCA and does not compute a 95% CI lower bound.

`evidence_pipeline._edge_stats` computes:

```text
edge = mean(returns_bps) - cost_bps
ci_low = edge - 1.96 * std / sqrt(n)
certified = ci_low >= min_edge_bps
```

Only the second is consistent with the Frozen Contract. Wave D makes the second
the canonical source.

### 4.4 `resolve_measured_edge` callers

Production source:

- `src/sigforge/cli/admin_alpha_commands.py` in `cmd_alpha_produce`
  (`--edge-from-evidence`)

Tests:

- `tests/test_measured_edge.py`
- `tests/test_measured_edge_direction_binding.py`
- `tests/test_production_min_edge_invariant.py`

No other production caller was found.

### 4.5 `run_alpha_gate` callers

Production source:

- `src/sigforge/application/factory.py`

Tests:

- `tests/test_alpha_authority_comparison.py`
- `tests/test_alpha_edge_contract.py`
- `tests/test_alpha_gate_authority.py`
- `tests/test_alpha_gate_production_path.py`
- `tests/test_decision_pipeline.py`
- `tests/test_first_order_gate_chain_e2e.py`

## 5. Wave A — Canonical Threshold Hygiene

### Change

Set the default for all three pure functions to `PRODUCTION_MIN_EDGE_BPS`.

Files:

- `src/sigforge/layer7_evolution/alpha/authority.py`
- `src/sigforge/layer7_evolution/alpha/readiness_authority.py`
- `src/sigforge/layer7_evolution/alpha/measured_edge.py`

### Rule

`8.0` may appear only in explicit test/research fixtures after this Wave. It
must not be a default on a production-facing function.

### Tests

Add default-boundary tests:

- `21.99` => `BLOCKED` / `None`
- `22.0` => threshold condition passes

Update legacy test fixtures that relied on the implicit `8.0` default to pass
the threshold explicitly or use canonical-compliant fixture values.

Targeted test set:

```text
tests/test_production_min_edge_invariant.py
tests/test_alpha_authority.py
tests/test_alpha_authority_readiness.py
tests/test_measured_edge.py
tests/test_measured_edge_direction_binding.py
```

Do not change thresholds to make tests pass.

## 6. Wave B — AlphaGate Live Fail-Closed

### Change

Add an early guard in `run_alpha_gate`:

```text
if mode == live and app.alpha_gate is None:
    return AlphaGateResult(
        allowed=False,
        reason="live alpha gate missing (fail-closed)",
        expected_edge_bps=0.0,
    )
```

This guard must run before the authority-edge branch and before the generic
`gate is None` branch, so it covers both current fail-open paths.

### Non-live

Keep the existing `no_alpha_gate` advisory behavior for paper/dry_run/testnet.
No non-live result may feed production authorization.

### Tests

Add:

- live + missing gate + no authority => deny
- live + missing gate + ENHANCE_ACTIVE authority => deny

Preserve:

- non-live + missing gate => existing advisory behavior

Targeted test set:

```text
tests/test_alpha_edge_contract.py
tests/test_alpha_gate_authority.py
tests/test_alpha_gate_production_path.py
tests/test_decision_pipeline.py
tests/test_first_order_gate_chain_e2e.py
```

## 7. Wave C — Explicit Provider and Envelope Separation

### New interfaces

`AlphaProvider`:

```python
class AlphaProvider(Protocol):
    def __call__(
        self,
        symbol: str,
        horizon: int,
        regime: str,
    ) -> list[AlphaSignal]: ...
```

### Provider-owned `AlphaSignal`

Fields:

```text
alpha_ref
provider_id
strategy_id
symbol
horizon
timestamp
direction
confidence
predicted_edge_bps      # provider-owned; never certified
factors
factor_ids
data_provenance
produced_at
```

Forbidden on `AlphaSignal`:

```text
certified
measured_edge_bps
ci_low
evidence_fingerprints
authority_state
```

### System-owned `AlphaEvidence`

Fields:

```text
alpha_ref
hypothesis_id
measured_edge_bps
gross_edge_bps
tca_bps
net_edge_bps
ci_low
ci_high
sample_count
certified
provenance
evidence_fingerprints
validated_at
```

`certified` is system-computed, never provider-supplied.

### Compatibility

`ProductionAlphaSignal` remains as a migration layer and must provide explicit
conversion methods:

```text
ProductionAlphaSignal -> AlphaSignal
ProductionAlphaSignal + validated evidence -> AlphaEvidence
```

Provider construction no longer populates certification-like fields on the
canonical path. The existing field `expected_edge_bps` on
`ProductionAlphaSignal` is treated as legacy compatibility, not as the final
architecture target.

### Files

Add:

- `src/sigforge/layer7_evolution/alpha/provider_contract.py`
- `src/sigforge/layer7_evolution/alpha/signal_envelope.py`
- `src/sigforge/layer7_evolution/alpha/evidence_envelope.py`

Adjust:

- `src/sigforge/layer7_evolution/alpha/production_provider.py`
- `src/sigforge/layer7_evolution/alpha/runtime_bridge.py`
- `src/sigforge/layer7_evolution/alpha/runtime_factory.py`

### Tests

Add:

- structural Protocol compliance for the existing provider
- `AlphaSignal` has no certified/authority fields
- `AlphaEvidence` is immutable and provenance-bearing
- provider cannot construct `AlphaEvidence`

Targeted test set:

```text
tests/test_production_alpha_runtime.py
tests/test_alpha_runtime_seam.py
tests/test_alpha_runtime_resolver_wiring.py
new tests for provider_contract / signal_envelope / evidence_envelope
```

## 8. Wave D — Canonical Reusable Evidence Validation

### Change

Add one public validation seam, for example:

```text
src/sigforge/layer7_evolution/alpha/evidence_validation.py
```

It must:

- accept the existing `alpha_validation` record or an equivalent validated
  measurement;
- convert `window_returns` to direction-aligned gross basis points;
- reuse the existing `_edge_stats` / `compute_measured_edge` CI-lower logic
  (or a thin public wrapper around it);
- subtract `PRODUCTION_CONSERVATIVE_TCA_BPS`;
- compute gross edge, net edge, 95% CI, CI lower, sample count;
- validate sample count, provenance, fingerprint, horizon, and evidence state;
- fail closed on any missing/invalid field;
- return `AlphaEvidence` with `certified = ci_low >= PRODUCTION_MIN_EDGE_BPS`.

Prohibited certification inputs:

```text
provider edge
confidence
raw signal score
heuristic edge
legacy point estimate
```

### Production consumer switch

Switch `cmd_alpha_produce --edge-from-evidence` from `resolve_measured_edge` to
the canonical validator.

Mark `resolve_measured_edge` deprecated in its docstring and keep it only for
legacy/test compatibility until its callers are migrated. Delete it in a later
Wave, not in Wave D.

### Verification requirement

Confirm whether `ValidationEvidence.window_returns` represents gross or net
returns before wiring TCA subtraction. The Frozen Contract requires gross edge
minus TCA. If the existing stored field is already net, do not double-count TCA;
record the finding and align the input contract before enabling the new path.

### Tests

Add boundary tests:

- `ci_low = 21.9` => `certified=False`
- `ci_low = 22.0` => `certified=True`
- insufficient samples => fail closed
- missing provenance => fail closed
- missing fingerprint => fail closed
- wrong horizon => fail closed
- non-measured/injected evidence => fail closed

Targeted test set:

```text
tests/test_alpha_evidence_pipeline.py
tests/test_alpha_produce_edge_e2e.py
tests/test_alpha_produce_cli.py
new tests for evidence_validation
```

## 9. End-to-End Production Invariant

The following dry evaluation cases must pass after A–D:

```text
case 1: no certified evidence          => BLOCKED
case 2: ci_low=12, raw_edge=12         => BLOCKED
case 3: ci_low=21.99, raw_edge=30      => BLOCKED
case 4: ci_low=22, certified=true      => threshold passes; all other gates run
case 5: legacy 8 bps config            => cannot bypass 22 bps contract
```

## 10. Frozen Zone

Zero modification required and permitted for A–D:

```text
src/sigforge/layer5_execution/**
src/sigforge/layer5_execution/oms.py
src/sigforge/layer5_execution/truth/**
src/sigforge/layer5_execution/risk/**
src/sigforge/layer5_execution/safety/**
src/sigforge/layer5_execution/exchange/binance.py
src/sigforge/application/hitl_gate.py
```

If any implementation requires editing a Frozen Zone file, STOP immediately and
do not widen scope.

Per-Wave checkpoint:

```text
git diff --name-only
git diff --check
```

Confirm:

```text
PRODUCTION_MIN_EDGE_BPS == 22.0
PRODUCTION_CONSERVATIVE_TCA_BPS == 17.0
```

## 11. Commit Boundary

Four independent commits:

```text
Wave A -> independent commit
Wave B -> independent commit
Wave C -> independent commit
Wave D -> independent commit
```

No squash. No push. No PR.

## 12. Non-Goals (do not implement in A–D)

```text
external Alpha adapter
watchdog / recovery full audit
Paper/Demo/Testnet lifecycle hardening
multi-asset extension
live production TCA accumulation
future long-history OI/orderflow/liquidation infrastructure
new SOL Alpha research
```

## 13. Spec Self-Review

- No `TBD` or placeholder implementation steps remain.
- The design keeps one authority and one certification semantics.
- Wave C preserves compatibility without making provider self-certification
  possible.
- Wave D resolves the point-estimate vs CI-lower split.
- Scope is limited to Alpha layer files plus `decision_pipeline.run_alpha_gate`.
- Frozen Zone is explicitly zero-diff.

## 14. Next Step

After human review of this design document:

```text
invoke writing-plans to produce an implementation plan
then execute Wave A -> B -> C -> D with per-Wave checkpoints
```
