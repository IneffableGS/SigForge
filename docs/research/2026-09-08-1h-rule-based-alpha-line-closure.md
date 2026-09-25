# SigForge — 1H Rule-Based Alpha Line Closure Record

- Date (UTC): 2026-09-08
- HEAD: `c18d5fa`
- Phase: RESEARCH GOVERNANCE CLOSURE

## Decision

```text
1H RULE-BASED ALPHA LINE = CLOSED
```

Human decision: `AUTHORIZE CLOSE 1H RULE-BASED ALPHA LINE`

## Evidence

### Experiment 1 — single-symbol SOLUSDT

- Artifact: `docs/research/2026-09-08-experiment-1-1h-core-alpha-results.md`
- Simple 1H rule families (momentum / trend / z-score mean reversion / breakout),
  horizons {1,4,12}, net of fee+slippage+realized funding, fixed
  TRAIN/VALIDATION/OOS:
  - Did **not** demonstrate robust net-of-cost OOS alpha.
  - SOL z-score@12H showed weak positive OOS but failed parameter-neighborhood
    and regime stability.

### Experiment 1B — multi-symbol BTCUSDT/ETHUSDT/SOLUSDT

- Artifacts:
  - `docs/research/2026-09-08-experiment-1b-multisymbol-preregistration.md`
  - `docs/research/2026-09-08-experiment-1b-multisymbol-results.md`
  - `data/experiment1b_research/audit.json`
  - `data/experiment1b_research/results.json`
- Data quality: PASS for all three symbols (51,892 bars each, no missing /
  duplicates / OHLC invalid / funding duplicates).
- Independent verification from `results.json`:
  - 14 family-params × 3 horizons × 3 symbols = 126 family-horizon-symbol cells
  - cells with Validation>0 and OOS>0 = 3
    - `zscore_24@12H` → SOLUSDT only
    - `zscore_48@12H` → SOLUSDT only
    - `breakout_48@4H` → ETHUSDT only
  - cross-symbol replicated positive cells (≥2 symbols) = **0**
- Parameter stability: not established.
- Regime stability: not established (e.g., SOL zscore@12H +0.085% in 2026 H1,
  −0.132% in H2).
- Net of costs: not positive; OOS: not robust.

## Classification

```text
NO ROBUST EDGE
```

Isolated positive observations exist (SOL z-score@12H, ETH breakout_48@4H),
but they fail cross-symbol, neighborhood, and/or regime stability
requirements. They are **not** candidate alpha, weak alpha, or promising alpha.

## Non-Conclusion

```text
This does NOT prove that no crypto alpha exists.
It closes only this specific simple 1H rule-based hypothesis line
(Experiment 1 / Experiment 1B).
```

## Governance

```text
No production promotion
No Layer5 changes
No execution changes
No listener activation
No trading
No parameter relaxation
No post-hoc feature addition
No ML rescue
No modification of Experiment 1/1B parameters, results.json, audit.json,
or cost/split/horizon/universe assumptions
```

## Future Research Boundary

```text
1B-3 Broader Features      = NOT AUTHORIZED
1B-4 Cross-Sectional       = NOT AUTHORIZED
1B-5 ML / AI               = NOT AUTHORIZED

All require a new explicit Human Gate.
```

## Current Research State

```text
Experiment 1     = CLOSED
Experiment 1B    = CLOSED
1H Rule-Based    = CLOSED
Experiment 0     = KEEP / IMMUTABLE
Phase 8.1C       = HOLD
Production       = UNCHANGED
Execution        = UNCHANGED
Mainnet          = NO TRADING
```

## Artifacts Referenced

```text
docs/research/2026-09-08-experiment-1-1h-core-alpha-preregistration.md
docs/research/2026-09-08-experiment-1-1h-core-alpha-results.md
docs/research/2026-09-08-experiment-1b-multisymbol-preregistration.md
docs/research/2026-09-08-experiment-1b-multisymbol-results.md
data/experiment1b_research/audit.json
data/experiment1b_research/results.json
```
