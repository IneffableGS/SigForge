# Binance USDT-M Pre-Live Order Feasibility Audit — small_live

**Date:** 2026-08-06 (Asia/Shanghai) · scan UTC: 2026-08-06T03:1xZ
**Mode:** read-only · **Scope:** no code / config / DB change, no order, no funding, no push/merge
**Profile reviewed:** `config/small_live` (`capital=100–200 USDT`, `max_position_pct=8%`,
`thin-capital` limits, `leverage ≤ 3x`, first-order cap ≤ 4 USDT)

## 1. Constraints used in the audit

| Constraint | Value | Source |
|---|---|---|
| Live equity band | [100, 200] USDT | `live_capital_min/max_usdt` |
| Max position pct | 8% of equity | `sigforge_risk.yaml: max_position_pct` |
| Max leverage | 3x | `sigforge_risk.yaml: max_leverage` |
| Thin-capital single-position notional | ≤ 100 USDT | `capital_thin_limits.max_position_notional_usdt` (not binding here) |
| Thin-capital total exposure | ≤ 200 USDT | `capital_thin_limits.max_total_exposure_usdt` (not binding for one order) |
| Thin-capital open orders | ≤ 3 | `capital_thin_limits.max_open_orders` (not binding for the first order) |
| First-order cap (authorization) | ≤ 4 USDT | user constraint |

**RiskGuard max allowed notional** for a single first order (from code:
`RiskEngine.pre/post_check` + `PortfolioEngine.size`):

```
notional = equity × size_pct × leverage
max      = equity × 8% × 3x  =  24 USDT (equity=100)  …  48 USDT (equity=200)
```

The thin-capital bounds (100 / 200 / 3) are looser than this for a single order and never bind.

## 2. Venue minimum formula

For each USDT-M PERPETUAL pair, from Binance `exchangeInfo` filters:

```
venue_min_notional = max(minQty × last_price, MIN_NOTIONAL)
```

Scan: **530** USDT-M PERPETUAL pairs with `status=TRADING` and a last price
(data from `fapiPublicGetExchangeInfo` + `fapiPublicGetTicker24hr`, 2026-08-06).

| Bucket | Count | Meaning |
|---|---|---|
| venue_min ≤ 4 USDT | **0** | No pair on Binance USDT-M can be ordered at ≤ 4 USDT |
| 4 < venue_min ≤ 48 | **529** | Executable interval non-empty under RiskGuard (min=5.0, max=20.0) |
| venue_min > 48 | **1** | BTCUSDT only (64.50 USDT) |

The floor across the entire USDT-M universe is **5.0 USDT** (`MIN_NOTIONAL=5` on 519 pairs;
5 pairs between 5 and 10; 5 pairs between 10 and 20 — e.g., ETHUSDT = 20; BTCUSDT = 50).

## 3. Executable interval

```
interval = [ venue_min_notional , RiskGuard_max ]
```

| equity | RiskGuard max | Interval non-empty? |
|---|---|---|
| 100 | 24 | yes for 529 pairs (venue_min ≤ 20), no for BTC (64.50) |
| 200 | 48 | yes for 529 pairs, no for BTC (64.50) |

## 4. BTC/USDT — quantitative non-executability

Current venue facts (BTCUSDT, USDT-M perpetual):

| Field | Value |
|---|---|
| last price | 64,503.9 USDT |
| minQty (`LOT_SIZE`) | 0.001 BTC |
| MIN_NOTIONAL | 50 USDT |
| tickSize | 0.10 USDT |
| 24h quote volume | ~$8.69B (liquidity is NOT the problem) |
| **venue_min_notional** | **max(0.001 × 64,503.9, 50) = 64.5039 USDT** |

Against the risk/capital bounds:

| Bound | Value | BTC gap |
|---|---|---|
| RiskGuard max @ equity 200 (8% × 3x) | 48 USDT | **64.50 − 48 = +16.50 USDT shortfall → interval EMPTY** |
| RiskGuard max @ equity 100 | 24 USDT | +40.50 USDT shortfall → interval EMPTY |
| First-order cap ≤ 4 USDT | 4 USDT | +60.50 USDT shortfall → impossible |
| Equity needed for BTC min @ 8% × 3x | 268.77 USDT | exceeds equity band [100, 200] |

**Conclusion:** BTC/USDT has no executable interval under ANY permitted parameter combination
(venue_min 64.50 > RiskGuard max 48 > first-order cap 4). Raising the cap, raising
`max_position_pct`, raising leverage, or raising the equity band would all be required —
every one of those reduces safety. BTC/USDT must be excluded from the first live order.

## 5. Candidate pairs with a non-empty executable interval

Liquid pairs with `venue_min = 5.0` (or 5.94 for BNB), top-of-book measured 2026-08-06:

| Pair | venue_min | RiskGuard window @ eq 100/200 | spread (bps) | top depth | 24h quote vol |
|---|---|---|---|---|---|
| SOLUSDT | 5.00 | [5.00, 24/48] | 1.36 | 5,234 SOL (~$384k) | ~$1.13B |
| XRPUSDT | 5.00 | [5.00, 24/48] | 0.96 | deep both sides | ~$473M |
| DOGEUSDT | 5.00 | [5.00, 24/48] | 1.44 | deep both sides | ~$198M |
| ADAUSDT | 5.00 | [5.00, 24/48] | 5.26 | deep both sides | ~$165M |
| BNBUSDT | 5.94 | [5.94, 24/48] | 0.17 | 6.45 BNB ask (~$3.8k) | ~$244M |
| 1000PEPEUSDT | 5.00 | [5.00, 24/48] | 0.35 | deep both sides | ~$105M |
| ETHUSDT | 20.00 | [20.00, 24/48] | 0.05 | deep | ~$7.2B |

All of these have ample depth for a 5–20 USDT order; spread is 0.05–5.3 bps.

## 6. Minimal adjustment options (no safety reduction)

1. **Revise the first-order cap from ≤4 to ≥5 USDT.** The ≤4 USDT cap is globally
   unsatisfiable on Binance USDT-M (venue floor = 5 USDT on every pair). Changing the cap
   to **5 USDT** does not reduce safety: 5 USDT ≤ 8% of the 100 USDT minimum equity (8 USDT),
   ≤ thin-capital single-position 100 USDT, ≤ total exposure 200 USDT, and unchanged
   equity band / leverage / kill / truth / quote / HITL gates.
2. **Select a liquid venue_min=5 pair** (e.g., SOL, XRP, DOGE, ADA, 1000PEPE) instead of
   BTC/USDT, with the first-order size inside [5, 24…48] USDT. This keeps every existing
   limit intact and produces a non-empty executable interval.
3. **Keep BTC/USDT only after parameter changes that reduce safety** (equity band to
   ≥ ~270 USDT and/or max_position_pct×leverage above 24%): not recommended and outside
   the "no safety reduction" constraint.

No config/code/database change was made to implement any option; these are decisions for
the operator/authorization, not this audit.

## 7. Caveats

- Prices and order books are point-in-time (scan at ~2026-08-06 03:1x UTC); the interval
  math shifts with price (BTC venue_min = max(0.001×price, 50) — always ≥50 USDT).
- Liquidity is measured by 24h quote volume + top-of-book depth; adequate for the
  5–20 USDT order sizes considered.
- The audit is informational; it is not a trading authorization, not an Alpha Validity /
  Profitability / Production claim.

---

CODE MODIFIED: NO · DATABASE MODIFIED: NO · ORDER: NO · FUNDING: NO · PUSH: NO · MERGE: NO
