# WP-05 Report: RiskGuard · PositionSizer · Kill Switch

**Date:** 2026-07-19  
**Branch:** `feat/personal-live-trading-mvp`  
**Worktree:** `D:\SigForge\.worktrees\personal-live-trading-mvp`  
**Status:** DONE  
**BASE:** `830964f`

## Follow-up (review fix)

**Finding:** `_overlay_trading_state` forced `trading_halted=False` when overlaying TradingContext, wiping circuit-breaker halt so OPEN_* incorrectly passed when Context was NORMAL.

**Fix:** Merge halt sources — `kill_switch` OR `RiskContext.trading_halted` OR `trading_state==HALTED` → effective HALTED. Do not clear `trading_halted` on overlay. Default OFF path unchanged.

**Regression:** `test_circuit_breaker_halt_not_wiped_by_normal_trading_context`; also `test_kill_switch_allows_close`.

**Verify:** 40 passed (same suite as below).

## Summary

WP-05 separates qualification (RiskGuard) from sizing (PositionSizer), enforces `TradingContext.kill_switch` / `trading_state`, and binds `ExecutionQuote.quote_id` into post/sizing when flags are ON. Default OFF preserves the legacy risk path (G01-B / PEW T0 green).

## Deliverables

| File | Action |
|------|--------|
| `src/sigforge/layer5_execution/risk/guard.py` | Created — RiskGuard facade (pre/post veto only) |
| `src/sigforge/layer5_execution/portfolio/engine.py` | Modified — PositionSizer role; quote price + quote_id binding |
| `src/sigforge/layer5_execution/portfolio/__init__.py` | Modified — export PositionSizer |
| `src/sigforge/layer5_execution/pipeline.py` | Modified — flag ON spine: pre → Approval → size → post |
| `src/sigforge/layer5_execution/risk/engine.py` | Unchanged rule bodies — Guard reuses engine + `evaluate_trading_state_rules` |
| `src/sigforge/contracts/policy.py` | Modified — optional `PortfolioSizingResult.quote_id` |
| `src/sigforge/application/factory.py` | Modified — pass risk_guard / kill_switch / execution_quote flags |
| `tests/test_risk_guard_kill_switch.py` | Created |
| `tests/test_position_sizer_uses_execution_quote.py` | Created |

## Semantics

| Component | Does | Does not |
|-----------|------|----------|
| RiskGuard | pre/post qualification; kill/HALTED hard-reject opens; REDUCING reduce/close only; quote_id required when `execution_quote_v0` + `allow_real_order` | size math |
| PositionSizer | authorized quantity; binds `quote_id` / uses quote price when `execution_quote_v0` | veto / HITL |

## Flag behavior

| Flag | OFF (default) | ON |
|------|---------------|-----|
| `risk_guard_v0` | Legacy `risk_engine.pre_check` path | RiskGuard.pre → Approval → PositionSizer → RiskGuard.post |
| `kill_switch_v0` | TradingContext.kill_switch ignored | kill_switch / HALTED reject opens; REDUCING allow close/reduce |
| `execution_quote_v0` | Sizer uses `RiskContext.current_price`; no quote_id bind | Sizer uses ExecutionQuote; post rejects missing quote_id when `allow_real_order` |

**Rollback:** `risk_guard_v0=false` + `kill_switch_v0=false` + `execution_quote_v0=false`.

## Tests

```bash
pytest tests/test_risk_guard_kill_switch.py \
  tests/test_position_sizer_uses_execution_quote.py \
  tests/integration/test_wp_g01b_golden_chain.py \
  tests/integration/test_pew_exit_smoke.py \
  tests/test_pew0_intent_wiring.py tests/test_pew1_outcome_wiring.py \
  tests/test_live_mvp_flags_default_off.py -q
```

**Result:** 40 passed

Coverage:
- [x] T1: kill / HALTED hard rejects opens (auditable reason codes)
- [x] REDUCING rejects open, allows CLOSE
- [x] Circuit-breaker `trading_halted` preserved under NORMAL TradingContext overlay
- [x] kill_switch allows CLOSE (opens still rejected)
- [x] kill_switch_v0 OFF ignores TradingContext.kill_switch
- [x] PositionSizer binds quote_id; uses quote price when flag ON
- [x] post/sizing missing quote_id + allow_real_order → reject
- [x] pipeline risk_guard_v0 + kill → no approval / no auto execute
- [x] T0 green (G01-B / PEW / flags default OFF)

## Self-Review

| Check | Result |
|-------|--------|
| Default OFF = G01-B identical | Pass — T0 green |
| RiskGuard ≠ sizing | Pass — no size API on Guard |
| PositionSizer ≠ veto | Pass — no pre/post on Sizer |
| Rule bodies not duplicated | Pass — reuses engine + `evaluate_trading_state_rules` |
| PEW publish entry unchanged | Pass |
| No FullStore / Replay / AI / FT main path | Pass |

## Concerns

- TradingContext / ExecutionQuote are light-injected on pipeline (`pipe.trading_context` / `pipe.execution_quote`); ModeRuntime assembly is WP-06.
- When `risk_guard_v0` ON without `policy_spine_v1`, auto path still uses `_route_execution` (legacy OMS intent path) after Guard size/post — intentional until live OrderCommand coupling expands.
