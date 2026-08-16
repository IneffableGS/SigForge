# Production Alpha Provider Abstraction Discovery

- Date: 2026-08-17
- Branch: `codex/production-alpha-first-order`
- Baseline HEAD: `4373670f7b0d47213e9ea60287e1b0d9d0cbbec4`
- Task type: Discovery-only (read-only architecture and coupling audit)
- Production state: Alpha search exhausted; no authorization; no trading

## 0. Executive Verdict

SigForge already has a meaningful Alpha-to-execution boundary. The real seams are:

1. A callable `AlphaProvider` (`symbol, horizon, regime) -> list[ProductionAlphaSignal]`.
2. A governance `AlphaRuntimeResolver` that filters candidates by registry state, health, decay, evidence, and symbol.
3. A pure `evaluate_alpha_authority` seam that only allows `ENHANCE_ACTIVE` after a positive measured edge, registry `live`, health, decay, evidence, symbol/regime match, minimum samples, and human approval.
4. An `AlphaGate` that consumes the authority edge and applies the canonical `min_edge_bps`.

The main future value is not a brand-new abstraction layer. It is making the existing callable seam an explicit typed contract, separating provider-owned signal/edge from system-verified evidence, and hardening two residual fail-open/legacy defaults found during this Discovery.

**Recommendation:** Do not build a large provider framework. Add a small `AlphaProvider` protocol and an `AlphaEvidence` validation boundary, then harden the two gaps. Continue to keep Alpha out of `OMS`, `RiskGuard`, `Truth/Reconciliation`, `Kill Switch`, `Flatten`, and venue execution.

## 1. Current Architecture

Production decision flow (Alpha-relevant slice):

```text
FactorPanelStore
    -> ProductionAlphaProvider / ProductionSignalProducer
    -> ProductionAlphaSignal
    -> AlphaRuntimeResolver (registry/health/decay/evidence/symbol)
    -> evaluate_authority_from_resolved
    -> AlphaAuthorityDecision
    -> run_alpha_gate (AlphaGate)
    -> RiskGuard / OMS / execution
```

Independent execution and safety layers:

```text
ExecutionPipeline
    -> OMS
    -> Truth / Reconciliation
    -> RiskGuard / RiskState
    -> Kill Switch / Emergency Flatten
    -> Venue / Binance adapter
```

The Alpha layer is advisory by default (`audit_only` / `shadow`) and must explicitly reach `ENHANCE_ACTIVE` before it can influence the decision path. The execution/safety layers do not read Alpha provider state.

Key source files:

- `src/sigforge/layer7_evolution/alpha/production_contract.py`
- `src/sigforge/layer7_evolution/alpha/production_provider.py`
- `src/sigforge/layer7_evolution/alpha/signal_production.py`
- `src/sigforge/layer7_evolution/alpha/runtime_factory.py`
- `src/sigforge/layer7_evolution/alpha/runtime_bridge.py`
- `src/sigforge/layer7_evolution/alpha/lifecycle_governance/runtime_resolver.py`
- `src/sigforge/layer7_evolution/alpha/authority.py`
- `src/sigforge/layer7_evolution/alpha/gate.py`
- `src/sigforge/layer7_evolution/alpha/readiness_authority.py`
- `src/sigforge/layer7_evolution/alpha/measured_edge.py`
- `src/sigforge/application/factory.py`
- `src/sigforge/application/decision_pipeline.py`
- `src/sigforge/core/config/settings.py`

## 2. Current Alpha Entry Points

### 2.1 Provider callable

`AnalyzeService.analyze(...)` accepts:

```python
alpha_provider: Callable[[str, int, str], list] | None = None
```

`build_production_alpha_provider(app, profile=...)` returns such a callable or `None` when the profile factor panel store is absent. The provider never derives an edge.

### 2.2 Production signal

`ProductionAlphaSignal` is the current provider output contract:

- `alpha_ref`
- `symbol`
- `horizon`
- `bias`
- `confidence`
- `composite_score`
- `expected_edge_bps` (pass-through only; never invented)
- `factors` / `factor_ids`
- `config_fingerprint`
- `hypothesis_id` / `model_id`
- `data_provenance`
- `evidence_fingerprints`
- `produced_at` / `source`

### 2.3 Measured edge ingestion

`resolve_measured_edge(record, hypothesis_id=..., min_edge_bps=PRODUCTION_MIN_EDGE_BPS)` is the only certified source of `expected_edge_bps`. It is called by the `alpha-produce --edge-from-evidence` CLI path, which passes the canonical threshold. It is not yet a first-class library seam that external adapters can reuse without going through the CLI.

### 2.4 Governance resolver

`build_alpha_runtime_resolver(app, provider, symbol=..., horizon=..., mode="shadow")` builds `resolver(symbol, regime) -> ResolvedAlphaSignals`. The resolver hard-binds `mode="shadow"` from this factory and rejects missing registry, evidence, unhealthy health, decay breach, and symbol mismatch.

### 2.5 Authority

`evaluate_authority_from_resolved(...)` calls `evaluate_alpha_authority(...)`, explicitly passing `min_edge_bps=PRODUCTION_MIN_EDGE_BPS`.

### 2.6 Gate

`run_alpha_gate(...)` consumes `AlphaAuthorityDecision`, and `AlphaGate.allow(...)` applies `settings.alpha.min_edge_bps`.

## 3. Alpha/Execution Coupling

Current coupling is low-to-moderate, not a hard entanglement:

- Alpha writes only into the decision/ledger/audit path; it does not create orders.
- Alpha Authority result is bound additively to `TradeIntent.strategy_source`; it does not override direction/size/symbol through a bypass.
- `AlphaGate` is the only point where the measured edge becomes an `expected_edge_bps` gate input.
- `RiskGuard`, `OMS`, `Truth/Reconciliation`, `Kill Switch`, and `Flatten` are downstream of the gate and do not consume Alpha provider objects.

Real coupling gaps:

1. **Implicit provider interface.** The boundary is a raw `Callable[[str, int, str], list]`. Any provider can be passed with no static contract or validation.
2. **Signal and evidence share one object.** `ProductionAlphaSignal.expected_edge_bps` is a pass-through field. Raw/predicted signal and certified measured evidence are not separate envelope types, so external providers may be tempted to populate an edge field without certified evidence.
3. **Evidence ingestion is CLI-scoped.** `resolve_measured_edge` is production canonical but is invoked in `cmd_alpha_produce`, not through a reusable evidence validation seam.
4. **Legacy default thresholds.** Three pure functions still declare `min_edge_bps: float = 8.0`:
   - `authority.evaluate_alpha_authority`
   - `readiness_authority.evaluate_authority_readiness`
   - `measured_edge.resolve_measured_edge`

   All current production callers pass `PRODUCTION_MIN_EDGE_BPS` (22.0), so no active production bypass was found. The defaults are a future-assembly hazard.
5. **Fail-open `run_alpha_gate` fallback.** In live mode, `run_alpha_gate` returns `allowed=True` when `app.alpha_gate is None`. The factory always mounts `AlphaGate`, so current production is not affected, but the seam should fail closed.

## 4. Proposed Alpha Provider Boundary

Do not build a second decision authority. Keep one chain:

```text
AlphaProvider
    -> AlphaSignal (raw/predicted, provider-owned)
    -> AlphaEvidence (measured/certified, system-validated)
    -> Evidence Validation
    -> Alpha Authority
    -> AlphaGate
    -> RiskGuard
    -> OMS
```

### 4.1 Provider contract

Proposed minimal protocol:

```python
class AlphaProvider(Protocol):
    def __call__(
        self,
        symbol: str,
        horizon: int,
        regime: str,
    ) -> list[AlphaSignal]: ...
```

Provider responsibilities:

- declare provider identity, strategy identity, instrument, timestamp, horizon, direction, expected edge, confidence/uncertainty, provenance, data timestamp, model/version, evidence status, certification status.
- never mutate authority, registry, OMS, venue, RiskGuard, HITL, or execution state.
- never mark itself `certified`.

### 4.2 Concept separation

These must remain distinct:

- **raw signal** — provider output before validation (factor score, bias, confidence).
- **predicted edge** — provider-claimed or model-projected edge; not yet certified.
- **measured edge** — edge derived from aligned OOS forward returns by `resolve_measured_edge`.
- **certified evidence** — locked-OOS 95% CI lower >= `PRODUCTION_MIN_EDGE_BPS` (22.0 bps), with provenance/fingerprint.
- **authority decision** — `AlphaAuthorityDecision` produced from certified evidence plus governance/human approval.
- **execution intent** — `TradeIntent` only after authority/gate/risk/safety gates.

## 5. External Alpha Contract

An external provider must not become a production authority by simply being present. It must emit the following fields, and each field must be classified:

| Field | Provider may provide | System must re-validate | Authority may consume |
| --- | --- | --- | --- |
| provider identity | yes | yes (identity allow-list) | only after validation |
| strategy identity | yes | yes (registry) | only after validation |
| instrument / symbol | yes | yes (symbol match) | only after validation |
| timestamp | yes | yes (freshness/order) | only after validation |
| horizon | yes | yes (primary 6h policy) | only after validation |
| direction | yes | yes (direction consistency) | only after validation |
| expected edge | yes | yes (not trusted raw) | only as measured evidence |
| confidence / uncertainty | yes | yes (never edge proxy) | no |
| provenance | yes | yes (hash/manifest) | only after validation |
| data timestamp | yes | yes (staleness) | only after validation |
| model/version | yes | yes (registry) | only after validation |
| evidence status | no | system derives | yes |
| certification status | no | system derives | yes |

Provider-owned fields are inputs. System-owned fields (`evidence_status`, `certification_status`, and the final edge used by the gate) must be recomputed from the production evidence contract.

## 6. Evidence Boundary

Hard rule:

```text
External Alpha != Certified Alpha
```

No external provider may directly produce:

- `certified = true`
- `AlphaAuthorityState.ENHANCE_ACTIVE`
- `FIRST_ORDER_READY`
- `FIRST_ORDER_AUTHORIZATION = anything other than BLOCKED`

External evidence must pass the existing production evidence/governance contract:

- locked OOS only
- independent calibration
- 95% CI lower >= 22.0 bps
- TCA = 17.0 bps
- purge = 26 bars
- embargo = 6 bars
- primary horizon = 6h
- provenance/fingerprint intact

## 7. Authority Boundary

Current authority boundary is sound for production callers:

- `evaluate_authority_from_resolved` always passes `min_edge_bps=PRODUCTION_MIN_EDGE_BPS`.
- `evaluate_alpha_authority` blocks `expected_edge_bps=None`, non-finite/non-positive, edge below threshold, missing evidence, health/decay failure, symbol/regime mismatch, insufficient samples, and missing human approval.
- `authority_edge_bps` only returns an edge for `ENHANCE_ACTIVE`.

Residual issue to record, not fix here:

- `evaluate_alpha_authority(min_edge_bps=8.0)` and `evaluate_authority_readiness(min_edge_bps=8.0)` retain legacy defaults. They are safe only because every current production caller passes 22.0. Recommend removing the legacy default or making the canonical constant the default so future callers cannot accidentally use 8.0.

## 8. Execution Independence

With no Alpha:

- forecast/council path still runs in non-live modes.
- live mode requires an `ENHANCE_ACTIVE` measured edge; otherwise `AlphaGate` denies (when mounted).
- `RiskGuard`, `OMS`, `Truth/Reconciliation`, `Kill Switch`, `Flatten`, venue, and HITL do not depend on Alpha objects.
- Alpha provider replacement does not require Frozen Zone changes.

The one residual execution-boundary caveat is the live `run_alpha_gate` branch that returns `allowed=True` when `app.alpha_gate is None`. This is not exercised by the production factory but should be made fail-closed.

## 9. Production Infrastructure Gaps

Already present (from source tree):

- watchdog (`application/watchdog.py`)
- recovery (`application/recovery_resilience.py`, `layer5_execution/recovery/*`)
- reconciliation (`layer5_execution/truth/reconciliation.py`, `layer2_forecast/reconciliation.py`)
- observability (`core/observability/*`, `layer7_evolution/observability/*`)
- persistence/ledgers (`persistence/*`)
- idempotency (`execution.adapter_idempotency_v0`)
- venue connectivity (`layer5_execution/exchange/binance.py`, `application/venue_*`)
- order/fill truth (`layer5_execution/truth/*`)
- operational runbook surface (CLI observability/recovery/kill/flatten/ledger commands)
- Paper/Demo/Testnet lifecycle (`mode_runtime.py`, `build_demo_app`, `build_dry_run_app`, `build_testnet_app`)

Hardening candidates worth evaluating next (no implementation here):

1. **Canonical threshold defaults.** Remove 8.0 legacy defaults from authority/readiness/measured-edge pure functions or require explicit canonical input.
2. **Live gate fail-closed.** `run_alpha_gate` must deny when live and `app.alpha_gate is None`.
3. **Watchdog/recovery observability.** Confirm watchdog, ledger reconciliation, and recovery are wired end-to-end in the intended production profile without changing Frozen Zone.
4. **Provider/evidence provenance.** Make evidence ingestion reusable outside the CLI and add a machine-verifiable fingerprint path.

## 10. Multi-Asset Extension Boundary

The existing architecture is already mostly symbol-agnostic at the decision layer. Multi-asset future work should:

- keep `symbol`/`instrument` as a first-class field on signal and evidence;
- avoid baking SOL-only assumptions into the provider protocol;
- preserve one Alpha Authority and one AlphaGate per decision, with per-symbol identity matching;
- not add per-asset authority thresholds that could drift from 22.0/17.0.

No multi-asset trading is proposed in this Discovery.

## 11. Frozen Zone Impact

No Frozen Zone change is proposed or made.

Must remain unchanged:

```text
layer5
OMS
Truth / Reconciliation
RiskGuard
Kill Switch
Emergency Flatten
Binance adapter / Venue
HITL
production execution path
```

The proposed provider/evidence boundary sits upstream of these layers and does not require edits to them.

## 12. Migration Strategy

1. Add a typed `AlphaProvider` protocol without changing the existing callable call sites.
2. Introduce `AlphaSignal` (provider-owned) and `AlphaEvidence` (system-owned) as separate envelopes; keep `ProductionAlphaSignal` compatible during migration.
3. Move evidence ingestion from CLI-only to a reusable validation seam that always receives canonical `PRODUCTION_MIN_EDGE_BPS`.
4. Add external/provider adapters only after the protocol and evidence boundary exist.
5. Harden the two fail-open/legacy gaps before enabling any new provider path.
6. Do not touch authority state, registry, OMS, risk, truth, venue, HITL, or Frozen Zone.

## 13. Risks

1. **Legacy 8.0 defaults (BENIGN LEGACY today, future-assembly risk).** Three pure functions default to `min_edge_bps=8.0`. Current production callers pass 22.0. A future caller that forgets the argument would re-introduce an 8 bps acceptance path.
2. **Live `run_alpha_gate` fail-open (not exercised today).** When `app.alpha_gate is None` in live mode, the function returns `allowed=True`. Production factory mounts the gate, so there is no active bypass, but the seam should deny by default.
3. **Provider self-certification risk.** Without separate signal/evidence envelopes, an external adapter could populate `expected_edge_bps` without certified evidence. The authority still requires evidence/registry/approval, so this is a governance backstop rather than a current bypass.
4. **Config threshold divergence.** `config/small_live/sigforge.yaml` uses `alpha.min_edge_bps=22`; other non-production configs still use `8`. These are research/soak profiles and do not enter the production authority path, but they must be kept clearly non-production.

No CONFIRMED BYPASS was found in the current production factory path.

## 14. Recommended Implementation Waves

Ordered from observed code findings, not from a generic checklist:

- **Wave A — Canonical threshold hygiene (small, high leverage).** Eliminate legacy `8.0` defaults in authority/readiness/measured-edge pure functions; make `PRODUCTION_MIN_EDGE_BPS` the canonical default or require explicit input. This is justified by the real duplicated legacy default.
- **Wave B — AlphaGate fail-closed seam.** Change live `run_alpha_gate` to deny when `app.alpha_gate is None`. Justified by the observed fail-open branch.
- **Wave C — AlphaProvider protocol + signal/evidence separation.** Make the existing callable seam explicit and separate raw/predicted signal from certified measured evidence. Justified by the implicit interface and shared `expected_edge_bps` field.
- **Wave D — Reusable evidence validation boundary.** Move `resolve_measured_edge` ingestion out of CLI-only usage into a library seam that always binds canonical threshold/provenance. Justified by CLI-scoped ingestion.
- **Wave E — External Alpha adapter.** Add provider adapters for research/external/paper/future-SOL sources only after A–D exist. Justified by future extensibility, not current need.
- **Wave F — Production observability/recovery hardening.** Evaluate watchdog, reconciliation, idempotency, and recovery wiring in the production profile without Frozen Zone changes. Justified by existing but not fully audited runtime wiring.
- **Wave G — Paper/Demo/Testnet lifecycle + multi-asset boundary.** Formalize mode lifecycle and symbol-agnostic extension only if a concrete external or multi-asset requirement appears.

## 15. Explicit Non-Goals

- No new SOL Alpha search, feature, model, threshold, or hypothesis.
- No measured edge, calibration, certification, or authority evidence generation.
- No authority/registry/DB writes.
- No approval, confirm, submit, execute, or trading.
- No push or PR.
- No Frozen Zone edits.
- No production code/config changes in this Discovery task.

## Machine-Judged Checkpoint

```text
PROJECT_PHASE = PRODUCTION_INFRASTRUCTURE_AND_ALPHA_PROVIDER_DISCOVERY
DISCOVERY_STATUS = COMPLETE
CURRENT_ALPHA_COUPLING = MODERATE (implicit callable seam; evidence ingestion CLI-scoped)
PROPOSED_PROVIDER_BOUNDARY = AlphaProvider -> AlphaSignal/AlphaEvidence -> Evidence Validation -> Authority -> AlphaGate -> RiskGuard -> OMS
PRODUCTION_INFRASTRUCTURE_GAPS = canonical threshold defaults; live AlphaGate fail-open branch; reusable evidence validation seam; watchdog/recovery wiring audit
FROZEN_ZONE_IMPACT = NONE
IMPLEMENTATION_WAVES = A (threshold hygiene), B (gate fail-closed), C (provider protocol + signal/evidence separation), D (evidence validation seam), E (external adapter), F (observability/recovery), G (paper/demo/multi-asset)
FIRST_ORDER_AUTHORIZATION = BLOCKED
FIRST_ORDER_READY = NOT_READY
NEXT_ACTION = HUMAN_REVIEW_REQUIRED
```
