# Pre-Live Operational Gate Report — Small-Capital Live Experiment

**Date:** 2026-08-06
**Branch:** `codex/small-live-experiment` @ `7d99714` (commits: `1fdb766` Task 1, `7d99714` Task 2)
**Worktree:** `D:\SigForge\.worktrees\small-live-experiment`
**Python:** `D:\SigForge\.venv\Scripts\python.exe`
**Profile under test:** `config/small_live` + `data/small_live_test_validation` (temp, gitignored)
**Credentials:** placeholder (`placeholder_key`/`placeholder_secret`) — no real/testnet Binance credentials used; `LLM_API_KEY` read from root `.env` and injected into process env for preflight (never written to files).

## 1. Environment

- OS: Windows (PowerShell); repo master `ef9b190` + spec `4c468d4`; worktree branch `codex/small-live-experiment`.
- `.env` `BINANCE_TESTNET=TRUE` (existing keys are testnet-natured; not used in this gate).
- Baseline canonical/claim/phase13 hashes recorded in `docs/superpowers/reports/gate-baseline.json`; after-run in `gate-after.json`.

## 2. Git

- Task 1 `1fdb766` — CLI `--config-dir/--data-dir` (trade / trade-confirm)
- Task 2 `7d99714` — small_live profile (4 YAML) + tests
- No new code/config changes during this gate.

## 3. Checklist

### Step 1 — small_live build smoke: **PASS**

Command:
```python
build_live_app(config_dir=config/small_live, data_dir=data/small_live_test_validation, env=EnvSettings(placeholder))
```
Evidence:
```json
{ "mode": "live", "backend": "native", "adapter": "BinanceExchange",
  "signal_bridge_is_none": true, "execution_backend": "native" }
```
Data confinement: exactly 8 files under `data/small_live_test_validation/`
(sigforge.db, sigforge_chroma/chroma.sqlite3, sigforge_decision_ledger.db,
sigforge_evaluation.db, sigforge_events.db, sigforge_forecasts.db,
sigforge_market_cache.db, sigforge_signals.db); no files outside the dir.

### Step 2 — live-preflight: **PASS (with run-env note)**

Command:
```powershell
python -m sigforge.cli.main admin live-preflight BTC/USDT --json
```
Initial run FAILED on `llm_api_key: OPENAI_API_KEY / LLM_API_KEY not set` — cause: CLI runs from the
worktree, `bootstrap_env(".env")` resolves the worktree's missing `.env` (root `.env` has non-empty
`LLM_API_KEY`, length 35). Re-run with `LLM_API_KEY` injected from root `.env`: **ok=true**, all checks green
(layer_health profile, kronos-small, ml-direction, ml-direction artifact, llm_api_key).
Note: `live-preflight` has no `--config-dir`; it evaluates the default profile. small_live-specific settings
are covered by `tests/test_small_live_profile.py`.
Operational note: in the live window the CLI must run from the repo root (or with `.env` present) so
`bootstrap_env` loads `LLM_API_KEY`.

### Step 3 — dry-run execution: **FAIL (blocker found — see §4)**

Command:
```powershell
python -m sigforge.cli.main trade BTC/USDT --live --config-dir config/small_live --data-dir data/small_live_test_validation --dry-run --json
```
Evidence:
```json
{ "mode": "live", "regime": "event_risk", "decision_action": "hold",
  "decision_rationale": "加权分数未达阈值 (score=0.000)", "intent_type": null,
  "data_gate": { "verdict": "allow", "core_score": 100, "context_score": 86 },
  "message": "无交易意图，未提交 L5 | decision=hold ...", "order_success": null }
```
EXIT=0, zero orders (dry-run guarantees no submission), `allow_real_order` consistent with mode=live.
**Blocker:** all three JSON council seats failed to load —
`FileNotFoundError: agent definition not found: config\small_live\agents\{trend_follower,funding_carry,onchain_flow}.json`.
Factory resolves `agents_dir = Path(config_dir)/json_agents_dir` (factory.py:799-801). `config/small_live/agents/`
does not exist; repo-root `config/agents/*.json` exist (3 files). Soak profile has the same gap
(`config/soak_testnet/agents` also missing), i.e., inherited from the soak template; current code + configs
produce seat failures and a 0.000-weighted hold decision.

### Step 4 — native recovery: **NOT EXECUTED (stopped per discipline)**

Step 3 blocker + the deliberate absence of live credentials make this step impossible to pass in this phase:
small_live is `testnet=false`; the adapter is mainnet; placeholder keys cannot authenticate venue balance/position
fetches. Per gate discipline, execution stops here and does not proceed to Steps 4–6.

### Step 5 — Safety drill (kill/flatten): **NOT EXECUTED (blocked)**

Kill/resume/kill-status are local-DB operations and could be exercised, but the gate sequence requires Step 4
first; CLI-level OPEN-rejection and flatten drills also need venue credentials. Underlying behavior is covered by
the passing safety suite (see §3 note).

### Step 6 — Gate behavior (expiry / quote stale / thin capital / ops-gate): **NOT EXECUTED (blocked)**

Behaviors verified by the 229-test safety suite (all PASS) and the new tests; CLI-level demonstration requires
live-key/venue scenario.

### Step 7 — Data isolation proof: **PASS**

Before/after SHA-256 + mtime comparison of:
`data/alpha_lifecycle.db`, `data/alpha_drafts.json`, `data/phase10_r1/*`, `data/factor_panel_phase10.db`,
`data/ohlcv_history_phase13.db`, `data/factor_panel_phase13.db`, `data/phase13_accumulation_status.json`,
`data/phase13_accumulation.ndjson` → **0 changed files**. No `claim_*` dirs exist. Phase10 hashes match
`scripts/phase13_accumulate.py` `PHASE10_FILES` constants.

## 4. Blockers

1. **P0 (profile completeness)**: `config/small_live/agents/` is missing the three council agent JSONs referenced
   by `council.json_seats` (`trend_follower`, `funding_carry`, `onchain_flow`). Without them, the decision path
   degrades to `hold / score=0.000` — no trade intent can be generated. Minimal fix (requires user approval,
   outside the approved delta list): copy `config/agents/{trend_follower,funding_carry,onchain_flow}.json` →
   `config/small_live/agents/` (or adjust `council.json_seats`). Same gap exists in `config/soak_testnet/`.
2. **Venue-credential boundary (by design)**: Steps 4–6 (native recovery, safety drills, gate CLI demos) require
   live/mainnet credentials, which are explicitly out of scope this phase.

## 5. Gate verdict

**NOT PASS** — cannot yet proceed to live-key configuration phase.

Required before re-running the gate:
1. User approval to add `config/small_live/agents/` (3 JSON files) — small config addition within the profile scope.
2. Re-run Step 3 dry-run: JSON seats must load and produce a non-hold decision path (or documented expected hold
   with valid votes).
3. After explicit user authorization of the live-key phase: re-run Steps 4–6 with real credentials under HITL,
   then the first ≤4 USDT BTC/USDT trade.

## 6. Status footer

CODE MODIFIED: NO (this gate; only report/evidence files added under `docs/superpowers/reports/`)
DATABASE MODIFIED: NO (canonical; 0 hash changes)
LIVE TRADE: NO
PUSH: NO
MERGE: NO

---

# Addendum — P0 Blocker Resolved (2026-08-06)

## Fix (user-approved)

`config/small_live/agents/` was missing the three council agent JSONs referenced by
`council.json_seats`. Fix = byte-identical copies from repo-root `config/agents/`:

| File | SHA-256 (source == target) |
|---|---|
| `trend_follower.json` | `b7abf5585fb2f05a0f06c7725509bc077eab5e59022da831530ba515acd6b7a0` |
| `funding_carry.json` | `c76296d77d4796b3db4c3ebde5bed5f454756fdfb28ec9da432b9f7ea0adcc1a` |
| `onchain_flow.json` | `f4d6a11cb2cbbd44e3a9219823354eca23d609b17560396b6842652fdd43da89` |

No Python code changed; `council.json_seats` untouched; no other files touched.

## Re-verification

1. `pytest tests/test_small_live_profile.py tests/test_cli_small_live_dirs.py -q` → **11 passed**.
2. Dry-run re-run (placeholder credentials; `data/small_live`):
   ```json
   { "mode": "live", "regime": "event_risk", "decision_action": "hold",
     "decision_rationale": "加权分数未达阈值 (score=0.128)", "intent_type": null,
     "data_gate": { "verdict": "allow", "core_score": 100, "context_score": 90 },
     "order_success": null }
   ```
   EXIT=0; no `FileNotFoundError`; full decision chain completed
   (L2 forecast all models ok → L3.5 scenario → L3 research → L4 council);
   `score` 0.000 → 0.128 confirms JSON seat votes are now flowing.
3. `decision=hold / score=0.128` is a market-snapshot decision below the intent threshold —
   **market state, not a system fault**.

## Step 3 status: RESOLVED

Original Step 3 FAIL (missing agents) is cleared. Gate re-evaluation of the remaining
venue-dependent steps (4–6) still requires explicit live-key authorization (out of scope
this phase).
