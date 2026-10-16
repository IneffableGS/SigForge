# Pre-Live Gate Summary — Small-Capital Live Experiment

**Date:** 2026-08-06
**Branch:** `codex/small-live-experiment` @ `7d99714` (+ pending agents/profile commit)
**Profile:** `config/small_live` · data: `data/small_live` / `data/small_live_test_validation`
**Credentials used:** placeholders only (no live/testnet Binance keys; `LLM_API_KEY` injected from root `.env`)

## PASS items

| Item | Result | Evidence |
|---|---|---|
| Step 1 build smoke | PASS | mode=live, backend=native, adapter=BinanceExchange, signal_bridge=None; 8 DB files confined to data_dir |
| Step 2 live-preflight | PASS | ok=true (5/5 checks) after `.env` availability fix (run from repo root in live window) |
| Step 3 dry-run (post-fix) | PASS | EXIT=0; no FileNotFoundError; full decision chain (L2 all models ok → L3.5 → L3 → L4); data_gate allow (core 88–100); zero orders; `decision=hold score=0.128` is market state, not fault |
| Agents P0 fix | PASS | 3 JSON byte-identical to `config/agents/` (SHA-256 verified) |
| Tests | PASS | `test_small_live_profile.py` + `test_cli_small_live_dirs.py` = 11 passed |
| Safety regression | PASS | 229-test safety suite green (executed earlier) |
| Step 7 data isolation | PASS | 0 hash/mtime changes on phase10_r1/*, alpha_lifecycle.db, phase13 files; no claim artifacts |
| Scope audit | PASS | no Python changes; factory/pipeline/OMS/risk/safety/recovery untouched; Phase10/ADR-0514/canonical/Phase13/claim untouched |

## NOT executed (explicitly deferred to live-key phase)

- Step 4 native-recovery against small_live (mainnet; requires live credentials — out of scope this phase)
- Step 5 kill / resume / flatten live drills (require venue; local-DB kill mechanics covered by tests)
- Step 6 approval-expiry / quote-stale / thin-capital / ops-gate CLI demos (covered by the 229-test suite)
- Any real order, any live key configuration, any mainnet venue contact

## Remaining risks (for the live-key phase)

1. **Venue-dependent verification pending**: recovery (`opens_blocked=false`, `truth_verified=true`, `reconciliation_pass=true`), kill/flatten drills, and a real HITL approval flow must be re-run with live credentials before the first trade.
2. **Runtime env**: CLI must run from repo root (or with `.env` present) so `bootstrap_env` loads `LLM_API_KEY`; otherwise `live-preflight` fails.
3. **Network/data quality**: this machine's Binance connectivity is flaky; when primary OHLCV falls back, `data_gate` blocks opens (verified: `CORE_BELOW_FLOOR`). This is protective, but means trade availability depends on data quality.
4. **Intent generation**: current snapshot yields `hold / score=0.128`; the first trade requires a snapshot producing a qualifying intent (HITL still gates submission).
5. **Daily-loss protection is manual**: `-10 USDT/day` is an operator threshold (kill+flatten), NOT an automatic loop; no automatic loss cap exists.

## Verdict: allowed to enter live-key configuration phase?

**YES — conditional.**
All code/ops/config checks pass. Proceeding to the live-key configuration **phase** is authorized as the next step, but:
- live keys must be configured by the user (operator), never by the agent;
- Steps 4–6 must be re-executed with live keys under HITL and must PASS before any real order;
- the first real trade (≤4 USDT BTC/USDT, HITL) requires a separate explicit approval after Step 4–6 pass.

## Status footer

CODE MODIFIED: NO (this phase) · DATABASE MODIFIED: NO (canonical; 0 hash changes) · LIVE TRADE: NO · PUSH: NO · MERGE: NO
