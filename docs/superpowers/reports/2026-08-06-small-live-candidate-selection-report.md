# Small-Live Candidate Selection Report — 2026-08-06

**Branch:** `codex/small-live-experiment` @ `016849d`
**Profile:** `config/small_live` + isolated replica of `data/small_live`
**Constraints unchanged:** RiskGuard, safety flags, HITL, capital band 100–200 USDT,
`max_position_pct=8%`, `max_leverage=3x`, first-order cap ≤ 4 USDT (NOT modified).

**Red lines honored:** NO CODE CHANGE / NO CONFIG CHANGE / NO DB CHANGE / NO FUNDING /
NO ORDER / NO PUSH / NO MERGE. All analysis writes were confined to a temporary replica
under `%TEMP%`; repo databases, `config/small_live`, and git working tree were not modified
(verified: `data/small_live` mtimes unchanged; `git status` shows only pre-existing docs).

## Method (read-only, full chain per candidate)

For each candidate the exact trade-path analysis chain was executed
(`AnalyzeService.analyze`, profile=`live_credible`, `data_gate_path=trade_open`, horizon=6):

```
data gate → regime → forecast (heuristic/structural/ml-direction/kronos-small)
→ alpha gate → council (L4) → decision
```

- ml-direction artifacts for the 10 alt candidates were trained **inside the temp replica**
  (operational readiness step equivalent; no repo artifact changes).
- LLM configuration loaded from the repo `.env` via in-process env injection; no secret
  printed or logged.
- No gate bypassed, no score manipulated; outputs are verbatim from the chain.

## Candidate universe

From the Binance USDT-M feasibility audit: all pairs with `venue_min_notional ≤ 10 USDT`
and high liquidity. Evaluated: the 5 named candidates (SOL, XRP, DOGE, ADA, 1000PEPE)
plus the next 5 by liquidity (BNB, HYPE, ZEC, UNI, LTC).

## Per-candidate full-chain results

| # | Candidate | data_gate (core/ctx) | regime | forecast (trend, dir_prob, conf) | alpha edge bps | council (key votes) | decision | intent |
|---|-----------|---|--------|--------|--------|--------|--------|---|
| 1 | SOL/USDT | **allow** (88/90) | event_risk | flat, 0.636, 0.747 | 44.5 | technical L .95, trend L .95, sentiment N .88 | **hold** (event_risk 抑制) | null |
| 2 | XRP/USDT | **block** (77/87) | event_risk | flat, 0.426, 0.675 | 30.0 | funding_carry L .95, others N | **hold** (score 0.038 < 阈值) | null |
| 3 | DOGE/USDT | **block** (77/90) | event_risk | flat, 0.315, 0.816 | 58.2 | technical S .95, trend S .95 | **hold** (event_risk 抑制) | null |
| 4 | ADA/USDT | **block** (77/90) | event_risk | down, 0.625, 0.826 | 60.1 | technical S .95, trend S .95 | **hold** (event_risk 抑制) | null |
| 5 | 1000PEPE/USDT | **allow** (100/90) | event_risk | flat, 0.402, 0.785 | 52.0 | technical S .95, trend S .95 | **hold** (event_risk 抑制) | null |
| 6 | BNB/USDT | **block** (77/90) | event_risk | flat, 0.489, 0.659 | 26.8 | technical L .95, trend L .95 | **hold** (event_risk 抑制) | null |
| 7 | HYPE/USDT | **allow** (100/90) | event_risk | flat, 0.463, 0.678 | 30.6 | technical L .95, trend L .95 | **hold** (event_risk 抑制) | null |
| 8 | ZEC/USDT | **block** (77/90) | event_risk | flat, 0.556, 0.673 | 29.5 | technical L .95, trend L .95 | **hold** (event_risk 抑制) | null |
| 9 | UNI/USDT | **block** (77/90) | event_risk | flat, 0.492, 0.684 | 31.8 | technical L .95, trend L .95 | **hold** (event_risk 抑制) | null |
| 10 | LTC/USDT | **block** (77/90) | event_risk | flat, 0.488, 0.709 | 36.8 | technical L .95, trend L .95 | **hold** (event_risk 抑制) | null |

Notes:
- `layer_health` = OK for all 10; all 4 forecast models "ok" per candidate.
- Data-gate block reason for the 7 blocked pairs: `OHLCV_SPOT_FALLBACK` + `CORE_BELOW_FLOOR`
  (core 77 < live floor 85) — a data-source availability issue (futures OHLCV fetch degraded),
  not a signal-quality rejection.
- `event_risk` regime is the binding decision-layer blocker: the PM rule suppresses new opens
  in this regime even where technical/trend votes were long (SOL, BNB, HYPE, ZEC, UNI, LTC).

## Venue / risk / liquidity overlay

| Candidate | venue_min (USDT) | RiskGuard max (eq 100/200) | executable interval | 24h quote vol | spread (bps) |
|---|---|---|---|---|---|
| SOL/USDT | 5.00 | 24 / 48 | [5.00, 24…48] | ~$1.14B | 1.35 |
| XRP/USDT | 5.00 | 24 / 48 | [5.00, 24…48] | ~$499M | 0.95 |
| HYPE/USDT | 5.00 | 24 / 48 | [5.00, 24…48] | ~$422M | 0.18 |
| ZEC/USDT | 5.00 | 24 / 48 | [5.00, 24…48] | ~$418M | 0.20 |
| BNB/USDT | 5.97 | 24 / 48 | [5.97, 24…48] | ~$235M | 0.17 |
| DOGE/USDT | 5.00 | 24 / 48 | [5.00, 24…48] | ~$197M | 1.43 |
| ADA/USDT | 5.00 | 24 / 48 | [5.00, 24…48] | ~$177M | 5.32 |
| UNI/USDT | 5.00 | 24 / 48 | [5.00, 24…48] | ~$113M | 2.44 |
| 1000PEPE/USDT | 5.00 | 24 / 48 | [5.00, 24…48] | ~$101M | 0.35 |
| LTC/USDT | 20.00 | 24 / 48 | [20.00, 24…48] | ~$35M | 2.22 |

Every candidate has a non-empty venue-vs-RiskGuard interval **except under the ≤4 USDT cap**:
no pair on Binance USDT-M has a minimum below 5 USDT, so the current 4 USDT first-order cap
leaves **no legal order size for any candidate** (cap must be revised separately, per instruction
it stays 4 USDT in this phase).

## Ops gate / safety stack (why even an OPEN would not execute today)

Even if a candidate produced an OPEN intent, the following hard blockers remain:

1. **Ops gate = no_go** (computed on the real small_live ledger replica):
   - Phase 1: `no_go` — P0 emergency active (kill switch latch = HALTED from the flatten drill);
   - Phase 2: `no_go` — emergency active; `valid_samples 0 < 50`; `soak 0.0d < 14d`;
   - live mode + `force_open=false` + `soft_block_modes=[live]` → OPEN **soft-blocked**.
2. **Kill switch active** (`state=halted`, `opens_allowed=false`) → L5 Safety Gate DENY.
3. **≤4 USDT cap < venue min 5 USDT** → no legal order size.
4. **Futures equity = 0 USDT** (prior audit, unchanged).

Structural observation (design-level, not a recommendation to change): Phase 2 requires
≥50 valid live_alpha samples and ≥14 soak days, but live OPEN is soft-blocked while
`no_go` — i.e., the configured gate would not admit the *first* live trade without an
explicit human decision on the ops-gate path.

## Recommendation ranking (informational, NOT a trade signal)

All 10 candidates produced **HOLD / no OPEN intent** — there is **no real trading
opportunity in the current market state**; do not force the first live trade.

Ranking below is readiness only (which candidates are best positioned **if** the market
regime, data sources, and human decisions change):

1. **SOL/USDT** — data gate allow, venue_min 5.0, tight spread, most liquid
2. **HYPE/USDT** — data gate allow, venue_min 5.0, tightest spread class
3. **1000PEPE/USDT** — data gate allow, venue_min 5.0, tight spread
4. XRP/USDT — liquid, tight spread; currently data-gate blocked (data source)
5. ZEC/USDT · 6. BNB/USDT · 7. DOGE/USDT · 8. UNI/USDT · 9. ADA/USDT — data-gate blocked
10. LTC/USDT — data-gate blocked and venue_min 20 (narrowest interval)

No config/small_live change was made; this is a recommendation only.

---

CODE MODIFIED: NO · CONFIG MODIFIED: NO · DATABASE MODIFIED: NO · FUNDING: NO ·
ORDER: NO · PUSH: NO · MERGE: NO
