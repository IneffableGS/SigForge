# Small-Live HITL Gate Runbook (Sprint 4)

> Read-only operational runbook for the FIRST HITL order on the small-capital
> live profile. The gate and evidence commands never execute orders.

## 0. Preconditions (already confirmed for small_live)

- Binance mainnet API key (IP whitelist ON), Futures Trading ON, Withdrawal OFF.
- `live_capital_min_usdt=100` / `max=200`; 200 USDT available; no open positions;
  Open Orders = 0.
- `config/small_live` frozen baseline: `auto_confirm_modes=[]`,
  `force_open=false`, `soft_block_modes=[live]`, all P0-E3 safety flags ON.

## 1. Pre-trade gate (read-only, fail-closed)

```powershell
sig-forge admin hitl-gate --config-dir config/small_live --data-dir data/small_live --json
```

- Expect `"verdict": "READY"` and exit code 0.
- The gate aggregates: production preflight (live_preflight), operational
  readiness (flags / heartbeat / alert channel / trading profile), and
  read-only safety state (safety NORMAL, execution truth verified, zero
  pending approvals).
- **BLOCKED** (exit 1) with itemized reasons: fix the listed reason first.
  Never bypass the gate or approval.
- The gate **never** executes `trade --live` / `trade-confirm --live` and
  never contains first-order evidence in its verdict.

## 2. Human approval boundary (Step 8A / 8B)

```powershell
# Step 8A - generate approval only (no order; order_success=null when pending)
sig-forge trade BTC/USDT --live --config-dir config/small_live --data-dir data/small_live --json
# If the analysis is HOLD, no approval is produced - stop.

# Step 8B - the ONLY real-order entry, after human review
sig-forge trade-confirm <approval_id> --live --config-dir config/small_live --data-dir data/small_live --json
```

- Approval expiry / safety / risk / kill / flatten semantics are enforced by
  the frozen P0-E3 baseline (do not modify).
- The HITL gate exists to verify readiness; it does not replace the human
  approval decision.

## 3. Post-order evidence receipt (no fabrication)

```powershell
# Optional informational annex while still BLOCKED (verdict unaffected)
sig-forge admin hitl-gate --config-dir config/small_live --data-dir data/small_live --check-fills --json

# First-order evidence aggregator (real fills only)
sig-forge admin first-order-evidence --config-dir config/small_live --data-dir data/small_live --json
```

- Until a real native/freqtrade fill exists, the evidence report is
  `"status": "NO_LIVE_FILLS_YET"` with `tca/pnl = null` - never fabricated.
- After the first real fill: `"status": "HAS_REAL_FILLS"` with engines, TCA
  (slippage p50/p95), PnL and regime labels; provenance `real_fill_data`.
- Native fills reach the evaluation ledger via the native alpha projection
  path; the evidence reader is read-only.

## 4. Rollback / safety

- Any adverse condition: rely on the frozen kill switch / emergency flatten /
  risk halting / approval-expiry semantics. Do not modify them via this
  runbook.
- This runbook and its commands are read-only tooling; they never trade.
