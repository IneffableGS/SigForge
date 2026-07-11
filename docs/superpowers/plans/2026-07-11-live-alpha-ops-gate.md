# Live Alpha Ops Gate Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add unified `OpsGate` that evaluates samples/soak/gap/excess/decay (+ optional FT health) into `go|no_go`, expose `admin ops-gate` + daily Feishu summary, and soft-block testnet/live opens unless `force_open`.

**Architecture:** Single `evaluate_ops_gate(...)` module feeds CLI, daily-alpha, and soft-block at AlphaGate/AnalyzeService (or TradeService) open path. Thresholds live under `alpha.ops_gate`.

**Tech Stack:** Python 3.11+, existing EvaluationLedger / sample_progress / execution_gap / AlphaGate, pytest.

**Spec:** `docs/superpowers/specs/2026-07-11-live-alpha-ops-gate-design.md`

---

## File map

| File | Action |
|------|--------|
| `src/sigforge/core/config/settings.py` | Modify — `OpsGateSettings` + `AlphaSettings.ops_gate` |
| `config/sigforge.yaml` | Modify — `alpha.ops_gate` defaults |
| `src/sigforge/layer7_evolution/alpha/ops_gate.py` | Create — evaluate + result types + Feishu render |
| `src/sigforge/layer7_evolution/alpha/__init__.py` | Modify — export |
| `src/sigforge/cli/admin.py` | Modify — `ops-gate` command; wire daily-alpha summary |
| `src/sigforge/layer7_evolution/alpha/gate.py` or `application/factory.py` AnalyzeService | Modify — soft-block opens |
| `src/sigforge/cli/admin.py` doctor (optional) | Modify — short ops-gate line |
| `scripts/p0_daily_check.ps1` | Modify — call `ops-gate --json` / honor exit code |
| `docs/ops/p0-live-alpha-runbook.md` | Modify — cross-link ops-gate |
| `tests/test_ops_gate.py` | Create |
| `tests/test_ops_gate_soft_block.py` | Create |
| `tests/test_ops_gate_cli.py` | Create (light) |

---

### Task 1: Settings + `evaluate_ops_gate` core

**Files:** `settings.py`, `ops_gate.py`, `tests/test_ops_gate.py`, `config/sigforge.yaml`

- [ ] **Step 1: Failing tests**

```python
# tests/test_ops_gate.py
def test_ops_gate_insufficient_samples_no_go(tmp_path):
    # empty or few live_alpha rows → verdict no_go, samples.status fail

def test_ops_gate_gap_over_threshold_no_go(tmp_path):
    # seed execution_gap with large |gap| → gap_p50 fail → no_go

def test_ops_gate_passing_synthetic_go(tmp_path):
    # enough live_alpha spanning soak_days_target, gap p50 under max,
    # excess_alpha_bps > 0, decay ok, require_ft_health=False → go
```

Use `EvaluationLedger` like `tests/test_alpha_hub.py`. For gap use ledger `kind=execution_gap` payloads that `build_execution_gap_report` understands — read `execution_gap.py`. For excess prefer rows with `excess_alpha_bps` in live_alpha payload; OpsGate should mean `mean(excess)` over `excess_window_days` (or document fallback to benchmark summary if needed).

- [ ] **Step 2: Implement settings**

```python
class OpsGateSettings(BaseModel):
    enabled: bool = True
    gap_p50_max_bps: float = 15.0
    excess_min_bps: float = 0.0
    excess_window_days: int = Field(default=30, ge=1, le=365)
    soft_block_modes: list[Literal["paper", "testnet", "live"]] = Field(
        default_factory=lambda: ["testnet", "live"]
    )
    force_open: bool = False
    require_ft_health: bool = True
    result_cache_sec: float = Field(default=60.0, ge=0.0, le=600.0)

class AlphaSettings(...):
    ...
    ops_gate: OpsGateSettings = Field(default_factory=OpsGateSettings)
```

Add yaml under `alpha.ops_gate`.

- [ ] **Step 3: Implement `ops_gate.py`**

```python
@dataclass
class OpsCheck:
    key: str
    status: Literal["pass", "fail", "inconclusive", "skipped"]
    value: float | int | str | None
    threshold: float | int | str | None
    message: str = ""

@dataclass
class OpsGateResult:
    verdict: Literal["go", "no_go", "disabled"]
    checks: list[OpsCheck]
    reason: str
    live_count: int = 0
    # optional snapshot fields for Feishu
```

`evaluate_ops_gate(ledger, alpha_settings, *, ft_health_ok: bool | None = None, decay_ok: bool | None = None) -> OpsGateResult`

Checks:
- samples / soak via `build_live_sample_progress`
- gap via `build_execution_gap_report` → field **`p50_gap_bps`**
- excess: mean of `excess_alpha_bps` on recent live_alpha (implement small helper in ops_gate)
- decay: if `decay_ok is None` → inconclusive (or skipped if no monitor); caller may pass True/False
- ft_health: if `require_ft_health` and `ft_health_ok is False` → fail; if None → inconclusive

Verdict go only if no fail/inconclusive on required checks.

- [ ] **Step 4: PASS + Commit** `feat(alpha): add OpsGateSettings and evaluate_ops_gate`

---

### Task 2: CLI `ops-gate` + daily Feishu summary

**Files:** `cli/admin.py`, `ops_gate.py` render helper, `tests/test_ops_gate_cli.py`

- [ ] **Step 1: Tests** — `main`/`dispatch_admin` with `ops-gate --json` exits 0/1 matching verdict; disabled → 0 or distinct.

- [ ] **Step 2: Implement**

```text
sig-forge admin ops-gate [--json] [--push]
```

- Load app / ledger like alpha-report
- Resolve FT health via existing freqtrade-health helper if cheap; else pass `ft_health_ok=None` when unavailable
- Exit code: `0` if `go` or `disabled`; `1` if `no_go`
- `--push`: FeishuNotifier.send_text(render_ops_gate_feishu(result))

Wire **daily-alpha** to append/include ops-gate summary in Feishu text (daily push regardless of green/red — replace or extend sample_progress card).

- [ ] **Step 3: Commit** `feat(cli): add admin ops-gate and daily Go/No-Go summary`

---

### Task 3: Soft-block opens

**Files:** soft-block helper + AnalyzeService / TradeService / AlphaGate integration; `tests/test_ops_gate_soft_block.py`

- [ ] **Step 1: Tests**

```python
def test_soft_block_rejects_testnet_open_when_no_go(...):
def test_force_open_allows_despite_no_go(...):
def test_paper_mode_not_blocked(...):
def test_close_intent_not_blocked(...):
```

Prefer unit-testing a pure function:

```python
def should_soft_block_open(*, mode: str, intent_type: str, result: OpsGateResult, settings: OpsGateSettings) -> tuple[bool, str]:
```

Then one integration smoke with FakeAnalyze/Trade path if feasible without network.

- [ ] **Step 2: Implement**

Hook where live/testnet opens are proposed — **prefer AnalyzeService** after gate / before publish intent when `app.mode in soft_block_modes` and intent is open-like (`open`, `increase`, `enter` — match TradeIntent types in codebase).

Cache: module-level or app-level cache keyed by time using `result_cache_sec`.

On block: do not publish TRADE_INTENT; record reason (ledger `ops_gate_block` optional YAGNI — at least log/return clear error in trade CLI).

- [ ] **Step 3: Commit** `feat(alpha): soft-block testnet/live opens on ops-gate no_go`

---

### Task 4: Doctor + day check script + docs

**Files:** `admin.py` doctor, `scripts/p0_daily_check.ps1`, runbook, design status

- [ ] Doctor prints one-line ops-gate verdict when ledger present
- [ ] `p0_daily_check.ps1`: invoke `sig-forge admin ops-gate --json`; fail check on no_go (document that early soak may need `force_open` / `enabled: false`)
- [ ] Runbook: link to `admin ops-gate` and config keys
- [ ] Spec status → 已实现
- [ ] README one line under Alpha ops if section exists
- [ ] Regression: `pytest tests/test_ops_gate.py tests/test_ops_gate_soft_block.py tests/test_ops_gate_cli.py tests/test_sample_progress.py tests/test_alpha_hub.py -q`
- [ ] Commit `docs: mark live alpha ops gate design implemented`

---

## Spec coverage

| Spec | Task |
|------|------|
| OpsGate evaluate + thresholds | 1 |
| admin ops-gate + daily Feishu | 2 |
| soft_block + force_open | 3 |
| doctor / 日检 / runbook | 4 |
| paper/close not blocked | 3 |
| no Web UI | all |

## Notes

- Gap field name is **`p50_gap_bps`**
- Early soak: document `alpha.ops_gate.enabled: false` or `force_open: true`
- Do not change FT strategy code
- Keep paper_alpha / paper CLI out of this gate (live_alpha only)
