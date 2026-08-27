# CryptoHFTData Adapter Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add a research-scope `CryptoHFTData → canonical research dataset`
adapter (candles + 8h funding) with fail-closed validation, fingerprint, and
real-data E2E, without touching `data/r3_window` or production code.

**Architecture:** New `src/sigforge/research_data/` package (pinned SDK
wrapper + pure canonical dataset logic), thin CLI scripts, canonical data in
`data/cryptohftdata_window/`, docs and tests alongside.

**Tech Stack:** Python 3.11+, pandas, pyarrow (via cryptohftdata), pytest,
`cryptohftdata==0.7.0` (optional extra `sigforge[research-data]`).

**Spec:** `docs/superpowers/specs/2026-08-27-cryptohftdata-adapter-design.md`

## Global Constraints

- Pin `cryptohftdata==0.7.0`; apply `base_url="https://api.cryptohftdata.com"` workaround.
- Default transport: no-key API path; never assume `CRYPTOHFTDATA_API_KEY`.
- All external data acquisition fail-closed.
- `data/r3_window` and frozen fingerprint unchanged; new data only in `data/cryptohftdata_window/`.
- No production/Frozen/Gate/evaluator/cost/evidence changes; no trading; no push.
- USER WIP files must remain unchanged.
- 4h bar grid (14,400,000 ms), 8h funding grid (28,800,000 ms), UTC.
- Common window: 2026-04-25T00:00:00Z .. 2026-08-26T20:00:00Z, binance_futures.

---

### Task 1: Research package skeleton + SDK wrapper

**Files:**
- Create: `src/sigforge/research_data/__init__.py`
- Create: `src/sigforge/research_data/cryptohftdata.py`
- Test: `tests/test_research_data_cryptohftdata.py`
- Modify: `pyproject.toml` (add `research-data` extra)

**Interfaces:**
- Consumes: `cryptohftdata` PyPI package (pinned 0.7.0).
- Produces: `CryptoHFTDataSource`, `CandleCoverage`, `CryptoHFTDataError`,
  `MissingDataError`, `SdkCompatibilityError`.

Steps:
- [ ] **Step 1**: Write failing tests (SDK version pin, base_url workaround,
  funding object key format, missing-object fail-closed via monkeypatched
  `_download_single_file`).
- [ ] **Step 2**: Run `pytest tests/test_research_data_cryptohftdata.py -v` — FAIL.
- [ ] **Step 3**: Implement `research_data/cryptohftdata.py`:
  - constants `PINNED_SDK_VERSION="0.7.0"`, `DEFAULT_API_BASE="https://api.cryptohftdata.com"`;
  - `CryptoHFTDataSource.__init__(api_key=None, base_url=DEFAULT_API_BASE, transport="auto", max_workers=8)`
    with version check and `CryptoHFTDataClient(base_url=base_url, api_key=api_key, use_jwt=False)`;
  - `funding_object_key(symbol, day, hour, exchange="binance_futures", data_type="mark_price")`;
  - `fetch_funding_rows(symbol, start_ms, end_ms, hours=(0,8,16), exchange="binance_futures")`
    iterating boundary (day, hour) pairs, calling `client._download_single_file(key)`,
    raising `MissingDataError` when None, extracting `(boundary_ms, rate)`
    with `research_data.canonical.extract_funding_rows`.
- [ ] **Step 4**: Run tests — PASS.
- [ ] **Step 5**: Add `research-data = ["cryptohftdata==0.7.0"]` extra to
  `pyproject.toml` `[project.optional-dependencies]`.

### Task 2: Canonical dataset logic

**Files:**
- Create: `src/sigforge/research_data/canonical.py`
- Test: `tests/test_canonical_dataset.py`

**Interfaces:**
- Consumes: `OHLCVBar` from `sigforge.layer1_data.models` (read-only import),
  `CryptoHFTDataError`.
- Produces: `SYMBOLS_19`, `CANONICAL_INTERVAL_MS=14_400_000`,
  `FUNDING_INTERVAL_MS=28_800_000`, `extract_funding_rows(frame, boundary_ms)`,
  `build_common_grid(bars_by_symbol)`, `align_funding(bars, funding_rows)`,
  `canonical_manifest(...)`, `fingerprint_of(manifest)`,
  `validate_canonical(...)`, `write_canonical_dataset(...)`.

Steps:
- [ ] **Step 1**: Write failing tests: common grid intersection; manifest
  shape; fingerprint stability; causal funding alignment; validator rejects
  duplicates/gaps/nonpositive OHLCV/early-bar funding gap; r3 fingerprint
  regression (skip if `data/r3_window` missing); dest guard rejects
  `data/r3_window`; no production imports.
- [ ] **Step 2**: Run tests — FAIL.
- [ ] **Step 3**: Implement `canonical.py` per spec §3-§5.
- [ ] **Step 4**: Run tests — PASS.

### Task 3: CLI scripts

**Files:**
- Create: `scripts/chd_source_audit.py`, `scripts/chd_build_canonical.py`,
  `scripts/chd_verify_canonical.py`, `scripts/chd_e2e.py`

**Interfaces:**
- Consumes: `CryptoHFTDataSource`, `canonical` functions.
- Produces: build report, verify report, E2E report (JSON), canonical files.

Steps:
- [ ] **Step 1**: Implement `chd_source_audit.py` (read-only probes, JSON out).
- [ ] **Step 2**: Implement `chd_build_canonical.py`
  (`--window-start --window-end --symbols --exchange --interval
  --funding-hours --dest --transport --limit-days --limit-symbols
  --force-rebuild`), incremental raw cache, fail-closed validation, atomic
  canonical write, fingerprint + `build_report.json`.
- [ ] **Step 3**: Implement `chd_verify_canonical.py` (independent re-read,
  fingerprint recompute, validation, `verify_report.json`, exit code).
- [ ] **Step 4**: Implement `chd_e2e.py` (r3-compatible loader, causal
  semantics checks, `evaluate_signal_array` mechanics — counts/alignment
  only, no research statistics).
- [ ] **Step 5**: Smoke-test scripts with `--help` and dry-run validation.

### Task 4: Real-data E2E + fingerprint

**Files:**
- Data: `data/cryptohftdata_window/` (gitignored)
- Docs: `docs/audits/2026-08-27-cryptohftdata-e2e/e2e_report.md` + `evidence.json`

Steps:
- [ ] **Step 1**: Run `chd_build_canonical.py` for the full candle window
  (19 symbols) and a bounded real funding sub-window; record timings.
- [ ] **Step 2**: Run `chd_verify_canonical.py` — PASS.
- [ ] **Step 3**: Run `chd_e2e.py` — mechanics PASS, no research stats.
- [ ] **Step 4**: Write E2E report; report whether FULL funding is complete
  or pending (no-key path duration) and exact fingerprint.
- [ ] **Step 5**: Commit docs + evidence (data dir stays gitignored).

### Task 5: Final reality / integration audit

**Files:**
- Create: `docs/audits/2026-08-27-cryptohftdata-final-integration-audit.md`

Steps:
- [ ] **Step 1**: Verify Frozen Zone 0 diff, production 0 diff, USER WIP
  unchanged, r3 fingerprint unchanged, tests green.
- [ ] **Step 2**: Write final audit with the seven required answers.
- [ ] **Step 3**: Commit.
