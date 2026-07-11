# Workflow YAML DAG Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add a dual-track WorkflowEngine that runs YAML DAGs via `sig-forge workflow list|validate|run`, with a default `analyze.yaml` mirroring L1–L4 + alpha_gate + bridge_paper (no live execution), without changing AnalyzeService/trade.

**Architecture:** Load workflow YAML → validate DAG → topological layers → NodeRegistry handlers write WorkflowContext. CLI is separate from analyze/trade.

**Tech Stack:** Python 3.11+, pydantic, PyYAML (already used), asyncio, pytest.

**Spec:** `docs/superpowers/specs/2026-07-11-workflow-yaml-dag-design.md`

---

## File map

| File | Action |
|------|--------|
| `src/sigforge/workflow/__init__.py` | Create |
| `src/sigforge/workflow/schema.py` | Create — WorkflowDef, NodeDef, WorkflowResult |
| `src/sigforge/workflow/loader.py` | Create |
| `src/sigforge/workflow/engine.py` | Create |
| `src/sigforge/workflow/registry.py` | Create |
| `src/sigforge/workflow/context.py` | Create — WorkflowContext |
| `src/sigforge/workflow/nodes/__init__.py` | Create — register builtins |
| `src/sigforge/workflow/nodes/fetch.py` | Create |
| `src/sigforge/workflow/nodes/forecast.py` | Create |
| `src/sigforge/workflow/nodes/scenario.py` | Create |
| `src/sigforge/workflow/nodes/research.py` | Create |
| `src/sigforge/workflow/nodes/council.py` | Create |
| `src/sigforge/workflow/nodes/alpha_gate.py` | Create |
| `src/sigforge/workflow/nodes/bridge_paper.py` | Create |
| `src/sigforge/cli/workflow.py` | Create |
| `src/sigforge/cli/main.py` | Modify — register workflow parsers + dispatch |
| `src/sigforge/core/config/settings.py` | Modify — WorkflowSettings |
| `config/sigforge.yaml` | Modify — workflow.dir |
| `config/workflows/analyze.yaml` | Create |
| `tests/test_workflow_loader.py` | Create |
| `tests/test_workflow_engine.py` | Create |
| `tests/test_workflow_nodes.py` | Create |
| `tests/test_workflow_cli.py` | Create (optional light) |

---

### Task 1: Schema + loader + DAG validate

**Files:** schema.py, loader.py, context.py, tests/test_workflow_loader.py

- [ ] **Step 1: Failing tests**

```python
from pathlib import Path
from sigforge.workflow.loader import load_workflow, validate_workflow_graph

def test_load_minimal_workflow(tmp_path: Path):
    p = tmp_path / "w.yaml"
    p.write_text("""
name: t
version: 1
nodes:
  a: { type: fetch_snapshot }
  b: { type: forecast, needs: [a] }
""", encoding="utf-8")
    wf = load_workflow(p)
    assert wf.name == "t"
    assert "b" in wf.nodes
    assert wf.nodes["b"].needs == ["a"]

def test_cycle_detected(tmp_path: Path):
    p = tmp_path / "c.yaml"
    p.write_text("""
name: c
nodes:
  a: { type: x, needs: [b] }
  b: { type: y, needs: [a] }
""", encoding="utf-8")
    wf = load_workflow(p)
    import pytest
    with pytest.raises(ValueError, match="cycle"):
        validate_workflow_graph(wf)
```

- [ ] **Step 2: Implement pydantic models**

```python
class NodeDef(BaseModel):
    type: str
    needs: list[str] = Field(default_factory=list)
    enabled: bool = True
    params: dict = Field(default_factory=dict)

class WorkflowDef(BaseModel):
    name: str
    version: int = 1
    description: str = ""
    inputs: dict = Field(default_factory=dict)
    nodes: dict[str, NodeDef]
```

`validate_workflow_graph`: unknown needs → error; Kahn/topo cycle → ValueError("cycle")

`topological_layers(wf) -> list[list[str]]`

- [ ] **Step 3: PASS + Commit** `feat(workflow): add YAML workflow schema and DAG validation`

---

### Task 2: Engine + NodeRegistry (mock nodes)

**Files:** engine.py, registry.py, tests/test_workflow_engine.py

- [ ] **Step 1: Tests**

```python
@pytest.mark.asyncio
async def test_engine_runs_layers_and_skips_disabled():
    # register mock types "a","b","c"
    # yaml: a -> b(enabled false) -> c needs [a,b]
    # assert statuses: a ok, b skipped, c ok
    # fail_fast test: a fails -> c not run
```

- [ ] **Step 2: Implement**

```python
class NodeHandler(Protocol):
    async def run(self, ctx: WorkflowContext, params: dict) -> dict: ...

class NodeRegistry:
    def register(self, type: str, handler: NodeHandler): ...
    def get(self, type: str) -> NodeHandler: ...

class WorkflowEngine:
    def __init__(self, registry: NodeRegistry, *, fail_fast: bool = True): ...
    async def run(self, wf: WorkflowDef, *, overrides: dict | None = None, dry_run: bool = False) -> WorkflowResult: ...
```

Dry-run: mark all enabled nodes as `dry_ok` without calling handlers (or call handlers that no-op if ctx.dry_run).

WorkflowContext: mutable dataclass/pydantic with fields from spec + `dry_run: bool` + `app` optional + `node_results: dict`.

WorkflowResult: name, status, node_results, error?, elapsed_ms

- [ ] **Step 3: Commit** `feat(workflow): add DAG engine and node registry`

---

### Task 3: Builtin nodes (fetch → council)

**Files:** nodes/*.py, tests/test_workflow_nodes.py

Handlers receive `ctx.app: SigForgeApp` (required for real run; tests use fakes).

- [ ] fetch_snapshot: `await ctx.app.hub.get_snapshot(SnapshotQuery(...))` → ctx.snapshot  
- [ ] forecast: use app.forecast_engine (read AnalyzeService for call pattern)  
- [ ] research: app research_engine  
- [ ] council: `decision.analyze(..., publish=False, publish_intent=False)` — **READ orchestrator signature** and pass correct kwargs  

Use FakeApp in unit tests with AsyncMock engines where possible.

- [ ] Commit `feat(workflow): add fetch/forecast/research/council nodes`

---

### Task 4: scenario + alpha_gate + bridge_paper

- [ ] scenario: call scenario engine if present; if missing engine → skip or fail soft  
- [ ] alpha_gate: use AlphaGate + settings; read intent/forecast from ctx; honor on_reject stop/continue  
- [ ] bridge_paper: if mode not in {shadow, paper} raise; write artifact JSON under `data/workflow_artifacts/` or SignalBridge shadow — prefer **write JSON artifact** first to avoid FT coupling; include intent dump + gate result  

Tests: live mode rejected; gate stop prevents bridge execution (engine-level or node checks ctx.gate_result).

- [ ] Commit `feat(workflow): add scenario, alpha_gate, and bridge_paper nodes`

---

### Task 5: Default analyze.yaml + CLI + settings

- [ ] Create `config/workflows/analyze.yaml` per spec  
- [ ] WorkflowSettings: `dir: str = "workflows"` on SigForgeSettings  
- [ ] yaml: `workflow: { dir: workflows }`  
- [ ] `cli/workflow.py`: list / validate / run  
- [ ] Wire `main.py` register + command dispatch like factor  

```text
sig-forge workflow list
sig-forge workflow validate analyze
sig-forge workflow run analyze --symbol BTC/USDT --dry-run
```

run (non-dry): build app via existing factory helper used by analyze CLI — read `cli/analysis.py` for pattern.

- [ ] Commit `feat(cli): add workflow list/validate/run commands`

---

### Task 6: Docs + regression

- [ ] Mark design status 已实现  
- [ ] Short note in README under CLI section (one paragraph dual-track) — only if README already lists commands  
- [ ] pytest: all new workflow tests + `tests/test_ask_service.py` or analyze smoke if exists  
- [ ] Commit `docs: mark workflow YAML DAG design implemented`

---

## Spec coverage

| Spec | Task |
|------|------|
| Schema / cycle / layers | 1–2 |
| Engine fail_fast / skip | 2 |
| Nodes C set | 3–4 |
| CLI + analyze.yaml | 5 |
| Dual-track no AnalyzeService change | all |
| Tests | 1–6 |

## Notes

- Do **not** modify AnalyzeService control flow  
- council must not publish live intents by default  
- Prefer small FakeApp tests over full network analyze in unit tests  
