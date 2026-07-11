# Rule tools + tool_trace Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans.

**Goal:** Make JSON rule agents call declared tools when inputs are missing (always call `compute_indicators`), and attach `metadata.tool_trace` summaries.

**Architecture:** Async `ensure_inputs` prefetch in `rule_engine` before scoring; `runner` awaits async `run_rule_engine`.

**Tech Stack:** Existing ToolRegistry / JsonAgentRunner / pytest.

**Spec:** `docs/superpowers/specs/2026-07-11-rule-tools-trace-design.md`

---

### Task 1: Async ensure_inputs + tool_trace in rule_engine

**Files:**
- Modify: `src/sigforge/layer4_decision/json_agents/rule_engine.py`
- Modify: `src/sigforge/layer4_decision/json_agents/runner.py`
- Modify: `tests/test_json_agent_rule.py`
- Create or extend: `tests/test_json_agent_rule_tools.py`

- [ ] **Step 1: Failing tests**

```python
@pytest.mark.asyncio
async def test_trend_follower_calls_compute_indicators_and_skips_snapshot_when_ohlcv_present():
    # rising bars snapshot; no hub
    # report.metadata["tool_trace"] contains compute_indicators ok=True
    # no datahub_get_snapshot in trace

@pytest.mark.asyncio
async def test_empty_ohlcv_fetches_snapshot_via_tool():
    # snapshot ohlcv=[]; FakeHub returns bars
    # runner with hub=FakeHub, tools=build_builtin_registry()
    # trace includes datahub_get_snapshot ok=True
```

- [ ] **Step 2: Implement**

- Change `run` to `async def run(...)`
- `ensure_inputs` builds working snapshot copy / indicators from tools
- Refactor `_run_trend_follower` to accept precomputed indicators dict optional
- Record tool_trace list on metadata
- Update runner to `await run_rule_engine(...)`
- Update any sync callers

- [ ] **Step 3: pytest** related tests PASS

- [ ] **Step 4: Commit** `feat(l4): rule agents prefetch via tools with tool_trace`

---

### Task 2: Spec status + regression

- [ ] Mark design status 已实现
- [ ] Run: `pytest tests/test_json_agent_rule.py tests/test_json_agent_llm.py tests/test_orchestrator_json_seats.py tests/test_tool_builtins.py -q`
- [ ] Commit `docs: mark rule-tools-trace design implemented`
