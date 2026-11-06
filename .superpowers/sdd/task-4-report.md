# Task 4 Report: Wire AnalyzeService + L1 / L2 / L4 / rule calc

**Status:** DONE  
**Commit:** `163fbf0` — feat(trace): wire AnalyzeService and L1-L4 span capture  
**Branch:** `feature/full-analysis-trace`

## Summary

Wired Analysis Trace capture through the full analyze path: `AnalyzeService.analyze` binds a `TraceRecorder` when `observability.analysis_trace.enabled`, and L1 / L2 / L4 / rule engine emit layer/phase/agent/calc/degrade spans plus lean JSON artifacts. Trace write failures are isolated and never fail analyze; EventStore lean replay remains unchanged.

## Deliverables

| File | Action |
|------|--------|
| `tests/test_analysis_trace_analyze_wire.py` | Created — end-to-end wire test |
| `src/sigforge/application/factory.py` | Modified — bind/finalize recorder around analyze |
| `src/sigforge/layer1_data/hub.py` | Modified — `layer:l1`, degrade children, truncated snapshot artifact |
| `src/sigforge/layer2_forecast/engine.py` | Modified — `layer:l2` + ensemble `calc` steps |
| `src/sigforge/layer4_decision/orchestrator.py` | Modified — phase spans + agent report/debate artifacts |
| `src/sigforge/layer4_decision/json_agents/rule_engine.py` | Modified — rule scoring `calc` steps when `capture_calc` |

## TDD Flow

1. Wrote `test_analyze_writes_analysis_trace` (paper app + monkeypatched `data_root`/`enabled`).
2. Implemented AnalyzeService bind + L1/L2/L4/rule span capture.
3. Verified green:
   - `tests/test_analysis_trace_analyze_wire.py` + `tests/test_analyze_service.py` → **4 passed**
   - Prior gateway/recorder/store → **6 passed**

## Interface Compliance

### `AnalyzeService.analyze`
- When `settings.observability.analysis_trace.enabled`: `AnalysisTraceStore.start_trace` → `TraceRecorder` → `bind_recorder`.
- Bind failures → log + fall back to `NullRecorder` (analyze continues).
- `try/finally`: `finalize(status, decision_summary)` + `reset_recorder`; finalize errors swallowed.
- `decision_summary` kept small: `action`, `regime`, `intent_type`.
- Analyze exception sets `finalize_status="error"` then re-raises.

### L1 (`MarketDataHub.get_snapshot`)
- `SpanKind.LAYER` name `l1`; skip artifact/end work if `start_span` returns `""`.
- Source meta with `degraded` / `fallback_errors` → child `SpanKind.DEGRADE`.
- Snapshot JSON artifact with OHLCV truncated to last 64 bars; span attrs include `bars_kept`.

### L2 (`ForecastEngine.forecast`)
- `SpanKind.LAYER` name `l2` around predict/ensemble.
- After `_ensemble`, short-lived `SpanKind.CALC` `ensemble` with steps: per-model weight + `merged_return`.

### L4 (`DecisionOrchestrator.analyze`)
- Outer `layer:l4`; phase spans: `analysts`, `debate`, `risk`, `pm`, `supervisor`.
- Each analyst report → `agent` span + summary JSON (thesis capped 500 chars).
- Each debate round → `agent` span (`debate_round_N`) with truncated theses.
- Phase artifacts stay summary-sized (bias/confidence/risk notes/action/errors).

### Rule engine
- After scoring: if not `NullRecorder` and `_capture_calc`, start `calc` span `rule:{id}`, `record_calc_steps` (`ma_signal`, `rsi_signal`, components, `score`), end span.
- Cap enforced by recorder `max_calc_steps`.

### Global constraints
| Constraint | Result |
|------------|--------|
| Trace write failures must not fail analyze | ✓ bind/finalize/span paths isolated |
| No fat LLM/tool payloads in EventStore | ✓ EventStore unchanged; artifacts in AnalysisTraceStore |
| `bus.replay` / `test_analyze_service` green | ✓ |
| `start_span == ""` skips further recording | ✓ |
| Small `decision_summary` | ✓ |

## Self-Review

| Check | Result |
|-------|--------|
| Wire test asserts trace + layer/phase spans + EventStore types | ✓ |
| NullRecorder no-ops safe at all layers | ✓ |
| OHLCV truncation / summary caps | ✓ |
| Existing analyze + prior trace tests | ✓ |
| Commit message matches brief | ✓ `163fbf0` |

### Minor notes (non-blocking)

- Wire test runtime ~6 minutes on this machine (paper analyze + cognitive stack); CI may want a marker/timeout budget.
- `analysis_trace.enabled` defaults to `True`, so harness analyzes also write under default `data_root` unless overridden.
- Large formatting churn in `factory.py` / `orchestrator.py` from span wrapping; behavior preserved aside from tracing.

## Test Summary

```
tests/test_analysis_trace_analyze_wire.py::test_analyze_writes_analysis_trace PASSED
tests/test_analyze_service.py — 3 passed
tests/test_analysis_trace_gateways.py + recorder + store — 6 passed
10 passed (wire+analyze ~353s; prior suite ~1.7s)
```

## Next Steps (Task 5+)

- Dashboard / query API over AnalysisTraceStore
- Optional: disable analysis_trace by default in paper harness / CI to avoid data-dir pollution and speed tests

---

## Review Fix Pass (Important findings)

**Status:** DONE  
**Commit:** `bce4272` — `fix(trace): harden L4 phase status, lean L1 artifact, public capture_calc`

### Fixes

1. **L4 phase spans** (`orchestrator.py`): each phase (`analysts` / `debate` / `risk` / `pm` / `supervisor`) tracks `*_status`; on exception `end_span(..., status="error")` before re-raise.
2. **L1 lean artifact** (`hub.py`): snapshot artifact is `{symbol, timeframe, metadata, sources, ohlcv[-64:]}` only — no full news/onchain/orderbook dumps; span attrs still include `bars_kept`.
3. **Public `capture_calc`** (`recorder.py` + `rule_engine.py`): `TraceRecorderProtocol` / `TraceRecorder` / `NullRecorder` expose `capture_calc`; rule engine uses `rec.capture_calc` (no `getattr(..., "_capture_calc")`); calc steps taken from existing score `components` + `score` meta.

### Re-test

```
tests/test_analysis_trace_analyze_wire.py::test_analyze_writes_analysis_trace PASSED
tests/test_analysis_trace_recorder.py::test_recorder_builds_span_tree PASSED
tests/test_analysis_trace_recorder.py::test_null_recorder_is_default PASSED
tests/test_analysis_trace_recorder.py::test_bind_exposes_recorder PASSED
4 passed, 1 warning in 51.91s
```
