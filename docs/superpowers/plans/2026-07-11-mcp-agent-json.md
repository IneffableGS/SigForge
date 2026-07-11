# MCP Tool Registry + JSON Agent Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add an internal MCP-shaped Tool Registry and parallel JSON Agent seats (rule/llm) that emit `AnalystReport` into L4 council without replacing hardcoded analysts.

**Architecture:** `ToolRegistry` validates and dispatches read-only tools backed by DataHub/indicators. `JsonAgentRunner` loads `config/agents/*.json`, runs `rule` or `llm` engines, and `DecisionOrchestrator` appends successful seat reports after the existing four analysts. No external MCP server; no trade tools.

**Tech Stack:** Python 3.11+, pydantic, asyncio, existing DataHub / openai optional path, pytest.

**Spec:** `docs/superpowers/specs/2026-07-11-mcp-agent-json-design.md`

---

## File map

| File | Action | Responsibility |
|------|--------|----------------|
| `src/sigforge/intelligence/tools/types.py` | Create | `AuthLevel`, `ToolDef`, `ToolResult`, `ToolContext` |
| `src/sigforge/intelligence/tools/registry.py` | Create | register / call with schema validation |
| `src/sigforge/intelligence/tools/builtins.py` | Create | 4 read-only tools |
| `src/sigforge/intelligence/tools/__init__.py` | Create | exports |
| `src/sigforge/layer4_decision/json_agents/schema.py` | Create | `AgentDefinition` pydantic model |
| `src/sigforge/layer4_decision/json_agents/loader.py` | Create | load from `config/agents` |
| `src/sigforge/layer4_decision/json_agents/rule_engine.py` | Create | weighted scoring → AnalystReport |
| `src/sigforge/layer4_decision/json_agents/llm_engine.py` | Create | limited tool loop + fallback |
| `src/sigforge/layer4_decision/json_agents/runner.py` | Create | facade |
| `src/sigforge/layer4_decision/json_agents/__init__.py` | Create | exports |
| `config/agents/trend_follower.json` | Create | seat |
| `config/agents/funding_carry.json` | Create | seat |
| `config/agents/onchain_flow.json` | Create | seat |
| `src/sigforge/core/config/settings.py` | Modify | `CouncilSettings` |
| `config/sigforge.yaml` | Modify | `council:` block |
| `src/sigforge/layer4_decision/orchestrator.py` | Modify | run json seats |
| `src/sigforge/application/factory.py` | Modify | pass council settings + hub into orchestrator if needed |
| `tests/test_tool_registry.py` | Create | |
| `tests/test_json_agent_rule.py` | Create | |
| `tests/test_json_agent_llm.py` | Create | |
| `tests/test_orchestrator_json_seats.py` | Create | |

---

### Task 1: Tool types + Registry

**Files:**
- Create: `src/sigforge/intelligence/tools/types.py`
- Create: `src/sigforge/intelligence/tools/registry.py`
- Create: `src/sigforge/intelligence/tools/__init__.py`
- Create: `tests/test_tool_registry.py`

- [ ] **Step 1: Write failing tests**

```python
# tests/test_tool_registry.py
import pytest

from sigforge.intelligence.tools.registry import ToolRegistry
from sigforge.intelligence.tools.types import AuthLevel, ToolContext, ToolDef, ToolResult


@pytest.mark.asyncio
async def test_registry_calls_handler_with_valid_args():
    reg = ToolRegistry()

    async def echo(args: dict, ctx: ToolContext) -> ToolResult:
        return ToolResult(ok=True, data={"msg": args["msg"]})

    reg.register(
        ToolDef(
            name="echo",
            description="echo",
            auth_level=AuthLevel.NONE,
            input_schema={
                "type": "object",
                "properties": {"msg": {"type": "string"}},
                "required": ["msg"],
                "additionalProperties": False,
            },
            handler=echo,
        )
    )
    out = await reg.call("echo", {"msg": "hi"}, ToolContext())
    assert out.ok is True
    assert out.data == {"msg": "hi"}


@pytest.mark.asyncio
async def test_registry_rejects_invalid_schema():
    reg = ToolRegistry()

    async def echo(args: dict, ctx: ToolContext) -> ToolResult:
        return ToolResult(ok=True, data=args)

    reg.register(
        ToolDef(
            name="echo",
            description="echo",
            auth_level=AuthLevel.NONE,
            input_schema={
                "type": "object",
                "properties": {"msg": {"type": "string"}},
                "required": ["msg"],
                "additionalProperties": False,
            },
            handler=echo,
        )
    )
    out = await reg.call("echo", {}, ToolContext())
    assert out.ok is False
    assert "msg" in (out.error or "")


@pytest.mark.asyncio
async def test_registry_unknown_tool():
    reg = ToolRegistry()
    out = await reg.call("nope", {}, ToolContext())
    assert out.ok is False
```

- [ ] **Step 2: Run — expect FAIL import**

`pytest tests/test_tool_registry.py -v`

- [ ] **Step 3: Implement types + registry**

```python
# types.py — AuthLevel(StrEnum): NONE, AUTHENTICATED, EXPLICIT_CONFIRM
# ToolResult(ok, data=None, error=None)
# ToolContext(hub=None, snapshot=None, forecast=None, research=None, symbol="", trace_id="")
# ToolDef(name, description, auth_level, input_schema: dict, handler: Callable)

# registry.py — ToolRegistry.register / call
# call: lookup → if auth != NONE return fail "auth not allowed in v1" for non-NONE
# → jsonschema validate (use jsonschema if in deps; else minimal required-keys check)
```

Prefer **stdlib-only validation** for v1 to avoid new deps: check `required` keys present and unknown keys if `additionalProperties is False`. Document that full JSON Schema comes later OR add `jsonschema` to optional deps if already transitive.

Check: `pip show jsonschema` / whether pydantic can validate via `TypeAdapter` — simplest path: hand-rolled required/additionalProperties check matching tests.

- [ ] **Step 4: pytest PASS**

- [ ] **Step 5: Commit** `feat(tools): add internal ToolRegistry with schema gate`

---

### Task 2: Builtin read-only tools

**Files:**
- Create: `src/sigforge/intelligence/tools/builtins.py`
- Modify: `tests/test_tool_registry.py` (or `tests/test_tool_builtins.py`)

- [ ] **Step 1: Failing tests**

```python
@pytest.mark.asyncio
async def test_compute_indicators_tool():
    from sigforge.intelligence.tools.builtins import build_builtin_registry
    from sigforge.layer1_data.models import OHLCVBar

    bars = [
        OHLCVBar(timestamp=i, open=100, high=101, low=99, close=100 + (i % 3), volume=1.0)
        for i in range(60)
    ]
    reg = build_builtin_registry()
    # pass ohlcv as list of dicts in args
    out = await reg.call(
        "compute_indicators",
        {"ohlcv": [b.model_dump() for b in bars]},
        ToolContext(),
    )
    assert out.ok
    assert "ma20" in out.data or "rsi" in out.data
```

Also stub test for `datahub_get_snapshot` with a fake hub:

```python
class FakeHub:
    async def get_snapshot(self, query, **kwargs):
        from sigforge.layer1_data.models import MarketSnapshot
        return MarketSnapshot(symbol=query.symbol, timeframe=query.timeframe, ohlcv=[])

@pytest.mark.asyncio
async def test_datahub_get_snapshot_tool():
    from sigforge.intelligence.tools.builtins import build_builtin_registry
    reg = build_builtin_registry()
    out = await reg.call(
        "datahub_get_snapshot",
        {"symbol": "BTC/USDT", "timeframe": "1h"},
        ToolContext(hub=FakeHub()),
    )
    assert out.ok
    assert out.data["symbol"] == "BTC/USDT"
```

- [ ] **Step 2–4: Implement builtins**

Register:

- `compute_indicators` — reuse `compute_indicators` + `ohlcv_bars_to_dicts` from layer4
- `datahub_get_snapshot` — `ctx.hub.get_snapshot(SnapshotQuery(...))` then `model_dump` with ohlcv truncated to last N
- `datahub_get_topic` — `ctx.hub.fetch_kind` via `topic_to_query` OR `get_by_topic`+refresh; return payload+meta summary
- `get_research_summary` — from `ctx.research` fields or `{"empty": True}`

`build_builtin_registry() -> ToolRegistry`

- [ ] **Step 5: Commit** `feat(tools): add DataHub and indicator builtin tools`

---

### Task 3: AgentDefinition loader + JSON files

**Files:**
- Create: `src/sigforge/layer4_decision/json_agents/schema.py`
- Create: `src/sigforge/layer4_decision/json_agents/loader.py`
- Create: `config/agents/trend_follower.json`
- Create: `config/agents/funding_carry.json`
- Create: `config/agents/onchain_flow.json`
- Create: `tests/test_json_agent_loader.py`

- [ ] **Step 1: Failing loader test**

```python
from pathlib import Path
from sigforge.layer4_decision.json_agents.loader import load_agent_definition, list_agent_ids

def test_load_trend_follower(tmp_path: Path, monkeypatch):
    agents = Path("config/agents")  # use repo config in worktree
    defn = load_agent_definition("trend_follower", agents_dir=agents)
    assert defn.id == "trend_follower"
    assert defn.engine in ("rule", "llm")
    assert "compute_indicators" in defn.tools or "datahub_get_snapshot" in defn.tools
```

- [ ] **Step 2–3: Implement pydantic `AgentDefinition` + loader**

Fields: id, name, engine, enabled, tools, required_data_kinds, scoring_weights, output_schema, instructions, llm (optional nested: provider, model, max_tool_rounds, fallback).

Write three JSON files per spec §5 (rule engines; onchain can keep llm block with fallback rule).

- [ ] **Step 4: PASS**

- [ ] **Step 5: Commit** `feat(l4): add JSON agent definitions and loader`

---

### Task 4: Rule engine

**Files:**
- Create: `src/sigforge/layer4_decision/json_agents/rule_engine.py`
- Create: `src/sigforge/layer4_decision/json_agents/runner.py`
- Create: `src/sigforge/layer4_decision/json_agents/__init__.py`
- Create: `tests/test_json_agent_rule.py`

- [ ] **Step 1: Failing test**

```python
@pytest.mark.asyncio
async def test_trend_follower_rule_produces_analyst_report():
    from sigforge.intelligence.tools.builtins import build_builtin_registry
    from sigforge.layer1_data.models import MarketSnapshot, OHLCVBar
    from sigforge.layer4_decision.json_agents.runner import JsonAgentRunner
    from sigforge.layer2_forecast.schema import Forecast

    bars = [
        OHLCVBar(timestamp=i * 60_000, open=100, high=110, low=90, close=100 + i * 0.5, volume=1.0)
        for i in range(60)
    ]
    snap = MarketSnapshot(symbol="BTC/USDT", timeframe="1h", ohlcv=bars)
    forecast = Forecast(
        symbol="BTC/USDT",
        timeframe="1h",
        horizon=12,
        direction="up",
        confidence=0.7,
        # fill required Forecast fields per actual schema — READ schema.py first
    )
    runner = JsonAgentRunner(tools=build_builtin_registry(), agents_dir=Path("config/agents"))
    report = await runner.run("trend_follower", snapshot=snap, forecast=forecast)
    assert report is not None
    assert report.agent_id == "trend_follower"
    assert report.bias in ("long", "short", "neutral")
    assert 0 <= report.confidence <= 1
    assert report.metadata.get("engine") == "rule"
```

**Before coding:** open `src/sigforge/layer2_forecast/schema.py` and construct a valid `Forecast` (or pass `forecast=None` and assert neutral-capable path).

Rule logic for `trend_follower`:

- call `compute_indicators` on snapshot.ohlcv
- ma_trend score from ma20 vs ma50
- rsi score
- forecast_align if forecast present
- weighted sum → bias via thresholds mirroring `_score_to_bias`

`funding_carry` / `onchain_flow`: read snapshot.funding_rate / snapshot.onchain dict fields; simple signed scores.

- [ ] **Step 2–4: Implement + PASS**

- [ ] **Step 5: Commit** `feat(l4): add JSON agent rule engine and runner`

---

### Task 5: Council settings + Orchestrator wiring

**Files:**
- Modify: `src/sigforge/core/config/settings.py`
- Modify: `config/sigforge.yaml`
- Modify: `src/sigforge/layer4_decision/orchestrator.py`
- Modify: `src/sigforge/application/factory.py`
- Create: `tests/test_orchestrator_json_seats.py`

- [ ] **Step 1: Settings**

```python
class CouncilSettings(BaseModel):
    json_seats: list[str] = Field(default_factory=list)
    json_agents_dir: str = "agents"

# on SigForgeSettings:
council: CouncilSettings = Field(default_factory=CouncilSettings)
```

yaml:

```yaml
council:
  json_seats:
    - trend_follower
    - funding_carry
    - onchain_flow
  json_agents_dir: agents
```

- [ ] **Step 2: Orchestrator**

Add optional deps: `json_runner: JsonAgentRunner | None = None`, `json_seats: list[str] | None = None`.

After building hardcoded `reports = [technical, flow, macro, sentiment]`:

```python
if self._json_runner and self._json_seats:
    for seat_id in self._json_seats:
        try:
            extra = await self._json_runner.run(
                seat_id,
                snapshot=snapshot,
                forecast=forecast,
                research=research,
                symbol=symbol,
                trace_id=trace,
            )
        except Exception:
            logger.exception("json seat %s failed", seat_id)
            extra = None
        if extra is not None:
            reports.append(extra)
            chain.append(ReasoningStep(...))
```

Factory: construct `JsonAgentRunner` with builtin registry + `hub` injected into ToolContext via runner (runner should accept `hub` and pass in context). **DecisionOrchestrator needs hub reference for tools** — pass `hub` into runner at construct time; runner puts it on ToolContext each run.

- [ ] **Step 3: Test**

```python
@pytest.mark.asyncio
async def test_orchestrator_appends_json_seats(monkeypatch):
    # build orchestrator with FakeRunner returning fixed AnalystReport
    ...
    assert any(r.agent_id == "trend_follower" for r in state... or capture reports)
```

Simplest: unit-test by subclassing / injecting a stub runner rather than full stack.

Also test empty `json_seats` → behavior unchanged (4 reports before debate) — spy on debate inputs if easy, or count ReasoningStep agent_ids.

- [ ] **Step 4: Run**

`pytest tests/test_orchestrator_json_seats.py tests/test_json_agent_rule.py tests/test_tool_registry.py -q`

Plus existing decision tests if any: `pytest tests/ -k orchestrator -q` or `tests/test_decision*` 

- [ ] **Step 5: Commit** `feat(l4): wire JSON agent seats into council orchestrator`

---

### Task 6: LLM engine + fallback

**Files:**
- Create: `src/sigforge/layer4_decision/json_agents/llm_engine.py`
- Modify: `runner.py`
- Create: `tests/test_json_agent_llm.py`

- [ ] **Step 1: Tests**

```python
@pytest.mark.asyncio
async def test_llm_engine_falls_back_to_rule_without_client():
    # AgentDefinition with engine=llm, fallback=rule; runner with llm_client=None
    # expect metadata.engine == "rule" or metadata.fallback_used is True

@pytest.mark.asyncio
async def test_llm_engine_parses_mock_response():
    # mock client returns AnalystReport-shaped JSON without tool calls
```

- [ ] **Step 2: Implement**

Reuse patterns from `debate_llm.py` / existing openai usage. Max rounds from definition. On failure → call rule_engine for same id.

- [ ] **Step 3: PASS + Commit** `feat(l4): add JSON agent LLM engine with rule fallback`

---

### Task 7: Provenance + docs + regression

**Files:**
- Modify report builder/provenance only if cheap: ensure `metadata.engine` surfaces in human report (optional one-liner)
- Update spec status to 已实现
- Run broad pytest subset

- [ ] **Step 1:**

```
pytest tests/test_tool_registry.py tests/test_tool_builtins.py tests/test_json_agent_loader.py tests/test_json_agent_rule.py tests/test_json_agent_llm.py tests/test_orchestrator_json_seats.py tests/test_market_data_hub.py -q
```

(Adjust filenames to what Tasks actually created.)

- [ ] **Step 2:** Mark `docs/superpowers/specs/2026-07-11-mcp-agent-json-design.md` status 已实现

- [ ] **Step 3: Commit** `docs: mark MCP+JSON agent design implemented`

---

## Spec coverage

| Spec item | Task |
|-----------|------|
| ToolDef / Registry / AuthLevel | 1 |
| Builtin read-only tools | 2 |
| Agent JSON + 3 seats | 3–4 |
| Rule engine | 4 |
| Orchestrator parallel seats | 5 |
| LLM + fallback | 6 |
| No external MCP / no trade tools / keep hardcoded | all |
| Tests + docs | 7 |

## Self-review notes

- Validate Forecast construction against real schema in Task 4 before locking test fixtures
- Prefer stub runner in Task 5 to avoid flaky full-pipeline tests
- Do not add jsonschema dependency unless already present; keep validator minimal
