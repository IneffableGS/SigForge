# Paper Trading First-Class UX Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Unify paper path with SignalBridge + FakeExchange fills + `paper_alpha` ledger, and add `paper timeline` / `paper pnl` CLI — without breaking freqtrade → `live_alpha`.

**Architecture:** `bridge_paper` / `trade --paper` insert intents with `engine_target=paper` (never `freqtrade`), execute via FakeExchange, `insert_fill(engine=paper)`, FillIngest maps to `paper_alpha`. Shadow only inserts `status=shadow` intent + artifact.

**Tech Stack:** Python 3.11+, existing SignalBridge SQLite, FakeExchange, EvaluationLedger, pytest.

**Spec:** `docs/superpowers/specs/2026-07-11-paper-trading-ux-design.md`

---

## File map

| File | Action |
|------|--------|
| `src/sigforge/layer5_execution/bridge/schema.py` | Modify — `EngineTarget.PAPER`, `FillEngine.PAPER` |
| `src/sigforge/layer5_execution/bridge/store.py` | Modify — optional `status=` on `insert_intent`; helpers if needed |
| `src/sigforge/layer5_execution/bridge/paper_exec.py` | Create — `execute_paper_intent(...)` FakeExchange + insert_fill |
| `src/sigforge/layer5_execution/bridge/fill_ingest.py` | Modify — `engine=paper` → `kind=paper_alpha` |
| `src/sigforge/application/factory.py` | Modify — `build_fill_ingest_service` when bridge present (not only freqtrade) |
| `src/sigforge/layer5_execution/pipeline.py` | Modify — paper path also mirrors to bridge when `signal_bridge` set |
| `src/sigforge/workflow/nodes/bridge_paper.py` | Modify — shadow vs paper semantics |
| `src/sigforge/cli/paper.py` | Create — timeline / pnl |
| `src/sigforge/cli/main.py` | Modify — register paper |
| `config/workflows/analyze.yaml` | Modify — document `mode: paper` default or keep shadow + comment |
| `tests/test_paper_bridge_exec.py` | Create |
| `tests/test_fill_ingest_paper.py` | Create |
| `tests/test_workflow_bridge_paper.py` | Create / extend |
| `tests/test_paper_cli.py` | Create |
| `README.md` | Modify — one short paper CLI paragraph |

---

### Task 1: Schema + insert_intent status + paper_alpha ingest mapping

**Files:** `schema.py`, `store.py`, `fill_ingest.py`, `factory.py`, tests

- [ ] **Step 1: Failing tests**

```python
# tests/test_fill_ingest_paper.py
def test_ingest_paper_fill_writes_paper_alpha(tmp_path):
    from sigforge.layer5_execution.bridge.schema import EngineTarget, FillEngine, IntentStatus
    from sigforge.layer5_execution.bridge.store import SignalBridge
    from sigforge.layer5_execution.bridge.fill_ingest import FillIngestService
    from sigforge.layer7_evolution.ledger import EvaluationLedger

    bridge = SignalBridge(tmp_path / "bridge.db")
    ledger = EvaluationLedger(tmp_path / "ledger.db")
    iid = bridge.insert_intent(
        trace_id="t1", symbol="BTC/USDT", intent_type="open", side="long",
        size_pct_equity=0.1, confidence=0.7, regime="bull", expected_edge_bps=12.0,
        engine_target=EngineTarget.PAPER, status=IntentStatus.PENDING,
        metadata={"expected_price": 100.0},
    )
    bridge.insert_fill(
        signal_intent_id=iid, trace_id="t1", engine=FillEngine.PAPER,
        fill_price=100.5, amount=0.01, fee_usdt=0.01, slippage_bps=5.0, success=True,
    )
    svc = FillIngestService(bridge, ledger)
    results = svc.ingest_pending()
    assert results[0]["status"] == "ingested"
    rows = ledger.query(kind="paper_alpha")  # use whatever query API exists; else raw SQL
    assert len(rows) >= 1
```

Also assert freqtrade fill still → `live_alpha` (copy pattern from `tests/test_fill_ingest.py`).

- [ ] **Step 2: Implement**

```python
# schema.py
class EngineTarget:
    FREQTRADE = "freqtrade"
    NATIVE = "native"
    SHADOW = "shadow"
    PAPER = "paper"

class FillEngine:
    FREQTRADE = "freqtrade"
    NATIVE = "native"
    PAPER = "paper"
```

`insert_intent(..., status: str | None = None)` — default `IntentStatus.PENDING`; allow `SHADOW`.

`fill_ingest._ingest_fill`:  
`kind = "paper_alpha" if fill["engine"] == FillEngine.PAPER else "live_alpha"`  
(keep execution_gap for both when expected_price present).

`build_fill_ingest_service`: if `evaluation_ledger` and `signal_bridge` (or construct bridge from settings path) exist, return service — **remove** `backend != "freqtrade" → None` guard. Prefer: build when bridge DB path resolvable.

- [ ] **Step 3: PASS + Commit** `feat(bridge): paper engine constants and paper_alpha ingest`

---

### Task 2: `execute_paper_intent` helper

**Files:** `bridge/paper_exec.py`, `tests/test_paper_bridge_exec.py`

- [ ] **Step 1: Test**

```python
@pytest.mark.asyncio
async def test_execute_paper_writes_fill(tmp_path):
    # build minimal FakeExchange + OMS or call helper with injected exchange
    # auto_confirm=True → intent + fill(engine=paper)
    # auto_confirm=False → intent only, no fill
```

- [ ] **Step 2: Implement**

```python
def execute_paper_intent(
    bridge: SignalBridge,
    *,
    intent_payload: dict,  # side, size, symbol, trace_id, expected_edge_bps, ...
    fill_price: float,
    amount: float,
    auto_confirm: bool = True,
    fee_usdt: float = 0.0,
) -> dict:
    """Insert paper intent; if auto_confirm, insert_fill(engine=paper) and mark consumed."""
```

Prefer **synchronous** mark-to-market fill using provided `fill_price` (from snapshot last) rather than full OMS in the helper — keeps workflow node free of full Pipeline. Optionally call FakeExchange if easily available; YAGNI: direct `insert_fill` with success=True is enough if price comes from snapshot.

If using FakeExchange: instantiate, place market order, read fill — then `insert_fill`.

Return `{"intent_id", "fill_id?", "status"}`.

- [ ] **Step 3: Commit** `feat(bridge): add execute_paper_intent helper`

---

### Task 3: `bridge_paper` node semantics

**Files:** `workflow/nodes/bridge_paper.py`, `tests/test_workflow_nodes.py` or `test_workflow_bridge_paper.py`

- [ ] **Step 1: Tests**

```python
async def test_bridge_paper_mode_paper_writes_alpha(tmp_path, monkeypatch):
    # FakeApp with data_dir, settings, optional bridge path under tmp
    # ctx.intent = simple object with model_dump / attrs
    # ctx.gate_result allowed
    # run bridge_paper mode=paper auto_confirm=true
    # assert bridge has fill; ledger has paper_alpha OR fill uningested ready

async def test_bridge_shadow_no_fill(...):
    # mode=shadow → intent status shadow, no fills

async def test_bridge_live_rejected(...):
    # raises ValueError
```

- [ ] **Step 2: Implement node**

- Resolve `SignalBridge` from `app.signal_bridge` or `SignalBridge(app.data_dir / ...)` using same path helper as factory (`resolve_bridge_path` if exists).
- Extract intent fields from `ctx.intent` (TradeIntent attrs).
- `fill_price` from `ctx.snapshot.ohlcv[-1].close` if present else metadata.
- Call `execute_paper_intent` or shadow insert.
- Keep JSON artifact write.
- Set `ctx.bridge_ref`.

Ensure **FT cannot consume**: never insert with `engine_target=freqtrade` from this node.

- [ ] **Step 3: Update** `config/workflows/analyze.yaml` — set `mode: paper` (spec success path) or keep shadow and document; **prefer `mode: paper`** for default dual-track paper UX.

- [ ] **Step 4: Commit** `feat(workflow): bridge_paper paper/shadow execution via SignalBridge`

---

### Task 4: Align `trade --paper` Pipeline mirror

**Files:** `pipeline.py`, `factory.py` (ensure paper app gets `signal_bridge` + ledger)

- [ ] **Step 1: Test** — unit or integration: after successful paper OMS fill, bridge has `FillEngine.PAPER` fill when `signal_bridge` attached.

- [ ] **Step 2: Implement**

In `_after_execution` / `_record_fill` when `signal_bridge` is not None and backend is paper (not freqtrade bridge queue):

1. `insert_intent(..., engine_target=PAPER)` (or update if already queued)
2. `insert_fill(..., engine=PAPER)`
3. Keep existing `repo.record_fill`

`build_paper_app`: attach SignalBridge + EvaluationLedger + allow fill_ingest (may already have ledger; add bridge).

Respect `settings.execution.auto_confirm_modes` — paper already typically auto; `--confirm` stays existing approval path (no bridge fill until confirmed execute).

- [ ] **Step 3: Commit** `feat(execution): mirror paper fills into SignalBridge`

---

### Task 5: CLI `paper timeline` / `paper pnl`

**Files:** `cli/paper.py`, `cli/main.py`, `tests/test_paper_cli.py`

- [ ] **Step 1: Tests** — `main(["paper", "timeline", "--json"])` exit 0; with seeded bridge+ledger shows trace.

- [ ] **Step 2: Implement**

```text
sig-forge paper timeline [--trace-id] [--symbol] [--limit] [--json]
sig-forge paper pnl [--symbol] [--window 30d] [--json]
```

timeline: join bridge intents/fills + ledger rows for `paper_alpha`.  
pnl: aggregate `paper_alpha` payloads (`pnl_usdt` / `alpha_bps`) via existing ledger/report helpers if any.

Wire like `workflow` module in `main.py`.

- [ ] **Step 3: Commit** `feat(cli): add paper timeline and pnl commands`

---

### Task 6: Docs + regression

- [ ] Mark design status `已实现`
- [ ] README one paragraph under Alpha/CLI
- [ ] Run: `pytest tests/test_fill_ingest.py tests/test_fill_ingest_paper.py tests/test_paper_bridge_exec.py tests/test_workflow_nodes.py tests/test_paper_cli.py tests/test_signal_bridge.py tests/test_exchange_fake.py -q`
- [ ] Commit `docs: mark paper trading UX design implemented`

---

## Spec coverage

| Spec | Task |
|------|------|
| EngineTarget.PAPER / FillEngine.PAPER | 1 |
| fill → paper_alpha | 1–2 |
| bridge_paper shadow/paper | 3 |
| trade --paper unify | 4 |
| paper timeline/pnl | 5 |
| FT live_alpha unbroken | 1, 6 |
| no live in bridge_paper | 3 |

## Notes

- **Never** insert paper/shadow intents as `engine_target=freqtrade` + `pending` (FT worker would consume).
- Prefer shared path helper for bridge DB location with factory.
- Do not change AnalyzeService control flow.
- Shadow remains intent+artifact only.
