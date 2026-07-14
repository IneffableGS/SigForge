# Data Gate Open Quality Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Replace L1 single-score open gates with Core/Context dual scores plus mode-tiered `allow|degrade|block` verdicts (analyze continues with annotations; trade opens apply size/confidence demotion or hard block).

**Architecture:** Extend `assess_data_quality` to emit `core_score`/`context_score`/`legacy_score`; new `evaluate_data_gate` maps scores + facts → `OpenDataVerdict`; `check_l1_data` softens for `path=analyze`; TradeService passes `path=trade_open` and AnalyzeService mutates/blocks opens like ops_gate.

**Tech Stack:** Python 3.11+, Pydantic settings, existing `MarketSnapshot` / `LayerHealth` / `AnalyzeService` / pytest.

**Spec:** [`docs/superpowers/specs/2026-07-14-data-gate-open-quality-design.md`](../specs/2026-07-14-data-gate-open-quality-design.md)

---

## File map

| File | Action |
|------|--------|
| `src/sigforge/layer1_data/quality.py` | Modify — dual scores, source_tier, legacy blend |
| `src/sigforge/application/data_gate.py` | Create — verdict engine + reason codes |
| `src/sigforge/core/config/settings.py` | Modify — `DataGateSettings` on `SigForgeSettings` |
| `config/sigforge.yaml` | Modify — `data_gate:` defaults |
| `src/sigforge/application/layer_health.py` | Modify — `check_l1_data` uses data_gate |
| `src/sigforge/application/decision_pipeline.py` | Modify — pass mode/path into L1 check |
| `src/sigforge/application/factory.py` | Modify — analyze kwarg `data_gate_path`; soft-block / degrade on publish |
| `src/sigforge/application/trade_service.py` | Modify — pass `data_gate_path="trade_open"` |
| `src/sigforge/layer4_decision/reports/builder.py` | Modify — surface data_gate in report |
| `src/sigforge/layer4_decision/reports/renderer.py` | Modify — text line for gate |
| `docs/ops/p0-live-alpha-runbook.md` | Modify — Data Gate vs Ops Gate blurb |
| `tests/test_data_quality_dual.py` | Create |
| `tests/test_data_gate.py` | Create |
| `tests/test_data_gate_l1_wire.py` | Create |

**Intent sizing note:** Prefer attaching `data_gate` onto `snapshot.metadata` and scaling `intent.entry.size_pct_equity` + capping `intent.confidence` in `AnalyzeService` before `_publish_trade_intent`, rather than changing `TradeIntent` schema.

---

### Task 1: Dual-layer quality scores

**Files:**
- Modify: `src/sigforge/layer1_data/quality.py`
- Create: `tests/test_data_quality_dual.py`

- [ ] **Step 1: Write failing tests**

Read `src/sigforge/layer1_data/models.py` first and build valid `MarketSnapshot` / `OHLCVBar` objects.

```python
# tests/test_data_quality_dual.py
from sigforge.layer1_data.quality import assess_data_quality, FieldStatus

def test_all_available_core_near_100():
    # snapshot with futures ohlcv source + funding + oi available + context fields
    q = assess_data_quality(snap)
    assert q.core_score >= 95
    assert q.context_score >= 90
    assert q.score == round(0.7 * q.core_score + 0.3 * q.context_score)

def test_vision_fallback_sets_tier_45_and_lowers_core():
    # metadata.sources.ohlcv.source = binance_vision_spot_ohlcv
    q = assess_data_quality(snap)
    assert q.ohlcv_source_tier_score == 45
    assert q.core_score < 90
```

- [ ] **Step 2: Run test — expect FAIL**

```powershell
cd D:\SigForge
.\.venv\Scripts\Activate.ps1
pytest tests/test_data_quality_dual.py -v --tb=short
```

Expected: FAIL (`core_score` missing)

- [ ] **Step 3: Implement dual scores in `quality.py`**

Extend `DataQualityReport`:

```python
class DataQualityReport(BaseModel):
    score: int = Field(ge=0, le=100)  # legacy
    core_score: int = Field(default=0, ge=0, le=100)
    context_score: int = Field(default=0, ge=0, le=100)
    ohlcv_source_tier_score: int = Field(default=20, ge=0, le=100)
    blocks: dict[str, DataQualityBlock] = Field(default_factory=dict)
    warnings: list[str] = Field(default_factory=list)
```

Add:

```python
_CORE_WEIGHTS = {"ohlcv": 40, "funding": 25, "open_interest": 20, "ohlcv_source_tier": 15}
_CONTEXT_WEIGHTS = {
    "orderbook": 25, "orderflow": 20, "derivatives": 15, "onchain": 15,
    "news": 10, "social": 5, "defi": 5, "macro": 5,
}

def ohlcv_source_tier_score(source: str) -> int:
    s = (source or "").lower()
    if "vision" in s or ("spot" in s and "futures" not in s):
        return 45
    if "binance_futures" in s or "fapi" in s:
        return 100
    if "okx" in s or "bybit" in s:
        return 75
    if "static" in s or not s:
        return 20
    if "fallback" in s:
        return 45
    return 75
```

After building blocks, compute weighted core/context; set `score = round(0.7 * core + 0.3 * ctx)`. If ohlcv source is vision/spot, prefer `FieldStatus.FALLBACK` on the ohlcv block.

- [ ] **Step 4: Run tests — PASS**

```powershell
pytest tests/test_data_quality_dual.py -v --tb=short
```

- [ ] **Step 5: Commit**

```powershell
git add src/sigforge/layer1_data/quality.py tests/test_data_quality_dual.py
git commit -m "feat(l1): dual core/context data quality scores"
```

---

### Task 2: Settings + `evaluate_data_gate`

**Files:**
- Modify: `src/sigforge/core/config/settings.py`
- Modify: `config/sigforge.yaml`
- Create: `src/sigforge/application/data_gate.py`
- Create: `tests/test_data_gate.py`

- [ ] **Step 1: Write failing matrix tests**

```python
# tests/test_data_gate.py
from sigforge.application.data_gate import evaluate_data_gate, DataGatePath
from sigforge.layer1_data.quality import DataQualityReport, DataQualityBlock, FieldStatus

def _q(**kwargs):
    base = dict(
        score=70, core_score=72, context_score=58, ohlcv_source_tier_score=45,
        blocks={
            "ohlcv": DataQualityBlock(status=FieldStatus.FALLBACK, source="binance_vision_spot_ohlcv"),
            "funding": DataQualityBlock(status=FieldStatus.FETCH_FAILED, detail="451"),
            "open_interest": DataQualityBlock(status=FieldStatus.AVAILABLE, source="ok"),
        },
        warnings=[],
    )
    base.update(kwargs)
    return DataQualityReport(**base)

def test_spot_plus_451_testnet_trade_degrade():
    v = evaluate_data_gate(
        quality=_q(), mode="testnet", path=DataGatePath.TRADE_OPEN,
        source_errors=[("funding", "Client error '451 '")], settings=None,
    )
    assert v.verdict == "degrade"
    assert v.size_mult <= 0.5
    assert set(v.reasons) & {"OHLCV_SPOT_FALLBACK", "HTTP_451_OR_GEO", "FUNDING_FAILED"}

def test_same_facts_live_trade_block():
    v = evaluate_data_gate(
        quality=_q(), mode="live", path=DataGatePath.TRADE_OPEN,
        source_errors=[("funding", "451")], settings=None,
    )
    assert v.verdict == "block"

def test_analyze_path_does_not_abort_on_451():
    v = evaluate_data_gate(
        quality=_q(), mode="testnet", path=DataGatePath.ANALYZE,
        source_errors=[("funding", "451")], settings=None,
    )
    assert v.abort_analyze is False

def test_funding_and_oi_failed_blocks_testnet_open():
    q = _q(
        core_score=40, ohlcv_source_tier_score=100,
        blocks={
            "ohlcv": DataQualityBlock(status=FieldStatus.AVAILABLE, source="binance_futures_ohlcv"),
            "funding": DataQualityBlock(status=FieldStatus.FETCH_FAILED),
            "open_interest": DataQualityBlock(status=FieldStatus.FETCH_FAILED),
        },
    )
    v = evaluate_data_gate(quality=q, mode="testnet", path=DataGatePath.TRADE_OPEN, source_errors=[], settings=None)
    assert v.verdict == "block"
    assert "FUNDING_AND_OI_FAILED" in v.reasons
```

- [ ] **Step 2: Run — FAIL (import error)**

```powershell
pytest tests/test_data_gate.py -v --tb=short
```

- [ ] **Step 3: Add `DataGateSettings` to `settings.py` and yaml**

```python
class DataGateFloorSettings(BaseModel):
    core: int = Field(ge=0, le=100)
    context: int = Field(ge=0, le=100)

class DataGateDegradeCoeffs(BaseModel):
    size_mult: float = Field(ge=0.05, le=1.0)
    confidence_cap: float = Field(ge=0.05, le=1.0)

class DataGateSettings(BaseModel):
    enabled: bool = True
    floors: dict[str, DataGateFloorSettings] = Field(default_factory=lambda: {
        "paper": DataGateFloorSettings(core=55, context=40),
        "testnet": DataGateFloorSettings(core=70, context=50),
        "live": DataGateFloorSettings(core=85, context=60),
    })
    degrade: dict[str, DataGateDegradeCoeffs] = Field(default_factory=lambda: {
        "spot_fallback": DataGateDegradeCoeffs(size_mult=0.5, confidence_cap=0.55),
        "geo_or_funding": DataGateDegradeCoeffs(size_mult=0.5, confidence_cap=0.50),
        "oi_only": DataGateDegradeCoeffs(size_mult=0.75, confidence_cap=0.60),
        "context_thin": DataGateDegradeCoeffs(size_mult=0.75, confidence_cap=0.65),
    })
```

Add field on `SigForgeSettings`: `data_gate: DataGateSettings = Field(default_factory=DataGateSettings)`.

Add matching `data_gate:` block to `config/sigforge.yaml` (spec §7).

- [ ] **Step 4: Implement `src/sigforge/application/data_gate.py`**

```python
class DataGatePath(StrEnum):
    ANALYZE = "analyze"
    TRADE_OPEN = "trade_open"

class OpenDataVerdict(BaseModel):
    verdict: str  # allow|degrade|block
    reasons: list[str] = Field(default_factory=list)
    size_mult: float = 1.0
    confidence_cap: float | None = None
    mode: str
    path: str
    core_score: int
    context_score: int
    abort_analyze: bool = False

def evaluate_data_gate(*, quality: DataQualityReport, mode: str, path: DataGatePath,
                       source_errors: list[tuple[str, str]], settings: DataGateSettings | None) -> OpenDataVerdict:
    # Hard rules from spec §5.1, then floors, then context_thin.
    # Severity: block > degrade > allow.
    # TRADE_OPEN + live + degrade => force block.
    # ANALYZE: abort_analyze only for OHLCV_EMPTY / PLACEHOLDER; other hard blocks become degrade for pipeline continuity.
    ...
```

Use default `DataGateSettings()` when `settings is None`.

- [ ] **Step 5: Tests PASS**

```powershell
pytest tests/test_data_gate.py tests/test_data_quality_dual.py -v --tb=short
```

- [ ] **Step 6: Commit**

```powershell
git add src/sigforge/application/data_gate.py src/sigforge/core/config/settings.py config/sigforge.yaml tests/test_data_gate.py
git commit -m "feat: add data_gate allow/degrade/block evaluator"
```

---

### Task 3: Wire L1 `check_l1_data` + pipeline path

**Files:**
- Modify: `src/sigforge/application/layer_health.py`
- Modify: `src/sigforge/application/decision_pipeline.py`
- Create / extend: `tests/test_data_gate_l1_wire.py`

- [ ] **Step 1: Failing wire tests**

```python
def test_check_l1_analyze_ok_with_451_funding(tmp_path):
    # vision + funding fetch_failed/451; path=ANALYZE, mode=testnet
    # assert check.ok is True
    # assert check.details["data_gate"]["abort_analyze"] is False

def test_check_l1_trade_open_live_not_ok(tmp_path):
    # same snapshot; path=TRADE_OPEN, mode=live
    # assert check.ok is False
```

- [ ] **Step 2: Update `check_l1_data`**

```python
def check_l1_data(
    snapshot: MarketSnapshot,
    cfg: LayerHealthSettings,
    *,
    mode: str = "paper",
    path: DataGatePath = DataGatePath.ANALYZE,
    data_gate_settings: DataGateSettings | None = None,
) -> LayerCheck:
```

When data_gate enabled:

1. Assess quality + `evaluate_data_gate`
2. Write `details["data_gate"]` and `snapshot.metadata["data_gate"]` / refreshed `data_quality`
3. Do **not** append legacy “451 禁止分析/下单” when `abort_analyze` is False
4. `ok = False` only if `(path==ANALYZE and abort_analyze) or (path==TRADE_OPEN and verdict==block)`
5. Treat `cfg.min_data_quality_score` as warning-only when data_gate enabled (comment explaining dual-gate)

When disabled: keep legacy logic.

Pass `mode=app.mode` and `data_gate_path` from `prepare_snapshot(..., data_gate_path=...)`.

- [ ] **Step 3: PASS + commit**

```powershell
pytest tests/test_data_gate_l1_wire.py tests/test_data_gate.py -v --tb=short
git add src/sigforge/application/layer_health.py src/sigforge/application/decision_pipeline.py tests/test_data_gate_l1_wire.py
git commit -m "feat(l1): wire data_gate into layer health by path"
```

---

### Task 4: TradeService path + degrade apply + soft-block publish

**Files:**
- Modify: `src/sigforge/application/data_gate.py` (helpers)
- Modify: `src/sigforge/application/factory.py`
- Modify: `src/sigforge/application/trade_service.py`
- Extend tests

- [ ] **Step 1: Failing tests**

```python
def test_apply_verdict_to_intent_scales_and_caps():
    # size 0.05 * 0.5 -> 0.025; confidence min(0.8, 0.55) -> 0.55

def test_should_block_open_for_data_gate_ignores_close():
    # intent_type close + verdict block -> False

def test_publish_soft_blocks_open_on_data_gate_block():
    # same pattern as ops_gate soft-block in AnalyzeService._publish_trade_intent
```

- [ ] **Step 2: Helpers**

```python
OPEN_INTENT_VALUES = {"open_long", "open_short", "add_position", "reverse"}

def is_open_intent(intent_type) -> bool: ...

def apply_verdict_to_intent(intent, verdict: OpenDataVerdict):
    if verdict.verdict != "degrade" or not is_open_intent(intent.intent_type):
        return intent
    # scale entry.size_pct_equity by size_mult; cap confidence
    ...

def should_block_open_for_data_gate(*, intent_type, snapshot_metadata) -> tuple[bool, str]:
    ...
```

- [ ] **Step 3: Wire**

- `TradeService.trade` calls `analyze(..., data_gate_path="trade_open")`
- Default analyze/watch/brief leave `data_gate_path="analyze"`
- After intent creation: apply degrade coeffs from metadata verdict
- In `_publish_trade_intent`: after ops_gate, check data_gate block; set `state["data_gate_block"]`; skip bus publish
- `TradeService` prints `data_gate_block` like `ops_gate_block`

- [ ] **Step 4: PASS + commit**

```powershell
pytest tests/test_data_gate*.py -v --tb=short
git add src/sigforge/application/data_gate.py src/sigforge/application/factory.py src/sigforge/application/trade_service.py tests/
git commit -m "feat(trade): enforce data_gate degrade/block on opens"
```

---

### Task 5: Report surface + runbook

**Files:**
- Modify: `src/sigforge/layer4_decision/reports/builder.py`
- Modify: `src/sigforge/layer4_decision/reports/renderer.py`
- Modify: `docs/ops/p0-live-alpha-runbook.md`

- [ ] **Step 1:** Add report line from `snapshot.metadata["data_gate"]`:

```text
数据门禁: verdict=degrade core=72 ctx=58 reasons=[OHLCV_SPOT_FALLBACK, FUNDING_FAILED]
```

- [ ] **Step 2:** Runbook: short “Data Gate vs Ops Gate” under troubleshooting (orthogonal: sample soak vs bar integrity).

- [ ] **Step 3: Commit**

```powershell
git add src/sigforge/layer4_decision/reports docs/ops/p0-live-alpha-runbook.md
git commit -m "docs+report: surface data_gate verdict in analysis output"
```

---

### Task 6: Regression sweep

- [ ] **Step 1:**

```powershell
pytest tests/test_data_quality_dual.py tests/test_data_gate.py tests/test_data_gate_l1_wire.py tests/test_live_credible.py tests/test_ops_gate.py -q --tb=line
```

Fix fallout from new `DataQualityReport` fields (defaults keep old call sites working).

- [ ] **Step 2: Commit fixes if any**

```powershell
git commit -m "test: stabilize data_gate regressions"
```

---

## Spec coverage

| Spec section | Task |
|--------------|------|
| Dual Core/Context + tier + legacy | Task 1 |
| Verdict + floors + hard rules | Task 2 |
| analyze vs trade L1 path | Task 3 |
| degrade size/cap + live block opens | Task 4 |
| Observability + ops doc | Task 5 |
| Success / regression | Task 6 |

## Out of scope

- Fixing Binance 451 connectivity
- `data_gate.force_open`
- OpsGate sample threshold changes
- YAML rule DSL (approach 3)
