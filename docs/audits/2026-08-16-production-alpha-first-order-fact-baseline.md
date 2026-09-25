# Production Alpha First-Order — Phase A Fact Baseline

Date: 2026-08-16
Mode: read-only audit
Git HEAD: 8a2e070b01b362a222f4ed92616bcad9dc605e34

## 1. Current Repository State

### FACT

- Current branch: `master`.
- HEAD: `8a2e070 config(live): small_live EventShock impact_major 1.5 -> 1.0 (calibration)`.
- Working tree is not clean:
  - Modified: `docs/ops/native-soak-incident-log.md`
  - Untracked docs/plans/audits and root analysis/report files exist.
- No business code changes were made during this Phase A audit.

### INFERENCE

- The repository is in a maintenance/audit state; the untracked documents do not directly affect the runtime execution path.

## 2. L2 Runtime Implementation

### FACT

Config `config/small_live/sigforge.yaml` lists:

```yaml
forecast:
  models:
  - heuristic
  - structural
  - ml-direction
  - kronos-small
  timesfm.enabled: false
  chronos2.enabled: false
```

`data/small_live/data/models` contains only BTC/USDT ML artifacts:

```text
btc_usdt_h6.joblib
btc_usdt_h12.joblib
btc_usdt_h24.joblib
```

No SOL/USDT joblib exists.

Recent SOL forecast records show:

```json
{"heuristic": "ok", "structural": "ok"}
```

No `ml-direction` or `kronos-small` appears in recent SOL `model_ensemble`.

### FACT — Heuristic direction_prob

File: `src/sigforge/layer2_forecast/models/heuristic.py`

```python
forecast_return = ret * (horizon / max(len(window), 1))
confidence = min(0.85, 0.4 + abs(forecast_return) * 10)
direction_prob = max(min(0.5 + forecast_return * 5, 0.95), 0.05)
```

### FACT — Structural direction_prob

File: `src/sigforge/layer2_forecast/models/structural.py`

```python
score = weighted signal score over available features
forecast_return = clamp(score * 0.04 * (horizon/12), -0.15, 0.15)
direction_prob = clamp(0.5 + score / 2.0, 0.05, 0.95)
confidence = min(0.9, 0.35 + agreement*0.1 + abs(score)*0.3)
if len(available_signals) < 4:
    confidence = min(confidence, 0.5)
```

Structural inputs include momentum, funding, derivatives, orderflow, onchain, news.

### FACT — Ensemble

File: `src/sigforge/layer2_forecast/engine.py`

```python
weights = [self._weight_for(raw) for raw in raws]
confidence = sum(r.confidence * w for r,w in zip(raws,weights)) / total_w
direction_prob = sum((r.direction_prob or 0.5) * w for r,w in zip(raws,weights)) / total_w
```

`_weight_for` uses raw confidence, optionally multiplied by model performance weights.

### INFERENCE

- For current SOL/USDT, `direction_prob` and `confidence` are produced by heuristic + structural models, not by an ML `predict_proba`.
- Because ensemble weights are confidence values, confidence is not independent from `direction_prob`.

### ASSUMPTION

- It is an assumption, not verified in Phase A, that adding `ml-direction` to config automatically improves SOL validity. No SOL artifact exists.

## 3. Probability and Confidence Semantics

### FACT

The code clamps directional strength to [0.05, 0.95].

No SOL calibration artifact was found.

Small-live forecast outcome data:

```text
forecast_records: 23
outcome_checked: 0
direction_correct: none
```

Signal outcome data:

```text
analysis_signals: 23
outcome_checked: 0
outcome_correct: none
```

### INFERENCE

There is no current SOL outcome evidence to calibrate `direction_prob` as a probability.

### UNKNOWN

Whether `direction_prob` represents:

- P(return > 0)
- P(direction correct)
- A score mapped to [0,1]

is not proven. The safest interpretation is score mapped to [0,1].

## 4. Expected Edge Definition

### FACT

File: `src/sigforge/layer7_evolution/alpha/gate.py`

```python
DEFAULT_COST_BPS = 5.0

def _edge_from_prob(prob):
    raw = (prob - 0.5) * 200.0
    capped = max(-100.0, min(100.0, raw))
    return capped - DEFAULT_COST_BPS

def compute_expected_edge_bps(direction_prob, *, confidence=None):
    edges = []
    if direction_prob is not None:
        edges.append(_edge_from_prob(direction_prob))
    if confidence is not None:
        edges.append(_edge_from_prob(confidence))
    return max(edges) if edges else 0.0
```

### FACT

- `200` is the linear slope that turns a probability deviation into bps.
- `5.0` is a fixed cost deduction.
- Raw output is capped to [-100, 100] before subtracting cost.
- `confidence` is an alternative input, and the maximum is used.

### INFERENCE

The formula is mathematically equivalent to a symmetric ±100 bps binary payoff:

```text
E[return_bps] = p*100 + (1-p)*(-100)
              = (2p - 1)*100
              = (p - 0.5)*200
```

This is an implicit model assumption, not an empirical result.

### UNKNOWN

- Why 200 is correct for SOL.
- Why cost is exactly 5 bps.
- Whether this binary payoff model matches actual holding horizon or execution.

## 5. `min_edge_bps=8`

### FACT

- `src/sigforge/core/config/settings.py` defaults:
  `min_edge_bps: float = Field(default=8.0, ge=0)`
- `config/small_live/sigforge.yaml`:
  `alpha.min_edge_bps: 8`
- Initial introduction commit:
  `ac4778c Add Alpha OS with Freqtrade bridge, AlphaGate, and live alpha tracking.`
- `DEFAULT_COST_BPS` was also introduced in the same commit.

### UNKNOWN

No backtest, walk-forward, TCA, or empirical distribution evidence was found that justifies 8 bps.

## 6. Alpha Authority vs Runtime Alpha Gate

### FACT

`alpha_preflight.run_alpha_preflight` current output:

```text
passed=False
OK alpha_runtime_ready
OK force_open_false
FAIL alpha_registry_ready
FAIL authority_enhance_active
FAIL measured_edge_present
FAIL alpha_ref_present
FAIL decision_id_present
FAIL strategy_id_present
FAIL hypothesis_id_present
FAIL candidate_rank_present
FAIL direction_reason_present
FAIL sizing_rationale_present
FAIL data_provenance_present
FAIL universe_scan_completed
FAIL candidate_selection_completed
FAIL decision_provenance_completed
FAIL sizing_provenance_completed
FAIL attribution_readiness_completed
```

`data/small_live/model_governance` contains only `model_lifecycle.db`; no `alpha_registry.db`.

### FACT

Runtime Alpha Gate uses:

```python
authority_edge = authority_edge_bps(alpha_authority)
if authority_edge is not None:
    expected_edge_bps = authority_edge
else:
    expected_edge_bps = compute_expected_edge_bps(
        forecast.direction_prob,
        confidence=forecast.confidence,
    )
```

### FACT

Default `live_credible` profile:

```text
alpha_gate=True
alpha_runtime_enabled=False
decision_fusion_v0=False
universe_to_candidate_v0=False
```

### INFERENCE

In the default live-credible path, `alpha_authority` is not built because `alpha_runtime_enabled=False`. Therefore runtime Alpha Gate falls back to the L2 heuristic edge.

### ASSUMPTION

This is a governance/runtime semantic mismatch; whether it is intentionally allowed is a design question for Phase B.

## 7. L4 vs L2 Direction

### FACT — `e4b92490...`

Trace facts:

- L2 trend: flat
- L2 `direction_prob`: 0.4821346862256674
- L2 `confidence`: 0.5000451478580817
- L4 PM decision: `open_long`
- Alpha Gate: rejected
- Evaluation ledger:

```json
{
  "status": "rejected",
  "reason": "expected_edge_bps -5.0 below min_edge_bps 8.0",
  "expected_edge_bps": -4.990970428383652
}
```

### FACT

No L5 proposal/approval/OMS/fill was produced for this trace.

Decision ledger still contains:

- `PREDICTION`
- `TRADE_INTENT`

`TRADE_INTENT` has:

```text
alpha_ref=None
signal_ref=None
strategy_source=None
decision_provenance=None
```

### INFERENCE

The `TRADE_INTENT` ledger row is an analysis projection, not an authorized proposal. This can be misleading.

## 8. OpsGate Current State

### FACT

Direct read-only evaluation returned:

```text
phase1=go
phase2=no_go
final=no_go
reason=Phase 2 hard gate: valid_samples 1 < 50; soak 0.0d < 14d
```

Phase 2 checks:

```text
samples: fail, value=1, threshold=50
soak: fail, value=0.0, threshold=14
valid_ratio: pass, value=1.0
gap_p50: inconclusive
excess: inconclusive
decay: inconclusive
ft_health: skipped
```

### FACT

`min_live_samples=50` and `soak_days_target=14` are configured in `config/small_live/sigforge.yaml`.

### UNKNOWN

No evidence found proving 50 samples / 14 days are statistically required for first order.

## 9. HITL Gate Signature Mismatch

### FACT

`src/sigforge/application/hitl_gate.py`:

```python
def _default_preflight(app, symbol, profile):
    from sigforge.application.live_preflight import run_live_preflight
    return run_live_preflight(app, symbol, profile=profile)
```

`src/sigforge/application/live_preflight.py`:

```python
def run_live_preflight(*, config_dir, data_dir, environment=..., ...)
```

### INFERENCE

The default HITL preflight runner has a signature mismatch. If used without an injected runner, it should fail and report `preflight_error`.

## 10. Current Safety/Execution State

### FACT

`data/small_live/sigforge.db`:

```text
safety_state.state = normal
kill_switch = false
flatten_active = false

execution_truth_state.truth_verified = true
execution_truth_state.opens_blocked = false
execution_truth_state.reconciliation_pass = true
execution_truth_state.symbols_synced = ["SOL/USDT"]

risk_state.trusted = true
risk_state.mode = live
risk_state.equity_usdt = 120.0
risk_state.position_summary SOL/USDT = venue_size 0
risk_state.opens_blocked_by_risk = false
```

## 11. P0/P1/P2 Classification

### P0

No confirmed direct fund-loss or bypass path was found during Phase A.

The highest-risk issue to resolve in Phase B:

- Default runtime can use unvalidated L2 heuristic edge as production Alpha Gate edge, despite Alpha Authority/preflight being CLOSED.

### P1

- `direction_prob` is consumed as edge without SOL calibration/OOS evidence.
- `confidence` is consumed as edge and maxed with direction_prob.
- `min_edge_bps=8` has no found statistical basis.
- `DEFAULT_COST_BPS=5` is fixed and lacks TCA evidence.
- L4 action and L2/Alpha edge direction are not checked for consistency.
- Alpha Authority is not mandatory in default runtime path.
- HITL default preflight runner has a signature mismatch.
- `TRADE_INTENT` ledger projection is indistinguishable from an authorized proposal.

### P2

- Runtime Alpha Gate and preflight Alpha readiness use the same name with different semantics.
- Alpha Gate outcome is not written to decision ledger.
- Current SOL has no model lifecycle/artifact/OOS bucket report.
- OpsGate phase-2 gap/excess/decay are inconclusive but not surfaced as first-order blockers with independent evidence.

## 12. Phase B Design Questions

The Phase B contract must answer:

1. What qualifies as probability?
2. What qualifies as confidence?
3. What qualifies as measured edge?
4. Should `expected_edge_bps` continue to derive from `direction_prob`?
5. Should confidence be removed from expected edge?
6. If uncalibrated direction_prob is not allowed, what evidence makes it allowed?
7. How should `min_edge_bps` be derived from cost/spread/slippage/funding/latency/horizon/empirical return distribution?
8. Must L4 action and Alpha edge direction match?
9. Should Alpha Authority be mandatory for production live?
10. Are OpsGate 50 samples / 14 days justified?
11. Should first order be L2→L4→Alpha Gate, L2→Alpha/Edge→L4, or fused?
12. How must analysis intent, authorized proposal, approval, submitted order, and fill be separated in ledger/observability?

## 13. Phase A Checkpoint

Status: **STOP — Phase A complete.**

No implementation changes were made.

Next phase: Phase B — Production Alpha Contract design, pending this fact baseline acceptance.
