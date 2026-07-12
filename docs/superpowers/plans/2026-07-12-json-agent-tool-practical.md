# JSON Agent / Tool Practical Enhancement Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans. Steps use checkbox (`- [ ]`) syntax.

**Goal:** Add five read-only tools, polish three JSON seats (prefetch + missing evidence + `tool_trace.summary`), surface tool traces in reports/`--show-tools`, and add `tools list` / `agent seats` CLI — without external MCP or trade tools.

**Architecture:** Extend `ToolContext` + builtins; deepen `rule_engine._ensure_inputs` and seat evidence templates; compress traces into `AgentSummary.tool_trace_summary`; thin CLI modules mirror `paper.py` patterns.

**Tech Stack:** Python 3.11+, existing ToolRegistry / JsonAgentRunner / AnalysisReport, argparse CLI, pytest.

**Spec:** `docs/superpowers/specs/2026-07-12-json-agent-tool-practical-design.md`

**Model constraint (if Subagent-Driven):** only `auto` (omit model), `composer-2.5-fast`, or `grok-4.5-fast-xhigh`.

---

## File map

| File | Action |
|------|--------|
| `src/sigforge/intelligence/tools/types.py` | Modify — `scenario`, `gate` on ToolContext |
| `src/sigforge/intelligence/tools/builtins.py` | Modify — 5 new tools |
| `src/sigforge/layer4_decision/json_agents/rule_engine.py` | Modify — prefetch new tools + summary + missing evidence |
| `src/sigforge/layer4_decision/json_agents/runner.py` | Modify — pass scenario/gate into ToolContext |
| `src/sigforge/layer4_decision/orchestrator.py` | Modify — forward scenario (gate optional/None at seat time) |
| `config/agents/trend_follower.json` | Modify |
| `config/agents/funding_carry.json` | Modify |
| `config/agents/onchain_flow.json` | Modify |
| `src/sigforge/layer4_decision/reports/schema.py` | Modify — `AgentSummary.tool_trace_summary` |
| `src/sigforge/layer4_decision/reports/builder.py` | Modify — fill summary from metadata |
| `src/sigforge/layer4_decision/reports/renderer.py` | Modify — render line |
| `src/sigforge/cli/analysis.py` | Modify — `--show-tools` |
| `src/sigforge/cli/tools.py` | Create |
| `src/sigforge/cli/agent_cmd.py` | Create — avoid clashing name `agent.py` if needed; export as agent seats |
| `src/sigforge/cli/main.py` | Modify — register tools/agent |
| `tests/test_tool_builtins.py` | Extend |
| `tests/test_json_agent_rule_tools.py` or `tests/test_json_agent_rule.py` | Extend |
| `tests/test_report_tool_trace.py` | Create (or extend report tests) |
| `tests/test_tools_cli.py` | Create |
| Spec + README | Status / short note |

---

### Task 1: ToolContext + five read-only tools

**Files:** `types.py`, `builtins.py`, `tests/test_tool_builtins.py`

- [ ] **Step 1: Failing tests** — append to `tests/test_tool_builtins.py`:

```python
@pytest.mark.asyncio
async def test_get_forecast_summary_empty_and_populated():
    from sigforge.intelligence.tools.builtins import build_builtin_registry
    from types import SimpleNamespace

    reg = build_builtin_registry()
    empty = await reg.call("get_forecast_summary", {}, ToolContext())
    assert empty.ok and empty.data == {"empty": True}

    fc = SimpleNamespace(trend="up", confidence=0.72, horizon=12)
    filled = await reg.call("get_forecast_summary", {}, ToolContext(forecast=fc))
    assert filled.ok
    assert filled.data["trend"] == "up"
    assert filled.data["confidence"] == 0.72


@pytest.mark.asyncio
async def test_get_scenario_and_gate_summary_empty():
    from sigforge.intelligence.tools.builtins import build_builtin_registry

    reg = build_builtin_registry()
    for name in ("get_scenario_summary", "get_alpha_gate_summary"):
        out = await reg.call(name, {}, ToolContext())
        assert out.ok and out.data == {"empty": True}


@pytest.mark.asyncio
async def test_datahub_get_funding_and_onchain_from_snapshot():
    from sigforge.intelligence.tools.builtins import build_builtin_registry
    from sigforge.layer1_data.models import MarketSnapshot

    snap = MarketSnapshot(
        symbol="BTC/USDT",
        timeframe="1h",
        funding_rate=0.0002,
        open_interest=1_000_000.0,
        onchain={"exchange_netflow_proxy": 100.0, "whale_activity": "accumulating"},
    )
    reg = build_builtin_registry()
    ctx = ToolContext(snapshot=snap, symbol="BTC/USDT")
    funding = await reg.call("datahub_get_funding", {}, ctx)
    assert funding.ok
    assert funding.data["funding_rate"] == 0.0002
    onchain = await reg.call("datahub_get_onchain", {}, ctx)
    assert onchain.ok
    assert onchain.data["exchange_netflow_proxy"] == 100.0


@pytest.mark.asyncio
async def test_datahub_wrappers_fail_without_hub_or_snapshot():
    from sigforge.intelligence.tools.builtins import build_builtin_registry

    reg = build_builtin_registry()
    out = await reg.call("datahub_get_funding", {}, ToolContext())
    assert out.ok is False
    assert out.error
```

- [ ] **Step 2: Run tests — expect FAIL** (unknown tools / missing fields)

```text
pytest tests/test_tool_builtins.py -q
```

- [ ] **Step 3: Implement**

In `types.py` add to `ToolContext`:

```python
scenario: Any | None = None
gate: Any | None = None
```

In `builtins.py`:

- `_summary_from_obj(obj, fields)` helper → dict or `{"empty": True}`
- `get_forecast_summary`: read `ctx.forecast` → `{trend, confidence, horizon}` (getattr / model_dump)
- `get_scenario_summary`: read `ctx.scenario` → compact keys (bull/bear probs or model_dump truncated)
- `get_alpha_gate_summary`: read `ctx.gate` → `{allowed, reason, expected_edge_bps}` if present
- `datahub_get_funding`: prefer `ctx.snapshot` funding/OI; else if hub: `get_snapshot` and extract; else `ok=False`
- `datahub_get_onchain`: prefer `ctx.snapshot.onchain`; else hub snapshot; else fail
- Register all five with `AuthLevel.NONE`, empty/minimal input schema

Do **not** trigger full analyze; truncate any large nested dumps.

- [ ] **Step 4: Tests pass**

```text
pytest tests/test_tool_builtins.py -q
```

Expected: all passed

- [ ] **Step 5: Commit**

```text
git add src/sigforge/intelligence/tools/types.py src/sigforge/intelligence/tools/builtins.py tests/test_tool_builtins.py
git commit -m "feat(tools): add forecast/scenario/gate and funding/onchain read-only tools"
```

---

### Task 2: Seat polish — prefetch, evidence, `tool_trace.summary`

**Files:** `rule_engine.py`, `runner.py`, `orchestrator.py` (scenario forward), three agent JSON, tests

- [ ] **Step 1: Failing tests** — extend `tests/test_json_agent_rule.py` or add `tests/test_json_agent_rule_tools.py`:

```python
@pytest.mark.asyncio
async def test_trend_follower_calls_forecast_summary_with_summary():
    # load trend_follower definition (or inline AgentDefinition with tools including get_forecast_summary)
    # run rule_engine with ToolContext(forecast=..., snapshot with ohlcv)
    # assert any(t["name"]=="get_forecast_summary" and t["ok"] and "summary" in t for t in report.metadata["tool_trace"])


@pytest.mark.asyncio
async def test_funding_carry_missing_funding_evidence():
    # snapshot without funding_rate; FakeHub that still returns no funding OR no hub
    # tools include datahub_get_funding
    # assert evidence contains "missing" (or "funding:missing") and report still valid
```

- [ ] **Step 2: Update agent JSON**

`trend_follower.json` tools:

```json
["datahub_get_snapshot", "compute_indicators", "get_forecast_summary", "get_scenario_summary"]
```

`funding_carry.json` tools:

```json
["datahub_get_snapshot", "datahub_get_funding", "get_forecast_summary"]
```

`onchain_flow.json` tools:

```json
["datahub_get_snapshot", "datahub_get_onchain", "get_research_summary"]
```

Do **not** add `get_alpha_gate_summary` to seats (per spec).

- [ ] **Step 3: Extend `_call_tool_with_trace`**

After building `entry`, if `result.ok` and `result.data` is dict:

```python
summary = _tool_result_summary(name, result.data)
if summary:
    entry["summary"] = summary[:80]
```

Implement `_tool_result_summary` for known tool names (forecast trend/conf; funding rate; onchain netflow; empty → `"empty"`).

- [ ] **Step 4: Extend `_ensure_inputs`**

After existing snapshot/indicators logic:

1. If `"get_forecast_summary" in declared` → always call (args `{}`); keep result for optional meta (scoring still may use `ctx.forecast`)
2. If `"get_scenario_summary" in declared` → always call
3. If `"get_research_summary" in declared` → always call (for trace; scoring unchanged)
4. If `"datahub_get_funding" in declared` and (funding_rate is None or OI is None):
   - call tool; on ok merge funding_rate/open_interest into working snapshot (model_copy)
5. If `"datahub_get_onchain" in declared` and not snapshot.onchain:
   - call tool; on ok merge `onchain` dict into snapshot

- [ ] **Step 5: Missing evidence templates**

In `_run_funding_carry`: if `funding is None` after inputs → `evidence.append("funding:missing")` (component stays 0).  
In `_run_onchain_flow`: if no usable netflow/whale → `evidence.append("onchain:missing")` when required fields absent.  
In `_run_trend_follower`: if forecast weight > 0 and `ctx.forecast` is None → `evidence.append("forecast:missing")`.

Slight weight tweaks allowed (keep sums ~1.0); document in commit if changed.

- [ ] **Step 6: Runner / orchestrator**

`JsonAgentRunner.run(..., scenario=None, gate=None)` → ToolContext fields.  
Orchestrator: pass `scenario` from analyze state if available; leave `gate=None` at seat time (known allowed empty).

- [ ] **Step 7: Tests pass + commit**

```text
pytest tests/test_json_agent_rule.py tests/test_json_agent_rule_tools.py tests/test_tool_builtins.py -q
```

```text
git commit -m "feat(l4): polish JSON seats with new tools, summaries, and missing evidence"
```

---

### Task 3: Report + `--show-tools`

**Files:** `reports/schema.py`, `builder.py`, `renderer.py`, `cli/analysis.py`, tests

- [ ] **Step 1: Helper**

```python
def compress_tool_trace(trace: list[dict] | None, *, limit: int = 3) -> str:
    if not trace:
        return ""
    parts = []
    for item in trace[:limit]:
        name = item.get("name", "?")
        ok = "ok" if item.get("ok") else "fail"
        summary = item.get("summary") or item.get("error") or ""
        parts.append(f"{name}:{ok}" + (f"({summary})" if summary else ""))
    return "; ".join(parts)[:200]
```

Place in `reports/builder.py` or small `reports/tool_trace.py`.

- [ ] **Step 2: Schema**

```python
class AgentSummary(BaseModel):
    agent_id: str
    bias: str
    confidence: float
    thesis: str
    tool_trace_summary: str = ""
```

- [ ] **Step 3: Builder** — when building each `AgentSummary`, set `tool_trace_summary=compress_tool_trace(r.metadata.get("tool_trace"))` for reports that have it (JSON seats); hardcoded agents stay `""`.

- [ ] **Step 4: Renderer** — in committee/agent section, if `tool_trace_summary`: append ` · tools: …`

- [ ] **Step 5: CLI `--show-tools`**

In `analysis.py` register:

```python
analyze.add_argument("--show-tools", action="store_true", help="Print JSON seat tool_trace summaries")
```

After analyze, if flag: print each JSON-ish agent_id + compressed trace from decision state / report committee (prefer AnalysisReport committee field).

JSON mode: ensure `tool_trace_summary` already in dumped report (no separate path required if schema field serializes).

- [ ] **Step 6: Test**

```python
def test_compress_and_agent_summary_renders_tools():
    # compress_tool_trace unit
    # AgentSummary with tool_trace_summary appears in ReportRenderer markdown
```

```text
pytest tests/test_report_tool_trace.py -q
```

- [ ] **Step 7: Commit**

```text
git commit -m "feat(report): surface JSON seat tool_trace in report and --show-tools"
```

---

### Task 4: CLI `tools list` / `agent seats` + docs

**Files:** `cli/tools.py`, `cli/agent_cmd.py`, `main.py`, tests, spec, README

- [ ] **Step 1: `cli/tools.py`**

```python
def cmd_list(args) -> int:
    from sigforge.intelligence.tools.builtins import build_builtin_registry
    reg = build_builtin_registry()
    # list registered ToolDef: name, auth_level, description
    # --json optional
    return 0

def register_parsers(sub):
    tools = sub.add_parser("tools", help="Internal tool registry")
    tools_sub = tools.add_subparsers(dest="tools_command", required=True)
    lst = tools_sub.add_parser("list", help="List read-only tools")
    lst.add_argument("--json", action="store_true")

def dispatch(command, args):
    if command != "tools":
        return None
    if args.tools_command == "list":
        return cmd_list(args)
    return 1
```

- [ ] **Step 2: `cli/agent_cmd.py`**

```python
def cmd_seats(args) -> int:
    # load settings → council.json_seats + json_agents_dir
    # for each seat load_agent_definition → id, enabled, engine, tools
    # seats in config but missing file → warn line, continue
    return 0
```

Register as:

```text
sig-forge agent seats
```

Wire in `main.py` like `paper`.

- [ ] **Step 3: Tests** `tests/test_tools_cli.py`

```python
def test_tools_list_includes_new_tools():
    from sigforge.cli.main import main
    # capture stdout via capsys; main(["tools", "list"]) == 0
    # assert "get_forecast_summary" in out and "datahub_get_funding" in out

def test_agent_seats_lists_configured(tmp_path, monkeypatch):
    # point settings/agents_dir at fixtures or repo config/agents
    # main(["agent", "seats"]) == 0
    # assert "trend_follower" in out
```

Count: `tools list` must show ≥9 tools.

- [ ] **Step 4: Docs**

- Spec status → **已实现**; add known allowed: gate summary empty at seat time; `get_alpha_gate_summary` registered but not declared on seats
- README: one line under CLI — `sig-forge tools list` / `sig-forge agent seats` / `analyze --show-tools`

- [ ] **Step 5: Regression**

```text
pytest tests/test_tool_builtins.py tests/test_json_agent_rule.py tests/test_json_agent_llm.py tests/test_orchestrator_json_seats.py tests/test_tools_cli.py tests/test_report_tool_trace.py -q
```

Include `tests/test_json_agent_rule_tools.py` if created. Avoid hanging full `test_analyze_service`.

- [ ] **Step 6: Commit**

```text
git commit -m "feat(cli): add tools list and agent seats; mark tool practical design done"
```

---

## Spec coverage

| Spec item | Task |
|-----------|------|
| 5 new tools + ToolContext | 1 |
| Seat tools / missing evidence / summary | 2 |
| AgentSummary + renderer + `--show-tools` | 3 |
| `tools list` / `agent seats` + docs | 4 |
| No OpsGate/MCP/trade tools | all |
| Gate empty at seat time | 2 + docs |

## Notes

- Prefer snapshot fields for funding/onchain wrappers; hub fallback only when snapshot incomplete and hub present.
- `tool_trace` must never store full OHLCV.
- PowerShell: no bash HEREDOC for commits — use `git commit -m "..."`.
- Do not commit `Dockerfile`, `tradesv3.sqlite*`, `scripts/_*.vbs/ps1`, `report/`.
