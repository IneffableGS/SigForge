# Legacy Symbol Opportunity Authority Retirement

- Date: 2026-08-19
- Branch: `codex/production-alpha-first-order`
- Baseline HEAD: `82e360b`

## Result

```text
LEGACY_RETIREMENT = COMPLETE
LEGACY_SYMBOL_OPPORTUNITY_AUTHORITY = RETIRED
CANDIDATE_OPPORTUNITY_AUTHORITY = YES
CANDIDATE_CONTROL_EFFECTIVE = YES
DUAL_PRODUCTION_OPPORTUNITY_PATH = NO
DEMO_SOAK_PATH = PRESERVED
```

## Change

`TradeService.trade` now requires candidate selection in normal live mode:

```text
mode == live
AND force_open == false
AND candidate_selection is None
=> BLOCKED
```

`candidate_mainline_blocks_execution` no longer allows a candidate-less
normal-live fallback.

Demo/soak operational mode (`force_open=true` or non-live) is unchanged.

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
