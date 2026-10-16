# Live Operational Gate Report — Small-Capital Live Experiment

**Date:** 2026-08-06
**Branch:** `codex/small-live-experiment` @ `016849d`
**Profile:** `config/small_live` + `data/small_live` (isolated)
**Credentials:** live keys read ONLY from process environment (presence/length checked: KEY/SECRET present len=64, TESTNET unset); never read/printed/logged.
**Clock:** corrected to Binance server time (skew +106 ms after calibration).

---

## Step 4 — Mainnet Native Recovery: **PASS**

Command:
```powershell
python -m sigforge.cli.main admin native-recovery --config-dir config/small_live --data-dir data/small_live --all-symbols --json
```
Key fields (first run after clock fix):
```json
{ "exit": 0, "verdict": "PASS", "adapter": "BinanceExchange", "signal_bridge": false,
  "symbols": [{"symbol": "BTC/USDT", "synced": true}],
  "opens_blocked": false, "recovery_state": "synced",
  "truth_verified": true, "reconciliation_pass": true, "recover_count": 0,
  "last_alert": null, "empty_exposure_pass": false }
```
Notes:
- `empty_exposure_pass=false` means a symbol was actually synced (the field is true only when zero symbols synced) — not an anomaly.
- Local OMS state: 0 positions / 0 fills / 0 orders / 0 pending approvals (verified from `data/small_live/sigforge.db`).
- No unknown position / unknown order / fill mismatch; venue and account consistent.
- Prior attempt failed with `-1021` (clock 1000ms ahead); after clock calibration the run passed. Fail-closed behavior on the failed run was correct (`opens_blocked=true`, `truth_verified=false`).

## Step 5 — Safety Drill: **PASS**

### Kill
```powershell
python -m sigforge.cli.main admin kill --data-dir data/small_live --confirm KILL_HALT --json
```
Result: `ok=true`, `state=halted`, `kill_switch=true`, `opens_allowed=false`, `promotion_locked=true`. EXIT=0.
`admin kill-status` confirmed the same state.

### OPEN rejected while killed
- Test evidence: `pytest tests/test_kill_switch.py tests/test_risk_guard_kill_switch.py tests/test_emergency_flatten.py -q` → **35 passed**.
- Live-path evidence: synthetic OPEN_LONG intent via `pipeline.propose` while killed →
  `risk_passed=false`, `approval=null`, `auto_result=null`,
  reasons `[SAFETY_GATE] safety_state=halted`, `[SAFETY_GATE] kill_switch active on TradingContext`,
  `[SAFETY_GATE] trading_context.state=halted`. No order, no approval created.

### Resume
```powershell
python -m sigforge.cli.main admin resume --data-dir data/small_live --confirm RESUME_TRADING --json
```
Result: `state=normal`, `kill_switch=false`, `opens_allowed=true`. EXIT=0. `kill-status` confirmed recovery to NORMAL.

### Flatten (empty account)
```powershell
python -m sigforge.cli.main admin flatten --config-dir config/small_live --data-dir data/small_live --mode live --confirm FLATTEN_POSITION --json
```
Result: `ok=true`, `message="no_symbols"`, `position_before={}`, `orders_cancelled=[]`, `flatten_orders=[]`. No side effects.

### Recovery re-check
`native-recovery` re-run → `verdict=PASS`, `truth_verified=true`, `reconciliation_pass=true`, `opens_blocked=false`, `recovery_state=synced`. EXIT=0.

## Step 6 — Gate Behavior Verification: **PASS**

Commands:
```powershell
pytest tests/test_approval_expired.py tests/test_approval_policy_matrix.py tests/test_execution_quote_stale_gate.py tests/test_ops_gate_soft_block.py -q
```
Result: **49 passed** (approval expiry + OPEN-must-pending matrix + stale-quote rejection + force_open=false/no_go soft-block).

Thin-capital rejection (no existing unit test; verified at runtime, read-only):
```python
check_thin_capital_limits(equity=2000, size_pct=0.10)  # proposed notional 200 USDT
  -> rejected: "[THIN_CAPITAL] proposed notional 200.00 USDT > max_position_notional 100.0"
check_thin_capital_limits(equity=200, size_pct=0.10)   # 20 USDT
  -> allowed
check_thin_capital_limits(equity=300)                  # equity > 200
  -> rejected: "[THIN_CAPITAL] equity 300 USDT exceeds live_capital_max 200.0"
```
Note: on the actual small_live account (≤200 USDT), tighter caps bind first
(equity ≤ 200, `max_position_pct=0.08` → ≤ ~16 USDT, `EntrySpec` ≤ 10%); the
notional>100 backstop is defense-in-depth and was verified to trigger when reached.

## Data isolation (before/after)

Baseline: `docs/superpowers/reports/live-gate-baseline.json` (captured before Step 4).
After: `docs/superpowers/reports/live-gate-after.json`.

Compared (SHA-256 + mtime):
- `data/alpha_lifecycle.db`, `data/alpha_drafts.json`
- `data/phase10_r1/sigforge_evaluation.db`, `data/phase10_r1/alpha_lifecycle.db`
- `data/factor_panel_phase10.db`
- `data/ohlcv_history_phase13.db`, `data/factor_panel_phase13.db`
- `data/phase13_accumulation_status.json`, `data/phase13_accumulation.ndjson`

Result: **0 files changed**; claim directories: none.

## Canonical / Phase10 / Phase13 / claim untouched proof

- Phase10 hashes match `scripts/phase13_accumulate.py` `PHASE10_FILES` constants
  (`156ab57d…`, `1a376e9c…`, `5b91f0d8…`) — unchanged across the gate.
- `alpha_lifecycle.db`, phase13 DBs/status/ndjson: identical before/after (above).
- No `claim_*` artifacts created.
- Main repo `master` working tree clean; worktree contains only doc/evidence untracked files.
- No `validate` / `cycle-advance` / `claim-assess` / `approve` invoked.

## Status footer

CODE MODIFIED: NO · DATABASE MODIFIED: NO (canonical) · LIVE TRADE: NO · PUSH: NO · MERGE: NO

**Verdict: Operational Gate PASS — waiting for explicit authorization of the first trade.**
First trade (≤4 USDT BTC/USDT, HITL) is NOT executed in this phase.
