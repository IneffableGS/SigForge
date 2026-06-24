# 开仓提醒 + Timeframe + Symbols — Phase 1 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 实现 K 线周期贯穿 analyze、开仓提醒引擎、watch CLI、symbols/markets API 与飞书精简开仓卡片。

**Architecture:** 在 `AnalyzeService` 增加 `timeframe` 参数；新增 `application/alerts/`（AlertEngine、AlertStateStore）与 `application/symbols/`（SymbolRegistry）；扩展 FastAPI 与 CLI；飞书新增 `send_alert_card()`。

**Tech Stack:** Python 3.11+, FastAPI, Pydantic settings, httpx, 现有 FeishuAppClient

**Spec:** `docs/superpowers/specs/2026-06-24-trading-dashboard-alerts-design.md`

---

## File Map

| 文件 | 职责 |
|------|------|
| `src/sigforge/core/config/settings.py` | `AlertSettings`, `UiSettings` |
| `src/sigforge/application/timeframe.py` | `resolve_horizon`, `VALID_TIMEFRAMES` |
| `src/sigforge/application/alerts/engine.py` | 触发判定逻辑 |
| `src/sigforge/application/alerts/state_store.py` | `alert_state.json` 读写 |
| `src/sigforge/application/alerts/card_builder.py` | 飞书精简卡片 Markdown |
| `src/sigforge/application/alerts/watch_service.py` | 轮询 watchlist |
| `src/sigforge/application/symbols/registry.py` | watchlist + favorites + markets 缓存 |
| `src/sigforge/application/factory.py` | `AnalyzeService.analyze(timeframe=...)` |
| `src/sigforge/notifications/feishu.py` | `send_alert()` |
| `src/sigforge/api/app.py` | 新端点 |
| `src/sigforge/cli.py` | `--timeframe`, `watch`, `symbols`, `alert-test` |
| `config/sigforge.yaml` | alerts / ui 配置块 |
| `tests/test_alerts.py` | AlertEngine 单元测试 |
| `tests/test_timeframe.py` | horizon 缩放测试 |
| `tests/test_symbols_registry.py` | SymbolRegistry 测试 |

---

### Task 1: 配置模型 AlertSettings / UiSettings

**Files:**
- Modify: `src/sigforge/core/config/settings.py`
- Modify: `config/sigforge.yaml`
- Test: `tests/test_settings_alerts.py`（新建）

- [ ] **Step 1: Write failing test**

```python
# tests/test_settings_alerts.py
from sigforge.core.config.settings import AlertSettings, SigForgeSettings, load_sigforge_settings


def test_alert_settings_defaults():
    s = AlertSettings()
    assert s.enabled is True
    assert s.min_confidence == 0.60
    assert s.cooldown_minutes == 30


def test_sigforge_yaml_loads_alerts(tmp_path):
    cfg = tmp_path / "config"
    cfg.mkdir()
    (cfg / "sigforge.yaml").write_text(
        "alerts:\n  min_confidence: 0.7\nui:\n  debounce_ms: 1500\n",
        encoding="utf-8",
    )
    raw = load_sigforge_settings(config_dir=cfg)
    assert raw.alerts.min_confidence == 0.7
    assert raw.ui.debounce_ms == 1500
```

- [ ] **Step 2: Run test — expect FAIL**

Run: `pytest tests/test_settings_alerts.py -v`  
Expected: FAIL — `AlertSettings` 不存在

- [ ] **Step 3: Implement settings**

在 `settings.py` 添加：

```python
class AlertSettings(BaseModel):
    enabled: bool = True
    min_confidence: float = Field(default=0.60, ge=0.0, le=1.0)
    poll_interval_sec: int = Field(default=300, ge=30)
    cooldown_minutes: int = Field(default=30, ge=1)
    push_channel: Literal["feishu_app", "none"] = "feishu_app"


class UiSettings(BaseModel):
    timeframes: list[str] = Field(default_factory=lambda: ["1m", "5m", "15m", "1h", "4h", "1d"])
    debounce_ms: int = Field(default=2000, ge=0)
    web_enabled: bool = True
```

在 `SigForgeSettings` 添加：

```python
alerts: AlertSettings = Field(default_factory=AlertSettings)
ui: UiSettings = Field(default_factory=UiSettings)
```

更新 `config/sigforge.yaml` 末尾添加 alerts/ui 块（见 spec §5）。

- [ ] **Step 4: Run test — expect PASS**

Run: `pytest tests/test_settings_alerts.py -v`

---

### Task 2: Timeframe 工具与 horizon 缩放

**Files:**
- Create: `src/sigforge/application/timeframe.py`
- Test: `tests/test_timeframe.py`

- [ ] **Step 1: Write failing test**

```python
# tests/test_timeframe.py
import pytest
from sigforge.application.timeframe import resolve_horizon, validate_timeframe


def test_resolve_horizon_scales_by_timeframe():
    assert resolve_horizon(12, "1h") == 12
    assert resolve_horizon(12, "15m") == 9
    assert resolve_horizon(12, "1d") == 24


def test_validate_timeframe_rejects_unknown():
    with pytest.raises(ValueError, match="timeframe"):
        validate_timeframe("2h")
```

- [ ] **Step 2: Run — FAIL**

- [ ] **Step 3: Implement**

```python
# src/sigforge/application/timeframe.py
VALID_TIMEFRAMES = ("1m", "5m", "15m", "1h", "4h", "1d")

_HORIZON_SCALE = {"1m": 0.25, "5m": 0.5, "15m": 0.75, "1h": 1.0, "4h": 1.5, "1d": 2.0}


def validate_timeframe(tf: str) -> str:
    tf = tf.lower()
    if tf not in VALID_TIMEFRAMES:
        raise ValueError(f"unsupported timeframe: {tf}; use one of {VALID_TIMEFRAMES}")
    return tf


def resolve_horizon(base_horizon: int, timeframe: str) -> int:
    tf = validate_timeframe(timeframe)
    scaled = round(base_horizon * _HORIZON_SCALE[tf])
    return max(1, min(48, scaled))
```

- [ ] **Step 4: Run — PASS**

---

### Task 3: AnalyzeService 支持 timeframe

**Files:**
- Modify: `src/sigforge/application/factory.py` — `AnalyzeService.analyze`
- Test: `tests/test_analyze_service.py`（追加）

- [ ] **Step 1: Write failing test**

```python
@pytest.mark.asyncio
async def test_analyze_respects_timeframe_param(tmp_path):
    from sigforge.application.factory import AnalyzeService, build_paper_app

    app = build_paper_app(data_dir=tmp_path / "data", with_execution=False, static_data=True)
    service = AnalyzeService(app)
    result = await service.analyze("BTC/USDT", timeframe="15m")
    assert result.state["snapshot"].timeframe == "15m"
```

- [ ] **Step 2: Run — FAIL**

- [ ] **Step 3: Modify `analyze` signature and SnapshotQuery**

```python
async def analyze(
    self,
    symbol: str,
    *,
    trace_id: str | None = None,
    has_position: bool = False,
    horizon: int | None = None,
    timeframe: str | None = None,
) -> AnalyzeResult:
    ...
    from sigforge.application.timeframe import resolve_horizon, validate_timeframe

    tf = validate_timeframe(
        timeframe or (self._app.settings.default_timeframe if self._app.settings else "1h")
    )
    if horizon is None:
        base = self._app.settings.forecast.default_horizon if self._app.settings else 12
        horizon = resolve_horizon(base, tf)
    snapshot = await self._app.hub.get_snapshot(
        SnapshotQuery(
            symbol=symbol,
            timeframe=tf,
            ...
        ),
        ...
    )
```

确保 `AnalyzeResult` / report builder 传递 `timeframe` 到 report metadata。

- [ ] **Step 4: Run test — PASS**

---

### Task 4: AlertEngine 触发逻辑

**Files:**
- Create: `src/sigforge/application/alerts/__init__.py`
- Create: `src/sigforge/application/alerts/state_store.py`
- Create: `src/sigforge/application/alerts/engine.py`
- Test: `tests/test_alerts.py`

- [ ] **Step 1: Write failing tests**

```python
# tests/test_alerts.py
from datetime import datetime, timedelta, timezone
from sigforge.application.alerts.engine import AlertEngine, AlertCandidate
from sigforge.application.alerts.state_store import AlertStateStore
from sigforge.core.config.settings import AlertSettings


def test_alert_fires_on_direction_change(tmp_path):
    store = AlertStateStore(tmp_path / "alert_state.json")
    engine = AlertEngine(AlertSettings(min_confidence=0.6, cooldown_minutes=30), store)
    store.save("BTC/USDT", "1h", action="hold", bias="neutral", pushed_at=None)
    cand = AlertCandidate(
        symbol="BTC/USDT", timeframe="1h", action="open_long", bias="bullish",
        confidence=0.72, risk_approved=True, trace_id="abc",
    )
    assert engine.should_push(cand) is True


def test_alert_blocked_by_cooldown(tmp_path):
    store = AlertStateStore(tmp_path / "alert_state.json")
    engine = AlertEngine(AlertSettings(cooldown_minutes=30), store)
    store.save("BTC/USDT", "1h", action="open_long", bias="bullish",
               pushed_at=datetime.now(timezone.utc))
    cand = AlertCandidate(symbol="BTC/USDT", timeframe="1h", action="open_long",
                          bias="bullish", confidence=0.8, risk_approved=True, trace_id="x")
    assert engine.should_push(cand) is False
```

- [ ] **Step 2: Run — FAIL**

- [ ] **Step 3: Implement AlertCandidate dataclass, AlertStateStore, AlertEngine.should_push**

逻辑：
- `action not in (open_long, open_short)` → False  
- `not risk_approved` → False  
- `confidence < min_confidence` → False  
- 若 `only_on_direction_change`：上次 action 已是同向开仓 → False  
- 若 `pushed_at` 在 cooldown 内 → False  

- [ ] **Step 4: Run — PASS**

---

### Task 5: 飞书开仓卡片

**Files:**
- Create: `src/sigforge/application/alerts/card_builder.py`
- Modify: `src/sigforge/notifications/feishu.py`
- Test: `tests/test_alerts.py`（追加）

- [ ] **Step 1: Write failing test**

```python
def test_build_alert_card_long():
    from sigforge.application.alerts.card_builder import build_alert_markdown
    from sigforge.layer4_decision.reports.schema import AnalysisReport, CoreConclusion

    report = _minimal_report(action_bias="bullish")  # helper in test file
    md = build_alert_markdown(report, action="open_long", timeframe="15m")
    assert "做多" in md
    assert "15m" in md
    assert "BTC/USDT" in md
```

- [ ] **Step 2: Run — FAIL**

- [ ] **Step 3: Implement `build_alert_markdown(report, *, action, timeframe) -> str`**

内容：标题、价格、置信度、支撑阻力、one_liner、委员会 2 条摘要、trace_id。

`FeishuNotifier.send_alert(markdown, *, symbol, action)` — 复用 `send_text` 或精简 interactive card。

- [ ] **Step 4: Run — PASS**

---

### Task 6: WatchService

**Files:**
- Create: `src/sigforge/application/alerts/watch_service.py`
- Test: `tests/test_alerts.py`（集成 mock AnalyzeService）

- [ ] **Step 1: Write failing async test**

```python
@pytest.mark.asyncio
async def test_watch_once_pushes_on_signal(tmp_path, monkeypatch):
    ...
    calls = []
    monkeypatch.setattr("sigforge.notifications.feishu.FeishuNotifier.send_alert", lambda self, **kw: calls.append(kw) or {"ok": True})
    result = await WatchService(app).run_once(symbols=["BTC/USDT"], timeframe="1h", push=True)
    # 使用 static_data app + mock decision 为 open_long
```

- [ ] **Step 2: Run — FAIL**

- [ ] **Step 3: Implement `WatchService.run_once` / `run_loop`**

```python
class WatchService:
    async def run_once(self, *, symbols, timeframe, push=False, force=False):
        for symbol in symbols:
            result = await AnalyzeService(self._app).analyze(symbol, timeframe=timeframe)
            cand = self._candidate_from_result(result, timeframe)
            if force or self._engine.should_push(cand):
                if push:
                    self._notifier.send_alert(...)
                self._store.save(...)
        return {"scanned": len(symbols), "pushed": ...}
```

- [ ] **Step 4: Run — PASS**

---

### Task 7: SymbolRegistry

**Files:**
- Create: `src/sigforge/application/symbols/registry.py`
- Test: `tests/test_symbols_registry.py`

- [ ] **Step 1: Write failing test**

```python
def test_registry_merges_watchlist_and_favorites(tmp_path):
    from sigforge.application.symbols.registry import SymbolRegistry
    reg = SymbolRegistry(
        watchlist=["BTC/USDT"],
        favorites_path=tmp_path / "watchlist.json",
        markets_cache_path=tmp_path / "markets.json",
    )
    reg.add_favorite("SOL/USDT")
    syms = reg.list_symbols()
    assert "BTC/USDT" in syms
    assert "SOL/USDT" in syms
```

- [ ] **Step 2–4: Implement + PASS**

`fetch_markets(search, limit)` — 优先 CCXT load_markets 过滤 USDT 永续，失败时返回 watchlist only。

---

### Task 8: API 端点

**Files:**
- Modify: `src/sigforge/api/app.py`
- Test: `tests/test_api_dashboard.py`（新建，TestClient）

- [ ] **Step 1: Extend AnalyzeRequest**

```python
class AnalyzeRequest(BaseModel):
    symbol: str = "BTC/USDT"
    timeframe: str = "1h"
    ...
    push_alert: bool = False
```

- [ ] **Step 2: Add routes**

```python
@app.get("/ohlcv")
async def ohlcv(symbol: str, timeframe: str = "1h", limit: int = 100): ...

@app.get("/symbols")
async def symbols(): ...

@app.get("/markets")
async def markets(search: str = "", limit: int = 50): ...

@app.post("/watch/once")
async def watch_once(body: WatchRequest): ...
```

- [ ] **Step 3: Test with TestClient — PASS**

---

### Task 9: CLI

**Files:**
- Modify: `src/sigforge/cli.py`

- [ ] **Step 1: Add `--timeframe` to analyze/trade**

```python
analyze.add_argument("--timeframe", "-t", default=None, help="K线周期: 1m,5m,15m,1h,4h,1d")
```

- [ ] **Step 2: Add subcommands**

```python
watch = sub.add_parser("watch", ...)
watch.add_argument("--symbols", default="")
watch.add_argument("--timeframe", "-t", default="1h")
watch.add_argument("--push", action="store_true")
watch.add_argument("--once", action="store_true")

symbols = sub.add_parser("symbols", ...)
alert_test = sub.add_parser("alert-test", ...)
```

- [ ] **Step 3: Wire handlers to WatchService / SymbolRegistry**

- [ ] **Step 4: Manual smoke**

```powershell
sig-forge analyze BTC/USDT -t 15m --brief
sig-forge symbols
sig-forge watch --once
```

---

### Task 10: 全量测试

- [ ] Run: `pytest tests/test_alerts.py tests/test_timeframe.py tests/test_symbols_registry.py tests/test_settings_alerts.py tests/test_analyze_service.py -q`
- [ ] Run: `pytest -q`（全 suite 无回归）

---

## Spec Coverage Checklist

| Spec § | Task |
|--------|------|
| 4.1 开仓提醒 | Task 4, 5, 6 |
| 4.2 多币种 | Task 7, 8 |
| 4.3 K 线周期 | Task 2, 3, 8, 9 |
| 4.4 CLI | Task 9 |
| 4.5 API | Task 8 |
| 4.6 Web P2 | 另见 Phase 2 plan（未含本 plan） |
| 4.7 TUI P3 | 另见 Phase 3 plan |

---

## Phase 2 / 3 概要（后续 plan）

- **P2:** `src/sigforge/ui/static/` — index.html + app.js + Lightweight Charts；FastAPI `StaticFiles` mount `/ui`  
- **P3:** `src/sigforge/tui/app.py` — Textual；`sig-forge dashboard` 命令
