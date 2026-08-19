# Production Alpha Provider Boundary Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Implement Wave A–D so AlphaProvider, AlphaSignal, canonical Evidence Validation, AlphaEvidence, Alpha Authority, and AlphaGate form one fail-closed production boundary without changing Frozen Zone.

**Architecture:** Add canonical threshold defaults, make live AlphaGate fail-closed, introduce provider-owned `AlphaSignal` and system-owned `AlphaEvidence`, then replace the point-estimate `resolve_measured_edge` production path with a single CI-lower evidence validator.

**Tech Stack:** Python 3.11+, dataclasses, `typing.Protocol`, pytest, existing `evidence_pipeline` statistics.

---

## Baseline

```text
HEAD = 86a4317
branch = codex/production-alpha-first-order
canonical = src/sigforge/layer7_evolution/alpha/production_contract.py
PRODUCTION_MIN_EDGE_BPS = 22.0
PRODUCTION_CONSERVATIVE_TCA_BPS = 17.0
purge = 26
embargo = 6
certification = locked-OOS 95% CI lower >= 22 bps
```

## Frozen Zone

Wave A–D must not modify:

```text
src/sigforge/layer5_execution/**
src/sigforge/layer5_execution/oms.py
src/sigforge/layer5_execution/truth/**
src/sigforge/layer5_execution/risk/**
src/sigforge/layer5_execution/safety/**
src/sigforge/layer5_execution/exchange/binance.py
src/sigforge/application/hitl_gate.py
```

Per-Wave check:

```bash
git diff --name-only
git diff --check
```

If any Frozen Zone file appears, STOP.

---

# Wave A — Canonical Threshold Hygiene

## Task A1: Add failing canonical-default boundary tests

**Files:**
- Create: `tests/test_production_threshold_defaults.py`

- [ ] **Step 1: Write the failing test**

```python
from __future__ import annotations

from sigforge.layer7_evolution.alpha.authority import (
    AlphaAuthorityState,
    evaluate_alpha_authority,
)
from sigforge.layer7_evolution.alpha.measured_edge import resolve_measured_edge
from sigforge.layer7_evolution.alpha.readiness_authority import (
    evaluate_authority_readiness,
)


def _authority_green(edge_bps: float) -> dict:
    return {
        "integration_mode": "enhance",
        "eligible_signals": [object()],
        "alpha_ref": "alpha_1",
        "expected_edge_bps": edge_bps,
        "registry_state": "live",
        "health_ok": True,
        "decay_ok": True,
        "evidence_ok": True,
        "symbol_ok": True,
        "regime_ok": True,
        "sample_count": 60,
        "human_approved": True,
    }


def _readiness_green(edge_bps: float) -> dict:
    return {
        "state_machine_complete": True,
        "resolver_gating_ok": True,
        "gate_consumer_ok": True,
        "audit_binding_ok": True,
        "comparison_ok": True,
        "fail_closed_ok": True,
        "default_path_zero_change": True,
        "frozen_zone_zero_diff": True,
        "canonical_hygiene_ok": True,
        "expected_edge_bps": edge_bps,
        "edge_provenance": "real_validated",
        "human_approved": True,
        "integration_mode": "enhance",
    }


def _record(return_pct: float) -> dict:
    return {
        "hypothesis_id": "h1",
        "measurement_source": "measured",
        "sample_n": 20,
        "window_returns": [return_pct] * 20,
        "window_returns_source": "signal_bucket_mean_v0.1",
        "timestamp": "2026-08-10T00:00:00+00:00",
    }


def test_authority_default_is_canonical():
    assert evaluate_alpha_authority(**_authority_green(21.99)).state is AlphaAuthorityState.BLOCKED
    assert evaluate_alpha_authority(**_authority_green(22.0)).state is AlphaAuthorityState.ENHANCE_ACTIVE


def test_readiness_default_is_canonical():
    assert evaluate_authority_readiness(**_readiness_green(21.99)).evidence_ready is False
    assert evaluate_authority_readiness(**_readiness_green(22.0)).production_enablement_ready is True


def test_measured_edge_default_is_canonical():
    assert resolve_measured_edge(_record(0.002199), hypothesis_id="h1") is None
    edge = resolve_measured_edge(_record(0.0022), hypothesis_id="h1")
    assert edge is not None
    assert edge.edge_bps == 22.0
```

- [ ] **Step 2: Run test to verify it fails**

Run:

```bash
pytest tests/test_production_threshold_defaults.py -v
```

Expected: `test_authority_default_is_canonical`, `test_readiness_default_is_canonical`, and `test_measured_edge_default_is_canonical` FAIL because the default is still 8.0.

## Task A2: Change the three defaults

**Files:**
- Modify: `src/sigforge/layer7_evolution/alpha/authority.py`
- Modify: `src/sigforge/layer7_evolution/alpha/readiness_authority.py`
- Modify: `src/sigforge/layer7_evolution/alpha/measured_edge.py`

- [ ] **Step 1: Import the canonical constant**

In `authority.py`, after the existing typing import add:

```python
from sigforge.layer7_evolution.alpha.production_contract import PRODUCTION_MIN_EDGE_BPS
```

In `readiness_authority.py`, after `from typing import Any` add:

```python
from sigforge.layer7_evolution.alpha.production_contract import PRODUCTION_MIN_EDGE_BPS
```

In `measured_edge.py`, after `from typing import Any` add:

```python
from sigforge.layer7_evolution.alpha.production_contract import PRODUCTION_MIN_EDGE_BPS
```

- [ ] **Step 2: Replace the defaults**

In `authority.py`:

```python
    min_edge_bps: float = PRODUCTION_MIN_EDGE_BPS,
```

In `readiness_authority.py`:

```python
    min_edge_bps: float = PRODUCTION_MIN_EDGE_BPS,
```

In `measured_edge.py`:

```python
    min_edge_bps: float = PRODUCTION_MIN_EDGE_BPS,
```

## Task A3: Update legacy test fixtures

**Files:**
- Modify: `tests/test_alpha_authority_readiness.py`
- Modify: `tests/test_measured_edge.py`
- Modify: `tests/test_measured_edge_direction_binding.py`
- Modify: `tests/test_alpha_gate_authority.py`
- Modify: `tests/test_alpha_authority_from_resolved.py`
- Modify: `tests/test_alpha_authority_cli_e2e.py`
- Modify: `tests/test_alpha_authority_binding.py`

- [ ] **Step 1: Update readiness fixtures that expect 12.5 to pass by default**

In `tests/test_alpha_authority_readiness.py`, change `expected_edge_bps=12.5` to `expected_edge_bps=25.0` in these functions:

- `test_all_green_full_ready`
- `test_approval_missing_blocks_operational`
- `test_audit_only_blocks_operational`
- `test_to_dict_serializable`

Example:

```python
def test_all_green_full_ready() -> None:
    report = evaluate_authority_readiness(
        **_code_ok(),
        expected_edge_bps=25.0,
        edge_provenance="real_validated",
        human_approved=True,
        integration_mode="enhance",
    )
    assert report.production_enablement_ready is True
```

- [ ] **Step 2: Update measured-edge fixtures that expect 12.5 to pass by default**

In `tests/test_measured_edge.py`, change the default `window_returns` tuple in `_record` from `(0.00125,) * 20` to `(0.0025,) * 20` (25 bps), and change the default-argument expectation in `test_valid_measured_edge_resolves`:

```python
def _record(
    *,
    hypothesis_id: str = HYP,
    measurement_source: str = "measured",
    window_returns: tuple[float, ...] | None = (0.0025,) * 20,
    sample_n: int = 20,
    timestamp: str = "2026-08-10T00:00:00+00:00",
    window_returns_source: str = "signal_bucket_mean_v0.1",
) -> dict:
    ...
```

Change:

```python
    assert edge.edge_bps == pytest.approx(25.0)
```

Keep `test_edge_below_threshold_fails_closed` unchanged because it explicitly passes `min_edge_bps=8.0`.

- [ ] **Step 3: Update the latest-loader fixture in `test_measured_edge.py`**

In `test_load_latest_picks_measured_for_hypothesis`, change:

```python
        payload=_record(
            timestamp="2026-08-10T00:00:00+00:00",
            window_returns=(0.002,) * 20,
        ),
```

to:

```python
        payload=_record(
            timestamp="2026-08-10T00:00:00+00:00",
            window_returns=(0.0025,) * 20,
        ),
```

and change:

```python
    assert edge.edge_bps == pytest.approx(20.0)
```

to:

```python
    assert edge.edge_bps == pytest.approx(25.0)
```

- [ ] **Step 4: Preserve direction/horizon resolver tests with an explicit legacy threshold**

In `tests/test_measured_edge_direction_binding.py`, in `test_direction_and_horizon_are_preserved`, pass:

```python
        min_edge_bps=8.0,
```

to the `resolve_measured_edge` call.

- [ ] **Step 5: Preserve the gate-consumer integration test with an explicit legacy threshold**

In `tests/test_alpha_gate_authority.py`, in `test_production_path_gate_consumer_via_evaluate`, add `min_edge_bps=8.0` to both `evaluate_alpha_authority(...)` calls.

- [ ] **Step 6: Update production-path authority fixtures to canonical edge**

In `tests/test_alpha_authority_from_resolved.py`, change default `edge_bps` from
`12.5` to `25.0` in `_signal`, `_resolved_object`, and `_resolved_dict`, and
change the two success assertions from `assert result.edge_bps == 12.5` to
`assert result.edge_bps == 25.0`.

In `tests/test_alpha_authority_cli_e2e.py`, change default `edge_bps` from
`12.5` to `25.0` in `_signal` and `_resolved_dict`, and change
`assert result.edge_bps == 12.5` to `assert result.edge_bps == 25.0`.

In `tests/test_alpha_authority_binding.py`, change the default in `_provider`
from `edge_bps: float | None = 12.5` to `edge_bps: float | None = 25.0`, and
change `assert block["edge_bps"] == 12.5` in
`test_production_path_enhance_binds_intent_and_ledger` to
`assert block["edge_bps"] == 25.0`.

## Task A4: Run targeted tests

Run:

```bash
pytest tests/test_production_threshold_defaults.py tests/test_alpha_authority.py tests/test_alpha_authority_readiness.py tests/test_alpha_gate_authority.py tests/test_alpha_authority_from_resolved.py tests/test_alpha_authority_cli_e2e.py tests/test_alpha_authority_binding.py tests/test_measured_edge.py tests/test_measured_edge_direction_binding.py tests/test_production_min_edge_invariant.py -v
```

Expected: PASS.

## Task A5: Commit Wave A

```bash
git diff --name-only
git diff --check
git add src/sigforge/layer7_evolution/alpha/authority.py src/sigforge/layer7_evolution/alpha/readiness_authority.py src/sigforge/layer7_evolution/alpha/measured_edge.py tests/test_production_threshold_defaults.py tests/test_alpha_authority_readiness.py tests/test_alpha_gate_authority.py tests/test_alpha_authority_from_resolved.py tests/test_alpha_authority_cli_e2e.py tests/test_alpha_authority_binding.py tests/test_measured_edge.py tests/test_measured_edge_direction_binding.py
git commit -m "fix(alpha): use canonical production min-edge default"
```

Verify Frozen Zone files are absent from `git diff --name-only`.

---

# Wave B — AlphaGate Live Fail-Closed

## Task B1: Add failing live-missing-gate tests

**Files:**
- Create: `tests/test_alpha_gate_live_fail_closed.py`

- [ ] **Step 1: Write the failing test**

```python
from __future__ import annotations

from types import SimpleNamespace

from sigforge.application.decision_pipeline import run_alpha_gate
from sigforge.layer7_evolution.alpha.authority import (
    AlphaAuthorityDecision,
    AlphaAuthorityState,
)


def _forecast():
    return SimpleNamespace(
        direction_prob=0.9,
        confidence=0.9,
        forecast_return=0.01,
        quantiles={},
        trend="up",
    )


def _app():
    return SimpleNamespace(mode="live", alpha_gate=None, settings=None)


def _active_authority() -> AlphaAuthorityDecision:
    return AlphaAuthorityDecision(
        state=AlphaAuthorityState.ENHANCE_ACTIVE,
        allowed=True,
        alpha_ref="alpha_1",
        mode="enhance",
        edge_bps=25.0,
    )


def test_live_missing_gate_without_authority_denies():
    result = run_alpha_gate(
        _app(),
        "SOL/USDT",
        _forecast(),
        {"regime": "ranging", "decision": SimpleNamespace(action="open_long")},
    )
    assert result.allowed is False
    assert result.reason == "live alpha gate missing (fail-closed)"


def test_live_missing_gate_with_active_authority_denies():
    result = run_alpha_gate(
        _app(),
        "SOL/USDT",
        _forecast(),
        {"regime": "ranging", "decision": SimpleNamespace(action="open_long")},
        alpha_authority=_active_authority(),
    )
    assert result.allowed is False
    assert result.reason == "live alpha gate missing (fail-closed)"
```

- [ ] **Step 2: Run test to verify it fails**

Run:

```bash
pytest tests/test_alpha_gate_live_fail_closed.py -v
```

Expected: both tests FAIL because current code returns `allowed=True` for missing gate.

## Task B2: Add live fail-closed guard

**Files:**
- Modify: `src/sigforge/application/decision_pipeline.py`

- [ ] **Step 1: Insert the guard**

In `run_alpha_gate`, immediately after:

```python
    mode = str(getattr(app, "mode", "") or "")
```

Insert:

```python
    if mode.strip().lower() == "live" and getattr(app, "alpha_gate", None) is None:
        return AlphaGateResult(
            allowed=False,
            reason="live alpha gate missing (fail-closed)",
            expected_edge_bps=0.0,
        )
```

- [ ] **Step 2: Remove the now-dead inner live no-gate branch**

In the existing live branch, replace:

```python
        gate = getattr(app, "alpha_gate", None)
        if gate is None:
            return AlphaGateResult(
                allowed=True,
                reason="no_alpha_gate",
                expected_edge_bps=0.0,
            )
        return AlphaGateResult(
            allowed=False,
            reason="production live requires ENHANCE_ACTIVE measured edge",
            expected_edge_bps=0.0,
        )
```

with:

```python
        return AlphaGateResult(
            allowed=False,
            reason="production live requires ENHANCE_ACTIVE measured edge",
            expected_edge_bps=0.0,
        )
```

Leave the bottom non-live `gate is None` branch unchanged.

## Task B3: Run targeted tests

Run:

```bash
pytest tests/test_alpha_gate_live_fail_closed.py tests/test_alpha_edge_contract.py tests/test_alpha_gate_authority.py tests/test_alpha_gate_production_path.py tests/test_decision_pipeline.py tests/test_first_order_gate_chain_e2e.py -v
```

Expected: PASS.

## Task B4: Commit Wave B

```bash
git diff --name-only
git diff --check
git add src/sigforge/application/decision_pipeline.py tests/test_alpha_gate_live_fail_closed.py
git commit -m "fix(alpha): fail closed when live alpha gate is missing"
```

---

# Wave C — AlphaProvider, AlphaSignal, AlphaEvidence

## Task C1: Create AlphaSignal

**Files:**
- Create: `src/sigforge/layer7_evolution/alpha/signal_envelope.py`

- [ ] **Step 1: Write the file**

```python
from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class AlphaSignal:
    """Provider-owned pre-validation signal.

    This type deliberately has no certified, measured_edge_bps, ci_low, or
    evidence_fingerprints field. Providers must not produce AlphaEvidence.
    """

    alpha_ref: str
    provider_id: str
    strategy_id: str
    symbol: str
    horizon: int
    timestamp: str
    direction: str | None
    confidence: float | None
    predicted_edge_bps: float | None
    factors: dict[str, float]
    factor_ids: tuple[str, ...]
    data_provenance: dict[str, Any]
    produced_at: str
    hypothesis_id: str = ""
    model_id: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "alpha_ref": self.alpha_ref,
            "provider_id": self.provider_id,
            "strategy_id": self.strategy_id,
            "symbol": self.symbol,
            "horizon": self.horizon,
            "timestamp": self.timestamp,
            "direction": self.direction,
            "confidence": self.confidence,
            "predicted_edge_bps": self.predicted_edge_bps,
            "factors": dict(self.factors),
            "factor_ids": list(self.factor_ids),
            "data_provenance": dict(self.data_provenance),
            "produced_at": self.produced_at,
            "hypothesis_id": self.hypothesis_id,
            "model_id": self.model_id,
        }
```

## Task C2: Create AlphaEvidence

**Files:**
- Create: `src/sigforge/layer7_evolution/alpha/evidence_envelope.py`

- [ ] **Step 1: Write the file**

```python
from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class AlphaEvidence:
    """System-owned validated evidence envelope."""

    alpha_ref: str
    hypothesis_id: str
    edge_bps: float
    gross_edge_bps: float
    tca_bps: float
    net_edge_bps: float
    ci_low: float
    ci_high: float
    sample_count: int
    certified: bool
    derivation: str
    provenance: dict[str, Any]
    evidence_fingerprints: dict[str, str]
    validated_at: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "alpha_ref": self.alpha_ref,
            "hypothesis_id": self.hypothesis_id,
            "edge_bps": self.edge_bps,
            "gross_edge_bps": self.gross_edge_bps,
            "tca_bps": self.tca_bps,
            "net_edge_bps": self.net_edge_bps,
            "ci_low": self.ci_low,
            "ci_high": self.ci_high,
            "sample_count": self.sample_count,
            "certified": self.certified,
            "derivation": self.derivation,
            "provenance": dict(self.provenance),
            "evidence_fingerprints": dict(self.evidence_fingerprints),
            "validated_at": self.validated_at,
        }
```

## Task C3: Create AlphaProvider Protocol

**Files:**
- Create: `src/sigforge/layer7_evolution/alpha/provider_contract.py`

- [ ] **Step 1: Write the file**

```python
from __future__ import annotations

from typing import Protocol

from sigforge.layer7_evolution.alpha.signal_envelope import AlphaSignal


class AlphaProvider(Protocol):
    def __call__(
        self,
        symbol: str,
        horizon: int,
        regime: str,
    ) -> list[AlphaSignal]: ...
```

## Task C4: Add compatibility conversion on ProductionAlphaSignal

**Files:**
- Modify: `src/sigforge/layer7_evolution/alpha/signal_production.py`

- [ ] **Step 1: Add the conversion method**

Add this method inside `ProductionAlphaSignal`:

```python
    def to_alpha_signal(self):
        from sigforge.layer7_evolution.alpha.signal_envelope import AlphaSignal

        return AlphaSignal(
            alpha_ref=self.alpha_ref,
            provider_id=self.source,
            strategy_id=self.hypothesis_id,
            symbol=self.symbol,
            horizon=int(self.horizon),
            timestamp=self.produced_at,
            direction=self.bias,
            confidence=self.confidence,
            predicted_edge_bps=None,
            factors=dict(self.factors),
            factor_ids=tuple(self.factor_ids),
            data_provenance=dict(self.data_provenance),
            produced_at=self.produced_at,
            hypothesis_id=self.hypothesis_id,
            model_id=self.model_id,
        )
```

`predicted_edge_bps` stays `None` here so a provider-owned signal never carries a
measured/certified edge through this compatibility layer.

## Task C5: Add separation invariant tests

**Files:**
- Create: `tests/test_alpha_provider_envelopes.py`

- [ ] **Step 1: Write tests**

```python
from __future__ import annotations

from sigforge.layer7_evolution.alpha.evidence_envelope import AlphaEvidence
from sigforge.layer7_evolution.alpha.provider_contract import AlphaProvider
from sigforge.layer7_evolution.alpha.signal_envelope import AlphaSignal


def test_alpha_signal_has_no_certification_fields():
    signal = AlphaSignal(
        alpha_ref="a",
        provider_id="p",
        strategy_id="s",
        symbol="SOL/USDT",
        horizon=6,
        timestamp="2026-08-17T00:00:00Z",
        direction="long",
        confidence=0.5,
        predicted_edge_bps=None,
        factors={},
        factor_ids=(),
        data_provenance={},
        produced_at="2026-08-17T00:00:00Z",
    )
    assert not hasattr(signal, "certified")
    assert not hasattr(signal, "measured_edge_bps")
    assert not hasattr(signal, "ci_low")
    assert not hasattr(signal, "evidence_fingerprints")


def test_alpha_evidence_is_system_owned_immutable():
    evidence = AlphaEvidence(
        alpha_ref="a",
        hypothesis_id="h",
        edge_bps=22.0,
        gross_edge_bps=39.0,
        tca_bps=17.0,
        net_edge_bps=22.0,
        ci_low=22.0,
        ci_high=22.0,
        sample_count=60,
        certified=True,
        derivation="oos_aligned_forward_returns_ci_v1.0",
        provenance={"source": "alpha_validation"},
        evidence_fingerprints={"validation_trace_id": "trace-1"},
        validated_at="2026-08-17T00:00:00Z",
    )
    assert evidence.certified is True
    assert evidence.ci_low == 22.0


def test_provider_protocol_returns_alpha_signal():
    # Structural check only; no runtime wiring change in Wave C.
    assert hasattr(AlphaProvider, "__call__")
```

## Task C6: Run targeted tests

Run:

```bash
pytest tests/test_alpha_provider_envelopes.py tests/test_production_alpha_runtime.py tests/test_alpha_runtime_seam.py tests/test_alpha_runtime_resolver_wiring.py -v
```

Expected: PASS.

## Task C7: Commit Wave C

```bash
git diff --name-only
git diff --check
git add src/sigforge/layer7_evolution/alpha/signal_envelope.py src/sigforge/layer7_evolution/alpha/evidence_envelope.py src/sigforge/layer7_evolution/alpha/provider_contract.py src/sigforge/layer7_evolution/alpha/signal_production.py tests/test_alpha_provider_envelopes.py
git commit -m "feat(alpha): add provider signal and evidence envelopes"
```

---

# Wave D — Canonical Reusable Evidence Validation

## Task D0: Verify `window_returns` semantics before wiring

Read-only verification.

Run:

```bash
rg -n "def factor_ic_series_with_returns|def signal_ic_series_with_returns|return_pct" src/sigforge/layer7_evolution/alpha/measure.py
```

Expected evidence:

- `signal_ic_series_with_returns` builds `vals = [float(s.return_pct) ...]`.
- `factor_ic_series_with_returns` builds equal-weight `forward.values()` means.
- Neither path subtracts TCA.

Conclusion: `window_returns` is gross forward return in percent. The canonical
validator must convert percent to bps and subtract `PRODUCTION_CONSERVATIVE_TCA_BPS`.

If the executor finds any cost subtraction in these producers, STOP and report
the discrepancy; do not double-count TCA.

## Task D1: Persist horizon on ValidationEvidence

**Files:**
- Modify: `src/sigforge/layer7_evolution/alpha/memory.py`
- Modify: `src/sigforge/layer7_evolution/alpha/validation_runner.py`

- [ ] **Step 1: Add the field**

In `ValidationEvidence`, after `window_returns` add:

```python
    horizon: str = ""
```

- [ ] **Step 2: Populate it in `from_validation`**

Add keyword:

```python
        horizon: str = "",
```

and set in the returned dataclass:

```python
            horizon=horizon,
```

- [ ] **Step 3: Serialize and deserialize it**

In `ValidationEvidence.to_dict`, add:

```python
            "horizon": self.horizon,
```

In `_evidence_from_payload`, add:

```python
        horizon=str(payload.get("horizon", "")),
```

- [ ] **Step 4: Pass the source horizon from `run_validation`**

In `validation_runner.py`, in the `ValidationEvidence.from_validation(...)` call add:

```python
        horizon=source_spec.horizon,
```

## Task D2: Create canonical evidence validator

**Files:**
- Create: `src/sigforge/layer7_evolution/alpha/evidence_validation.py`

- [ ] **Step 1: Write the file**

```python
from __future__ import annotations

import math
from datetime import datetime, timezone
from typing import Any

from sigforge.layer7_evolution.alpha.evidence_envelope import AlphaEvidence
from sigforge.layer7_evolution.alpha.evidence_pipeline import _edge_stats
from sigforge.layer7_evolution.alpha.production_contract import (
    PRODUCTION_CONSERVATIVE_TCA_BPS,
    PRODUCTION_MIN_EDGE_BPS,
)

EDGE_DERIVATION = "oos_aligned_forward_returns_ci_v1.0"


def _finite_returns(record: dict[str, Any]) -> list[float] | None:
    raw = record.get("window_returns")
    if not isinstance(raw, list) or not raw:
        return None
    out: list[float] = []
    for value in raw:
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            return None
        number = float(value)
        if not math.isfinite(number):
            return None
        out.append(number)
    return out


def validate_alpha_evidence(
    record: dict[str, Any] | None,
    *,
    hypothesis_id: str,
    min_edge_bps: float = PRODUCTION_MIN_EDGE_BPS,
    tca_bps: float = PRODUCTION_CONSERVATIVE_TCA_BPS,
    min_samples: int = 10,
    max_age_days: int = 30,
    expected_horizon: str | None = None,
    require_fingerprint: bool = True,
) -> AlphaEvidence | None:
    if not record:
        return None
    if record.get("measurement_source") != "measured":
        return None
    if record.get("hypothesis_id") != hypothesis_id:
        return None

    returns = _finite_returns(record)
    if returns is None:
        return None

    source = record.get("window_returns_source")
    if not isinstance(source, str) or not source.strip():
        return None

    sample_n = int(record.get("sample_n") or 0)
    if sample_n < min_samples or len(returns) < min_samples:
        return None

    if expected_horizon is not None:
        record_horizon = str(record.get("horizon") or "")
        if not record_horizon or record_horizon != str(expected_horizon):
            return None

    timestamp = record.get("timestamp")
    if not isinstance(timestamp, str) or not timestamp.strip():
        return None
    try:
        parsed = datetime.fromisoformat(timestamp.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    if (datetime.now(timezone.utc) - parsed).total_seconds() > max_age_days * 86400.0:
        return None

    if require_fingerprint:
        fingerprint = record.get("_evidence_trace_id")
        if not isinstance(fingerprint, str) or not fingerprint.strip():
            return None
        fingerprints = {"validation_trace_id": fingerprint}
    else:
        fingerprints = dict(record.get("evidence_fingerprints") or {})

    returns_bps = [value * 10000.0 for value in returns]
    stats = _edge_stats(
        returns_bps,
        cost_bps=tca_bps,
        min_samples=min_samples,
        min_edge_bps=min_edge_bps,
    )
    if stats["edge_bps"] is None or stats["mean_return_bps"] is None:
        return None
    ci = stats["confidence_interval"]
    if not isinstance(ci, dict) or "low" not in ci or "high" not in ci:
        return None

    net_edge = float(stats["edge_bps"])
    gross_edge = float(stats["mean_return_bps"])
    return AlphaEvidence(
        alpha_ref=str(record.get("alpha_ref") or ""),
        hypothesis_id=hypothesis_id,
        edge_bps=round(net_edge, 4),
        gross_edge_bps=round(gross_edge, 4),
        tca_bps=float(tca_bps),
        net_edge_bps=round(net_edge, 4),
        ci_low=float(ci["low"]),
        ci_high=float(ci["high"]),
        sample_count=int(stats["sample_count"]),
        certified=bool(stats["certified"]),
        derivation=EDGE_DERIVATION,
        provenance={
            "record_kind": "alpha_validation",
            "measurement_source": "measured",
            "window_returns_count": len(returns),
            "window_returns_source": source,
            "validation_timestamp": timestamp,
            "derivation": EDGE_DERIVATION,
        },
        evidence_fingerprints=fingerprints,
        validated_at=datetime.now(timezone.utc).isoformat(),
    )
```

## Task D3: Add validator boundary tests

**Files:**
- Create: `tests/test_evidence_validation.py`

- [ ] **Step 1: Write tests**

```python
from __future__ import annotations

from sigforge.layer7_evolution.alpha.evidence_validation import validate_alpha_evidence


def _record(return_pct: float, **overrides) -> dict:
    record = {
        "hypothesis_id": "h1",
        "measurement_source": "measured",
        "sample_n": 60,
        "window_returns": [return_pct] * 60,
        "window_returns_source": "signal_bucket_mean_v0.1",
        "timestamp": "2026-08-10T00:00:00+00:00",
        "horizon": "6",
        "_evidence_trace_id": "trace-1",
    }
    record.update(overrides)
    return record


def test_certified_false_when_ci_low_below_22():
    evidence = validate_alpha_evidence(_record(0.0038), hypothesis_id="h1", expected_horizon="6")
    # gross 38 bps - 17 bps TCA = 21 bps net; constant returns => ci_low == 21
    assert evidence is not None
    assert evidence.certified is False


def test_certified_true_when_ci_low_at_22():
    evidence = validate_alpha_evidence(_record(0.0039), hypothesis_id="h1", expected_horizon="6")
    # gross 39 bps - 17 bps TCA = 22 bps net; constant returns => ci_low == 22
    assert evidence is not None
    assert evidence.certified is True

def test_invalid_evidence_fails_closed():
    assert validate_alpha_evidence(None, hypothesis_id="h1") is None
    assert validate_alpha_evidence(_record(0.0039, measurement_source="injected"), hypothesis_id="h1") is None
    assert validate_alpha_evidence(_record(0.0039, window_returns_source=""), hypothesis_id="h1") is None
    assert validate_alpha_evidence(_record(0.0039, _evidence_trace_id=""), hypothesis_id="h1") is None
    assert validate_alpha_evidence(_record(0.0039), hypothesis_id="h1", expected_horizon="12") is None
```

## Task D4: Switch production CLI to the validator

**Files:**
- Modify: `src/sigforge/cli/admin_alpha_commands.py`

- [ ] **Step 1: Replace the import**

In `cmd_alpha_produce`, replace the measured-edge import block with:

```python
        from sigforge.layer7_evolution.alpha.evidence_validation import (
            validate_alpha_evidence,
        )
        from sigforge.layer7_evolution.alpha.measured_edge import (
            load_latest_measured_validation,
        )
        from sigforge.layer7_evolution.alpha.production_contract import (
            PRODUCTION_CONSERVATIVE_TCA_BPS,
            PRODUCTION_MIN_EDGE_BPS,
        )
```

- [ ] **Step 2: Replace the resolver call**

Replace:

```python
        measured_edge = resolve_measured_edge(
            validation_record,
            hypothesis_id=getattr(args, "hypothesis_id", "ob_alpha_v1"),
            min_edge_bps=PRODUCTION_MIN_EDGE_BPS,
        )
        if measured_edge is None:
```

with:

```python
        measured_edge = validate_alpha_evidence(
            validation_record,
            hypothesis_id=getattr(args, "hypothesis_id", "ob_alpha_v1"),
            min_edge_bps=PRODUCTION_MIN_EDGE_BPS,
            tca_bps=PRODUCTION_CONSERVATIVE_TCA_BPS,
            expected_horizon=str(getattr(args, "horizon", 12)),
        )
        if measured_edge is None or not measured_edge.certified:
```

## Task D5: Update edge e2e expectations for TCA and CI-lower

**Files:**
- Modify: `tests/test_alpha_produce_edge_e2e.py`

- [ ] **Step 1: Make the success fixture gross enough after TCA**

Change `_seed_measured_validation` default:

```python
    mean_return: float = 0.0045,
```

Add `horizon` to the seeded payload:

```python
            "horizon": "12",
```

- [ ] **Step 2: Update success expectations**

Change:

```python
    assert payload["signal"]["expected_edge_bps"] == 25.0
    assert payload["measured_edge"]["edge_bps"] == 25.0
    assert payload["measured_edge"]["derivation"] == "oos_window_returns_mean_v0.1"
```

to:

```python
    assert payload["signal"]["expected_edge_bps"] == 28.0
    assert payload["measured_edge"]["edge_bps"] == 28.0
    assert payload["measured_edge"]["derivation"] == "oos_aligned_forward_returns_ci_v1.0"
```

Change:

```python
    assert authority.edge_bps == 25.0
```

to:

```python
    assert authority.edge_bps == 28.0
```

- [ ] **Step 3: Add a TCA-driven negative case**

Add:

```python
def test_edge_from_evidence_fails_closed_gross_edge_below_22_after_tca(
    tmp_path, capsys
) -> None:
    _seed_measured_validation(tmp_path, mean_return=0.0025)
    rc, payload = _produce(tmp_path, capsys, edge_from_evidence=True)
    assert rc == 1
    assert payload["signal"] is None
```

## Task D6: Mark legacy resolver deprecated

**Files:**
- Modify: `src/sigforge/layer7_evolution/alpha/measured_edge.py`

- [ ] **Step 1: Update the docstring**

Replace the first line of the module docstring with:

```python
"""DEPRECATED point-estimate measured-edge resolver.

Production certification now uses ``evidence_validation.validate_alpha_evidence``.
This module remains only for legacy compatibility until all callers migrate.
"""
```

Do not delete `resolve_measured_edge`.

## Task D7: Add final end-to-end invariant tests

**Files:**
- Create: `tests/test_alpha_provider_end_to_end_invariants.py`

- [ ] **Step 1: Write tests**

```python
from __future__ import annotations

from types import SimpleNamespace

from sigforge.application.decision_pipeline import run_alpha_gate
from sigforge.layer7_evolution.alpha.authority import (
    AlphaAuthorityState,
    evaluate_alpha_authority,
)
from sigforge.layer7_evolution.alpha.evidence_validation import validate_alpha_evidence


def _authority_green(edge_bps: float | None) -> dict:
    return {
        "integration_mode": "enhance",
        "eligible_signals": [object()],
        "alpha_ref": "alpha_1",
        "expected_edge_bps": edge_bps,
        "registry_state": "live",
        "health_ok": True,
        "decay_ok": True,
        "evidence_ok": True,
        "symbol_ok": True,
        "regime_ok": True,
        "sample_count": 60,
        "human_approved": True,
    }


def _record(return_pct: float) -> dict:
    return {
        "hypothesis_id": "h1",
        "measurement_source": "measured",
        "sample_n": 60,
        "window_returns": [return_pct] * 60,
        "window_returns_source": "signal_bucket_mean_v0.1",
        "timestamp": "2026-08-10T00:00:00+00:00",
        "horizon": "6",
        "_evidence_trace_id": "trace-1",
    }


def test_no_certified_evidence_blocks_authority():
    result = evaluate_alpha_authority(**_authority_green(None))
    assert result.state is AlphaAuthorityState.BLOCKED


def test_ci_low_below_22_blocks_evidence():
    evidence = validate_alpha_evidence(_record(0.0038), hypothesis_id="h1", expected_horizon="6")
    assert evidence is not None
    assert evidence.certified is False


def test_ci_low_at_22_certifies_but_authority_requires_full_conditions():
    evidence = validate_alpha_evidence(_record(0.0039), hypothesis_id="h1", expected_horizon="6")
    assert evidence is not None
    assert evidence.certified is True
    result = evaluate_alpha_authority(**_authority_green(evidence.edge_bps))
    assert result.state is AlphaAuthorityState.ENHANCE_ACTIVE


def test_legacy_8_bps_cannot_bypass_authority():
    result = evaluate_alpha_authority(**_authority_green(12.0))
    assert result.state is AlphaAuthorityState.BLOCKED


def test_live_missing_alpha_gate_denies():
    app = SimpleNamespace(mode="live", alpha_gate=None, settings=None)
    forecast = SimpleNamespace(
        direction_prob=0.9,
        confidence=0.9,
        forecast_return=0.01,
        quantiles={},
        trend="up",
    )
    result = run_alpha_gate(
        app,
        "SOL/USDT",
        forecast,
        {"regime": "ranging", "decision": SimpleNamespace(action="open_long")},
    )
    assert result.allowed is False
```

## Task D8: Run targeted tests

Run:

```bash
pytest tests/test_evidence_validation.py tests/test_alpha_produce_edge_e2e.py tests/test_alpha_produce_cli.py tests/test_alpha_provider_end_to_end_invariants.py tests/test_measured_edge.py tests/test_measured_edge_direction_binding.py tests/test_production_min_edge_invariant.py -v
```

Expected: PASS.

## Task D9: Commit Wave D

```bash
git diff --name-only
git diff --check
git add src/sigforge/layer7_evolution/alpha/memory.py src/sigforge/layer7_evolution/alpha/validation_runner.py src/sigforge/layer7_evolution/alpha/evidence_validation.py src/sigforge/layer7_evolution/alpha/measured_edge.py src/sigforge/cli/admin_alpha_commands.py tests/test_evidence_validation.py tests/test_alpha_produce_edge_e2e.py tests/test_alpha_provider_end_to_end_invariants.py
git commit -m "feat(alpha): add canonical ci-lower evidence validation"
```

Verify no `src/sigforge/layer5_execution/**` or `src/sigforge/application/hitl_gate.py`
entry appears in `git diff --name-only`.

---

# Final Verification

After all four Waves:

```bash
git status --short
git diff --check
rg -n "min_edge_bps: float = 8.0" src/sigforge/layer7_evolution/alpha
rg -n "resolve_measured_edge" src/sigforge
```

Expected:

- No `min_edge_bps: float = 8.0` in production Alpha source.
- `resolve_measured_edge` only remains as a deprecated definition and legacy
  tests; no production CLI caller remains.
- `docs/audits/2026-08-16-min-edge-certification-semantics-audit.md` remains
  untracked and is not added.

No push. No PR. No approval/confirm/submit/execute. No trading.

---

# Self-Review Notes

- Wave A covers the three legacy defaults.
- Wave B covers both `run_alpha_gate` fail-open branches with one early guard.
- Wave C creates `AlphaSignal`/`AlphaEvidence`/`AlphaProvider` and keeps
  `ProductionAlphaSignal` as a compatibility layer with no self-certification.
- Wave D first confirms gross semantics, then adds a single CI-lower validator,
  switches the CLI, and keeps the legacy resolver deprecated.
- End-to-end invariants cover no evidence, CI lower < 22, provider edge,
  threshold boundary, and live missing gate.
- Frozen Zone files are never in the file lists.
