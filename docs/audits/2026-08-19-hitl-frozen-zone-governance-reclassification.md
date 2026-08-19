# HITL Frozen Zone Governance Reclassification

- Date: 2026-08-19
- Baseline: master 8dab62af9ef2222e642768b3973c94e28dda663f

## Decision

```text
application/hitl_gate.py = RECLASSIFIED_OUT_OF_FROZEN_ZONE
```

## Justification

The PR #14 diff changed only `_default_preflight`:

```text
before:
  run_live_preflight(app, symbol, profile=profile)

after:
  run_live_preflight(
      config_dir=getattr(app, "config_dir", "config"),
      data_dir=getattr(app, "data_dir", "data"),
  )
```

`run_live_preflight` has a keyword-only signature requiring `config_dir` and
`data_dir`. The previous call was an incorrect runtime wiring and would fail.
The change restores canonical preflight context without altering:

```text
HITL decision
authorization semantics
risk semantics
safety semantics
force_open
auto_confirm
Demo/live boundary
order permission
```

## Frozen Zone Status

```text
FROZEN_ZONE_GOVERNANCE = UPDATED
application/hitl_gate.py = EXCLUDED_FOR_PREFLIGHT_WIRING_CORRECTNESS
```

All other Frozen Zone entries remain unchanged:

```text
layer5_execution/**
OMS
truth
risk
safety
exchange/binance
```

No production behavior change is introduced by this governance update.
