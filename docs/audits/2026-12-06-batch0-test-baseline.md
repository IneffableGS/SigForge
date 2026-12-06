# Batch 0 — Safe Test Baseline Audit (`2026-12-06`)

> **Verdict**: `PASS_WITH_LIMITATIONS`
> **HEAD**: `f1363aec7a3155463429c297fa3b785746ac774e` (`integrated`, ahead of `origin/integrated` by 1 commit)
> **Environment**: `D:\SigForge`, `.venv` Python `3.11.9`, `pytest 9.1.1`

---

## 1. Execution & Isolation Parameters

- Interpreter / flags: `.venv\Scripts\python.exe -B -m pytest -p no:cacheprovider`
- Environment variables: `PYTHONDONTWRITEBYTECODE=1`, `CI=1`, `TEMP=C:\Users\LBW_R\AppData\Local\Temp`, `TMP=C:\Users\LBW_R\AppData\Local\Temp`
- Concurrency: serial execution only (no `-n` / `pytest-xdist`)
- Network & Real DB policy: zero live network calls; zero real research DB access (`data/research/`, `data/soak_demo/`, `data/feature_store/`)

---

## 2. Static Safety Classification (L1–L3 & Flagged Tests)

| Classification | Scope / Files | Risk Reason & Isolation Notes |
|---|---|---|
| `SAFE_TO_RUN` | `tests/test_cost_semantics.py`, `tests/test_pbo.py`, `tests/test_deflated_sharpe.py`, `tests/test_embargo_semantics.py`, `tests/test_purged_walkforward_and_neutralize.py`, `tests/test_risk_metrics.py`, plus synthetic cases in `tests/test_weekly_backtest.py` and `tests/test_index20_pit_trend.py` | Pure unit / `tmp_path` synthetic checks; no repo `data/` writes or network calls. (Note: `tests/test_purged_cv.py` does not exist in repo; purged CV tests live in `tests/test_embargo_semantics.py` and `tests/test_purged_walkforward_and_neutralize.py`.) |
| `SAFE_WITH_ISOLATION` | `tests/governance/` (21 files), `tests/characterization/` (4 files), `tests/test_simulation_ledger.py`, `tests/test_research_clock_api.py`, `tests/test_portfolio_backtest.py`; plus inspected flagged tests: `tests/test_feature_sets.py`, `tests/test_research_authoring.py`, `tests/test_api_app_import_side_effects.py`, `tests/test_ops_drill_guard.py` | Require `tmp_path`/`tmp_path_factory`, `CI=1`, `-B`, `-p no:cacheprovider`, external `TEMP`/`TMP`, and serial execution. Verified: `shutil.rmtree` in `test_feature_sets.py` / `test_research_authoring.py` targets `tmp_path_factory`, not repo `data/`; `test_api_app_import_side_effects.py:57` is an `assert ==` inside `scrubbed_dotenv_secrets()`; `test_ops_drill_guard.py:25` mutates `os.environ["SIGFORGE_OPS_DRILL"]` inside `try/finally` (serial-only). |
| `READ_ONLY_ONLY` | `tests/test_weekly_backtest.py::test_the_engine_reproduces_the_incubation_evidence`, `tests/test_index20_pit_trend.py::test_local_history_replays_every_week_from_that_months_members`, plus the remaining 12 `@requires_local_data` files | Open `data/research/universe100/*.db` via `mode=ro` URI (`weekly_research_data._ro`); deselected / `NOT_RUN` in Batch 0 to uphold zero real research DB access. |
| `UNSAFE` | `tests/test_real_research_foundation.py`, `tests/test_slice_a_canonical_entry.py` (2 `@pytest.mark.network` files) | Live `api.binance.com` calls when `CI` is unset; prohibited under Batch 0 zero-network rule. |
| `NOT_VERIFIED` | Remaining ~1,214 test files (including 45 files containing hardcoded `Path("data/...")` literals not individually runtime-verified here, L4 integration, and L5 full suite) | Excluded from Batch 0 execution; status remains `NOT_RUN` / `HISTORICAL_ONLY`. |

---

## 3. `CURRENTLY_VERIFIED` Results (HEAD `f1363aec`, `2026-12-06`)

| Tier / Command Scope | Files | Passed | Failed | Skipped | Deselected | Elapsed | Exit | Status |
|---|---:|---:|---:|---:|---:|---:|---:|---|
| **L1**: `tests/governance` | 21 | 148 | 0 | 0 | 0 | 39.29s | 0 | `CURRENTLY_VERIFIED` |
| **L2**: `tests/characterization` | 4 | 17 | 0 | 0 | 0 | 43.56s | 0 | `CURRENTLY_VERIFIED` |
| **L3**: Research Core Safe Subset (`test_weekly_backtest.py`, `test_index20_pit_trend.py`, `test_simulation_ledger.py`, `test_research_clock_api.py`, `test_cost_semantics.py`, `test_pbo.py`, `test_deflated_sharpe.py`, `test_embargo_semantics.py`, `test_purged_walkforward_and_neutralize.py`, `test_risk_metrics.py`, `test_portfolio_backtest.py`) | 11 | 118 | 0 | 0 | 2 | 31.17s | 0 | `CURRENTLY_VERIFIED` |
| **Total Executed (L1–L3 Safe Subset)** | **36** | **283** | **0** | **0** | **2** | **114.02s** | **0** | `CURRENTLY_VERIFIED` |

- **Governance CLI (`python -B -m sigforge.governance check --format json`)**: exit `0`, overall `verdict=PENDING` solely due to expected `governance_state` (`P5_FAIL_CLOSED`). All other 9 checks (`architecture_boundary` SCC=3<=3, `bootstrap_measurement`, `config_invariant`, `coverage_enforcement`, `frozen_zone_integrity` violations=0, `futures_measurement`, `security_boundary`, `dead_code_report`, `trend_report`) returned `PASS`.

---

## 4. Integrity & Side-Effect Verification

- **Git workspace**: `git status --porcelain=v1 -uall` was empty before and immediately after all test runs.
- **SQLite DBs**: All 10 checked SQLite files under `data/research/universe100/*.db`, `data/research/studies/*.db`, `data/soak_demo/sigforge.db`, and `data/feature_store/derivatives.db` had identical `Length` and `LastWriteTimeUtc` pre- and post-run.
- **Caches & Temp**: `.pytest_cache` untouched (latest file mtime `2026-12-01`); no `__pycache__` generated; external `TEMP`/`TMP` used cleanly.
- **Network**: `CI=1` active and all `@pytest.mark.network` tests excluded; zero live exchange calls.
