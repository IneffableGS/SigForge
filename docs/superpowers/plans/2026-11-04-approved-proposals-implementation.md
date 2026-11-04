# Approved proposals (2026-11-04) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Implement the three proposals the owner approved on 2026-11-04 ("1、2、3均同意，可执行开发"): outcome-blind amendment of the frozen research units, the layered certification standard, and the rule-based point-in-time "crypto 20" symbol standard with the 1w / slow-signal panels; then an adversarial fact audit.

**Architecture:** Each proposal is one part. Part A (unit amendment) comes first because it must land before any unit reaches an evaluation. New behaviour lives in new focused modules; frozen evaluator files and their locks are never edited. Part B plugs a layered economic verdict into certification the same way `economic_qualified` already plugs in. Part C adds one index contract in `layer0_universe` that research, collection and display read.

**Tech Stack:** Python 3.11/3.12, numpy, scipy 1.17 (`scipy.stats.multivariate_normal`), pytest; React frontend only where noted.

**Spec:**
- `docs/governance/2026-11-04-certification-standard-redesign-proposal.md` (§5, with §9 recommendations as approved)
- `docs/governance/2026-11-04-symbol-standard-proposal.md` (§5–§10)
- Unit amendment table: owner reply of 2026-11-04, recorded in Task A5's amendment record.

## Global Constraints

- Frozen Zone zero diff: `src/sigforge/layer5_execution/`, `core/config/binance_env.py`, `core/secrets/`, `application/live_preflight.py`, `config/small_live/`, `config/soak_demo/`.
- Never edit files listed in an existing preregistration lock (`docs/audits/*preregistration-lock.json`); never rewrite historical evidence; never rerun H03.
- `PRODUCTION_MIN_EDGE_BPS = 22.0` stays a literal in `layer7_evolution/alpha/production_contract.py` (`config_invariant`); the per-trade buffer is derived as `PRODUCTION_MIN_EDGE_BPS - PRODUCTION_CONSERVATIVE_TCA_BPS` (= 5), never a new literal.
- Protected 50 (minimum sample) unchanged.
- New names get registered in `docs/architecture/naming-conventions.md` §3 before use: 分层认证标准 (layered certification standard), 分阶段评估 (group-sequential evaluation), 按实际换手计成本 (turnover-scaled cost), 加密 20 指数 / 核心 10 / 观察带 / 采集集合.
- Changing an HTTP GET response or CLI command updates `tests/characterization/golden/` and is stated in the commit.
- Stage files by explicit path; English conventional commits ending with `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.
- Tests: `.venv\Scripts\python.exe -m pytest` with `TEMP=D:\sigforge-tmp`, `--basetemp` under it, `-n 3` for the full suite.

## Review Focus

1. An interim look must not leak statistics: a `CONTINUE` result carries no mean / CI / z. Test in A2.
2. The scheduler must never record `CONTINUE` as a final verdict, and must never record a verdict for a withdrawn unit. Test in A4.
3. Certification with the layered standard and fewer than 50 samples, or an unreadable confirmatory registry, must be NOT_CERTIFIED, not an exception. Test in B3.
4. The index generator with a month that has fewer than 20 eligible pairs must produce a short month flagged `UNDERFILLED`, not pad with ineligible pairs. Test in C1.
5. Display and collectors with the index contract missing must fail closed (empty curated sets / exit 3 with a clear message), not fall back to a hand list. Tests in C3.

---

## Part A — Outcome-blind amendment of the frozen units

Owner-approved table: withdraw H-XREV-4H and H-OFLOW-1H; amend H-TAKER-4H, H-OICONF-4H, H-FUND-4H (period-invariant gate, turnover-scaled cost, group-sequential looks; factor, direction, quantile, universe v2, freeze time unchanged); amend H-HLPOS-24H (decision window, gate, group-sequential looks, later deadline); HAR untouched.

### Task 1 (A1): Turnover-scaled long-short periods

**Files:**
- Modify: `src/sigforge/layer7_evolution/alpha/measure.py` (add two functions; `factor_long_short_returns` untouched)
- Modify: `src/sigforge/layer7_evolution/research/factor_screen.py` (use the helper; outputs identical)
- Test: `tests/test_long_short_turnover.py`

**Interfaces:**
- Produces: `leg_turnover(new: tuple[dict[str, float], dict[str, float]], prev: tuple[dict, dict] | None) -> float` — 1.0 when `prev is None`, else mean over the two legs of `sum|w_new - w_old| / 2` (factor_screen's existing definition).
- Produces: `factor_long_short_periods(factor_store, *, exchange, factor_id, horizon, timestamps, expected_direction, quantile=LONG_SHORT_QUANTILE) -> list[tuple[str, float, float]]` — `(ts, gross_return, turnover)` per timestamp with ≥ 2 usable symbols, legs from `long_short_leg_weights`, flipped for `"short"`.

- [ ] Step 1: tests — `test_leg_turnover_first_period_is_full`, `test_leg_turnover_unchanged_weights_is_zero`, `test_leg_turnover_full_replacement_is_one`, `test_periods_gross_matches_factor_long_short_returns_at_zero_cost` (same store, cost 0 → identical gross), `test_factor_screen_card_unchanged_after_refactor` (fixed synthetic panel; compare every card field to values captured before the change).
- [ ] Step 2: run, expect ImportError / FAIL.
- [ ] Step 3: implement both functions; switch factor_screen's inline turnover to `leg_turnover`.
- [ ] Step 4: run the new tests plus `tests/test_factor_screen*.py`; expect PASS.
- [ ] Step 5: commit `feat(research): turnover of long-short legs as a shared helper`.

### Task 2 (A2): Group-sequential evaluation

**Files:**
- Create: `src/sigforge/layer7_evolution/research/sequential_evaluation.py`
- Test: `tests/test_sequential_evaluation.py`

**Interfaces:**
- Consumes: `time_block_bootstrap_means` (mean_reversion_cost_sensitivity), `sharpe` (contracts.risk_metrics), `SHARPE_ANNUALIZED_MIN`, `MIN_PERIODS`, `COST_STRESS_MULTIPLIER`, `HOURS_PER_YEAR` from `period_invariant_gate`.
- Produces: `obrien_fleming_boundaries(looks: Sequence[int], one_sided_alpha: float) -> tuple[float, ...]` — Lan-DeMets O'Brien-Fleming spending `α(t) = 2 − 2Φ(Φ⁻¹(1 − α/2)/√t)` at `t_k = looks[k]/looks[-1]`, boundaries solved with the joint normal of `Z_k` (`corr = √(t_i/t_j)`).
- Produces: `evaluate_sequential(periods: Sequence[PanelTrade], *, looks: Sequence[int], boundaries: Sequence[float], period_hours: float, block_size: int, futility_from_look: int = 2, seed: int = 0, n_boot: int = 2000) -> dict` — verdicts `EVIDENCE MISSING` (n < looks[0]), `CONTINUE`, `PASS`, `FAIL`. At the highest look `k` with `n ≥ looks[k]` it uses exactly the first `looks[k]` periods; `z = mean / std(bootstrap means)`; PASS iff `z ≥ c_k` and n ≥ 50 and mean at 2× cost > 0 and annualized Sharpe > 1.5; FAIL at the last look otherwise, or at look ≥ `futility_from_look` (1-based) when `z ≤ 0`. Looks are evaluated in order, so an earlier stop is never overridden.

- [ ] Step 1: tests — `test_single_look_boundary_equals_fixed_sample_z` (`looks=(100,)`, α 0.025 → 1.95996 ± 1e-4); `test_four_look_boundaries_match_reference` (`(1,2,3,4)` equal spacing, α 0.025 → approx `(4.333, 2.963, 2.359, 2.014)` ± 0.01, the Lan-DeMets OBF reference values); `test_boundaries_decrease`; `test_continue_carries_no_statistics` (keys ⊆ `{unit_id?, verdict, look, n_periods, next_look}`); `test_strong_signal_passes_at_first_look`; `test_negative_signal_fails_for_futility_at_second_look`; `test_final_look_without_pass_fails`; `test_uses_only_first_looks_k_periods` (appending periods after a look does not change that look's z); `test_type_one_error_close_to_alpha` (2000 simulated null series, rejection rate ≤ 0.035 for α 0.025, seed fixed).
- [ ] Step 2: run, expect FAIL.
- [ ] Step 3: implement; boundaries by sequential root-finding on `multivariate_normal.cdf` (scipy), cached per `(looks, α)`.
- [ ] Step 4: run; PASS.
- [ ] Step 5: commit `feat(research): group-sequential evaluation with O'Brien-Fleming spending`.

### Task 3 (A3): Amended unit evaluator

**Files:**
- Create: `src/sigforge/layer7_evolution/research/amended_units.py`
- Create: `scripts/research/amended_units_evaluate.py` (same `main(["--data-dir", ..., "--out", ...])` contract as the frozen scripts)
- Test: `tests/test_amended_units.py`

**Interfaces:**
- Consumes: A1 `factor_long_short_periods`; A2 `obrien_fleming_boundaries`, `evaluate_sequential`; frozen `h_newinfo.UNITS` / `FREEZE_AT` / `post_freeze` and `h_hlpos.net_ratio` / `COINS` / `HORIZON_BARS` / `COHORT` (imported, never edited).
- Produces: `AMENDED_UNITS: dict[str, AmendedUnit]` for `H-TAKER-4H`, `H-OICONF-4H`, `H-FUND-4H`, `H-HLPOS-24H`; `WITHDRAWN_UNITS = ("H-XREV-4H", "H-OFLOW-1H")`; `evaluate_unit(unit_id, *, data_dir: Path) -> dict`.
- Pinned values: 4h looks `(360, 720, 1080, 2190)`, block 6, one-sided α per unit `0.025 / 3` (Bonferroni over the three-unit family); cost per period `2 × PRODUCTION_CONSERVATIVE_TCA_BPS × turnover`; H-HLPOS: decision snapshot = first snapshot in `[00:00, 03:00)` UTC, one portfolio period per day = mean of that day's BTC/ETH trades, cost `base_round_trip_cost_bps()` per trade (unchanged), looks `(60, 120, 180, 365)` days, block 3, one-sided α 0.025; deadline (HARD STOP when the last look is not reached) 2028-01-31 for all four.

- [ ] Step 1: tests — `test_newinfo_cost_scales_with_turnover` (fixed panel where weights never change after the first period → cost 34 bps only in period one); `test_newinfo_alpha_is_bonferroni_over_three`; `test_hlpos_window_accepts_a_snapshot_at_0105_utc` (the OI-46 case); `test_hlpos_rejects_a_snapshot_at_0300_utc`; `test_hlpos_one_period_per_day_averages_coins`; `test_withdrawn_units_are_not_evaluated`; `test_frozen_lock_files_unchanged` (`lock_mismatches` on the three original locks is empty).
- [ ] Step 2: run, expect FAIL.
- [ ] Step 3: implement module and script.
- [ ] Step 4: run; PASS.
- [ ] Step 5: commit `feat(research): amended evaluation of the frozen derivative and positioning units`.

### Task 4 (A4): Scheduler for amended and withdrawn units

**Files:**
- Modify: `scripts/research/run_single_evaluations.py`
- Modify: `src/sigforge/application/single_evaluation.py` (`record_outcomes` treats `CONTINUE` like waiting; `required` = `next_look`; new state `WITHDRAWN`)
- Test: `tests/test_single_evaluation.py` (extend), `tests/test_run_single_evaluations_amended.py`

**Interfaces:**
- Consumes: A3 `AMENDED_UNITS`, `WITHDRAWN_UNITS`; amendment lock from A5.
- Produces: status rows `{"unit_id", "state": "WAITING"|"FINAL"|"INVALID"|"WITHDRAWN", ...}`; HAR is not in this scheduler and stays untouched.

- [ ] Step 1: tests — `test_continue_is_not_recorded`; `test_withdrawn_unit_row_and_no_file`; `test_original_lock_mismatch_marks_amended_units_invalid`; `test_amendment_lock_mismatch_marks_invalid`; `test_status_json_shape_still_read_by_source_health` (load with `layer1_data/source_health.py`'s reader).
- [ ] Step 2: run, expect FAIL.
- [ ] Step 3: implement.
- [ ] Step 4: run; PASS.
- [ ] Step 5: commit with A5.

### Task 5 (A5): Amendment record and lock

**Files:**
- Create: `docs/research/2026-11-04-unit-amendment-sequential-evaluation.md` (owner decision quote; outcome-blind attestation: interim runs reported counts only — `h_newinfo.evaluate`, `h_xrev.evaluate`, `h_hlpos.evaluate` return before any statistic below their minimum; per-unit before/after table; power reasoning; deadlines; HAR untouched)
- Create: `docs/audits/2026-11-04-unit-amendment-lock.json` (same format as the existing locks: `files: {path: sha256 of LF-normalized bytes}` for the record, A1–A3 modules and the script)
- Modify: `docs/governance/CHANGE-LEDGER.md`, `docs/refactor/OPEN-ISSUES.md` (OI-46, OI-47), `docs/architecture/naming-conventions.md` §3
- Test: `tests/test_unit_amendment_lock.py` (`lock_mismatches` empty)

- [ ] Steps: write record → generate lock with a one-off command (`python -c` using `hashlib`) → test → commit A4+A5 `feat(research): withdraw two units and switch four to group-sequential evaluation`.

---

## Part B — Layered certification standard (cert-v2)

Layers A (statistical), B (economic), C (cost) and E (per-trade) now; D (live grading) when the first candidate exists (approved §9 item 5).

### Task 6 (B1): Confirmatory test registry and buffer constant

**Files:**
- Create: `docs/registries/confirmatory_tests.json` — one entry per preregistered unit (cell) that received its single evaluation: `{unit_id, family, evaluated_at, verdict, evidence_ref}`; every `evidence_ref` an existing repo path.
- Create: `src/sigforge/layer7_evolution/research/confirmatory_registry.py`: `confirmatory_test_count(path: Path = DEFAULT_PATH) -> int` (raises `ConfirmatoryRegistryError` on missing / malformed / evidence path absent).
- Modify: `src/sigforge/layer7_evolution/alpha/production_contract.py`: `PRODUCTION_EDGE_BUFFER_BPS = PRODUCTION_MIN_EDGE_BPS - PRODUCTION_CONSERVATIVE_TCA_BPS`.
- Test: `tests/test_confirmatory_registry.py` (count ≥ 1; each evidence_ref exists; duplicates rejected; buffer == 5.0).

- [ ] Steps: compile entries from `docs/research/*results*.md`, `*final-report*.md`, `*closure*.md`, `docs/audits/*` (read each; no inference of unrecorded cells) → test → implement → commit.

### Task 7 (B2): Layered economic verdict

**Files:**
- Create: `src/sigforge/application/certification_standard.py`
- Test: `tests/test_certification_standard.py`

**Interfaces:**
- Consumes: `EconomicSample` (net_bps, fee, slippage, entry_notional, provenance, entry/exit event timestamps), `evaluate_deflated_sharpe`, B1 `confirmatory_test_count`, `PRODUCTION_CONSERVATIVE_TCA_VALIDATED_ORDER_NOTIONAL_USDT`.
- Produces: `LayeredEconomics` (frozen dataclass: `criteria: dict[str, str]`, `cost_source: str`, `statistics: dict`, `verdict: "PASS"|"FAIL"|"UNKNOWN"`) and `evaluate_layered_economics(samples, *, confirmatory_tests: int, planned_notional_usdt: Decimal | None) -> LayeredEconomics`.
- Criteria (names fixed): `n_ge_50`; `dsr_ge_0_95` (DSR of per-sample net bps with N = confirmatory_tests); `sharpe_annualized_gt_1_5` (per-sample Sharpe × √(n / years from first entry to last exit)); `net_mean_gt_0_at_2x_cost` (cost = (fee + slippage) / entry_notional); `capacity_within_validated_notional` (planned ≤ 1000 USDT, else UNKNOWN); `cost_source_single` (all samples one provenance; `cost_source` ∈ real / paper / modeled).

- [ ] Steps: tests (one per criterion PASS and FAIL, UNKNOWN on missing timestamps, mixed provenance FAIL, N from registry raises → UNKNOWN) → implement → commit.

### Task 8 (B3): Certification uses the layered standard

**Files:**
- Modify: `src/sigforge/application/research_certification.py` (`evaluate_certification(..., layered_economics=None)`; when supplied: rules `cert-v2`, its criteria replace `ci_low_ge_22bps` / `net_gt_0`, keep every other criterion; `evaluate_evidence_package` builds it from the bound sequence and passes it)
- Modify: `src/sigforge/application/economic_truth_production.py` (`qualify_evidence` hurdle `0`, ref `NET_CI_LOW_NON_NEGATIVE`)
- Test: `tests/test_certification_layered.py`; update tests that assert the old official path.

- [ ] Steps: tests (`cert-v2` decision with all-PASS layered → CERTIFIED; layered FAIL → NOT_CERTIFIED with reason; legacy call without layered keeps `cert-v1` byte-identical; n < 50 → NOT_CERTIFIED; registry error → NOT_CERTIFIED) → implement → run affected suites (`tests/test_certification*`, `tests/test_economic_truth*`, `tests/test_threshold_semantics.py`) → commit.

### Task 9 (B4): Production consumers

**Files:**
- Modify: `src/sigforge/application/strategy_engine/engine.py` (replace the `ci_low_bps < 22` re-check with `expected_net_edge_bps < PRODUCTION_EDGE_BUFFER_BPS` → new `StrategyRejectionReason.EDGE_BELOW_COST_BUFFER`)
- Modify: `src/sigforge/application/strategy_engine/contract.py` (enum value)
- Modify: `src/sigforge/application/readiness/{producers,assembler,small_live_readiness}.py`, `application/promotion/contract.py` (rename `ci_lower_ge_22bps*` → `edge_buffer_verified` / `layered_certification_pass`; producer uses the buffer)
- Modify: `src/sigforge/application/cost_semantics.py` (semantic text)
- Test: update `tests/test_threshold_semantics.py`, `tests/test_small_live_readiness_producers.py`, `tests/test_promotion_contract.py`, strategy engine tests.

- [ ] Steps: grep `docs/` for the old names first (historical evidence keeps them; code renames only) → failing tests → implement → affected suites → commit. Alpha gate (`alpha/gate.py`, frozen config `min_edge_bps: 22`) unchanged; record whether the authority edge is gross or net in B5.

### Task 10 (B5): Records

- Approval section in the certification proposal; CHANGE-LEDGER entry; naming-conventions §3; `docs/system-knowledge` paragraphs on 22 bps; note the EQ touch point the proposal §2 missed. Commit.

---

## Part C — Crypto 20 index, collection, display, horizons, factors

### Task 11 (C1): Index rule (pure)

**Files:**
- Create: `src/sigforge/layer0_universe/crypto_index.py`
- Test: `tests/test_crypto_index.py`

**Interfaces:**
- Consumes: `pit_membership.eligible_symbol`.
- Produces: `IndexRule` (size 20, core 10, enter_rank 15, exit_rank 25, watch_band 30, seasoning_days 180, lookback_days 90, completeness 0.95); `IndexMonth(month, members, core, watch, collection, ranks, flags)`; `index_month(month: str, daily_quote_volume: Mapping[str, Mapping[str, float]], listing_day: Mapping[str, str], perp_symbols: Mapping[str, str | None], previous: IndexMonth | None, rule: IndexRule) -> IndexMonth`; `build_index_history(...) -> list[IndexMonth]`; `index_fingerprint(history) -> str`.

- [ ] Steps: tests (ranking by 90d median; seasoning; completeness; perp required by onboard date; buffer keeps a member at rank 22 and drops at 26; newcomer at 16 waits; underfilled month flagged; core = top 10 members by rank; collection = members ∪ watch) → implement → commit.

### Task 12 (C2): Generator and contract file

**Files:**
- Create: `scripts/research/build_crypto_index.py` (Binance public endpoints; writes `data/universe/binance_index20_v1.json` and `data/research/crypto_index/daily_bars/*.json`)
- Create: loader in `crypto_index.py`: `load_index_contract(path) -> IndexContract`, `month_view(contract, at: datetime) -> IndexMonth` (raises `IndexContractError` when the month is missing)
- Test: `tests/test_crypto_index_contract.py` (round-trip, fingerprint mismatch raises, missing month raises)

- [ ] Steps: tests → implement → run the generator once for real (network) → commit code (data is git-ignored).

### Task 13 (C3): Consumers

**Files:**
- Modify: `scripts/ops/run_market_streams.py` (core 10 of the current month), `scripts/ops/accumulate_derivatives.py` (collection set ∪ universe v2 symbols)
- Modify: `src/sigforge/api/binance_market_contracts.py` + `config/universe_tiers.yaml` (tier 6 = core 10, tier 5 = index 20, default ticker / funding lists = core 10; thresholds stay in yaml)
- Modify: `frontend/src/components/Header.tsx`, `MarketRadar.tsx` (read the default list from the existing tickers response instead of hard-coded arrays)
- Modify: `layer1_data/panel_symbols.py`, `layer1_data/sources/bookticker/preflight.py`, `scripts/start_bookticker_collector.ps1`, `layer2_factor/universe.py` (historical constants: docstrings; bookTicker default → core 10)
- Test: `tests/test_symbol_sources.py`; golden regeneration for affected GET snapshots; `npm test` for the two components.

- [ ] Steps: failing tests → implement → golden regen + review diff → frontend tests/build → commit.

### Task 14 (C4): Index panels (1d holding with slow signals, 1w holding)

**Files:**
- Create: `src/sigforge/layer2_factor/index_panels.py` (factor panel DBs `factor_panel_index20_1d.db`, `_1w.db` in the existing `factor_values` / `forward_returns` schema; members per month from C2)
- Create: `scripts/research/build_index_panels.py`
- Test: `tests/test_index_panels.py`

**Interfaces:**
- Factors (priority 1): `ret_7d`, `ret_30d` (momentum), `size_qv90` = log 90-day median quote volume, `amihud_30d` = mean(|ret_1d| / quote_volume) over 30 days, `vol_30d`; forward returns `1d` (daily panel) and `1w` (Monday 00:00 UTC panel). Point-in-time: a factor at `ts` uses bars closed before `ts`; only that month's members.

- [ ] Steps: tests (PIT: no bar at or after ts used; membership switch at month boundary; weekly timestamps are Mondays; forward return of the last bar missing, not zero) → implement → build once → commit.

## Part D — Adversarial fact audit

### Task 15 (D1)

- Re-verify every factual statement written on 2026-11-04 (two proposals, amendment record, ledger entries, OPEN-ISSUES rows, final report) against code and data; list each claim with FACT / corrected / UNKNOWN in `docs/refactor/2026-11-04-implementation-audit.md`.
- Full suite, governance check, ruff, Frozen Zone diff, lock checks; end-to-end runs: scheduler once, `sf admin live-gate`, certification on a fixture package through `evaluate_evidence_package`, index generator status, panel builder.
- Commit the audit.
