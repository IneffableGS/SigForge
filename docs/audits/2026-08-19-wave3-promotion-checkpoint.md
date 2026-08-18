# Wave 3 — Candidate Mainline Promotion

- Date: 2026-08-19
- Branch: `codex/production-alpha-first-order`
- Baseline HEAD: `a5465e5`

## Result

```text
P1_ROOT_CAUSE = candidate opportunity authority incorrectly conflated with operational execution mode
P1_RESOLVED = YES
OPPORTUNITY_AUTHORITY = CANDIDATE (for normal live production)
OPERATIONAL_MODE_AUTHORITY = ModeRuntime / build_demo_app (preserved)
CANDIDATE_CONTROL_EFFECTIVE = YES (normal live path only)
NORMAL_PRODUCTION_MAINLINE = CANDIDATE_LEVEL
LEGACY_SYMBOL_AUTHORITY = PRESENT (not yet retired)
DUAL_PRODUCTION_OPPORTUNITY_PATH = YES (legacy still present)
DEMO_SOAK_PATH = PRESERVED
```

## Boundary

`candidate_mainline_blocks_execution` scopes Candidate control to:

```text
mode == live
AND force_open == false
AND candidate_selection exists
AND authorization != READY
```

Demo/soak operational mode (`force_open=true` or non-live mode) is not blocked by
the Candidate opportunity path.

## Safety

```text
22 bps = unchanged
statistical contract = unchanged
production safety = unchanged
FROZEN_ZONE = ZERO_DIFF
REAL_TRADING = NO
PUSH = NO
PR = NO
```

## Not Started

```text
LEGACY_RETIREMENT = NOT_STARTED
UNIVERSE_EXPANSION = NOT_STARTED
```
