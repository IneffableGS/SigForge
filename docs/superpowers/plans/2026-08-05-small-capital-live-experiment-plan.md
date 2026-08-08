# Small-Capital Live Experiment Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** In ≤7 days, safely reach the first real ≤200 USDT controlled trade, by adding CLI config/data-dir isolation and an isolated `config/small_live` profile — with no changes to factory / pipeline / OMS / risk / safety / recovery.

**Architecture:** The only business-code change is `src/sigforge/cli/trade.py` (add `--config-dir` / `--data-dir` to `trade` and `trade-confirm`, pass-through to the existing `build_app`). A new `config/small_live/` directory (4 YAML files copied from `config/soak_testnet/` with a fixed delta list) plus a fresh `data/small_live/` provide full runtime isolation. All existing safety mechanisms (HITL, kill, flatten, recovery, truth, quote, thin-capital, ops-gate) are kept untouched and are regression-tested.

**Tech Stack:** Python 3.11+, argparse CLI, pydantic settings, pytest, CCXT native Binance adapter.

---

## Approved Spec Reference

`docs/superpowers/specs/2026-08-05-small-capital-live-experiment-design.md` (committed `4c468d4`, user-approved).

## Non-Goals (do NOT implement)

- RiskStateService automatic daily-loss/drawdown loop (P1, later).
- Phase 13 / OOS / Alpha Claim / lifecycle promotion / validate / cycle-advance / claim-assess / approve.
- Phase 10 / ADR-0514 / canonical lifecycle / claim DB changes.
- Freqtrade cleanup, bandit / regime / FinRL / Chroma / new models, OKX / multi-venue.
- Any OMS / execution / risk / safety / recovery refactor; any change to factory / pipeline.
- README / historical doc fixes.

## Fixed Facts (verified on master `ef9b190`)

- `build_app(mode, *, config_dir="config", data_dir="data", with_execution=True)` already forwards both to the mode factories.
- `build_live_app` forces `backend=native` and constructs `BinanceExchange` (mainnet).
- `ConfigCenter.load(name)` reads `<config_dir>/<name>.yaml`; missing file raises `FileNotFoundError`; the small_live profile therefore needs all 4 YAML files.
- `register_market_data_sources(hub, env, settings)` does NOT receive `data_dir`; with `data_dir=None` the santiment cache falls back to `data/santiment`, ETF dir to CWD `etf_flow/`, liquidation rollup to CWD `liquidation_rollup.db`, and analysis traces use config `data_root` relative to CWD. **Mitigation (config-only, in scope):** small_live disables `santiment.enabled`, `derivatives_extra_enabled` (kills ETF+liquidation registration), and `observability.analysis_trace.enabled`. Everything else (DBs, chroma, feature_store, audit, market cache) resolves under `data_dir`.
- `-10 USDT/day` is a **manual operator stop threshold**, not an automatic loss cap and not a guarantee. The automatic daily-loss loop is NOT wired into the runtime and must not be described as active.
- `controlled live experiment ≠ Alpha Validity ≠ Profitability Claim ≠ Production Promotion`.

---

## File Structure

| Path | Responsibility | Action |
|---|---|---|
| `src/sigforge/cli/trade.py` | CLI parsers + pass-through of `--config-dir/--data-dir` | Modify (only business code) |
| `tests/test_cli_small_live_dirs.py` | Unit tests: parser defaults, explicit values, cmd pass-through | Create |
| `config/small_live/sigforge.yaml` | Small-capital live profile (main config) | Create |
| `config/small_live/sigforge_risk.yaml` | Live risk limits (byte-copy of soak) | Create |
| `config/small_live/sigforge_regime_weights.yaml` | Regime weights (byte-copy of soak) | Create |
| `config/small_live/sigforge_regime_models.yaml` | Regime→model routing (byte-copy of soak) | Create |
| `tests/test_small_live_profile.py` | Profile content, build, isolation tests | Create |
| `data/small_live/` | Empty runtime data dir (created by factory on first build) | Created at runtime, not in git |

---

### Task 1: CLI `--config-dir` / `--data-dir` for `trade` and `trade-confirm`

**Files:**
- Modify: `src/sigforge/cli/trade.py`
- Test: `tests/test_cli_small_live_dirs.py`

- [ ] **Step 1: Write the failing test file**

Create `tests/test_cli_small_live_dirs.py`:

```python
"""CLI config/data dir isolation for trade / trade-confirm (small-live experiment)."""
from __future__ import annotations

import argparse
import asyncio

import pytest

from sigforge.cli import trade as trade_mod


def _subparsers() -> argparse._SubParsersAction:
    parser = argparse.ArgumentParser(prog="sig-forge")
    return parser.add_subparsers(dest="command", required=True)


def _parse(sub, argv: list[str]) -> argparse.Namespace:
    return sub.parse_args(argv)


def test_trade_parser_defaults_config_data_dirs():
    sub = _subparsers()
    trade_mod.register_parsers(sub)
    ns = _parse(sub, ["trade", "BTC/USDT"])
    assert ns.config_dir == "config"
    assert ns.data_dir == "data"


def test_trade_parser_explicit_config_data_dirs():
    sub = _subparsers()
    trade_mod.register_parsers(sub)
    ns = _parse(
        sub,
        [
            "trade",
            "BTC/USDT",
            "--config-dir",
            "config/small_live",
            "--data-dir",
            "data/small_live",
        ],
    )
    assert ns.config_dir == "config/small_live"
    assert ns.data_dir == "data/small_live"


def test_trade_confirm_parser_config_data_dirs():
    sub = _subparsers()
    trade_mod.register_parsers(sub)
    ns = _parse(
        sub,
        [
            "trade-confirm",
            "appr-abc",
            "--config-dir",
            "config/small_live",
            "--data-dir",
            "data/small_live",
        ],
    )
    assert ns.config_dir == "config/small_live"
    assert ns.data_dir == "data/small_live"


def test_cmd_trade_passes_config_data_dirs(monkeypatch):
    captured: dict = {}

    def fake_build_app(mode, **kwargs):
        captured["mode"] = mode
        captured.update(kwargs)
        raise AssertionError("build_app called")

    import sigforge.application.factory as factory_mod

    monkeypatch.setattr(factory_mod, "build_app", fake_build_app)
    ns = argparse.Namespace(
        symbol="BTC/USDT",
        shadow_dry_run=False,
        testnet=False,
        live=True,
        confirm=False,
        dry_run=False,
        json=False,
        profile="live_credible",
        config_dir="config/small_live",
        data_dir="data/small_live",
    )
    with pytest.raises(AssertionError):
        asyncio.run(trade_mod.cmd_trade(ns))
    assert captured["mode"] == "live"
    assert captured["config_dir"] == "config/small_live"
    assert captured["data_dir"] == "data/small_live"


def test_cmd_trade_defaults_config_data_dirs(monkeypatch):
    captured: dict = {}

    def fake_build_app(mode, **kwargs):
        captured["mode"] = mode
        captured.update(kwargs)
        raise AssertionError("build_app called")

    import sigforge.application.factory as factory_mod

    monkeypatch.setattr(factory_mod, "build_app", fake_build_app)
    ns = argparse.Namespace(
        symbol="BTC/USDT",
        shadow_dry_run=False,
        testnet=False,
        live=False,
        confirm=False,
        dry_run=False,
        json=False,
        profile="live_credible",
    )
    with pytest.raises(AssertionError):
        asyncio.run(trade_mod.cmd_trade(ns))
    assert captured["mode"] == "paper"
    assert captured["config_dir"] == "config"
    assert captured["data_dir"] == "data"


def test_cmd_trade_confirm_passes_config_data_dirs(monkeypatch):
    captured: dict = {}

    def fake_build_app(mode, **kwargs):
        captured["mode"] = mode
        captured.update(kwargs)
        raise AssertionError("build_app called")

    import sigforge.application.factory as factory_mod

    monkeypatch.setattr(factory_mod, "build_app", fake_build_app)
    ns = argparse.Namespace(
        approval_id="appr-abc",
        shadow_dry_run=False,
        testnet=False,
        live=True,
        json=False,
        config_dir="config/small_live",
        data_dir="data/small_live",
    )
    with pytest.raises(AssertionError):
        trade_mod.cmd_trade_confirm(ns)
    assert captured["mode"] == "live"
    assert captured["config_dir"] == "config/small_live"
    assert captured["data_dir"] == "data/small_live"
```

- [ ] **Step 2: Run the tests and verify they fail**

Run:
```powershell
.venv\Scripts\python.exe -m pytest tests/test_cli_small_live_dirs.py -q
```
Expected: FAIL — `error: unrecognized arguments: --config-dir` (parser tests) and `AttributeError: 'Namespace' object has no attribute 'config_dir'` (cmd pass-through tests).

- [ ] **Step 3: Minimal implementation in `src/sigforge/cli/trade.py`**

3a. In `cmd_trade`, replace:

```python
    mode = mode_from_args(args)
    app = build_app(mode, with_execution=True)
```

with:

```python
    mode = mode_from_args(args)
    app = build_app(
        mode,
        with_execution=True,
        config_dir=getattr(args, "config_dir", "config"),
        data_dir=getattr(args, "data_dir", "data"),
    )
```

3b. In `cmd_trade_confirm`, replace:

```python
    mode = mode_from_args(args)
    app = build_app(mode, with_execution=True)
```

with:

```python
    mode = mode_from_args(args)
    app = build_app(
        mode,
        with_execution=True,
        config_dir=getattr(args, "config_dir", "config"),
        data_dir=getattr(args, "data_dir", "data"),
    )
```

3c. In `register_parsers`, inside the `trade` parser block (after the `--profile` argument), add:

```python
    trade.add_argument("--config-dir", default="config", help="Config directory (default: config)")
    trade.add_argument("--data-dir", default="data", help="Data directory (default: data)")
```

3d. In `register_parsers`, inside the `trade_confirm` parser block (after the `--json` argument), add:

```python
    trade_confirm.add_argument("--config-dir", default="config", help="Config directory (default: config)")
    trade_confirm.add_argument("--data-dir", default="data", help="Data directory (default: data)")
```

- [ ] **Step 4: Run the tests and verify they pass**

Run:
```powershell
.venv\Scripts\python.exe -m pytest tests/test_cli_small_live_dirs.py -q
```
Expected: PASS (7 passed).

- [ ] **Step 5: CLI regression**

Run:
```powershell
.venv\Scripts\python.exe -m pytest tests/test_cli_dry_run_mode.py tests/test_cli_progress_hitl.py tests/test_sf_cli.py -q
```
Expected: PASS.

- [ ] **Step 6: Commit**

```powershell
rtk git add src/sigforge/cli/trade.py tests/test_cli_small_live_dirs.py
rtk git commit -m "feat(cli): add --config-dir/--data-dir to trade and trade-confirm"
```

---

### Task 2: small_live profile (4 YAML) + content / build / isolation tests

**Files:**
- Create: `config/small_live/sigforge.yaml`
- Create: `config/small_live/sigforge_risk.yaml`
- Create: `config/small_live/sigforge_regime_weights.yaml`
- Create: `config/small_live/sigforge_regime_models.yaml`
- Test: `tests/test_small_live_profile.py`

- [ ] **Step 1: Write the failing test file**

Create `tests/test_small_live_profile.py`:

```python
"""small_live profile content + build + data isolation (approved design spec)."""
from __future__ import annotations

from pathlib import Path

from sigforge.application.factory import build_live_app
from sigforge.core.config.settings import EnvSettings, load_sigforge_settings

REPO_ROOT = Path(__file__).resolve().parents[1]
SMALL_LIVE_CONFIG = REPO_ROOT / "config" / "small_live"

SAFETY_FLAGS = (
    "mode_runtime_v0",
    "oms_lifecycle_v0",
    "execution_quote_v0",
    "risk_guard_v0",
    "fill_immutable_v0",
    "outcome_lifecycle_v0",
    "approval_expired_v0",
    "kill_switch_v0",
    "adapter_idempotency_v0",
    "recovery_v0",
    "native_alpha_projection_v0",
    "emergency_gate_v0",
    "ops_gate_phases_v0",
    "capital_thin_limits_v0",
)


def _tree(path: Path) -> dict[str, int]:
    return {
        str(p.relative_to(path)): p.stat().st_size
        for p in sorted(path.rglob("*"))
        if p.is_file()
    }


def test_small_live_four_yaml_files_exist():
    for name in (
        "sigforge.yaml",
        "sigforge_risk.yaml",
        "sigforge_regime_weights.yaml",
        "sigforge_regime_models.yaml",
    ):
        assert (SMALL_LIVE_CONFIG / name).is_file(), name


def test_small_live_profile_safety_deltas():
    settings = load_sigforge_settings(SMALL_LIVE_CONFIG)
    exec_cfg = settings.execution
    assert exec_cfg.backend == "native"
    assert exec_cfg.auto_confirm_modes == []
    for flag in SAFETY_FLAGS:
        assert getattr(exec_cfg, flag) is True, flag
    assert settings.testnet is False
    assert settings.live_capital_min_usdt == 100.0
    assert settings.live_capital_max_usdt == 200.0
    assert settings.symbols == ["BTC/USDT"]
    ops = settings.alpha.ops_gate
    assert ops.enabled is True
    assert ops.force_open is False
    assert ops.require_ft_health is False
    assert ops.soft_block_modes == ["live"]


def test_small_live_profile_isolation_deltas():
    settings = load_sigforge_settings(SMALL_LIVE_CONFIG)
    dp = settings.data_providers
    assert dp.santiment.enabled is False
    assert dp.derivatives_extra_enabled is False
    assert settings.observability.analysis_trace.enabled is False


def test_build_live_app_uses_small_live_profile(tmp_path):
    data_dir = tmp_path / "small_live_data"
    app = build_live_app(
        config_dir=str(SMALL_LIVE_CONFIG),
        data_dir=str(data_dir),
        env=EnvSettings(api_key="k", api_secret="s", testnet=True),
    )
    assert app.mode == "live"
    assert app.settings.execution.backend == "native"
    assert app.pipeline is not None
    assert app.pipeline.signal_bridge is None
    assert type(app.pipeline.oms.exchange).__name__ == "BinanceExchange"


def test_small_live_build_confinement(tmp_path):
    config_before = _tree(SMALL_LIVE_CONFIG)
    data_dir = tmp_path / "small_live_data"
    build_live_app(
        config_dir=str(SMALL_LIVE_CONFIG),
        data_dir=str(data_dir),
        env=EnvSettings(api_key="k", api_secret="s", testnet=True),
    )
    assert _tree(SMALL_LIVE_CONFIG) == config_before
    assert data_dir.is_dir()
    outside = [
        str(p) for p in tmp_path.rglob("*") if "small_live_data" not in str(p)
    ]
    assert outside == []
```

- [ ] **Step 2: Run the tests and verify they fail**

Run:
```powershell
.venv\Scripts\python.exe -m pytest tests/test_small_live_profile.py -q
```
Expected: FAIL — `FileNotFoundError: [Errno 2] ... config\small_live\sigforge.yaml` (directory does not exist yet).

- [ ] **Step 3: Create the four YAML files**

3a. Copy byte-identical:
- `config/soak_testnet/sigforge_risk.yaml` → `config/small_live/sigforge_risk.yaml`
- `config/soak_testnet/sigforge_regime_weights.yaml` → `config/small_live/sigforge_regime_weights.yaml`
- `config/soak_testnet/sigforge_regime_models.yaml` → `config/small_live/sigforge_regime_models.yaml`

3b. Create `config/small_live/sigforge.yaml` = copy of `config/soak_testnet/sigforge.yaml` with the following EXACT replacements (nothing else changes):

```yaml
# 1) top-level
testnet: false

# 2) capital
live_capital_max_usdt: 200.0

# 3) symbols
symbols:
- BTC/USDT

# 4) data providers (isolation: no cache-writing L1 providers)
data_providers:
  santiment:
    enabled: false
  derivatives_extra_enabled: false

# 5) ops gate
alpha:
  ops_gate:
    force_open: false

# 6) observability (no CWD-relative trace writes)
observability:
  analysis_trace:
    enabled: false
```

All other content (safety flags `=true`, `execution.backend: native`, `auto_confirm_modes: []`, `data_market_mode: mainnet`, `layer_health`, `data_gate`, `sigforge_risk` values, regime files) remains exactly as in the soak profile.

- [ ] **Step 4: Run the tests and verify they pass**

Run:
```powershell
.venv\Scripts\python.exe -m pytest tests/test_small_live_profile.py -q
```
Expected: PASS (6 passed).

- [ ] **Step 5: Commit**

```powershell
rtk git add config/small_live tests/test_small_live_profile.py
rtk git commit -m "feat(small-live): add isolated small-capital live profile"
```

---

### Task 3: Safety-mechanism regression sweep

**Files:** none (verification only; fix only if a regression is found, then commit the fix separately).

- [ ] **Step 1: Run the audit safety test set**

Run:
```powershell
.venv\Scripts\python.exe -m pytest tests/test_kill_switch.py tests/test_emergency_flatten.py tests/test_safety_state_machine.py tests/test_position_sync_blocks_open.py tests/test_execution_truth_reconciliation.py tests/test_execution_truth_risk_guard.py tests/test_execution_truth_startup.py tests/test_execution_quote_stale_gate.py tests/test_position_sizer_uses_execution_quote.py tests/test_risk_capital_circuit.py tests/test_risk_state_service.py tests/test_risk_service_enact_integration.py tests/test_risk_rules.py tests/test_risk_rules_exposure.py tests/test_risk_state_drawdown.py tests/test_fill_recovery.py tests/test_ops_gate_soft_block.py tests/test_approval_expired.py tests/test_capital_thin_limits_settings.py tests/test_native_factory_backend.py tests/test_emergency_gate.py tests/test_ops_gate.py tests/test_ops_gate_phases.py tests/test_approval.py tests/test_native_recovery_wiring.py tests/test_live_credible.py tests/test_outcome_lifecycle.py -q
```
Expected: PASS (231 passed — same set as the audit).

- [ ] **Step 2: Run the new + CLI regression together**

Run:
```powershell
.venv\Scripts\python.exe -m pytest tests/test_cli_small_live_dirs.py tests/test_small_live_profile.py tests/test_cli_dry_run_mode.py tests/test_cli_progress_hitl.py tests/test_sf_cli.py -q
```
Expected: PASS.

- [ ] **Step 3: If any test fails, fix only the regression (minimal diff) and commit separately; otherwise no commit.**

---

### Task 4: Operator pre-live verification (gated — executed only after user approval and live-key provisioning)

**Files:** none. These commands are run by the operator in the live window; none place a real order except the final HITL `trade-confirm`.

- [ ] **Step 1: Build smoke**
Run:
```powershell
.venv\Scripts\python.exe -c "from sigforge.application.factory import build_live_app; from sigforge.core.config.settings import load_env_settings; app = build_live_app(config_dir='config/small_live', data_dir='data/small_live', env=load_env_settings()); print(app.mode, app.settings.execution.backend, type(app.pipeline.oms.exchange).__name__, app.pipeline.signal_bridge)"
```
Expected: `live native BinanceExchange None`.

- [ ] **Step 2: live-preflight**
Run:
```powershell
sig-forge admin live-preflight --symbol BTC/USDT
```
Expected: ok=true (layer health + ML artifact).

- [ ] **Step 3: Dry-run trade (no order)**
Run:
```powershell
sig-forge trade BTC/USDT --live --config-dir config/small_live --data-dir data/small_live --dry-run --json
```
Expected: risk pre-check passes; no order_id; no approval created.

- [ ] **Step 4: Native recovery**
Run:
```powershell
sig-forge admin native-recovery --config-dir config/small_live --data-dir data/small_live --all-symbols --json
```
Expected: exit 0, `opens_blocked=false`, `truth_verified=true`, `reconciliation_pass=true`.

- [ ] **Step 5: Kill/resume + flatten drills**
Run:
```powershell
sig-forge admin kill --data-dir data/small_live --confirm KILL
sig-forge admin kill-status --data-dir data/small_live
sig-forge admin resume --data-dir data/small_live --confirm RESUME
sig-forge admin flatten --config-dir config/small_live --data-dir data/small_live --mode live --confirm FLATTEN
```
Expected: kill → status shows kill_switch=true; resume restores; flatten on empty account → ok, no orders.

- [ ] **Step 6: Approval expiry / quote stale / thin-capital / ops-gate soft-block**
Run:
```powershell
.venv\Scripts\python.exe -m pytest tests/test_approval_expired.py tests/test_execution_quote_stale_gate.py tests/test_capital_thin_limits_settings.py tests/test_ops_gate_soft_block.py -q
sig-forge admin ops-gate --phase all --json
```
Expected: tests PASS; ops-gate verdict reflects current samples (likely `no_go`); with `force_open=false`, an OPEN path reports the ops-gate soft-block (application-layer, `ops_gate_block` state) instead of silently passing.

- [ ] **Step 7: Data isolation check**
Run:
```powershell
Get-FileHash data/alpha_lifecycle.db, data/factor_panel_phase10.db, data/ohlcv_history_phase13.db, data/factor_panel_phase13.db | Format-Table
```
Expected: hashes unchanged from a pre-run baseline; no new `santiment/`, `etf_flow/`, or `liquidation_rollup.db` files at repo root / `data/`.

- [ ] **Step 8: First real trade (HITL, operator-only)**
Run:
```powershell
sig-forge trade BTC/USDT --live --config-dir config/small_live --data-dir data/small_live --json
sig-forge trade-confirm <approval_id> --live --config-dir config/small_live --data-dir data/small_live --json
```
Expected: approval_id created; after explicit confirm, order fills; `live_alpha` row with fill_id/oms_fill=true appears in `data/small_live/sigforge_evaluation.db`; `admin native-recovery` still PASSES afterwards.

- [ ] **Step 9: First-week manual daily-loss stop procedure (operator discipline, NOT automatic)**
- Check equity daily; when day PnL reaches **-10 USDT (manual threshold)**, immediately run:
```powershell
sig-forge admin kill --data-dir data/small_live --confirm KILL
sig-forge admin flatten --config-dir config/small_live --data-dir data/small_live --mode live --confirm FLATTEN
```
- Do not describe -10 USDT as a maximum loss or a system guarantee; the automatic RiskStateService loop is NOT wired into the runtime.

---

## Self-Review (run after writing, before execution)

1. **Spec coverage:** §3 CLI isolation → Task 1; §4 four-YAML profile + deltas → Task 2; §5 data isolation → Task 2 (isolation deltas + confinement test) + Task 4 Step 7; §6 pre-live checklist → Task 4; §7 safety boundaries → Task 3 regression; §8 manual daily-stop → Task 4 Step 9; §9 prohibitions → Non-Goals; §10 TDD scope → Tasks 1–3; §11 non-claims → Non-Goals + plan facts.
2. **Placeholder scan:** no TBD/TODO; all commands and expected outputs are concrete.
3. **Type/interface consistency:** `build_app(mode, with_execution=True, config_dir=..., data_dir=...)` matches the factory signature used by `cmd_trade`/`cmd_trade_confirm`; `getattr(args, ...)` defaults keep Namespace-based callers working; settings field names (`settings.testnet`, `settings.symbols`, `settings.live_capital_min_usdt/max_usdt`, `settings.execution.<flag>`, `settings.alpha.ops_gate.force_open/soft_block_modes/require_ft_health`, `settings.data_providers.santiment.enabled`, `settings.data_providers.derivatives_extra_enabled`, `settings.observability.analysis_trace.enabled`) match `src/sigforge/core/config/settings.py`.
4. **Scope consistency:** only `trade.py` + 4 YAML + tests are touched; no factory/pipeline/OMS/risk/safety/recovery changes; no Phase 13 / claim / lifecycle / README work.

---

## Execution Handoff

After the user approves this plan:

1. **Subagent-Driven (recommended)** — dispatch a fresh subagent per task, review between tasks.
2. **Inline Execution** — execute in this session with `superpowers:executing-plans`, batch with checkpoints.
