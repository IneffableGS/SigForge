# Workflow Parity + Compare Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans. Steps use checkbox (`- [ ]`) syntax.

**Goal:** Extract shared decision pipeline from AnalyzeService, point workflow nodes at it for parity, and add `workflow compare analyze` with CompareSnapshot diff — without OpsGate/live publish in workflow.

**Architecture:** `application/decision_pipeline.py` shared steps; AnalyzeService + workflow nodes call same functions; compare CLI runs both sides (prefer shared snapshot) and diffs.

**Tech Stack:** Python 3.11+, existing AnalyzeService / workflow engine, pytest.

**Spec:** `docs/superpowers/specs/2026-07-12-workflow-parity-compare-design.md`

**Model constraint (if Subagent-Driven):** only `auto` (omit model), `composer-2.5-fast`, or `grok-4.5-fast-xhigh`.

---

## File map

| File | Action |
|------|--------|
| `src/sigforge/application/decision_pipeline.py` | Create |
| `src/sigforge/application/factory.py` | Modify — AnalyzeService.analyze calls shared steps |
| `src/sigforge/workflow/nodes/fetch.py` | Modify |
| `src/sigforge/workflow/nodes/forecast.py` | Modify |
| `src/sigforge/workflow/nodes/scenario.py` | Modify |
| `src/sigforge/workflow/nodes/research.py` | Modify |
| `src/sigforge/workflow/nodes/council.py` | Modify |
| `src/sigforge/workflow/nodes/alpha_gate.py` | Modify |
| `src/sigforge/workflow/compare.py` | Create — CompareSnapshot + diff |
| `src/sigforge/cli/workflow.py` | Modify — `compare analyze` |
| `tests/test_decision_pipeline.py` | Create |
| `tests/test_workflow_compare.py` | Create |
| `docs/.../2026-07-12-workflow-parity-compare-design.md` | Status 已实现 |
| README short note | Modify |

---

### Task 1: `prepare_snapshot` + fetch parity

**Files:** `decision_pipeline.py`, `factory.py`, `nodes/fetch.py`, `tests/test_decision_pipeline.py`

- [x] **Step 1: Failing test** — mock app/hub: `prepare_snapshot` calls `get_snapshot` with `require_min_bars`, sets `data_market_mode` / `execution_mode` meta; optional enrich flags respected when runtime says so.

- [x] **Step 2: Extract** from `AnalyzeService.analyze` ~L741–833 into:

```python
async def prepare_snapshot(
    app, symbol, *, timeframe=None, profile=None, trace_id=None, progress=None, horizon=None
) -> tuple[MarketSnapshot, int, Any]:  # snapshot, horizon, runtime
```

- [x] **Step 3:** AnalyzeService calls it; `fetch.py` node calls it and sets `ctx.snapshot` (store horizon/runtime on ctx.extras if needed).

- [x] **Step 4:** Commit `feat(decision): extract prepare_snapshot for analyze/workflow parity`

---

### Task 2: forecast / scenario / research / council / alpha_gate parity

**Files:** `decision_pipeline.py`, `factory.py`, remaining nodes, tests

- [x] Extract `run_forecast`, `run_scenario`, `run_research`, `run_council`, `run_alpha_gate` from AnalyzeService (~L835–1005 for decision parts; gate without OpsGate publish).

- [x] Council always callable with `publish=False, publish_intent=False` from workflow; AnalyzeService keeps existing publish behavior via parameters.

- [x] `run_alpha_gate`: include profile composite/min_factor when resolvable (same as analyze); return `AlphaGateResult`.

- [x] Wire all workflow nodes to shared functions.

- [x] Tests: static_data or mocks — forecast trend path / council no-publish / gate result shape.

- [x] Commit `feat(decision): share forecast/research/council/gate between analyze and workflow`

**Avoid** running full hanging `test_analyze_service` every step; run targeted mocks + one static smoke if fast.

---

### Task 3: CompareSnapshot + `workflow compare analyze`

**Files:** `workflow/compare.py`, `cli/workflow.py`, `tests/test_workflow_compare.py`

- [x] **Types:**

```python
class CompareSnapshot(BaseModel):
    symbol: str
    timeframe: str
    forecast_trend: str | None = None
    forecast_confidence: float | None = None
    forecast_horizon: int | None = None
    research_sentiment: float | None = None
    research_confidence: float | None = None
    decision_action: str | None = None
    decision_confidence: float | None = None
    regime: str | None = None
    gate_allowed: bool | None = None
    gate_reason: str | None = None

def diff_compare(a: CompareSnapshot, b: CompareSnapshot, *, tol_confidence: float = 0.05) -> list[dict]:
    ...

def snapshots_match(...) -> bool: ...
```

- [x] Builders: from AnalyzeResult + explicit gate; from WorkflowContext after run (skip bridge or ignore).

- [x] CLI:

```text
sig-forge workflow compare analyze --symbol BTC/USDT [-t 1h] [--profile ...] [--json] [--tol-confidence 0.05]
```

Prefer: one `prepare_snapshot`, then run decision steps for both (or AnalyzeService + workflow with shared snapshot injection if practical). Exit 0 match / 1 diff.

- [x] Tests: identical snapshots → match; confidence delta > tol → fail; CLI dry fixture.

- [x] Commit `feat(cli): add workflow compare analyze`

---

### Task 4: Docs + regression

- [x] Spec status 已实现; README note on compare; list known diffs if any
- [x] Regression:

```text
pytest tests/test_decision_pipeline.py tests/test_workflow_compare.py tests/test_workflow_nodes.py tests/test_workflow_cli.py tests/test_workflow_engine.py tests/test_workflow_loader.py -q
```

- [ ] Optional quick static analyze smoke if stable
- [x] Commit `docs: mark workflow parity compare design implemented`

---

## Spec coverage

| Spec | Task |
|------|------|
| prepare_snapshot shared | 1 |
| forecast…gate shared | 2 |
| compare CLI | 3 |
| no OpsGate/live in workflow | 2–3 |
| docs / known diffs | 4 |

## Notes

- AnalyzeService gate today may not surface on AnalyzeResult — compare builders must capture gate explicitly.
- Do not merge OpsGate into workflow nodes.
- Small commits; keep factory.py changes reviewable.
