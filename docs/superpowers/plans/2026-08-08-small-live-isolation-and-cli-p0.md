# Small-Live Isolation & CLI P0 — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans
> to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax.

**Goal:** Close the three code-side P0 gaps that block a safe small-capital
live experiment: (1) small_live profile isolation deltas per the approved
design, (2) `trade`/`trade-confirm` `--config-dir`/`--data-dir` pass-through,
(3) live-preflight isolation-config gate + canonical path extension.

**Architecture:** Config-only changes to `config/small_live/sigforge.yaml`;
CLI parser + `build_app` pass-through in `src/sigforge/cli/trade.py`; a new
`isolation_config` check in `src/sigforge/application/live_preflight.py` plus
extended patterns in `src/sigforge/application/data_isolation.py`. No changes
to OMS / Risk / Safety / Recovery / Truth semantics.

**Tech Stack:** Python 3.11, argparse CLI, pydantic settings, pytest.

**Baseline:** `master` @ `1cfc8ce` + Production Hardening working tree
(uncommitted). Branch: `codex/p0-small-live-isolation`.

---

### Task 1: small_live profile isolation deltas

**Files:**
- Modify: `config/small_live/sigforge.yaml` (`data_providers.santiment.enabled`,
  `data_providers.derivatives_extra_enabled`,
  `observability.analysis_trace.enabled`, header comment)
- Test: `tests/test_small_live_config.py`

- [ ] **Step 1: Write the failing test**

Append to `tests/test_small_live_config.py`:

```python
def test_small_live_isolation_deltas() -> None:
    """Approved design §4/§5: CWD-relative providers must be disabled so a
    small_live runtime never writes outside data/small_live."""
    from sigforge.core.config.settings import load_sigforge_settings

    settings = load_sigforge_settings(str(SMALL_LIVE))
    dp = settings.data_providers
    assert dp.santiment.enabled is False
    assert dp.derivatives_extra_enabled is False
    assert settings.observability.analysis_trace.enabled is False
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m pytest tests/test_small_live_config.py::test_small_live_isolation_deltas -q`
Expected: FAIL (assertion `is True` / `enabled is True`).

- [ ] **Step 3: Apply config deltas**

In `config/small_live/sigforge.yaml`:
- `data_providers.santiment.enabled: true` → `false`
- `data_providers.derivatives_extra_enabled: true` → `false`
- `observability.analysis_trace.enabled: true` → `false`
- Fix the header comment to reference `config/small_live` instead of
  `config/soak_testnet`.

- [ ] **Step 4: Run test to verify it passes**

Run: `python -m pytest tests/test_small_live_config.py -q`
Expected: PASS.

### Task 2: trade / trade-confirm --config-dir / --data-dir

**Files:**
- Modify: `src/sigforge/cli/trade.py`
- Create: `tests/test_cli_small_live_dirs.py`

- [ ] **Step 1: Write the failing tests**

Create `tests/test_cli_small_live_dirs.py` (parser defaults/explicit values +
`cmd_trade`/`cmd_trade_confirm` pass-through with monkeypatched `build_app`).

- [ ] **Step 2: Run tests to verify they fail**

Run: `python -m pytest tests/test_cli_small_live_dirs.py -q`
Expected: FAIL (no `--config-dir` option; pass-through not implemented).

- [ ] **Step 3: Implement**

In `register_parsers`: add `--config-dir` (default `"config"`) and `--data-dir`
(default `"data"`) to both `trade` and `trade-confirm`. In `cmd_trade` and
`cmd_trade_confirm`: `build_app(mode, with_execution=True,
config_dir=getattr(args, "config_dir", "config"),
data_dir=getattr(args, "data_dir", "data"))`.

- [ ] **Step 4: Run tests to verify they pass**

Run: `python -m pytest tests/test_cli_small_live_dirs.py tests/test_wp08f_f5_trade_mode_demo.py -q`
Expected: PASS.

### Task 3: live-preflight isolation-config gate + canonical patterns

**Files:**
- Modify: `src/sigforge/application/live_preflight.py`
- Modify: `src/sigforge/application/data_isolation.py`
- Test: `tests/test_live_preflight.py`, `tests/test_data_isolation.py`

- [ ] **Step 1: Write the failing tests**

Add to `tests/test_live_preflight.py` a test that a config with
`santiment.enabled=True` / `derivatives_extra_enabled=True` /
`analysis_trace.enabled=True` fails the new `isolation_config` check; and to
`tests/test_data_isolation.py` assertions that the new canonical patterns are
present.

- [ ] **Step 2: Run tests to verify they fail**

Run: `python -m pytest tests/test_live_preflight.py tests/test_data_isolation.py -q`
Expected: FAIL (no `isolation_config` check; new patterns absent).

- [ ] **Step 3: Implement**

Add `_check_isolation_config(settings, data_dir, root)` to `live_preflight.py`
(gated on `data_dir_is_isolated`): require `santiment.enabled is False`,
`derivatives_extra_enabled is False`, `analysis_trace.enabled is False`
(or its `data_root` resolves inside `data_dir`). Extend
`data_isolation.CANONICAL_REL_PATTERNS` with `data/santiment`, `data/traces`,
`etf_flow`, `liquidation_rollup.db`.

- [ ] **Step 4: Run tests to verify they pass**

Run: `python -m pytest tests/test_live_preflight.py tests/test_data_isolation.py tests/test_small_live_config.py -q`
Expected: PASS.

### Task 4: Regression + commit

- [ ] Run WP-08 + security + env/execution regression subsets; full suite if time allows.
- [ ] `ruff check` on changed Python files (global `C:\Users\LBW_R\.local\bin\ruff.exe`).
- [ ] Logical commits on `codex/p0-small-live-isolation`:
  1. Production hardening as-is (exclude phase13 windowless-subprocess files).
  2. phase13 in-flight windowless-subprocess work (`core/subproc.py` + users).
  3. P0 closure (Tasks 1–3).
