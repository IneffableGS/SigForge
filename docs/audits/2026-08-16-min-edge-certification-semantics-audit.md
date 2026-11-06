# min_edge_bps / certified / Authority — Full-Chain Read-Only Audit

Date: 2026-08-16
HEAD: `2def024`
Mode: read-only

## Machine Verdict

```text
CERTIFICATION_SEMANTICS = BYPASS
NEXT_ACTION = CONTRACT_FIX_REQUIRED
```

## Summary

The evidence-certification path now uses the frozen `22.0 bps` threshold, but
the Authority and runtime AlphaGate paths still use legacy/default `8.0 bps`.
This is not a benign legacy-only situation: if Alpha Authority is enabled with
a measured edge between 8 and 22 bps, the runtime gate can accept it, bypassing
the frozen 22 bps production contract.

## Threshold Definitions

### Frozen production evidence certification

```text
min_edge_bps = 22.0
```

Used correctly by:

- `src/sigforge/layer7_evolution/alpha/evidence_pipeline.py`
  - `compute_measured_edge(..., min_edge_bps=22.0)`
  - `_edge_stats(..., min_edge_bps)`
- `src/sigforge/layer7_evolution/alpha/research_pipeline.py`
  - `evaluate_locked_oos` certifies only when CI lower >= 22.0

### Legacy runtime/default thresholds

```text
min_edge_bps = 8.0
```

Found in:

- `src/sigforge/core/config/settings.py:188`
  - `AlphaSettings.min_edge_bps` default `8.0`
- `config/small_live/sigforge.yaml:237`
  - `alpha.min_edge_bps: 8`
- `config/sigforge.yaml:256`
  - `alpha.min_edge_bps: 8`
- `src/sigforge/layer7_evolution/alpha/gate.py:77`
  - runtime AlphaGate uses `self._settings.min_edge_bps`
- `src/sigforge/layer7_evolution/alpha/authority.py:143`
  - `evaluate_alpha_authority(min_edge_bps=8.0)`
- `src/sigforge/layer7_evolution/alpha/readiness_authority.py:68`
  - `evaluate_authority_readiness(min_edge_bps=8.0)`
- `src/sigforge/layer7_evolution/alpha/measured_edge.py:83`
  - `resolve_measured_edge(min_edge_bps=8.0)`
- `src/sigforge/cli/admin_alpha_commands.py:1770`
  - `alpha-produce --edge-from-evidence` defaults to `8.0`

## Call Chains

### Evidence certification path

```text
evidence_pipeline.compute_measured_edge
  -> _edge_stats(min_edge_bps=22.0)
  -> certified = CI lower >= 22.0
```

This path is now CONSISTENT with the frozen contract.

### Runtime Authority path

```text
runtime_factory.evaluate_authority_from_resolved
  -> authority.evaluate_alpha_authority(...)
       no min_edge_bps passed -> default 8.0
  -> authority_edge_bps(ENHANCE_ACTIVE)
  -> decision_pipeline.run_alpha_gate
  -> AlphaGate.allow(expected_edge_bps, settings.alpha.min_edge_bps=8.0)
```

This path can accept an authority edge >= 8 bps but < 22 bps.

### Legacy measured-edge production CLI path

```text
admin_alpha_commands.cmd_alpha_produce
  -> measured_edge.resolve_measured_edge(...)
       min_edge_bps default or CLI default = 8.0
  -> producer.produce(expected_edge_bps)
```

This path can also produce evidence with a threshold lower than the frozen
certification threshold.

## Danger Classification

### CONFIRMED BYPASS

Runtime AlphaGate + Alpha Authority still use 8 bps. If an authority edge is
between 8 and 22 bps, the production runtime path can accept it even though
the frozen measured-edge certification requires >= 22.

Current mitigating fact:

- Alpha Authority is currently CLOSED.
- `alpha_runtime_enabled=false` in the current `live_credible` profile.
- `FIRST_ORDER_AUTHORIZATION` remains BLOCKED.

But the semantic bypass exists in code/config and would become active if
Authority is enabled without also fixing these thresholds.

### CONTRACT DRIFT

`authority.py`, `readiness_authority.py`, `measured_edge.py`, and all shipped
configs still default to 8.0. This is inconsistent with the frozen 22.0
production evidence criterion.

### SAFE / BENIGN LEGACY

None of the legacy 8.0 defaults are safe for production authorization; they are
only benign while authority is not active.

## Frozen Zone / Safety

No files were modified in this audit.

```text
No code/config changes.
No authority writes.
No approval/order.
No real trade.
No push/PR.
```

## Current Gate State

```text
FIRST_ORDER_AUTHORIZATION = BLOCKED
FIRST_ORDER_READY = NOT_READY
```

## Minimum Required Fixes

Do not apply in this audit. Required future contract fix:

1. Make production Authority evaluation use `min_edge_bps=22.0`.
2. Make `resolve_measured_edge` production callers use `min_edge_bps=22.0`.
3. Make runtime AlphaGate use the frozen `22.0` for production live, or remove
   the legacy config override path for production live.
4. Update `readiness_authority` to use the same canonical 22.0 threshold.
5. Add a regression test proving an edge in `[8,22)` cannot pass Authority or
   AlphaGate in production live.

## Final Verdict

```text
CERTIFICATION_SEMANTICS = BYPASS
NEXT_ACTION = CONTRACT_FIX_REQUIRED
```
