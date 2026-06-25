# Alpha OS + Dual-Engine（Freqtrade Live 主引擎）Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan step-by-step. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 将 SigForge 升级为 Alpha OS：L7 Alpha Hub 驱动闭环，Freqtrade 作为 live 主执行引擎，Native CCXT 仅 emergency fallback。

**Architecture:** L1–L4 不变；新增 `layer7_evolution/alpha/` 与 `layer5_execution/bridge/`；L5 Policy Shell 在 Risk/Protector 之后写 SignalBridge；Freqtrade 独立进程运行 `SigForgeSignalStrategy` 消费信号并回写 fills。

**Tech Stack:** Python 3.11+, SQLite, FastAPI, Freqtrade（可选依赖 `sigforge[freqtrade]`）, pytest

**Spec:** `docs/superpowers/specs/2026-06-25-alpha-os-dual-engine-design.md`

---

## File Map

| 路径 | 职责 |
|------|------|
| `src/sigforge/layer7_evolution/alpha/` | AlphaGate, Metrics, Decay, Report |
| `src/sigforge/layer5_execution/bridge/` | SignalBridge, FillIngest, schema |
| `src/sigforge/layer5_execution/fallback/` | NativeFallbackController |
| `src/sigforge/application/freqtrade_worker.py` | FT 进程管理、health |
| `freqtrade/user_data/strategies/SigForgeSignalStrategy.py` | FT Strategy |
| `config/sigforge.yaml` | alpha + execution.freqtrade 块 |
| `src/sigforge/core/config/settings.py` | AlphaSettings 等 |
| `src/sigforge/cli/admin.py` | alpha-report, execution-gap, freqtrade-* |

---

### Task 1: Alpha Settings + Ledger kind 扩展

**Files:**
- Modify: `src/sigforge/core/config/settings.py`
- Modify: `config/sigforge.yaml`
- Modify: `src/sigforge/layer7_evolution/ledger.py`
- Test: `tests/test_alpha_hub.py`

- [ ] **Step 1: Write failing test**

```python
# tests/test_alpha_hub.py
from sigforge.core.config.settings import AlphaSettings, load_sigforge_settings


def test_alpha_settings_defaults(tmp_path):
    cfg = tmp_path / "sigforge.yaml"
    cfg.write_text("alpha:\n  enabled: true\n", encoding="utf-8")
    s = load_sigforge_settings(config_dir=tmp_path)
    assert s.alpha.enabled is True
    assert s.alpha.min_edge_bps == 8


def test_ledger_append_alpha_kind(tmp_path):
    from sigforge.layer7_evolution.ledger import EvaluationLedger

    ledger = EvaluationLedger(tmp_path / "eval.db")
    row_id = ledger.append(
        trace_id="t1",
        symbol="BTC/USDT",
        kind="live_alpha",
        payload={"alpha_bps": 12.5, "benchmark_bps": 0.0},
        regime="trending",
    )
    assert row_id >= 1
    rows = ledger.by_trace("t1")
    assert rows[0]["kind"] == "live_alpha"
```

- [ ] **Step 2: Run test — expect FAIL**

Run: `pytest tests/test_alpha_hub.py -v`  
Expected: FAIL (`AlphaSettings` 或 `alpha` 字段不存在)

- [ ] **Step 3: Implement**

在 `settings.py` 添加：

```python
class AlphaSettings(BaseModel):
    enabled: bool = True
    min_edge_bps: float = Field(default=8.0, ge=0)
    decay_window_days: int = Field(default=30, ge=7, le=365)
    decay_halt_threshold: float = Field(default=-0.05)
    benchmark: Literal["btc_buy_hold", "eth_buy_hold", "zero"] = "btc_buy_hold"


class ExecutionFreqtradeSettings(BaseModel):
    enabled: bool = True
    config_path: str = "freqtrade/user_data/config/sigforge_live.json"
    strategy: str = "SigForgeSignalStrategy"
    signal_bridge: str = "data/sigforge_signals.db"
    heartbeat_sec: int = 30
    process: Literal["managed", "external"] = "managed"


class NativeFallbackSettings(BaseModel):
    enabled: bool = True
    allow_open: bool = False
    heartbeat_timeout_sec: int = 60
    max_pending_age_sec: int = 120
    max_failures_15min: int = 3
```

扩展 `ExecutionSettings`：`backend: Literal["paper", "native", "freqtrade"] = "paper"`，`freqtrade: ExecutionFreqtradeSettings`，`native_fallback: NativeFallbackSettings`。

扩展 `SigForgeSettings`：`alpha: AlphaSettings = Field(default_factory=AlphaSettings)`。

`config/sigforge.yaml` 添加 spec §8.1 配置块。

- [ ] **Step 4: Run test — expect PASS**

- [ ] **Step 5: Commit**（用户要求时）

---

### Task 2: SignalBridge SQLite

**Files:**
- Create: `src/sigforge/layer5_execution/bridge/__init__.py`
- Create: `src/sigforge/layer5_execution/bridge/schema.py`
- Create: `src/sigforge/layer5_execution/bridge/store.py`
- Test: `tests/test_signal_bridge.py`

- [ ] **Step 1: Write failing test**

```python
def test_signal_bridge_insert_and_consume(tmp_path):
    from sigforge.layer5_execution.bridge.store import SignalBridge

    bridge = SignalBridge(tmp_path / "signals.db")
    sid = bridge.insert_intent(
        trace_id="tr1",
        symbol="BTC/USDT",
        intent_type="open_long",
        side="long",
        size_pct_equity=0.05,
        confidence=0.72,
        regime="trending",
        expected_edge_bps=10.0,
        engine_target="freqtrade",
        metadata={"agent_votes": {}},
    )
    pending = bridge.list_pending(engine_target="freqtrade")
    assert len(pending) == 1
    assert bridge.consume(pending[0]["id"]) is True
    assert bridge.list_pending(engine_target="freqtrade") == []
```

- [ ] **Step 2–4: Implement `SignalBridge`** — 表结构见 spec §6.1；`consume` 原子 UPDATE status pending→consumed。

- [ ] **Step 5: Run tests**

Run: `pytest tests/test_signal_bridge.py -v`

---

### Task 3: ExecutionPipeline 写 Bridge（替代直接下单）

**Files:**
- Modify: `src/sigforge/layer5_execution/pipeline.py`
- Modify: `src/sigforge/application/factory.py`
- Test: `tests/test_signal_bridge.py`

- [ ] **Step 1: Write failing test**

```python
@pytest.mark.asyncio
async def test_pipeline_freqtrade_mode_writes_bridge_not_exchange(tmp_path):
    # build app execution.backend=freqtrade, mock exchange should NOT create_entry_order
    ...
```

- [ ] **Step 2–4: Implement**

当 `settings.execution.backend == "freqtrade"` 且 risk 通过：
- `propose()` / `execute()` 写 SignalBridge，`auto_result` 为 pending 占位
- 保留 paper/native 现有路径

- [ ] **Step 5: Run related tests**

Run: `pytest tests/test_signal_bridge.py tests/test_contracts_execution.py -v`

---

### Task 4: AlphaGate

**Files:**
- Create: `src/sigforge/layer7_evolution/alpha/gate.py`
- Create: `src/sigforge/layer7_evolution/alpha/__init__.py`
- Modify: `src/sigforge/application/analyze_service.py` 或 trade 入口
- Test: `tests/test_alpha_hub.py`

- [ ] **Step 1: Write failing test**

```python
def test_alpha_gate_blocks_low_edge():
    from sigforge.layer7_evolution.alpha.gate import AlphaGate
    from sigforge.core.config.settings import AlphaSettings

    gate = AlphaGate(AlphaSettings(min_edge_bps=8))
    r = gate.allow(expected_edge_bps=3.0, regime="ranging", symbol="BTC/USDT")
    assert r.allowed is False
    assert "min_edge" in r.reason
```

- [ ] **Step 2–4: Implement `AlphaGate`** — 接入 trade/watch 路径，blocked 时写 ledger kind=`signal_alpha`, status=rejected。

- [ ] **Step 5: Run tests**

---

### Task 5: AlphaMetrics + alpha-report CLI

**Files:**
- Create: `src/sigforge/layer7_evolution/alpha/metrics.py`
- Create: `src/sigforge/layer7_evolution/alpha/report.py`
- Modify: `src/sigforge/cli/admin.py`
- Test: `tests/test_alpha_hub.py`

- [ ] **Step 1: Write failing test** — 给定 ledger 样例行，report 输出含 `research_alpha`, `live_alpha`, `execution_gap`。

- [ ] **Step 2–4: Implement `admin alpha-report [--json]`**

- [ ] **Step 5: Run tests + manual**

Run: `sig-forge admin alpha-report --json`

---

### Task 6: Freqtrade Strategy + 配置模板

**Files:**
- Create: `freqtrade/user_data/strategies/SigForgeSignalStrategy.py`
- Create: `freqtrade/user_data/config/sigforge_testnet.json`
- Create: `freqtrade/user_data/config/sigforge_live.json`
- Create: `docs/freqtrade/setup.md`
- Test: `tests/test_freqtrade_strategy.py`（mock bridge DB）

- [ ] **Step 1: Strategy 读取 SignalBridge pending 行**

- [ ] **Step 2: 映射 enter/exit，写 fill_events 表**

- [ ] **Step 3: Document 安装**

```powershell
pip install freqtrade
# 或 pip install -e ".[freqtrade]" 若 pyproject 增加 extra
```

- [ ] **Step 4: `admin freqtrade-backtest` CLI 包装**

---

### Task 7: FillIngestService + live_alpha

**Files:**
- Create: `src/sigforge/layer5_execution/bridge/fill_ingest.py`
- Modify: `src/sigforge/layer7_evolution/service.py`
- Test: `tests/test_signal_bridge.py`

- [ ] **Step 1–4: Implement ingest** — 读 fill_events → 发布 `EventType.OUTCOME` → ledger `live_alpha`

- [ ] **Step 5: Wire `serve` 或 scheduler 定期 ingest**

---

### Task 8: NativeFallbackController

**Files:**
- Create: `src/sigforge/layer5_execution/fallback/controller.py`
- Modify: `src/sigforge/application/freqtrade_worker.py`
- Test: `tests/test_native_fallback.py`

- [ ] **Step 1: Write failing test** — heartbeat 超时 → `should_fallback() True`；open_long intent → `allow_native_open() False`

- [ ] **Step 2–4: Implement** — 满足 spec §4.3 时走 NativeEngine close-only；写 ALERT + 飞书

- [ ] **Step 5: Integration test with mock heartbeat**

---

### Task 9: Protector 只读监控 FT 账户

**Files:**
- Modify: `src/sigforge/layer5_execution/protector.py`
- Test: `tests/test_protector.py`（若有）

- [ ] **Step 1–4: 当 execution.backend=freqtrade，Protector 仍通过 CCXT 读持仓/挂单**

- [ ] **Step 5: 孤儿 SL 检测 → bridge force_reduce**

---

### Task 10: 文档与 README 更新

**Files:**
- Modify: `README.md`
- Modify: `config/README.md`
- Modify: `config/integrations.yaml`（freqtrade 条目）

- [ ] 更新定位：Crypto Alpha OS
- [ ] Live 流程：alpha-report → testnet FT → live FT
- [ ] Emergency fallback 说明

---

## 依赖顺序

```
Task 1 → Task 2 → Task 3 → Task 4
              ↓
         Task 5 (alpha-report)
              ↓
Task 6 (FT Strategy) → Task 7 (FillIngest)
              ↓
         Task 8 (Fallback) → Task 9 (Protector) → Task 10
```

## 验收门禁（D-4 之前必须通过）

- [ ] `sig-forge pnl-backtest BTC/USDT` research_alpha 相对 buy-hold 为正或用户签署风险接受
- [ ] `sig-forge admin freqtrade-backtest` 可跑通
- [ ] testnet 7d soak：fill 回写率 > 95%

## Self-Review（plan ↔ spec）

| Spec 章节 | Task |
|-----------|------|
| §5 Alpha Hub | 1, 4, 5 |
| §6 SignalBridge | 2, 3, 7 |
| §4 选项 2 FT live | 3, 6, 7 |
| §4.3 Fallback | 8 |
| §4.4 Protector | 9 |
| §8 配置 | 1, 10 |

无 TBD 占位。

---

**Plan complete.** 执行选项：

1. **Subagent-Driven（推荐）** — 每 Task 独立 subagent + 任务间 review  
2. **Inline Execution** — 本会话按 Task 1→10 连续实现  

请告知从 **Task 1** 开始 inline 实现，或指定优先 Task。
