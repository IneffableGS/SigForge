# Personal Live Trading MVP — WP Checklist

**Plan:** `docs/superpowers/plans/2026-07-19-personal-live-trading-mvp.md`  
**Spec:** `docs/superpowers/specs/2026-07-19-personal-live-trading-mvp-design.md`

## Baseline (T0) — must stay green every WP

```bash
pytest tests/integration/test_wp_g01b_golden_chain.py tests/integration/test_pew_exit_smoke.py tests/test_pew0_intent_wiring.py tests/test_pew1_outcome_wiring.py -q
```

**Constraints:** G01-B Golden and PEW boundaries unchanged; `PAPER_SPINE_ON` acceptance profile unchanged; all MVP flags default OFF unless a WP explicitly enables one.

## WP-00 — Baseline Freeze & Flag Scaffold

| Item | Status |
|------|--------|
| T0 green | Record in WP report |
| MVP flags in `ExecutionSettings` (default `False`) | WP-00 |
| `config/sigforge.yaml` commented examples only | WP-00 |
| `tests/integration/flags.py` `LIVE_MVP_EXECUTION_FLAGS` | WP-00 |
| Default `SigForgeSettings` assertion test | WP-00 |

**Rollback:** Keep all `execution.*_v0` flags `false` (or omit); no runtime behavior change.

## Feature flags (`execution.*`, default OFF)

| Flag | WP |
|------|-----|
| `mode_runtime_v0` | WP-01 |
| `execution_quote_v0` | WP-01 |
| `kill_switch_v0` | WP-01 / WP-05 |
| `oms_lifecycle_v0` | WP-02 |
| `outcome_lifecycle_v0` | WP-02 |
| `fill_immutable_v0` | WP-03 |
| `approval_expired_v0` | WP-04 |
| `risk_guard_v0` | WP-05 |
| `adapter_idempotency_v0` | WP-07 |
| `recovery_v0` | WP-08 |
| `strategy_port_v0` | WP-09 |

## Later gates (from plan)

- **T1+:** per-WP integration tests (see plan § WP-01..WP-10)
- **MVP Exit:** T2 + T4 + T5 + T6 (Spec §5.5)
