# Native Recovery Wiring Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 将既有 `PositionSync` / `FillRecovery` 接入 Native Testnet/Live Composition Root，并以 Fail-Closed + Explicit CLI 补齐 Restart Mandatory，解锁 OV-03C / 14d Soak Day0。

**Architecture:** Pipeline 仅作 DI 装配（Composition Root）；Recovery 逻辑留在独立模块；RiskGuard 仍只读 `opens_blocked`；`sig-forge admin native-recovery` 显式编排 recover→sync→report；禁止 startup auto recovery。

**Tech Stack:** Python 3.11+ · `ExecutionPipeline` · `PositionSync` / `FillRecovery` · `ExchangeClient` · pytest · CLI `admin.py`

**Spec:** `docs/superpowers/specs/2026-07-22-native-recovery-wiring-design.md`（§16 Frozen · User Approved）

## Global Constraints

- Pipeline = Composition Root only；**禁止** Pipeline 内 reconcile / auto sync / auto recover / scheduler。
- Explicit Recovery only；**禁止** `startup_recovery` / `build_*_app` 副作用。
- **禁止**修改 OMS contract、`record_fill` 签名、`execute_intent` 主链、Promotion Gate。
- **禁止**新 Service / Runner / Dashboard / Ledger / PositionProvider。
- RiskGuard **规则矩阵不变**；仅注入已有 `recovery_v0` + `position_sync`。
- `recovery_v0` 默认 OFF；Soak 配置 ON。
- PositionSync **不**持有/依赖 Exchange；`venue_size` 由 CLI 经 `ExchangeClient` 注入。
- G01-B / PEW / `test_live_mvp_flags_default_off` 必须保持绿。

---

## A. 文件级修改计划

| 文件 | 目的 | 修改点 | **不修改** |
|------|------|--------|------------|
| `src/sigforge/layer5_execution/recovery/position_sync.py` | Fail-Closed + RecoveryState | `mode` 参数；initial blocked；`RecoveryState` 枚举与属性；sync 转移 | RiskGuard 规则；OMS；venue SDK |
| `src/sigforge/layer5_execution/recovery/__init__.py` | 导出 `RecoveryState` | `__all__` | — |
| `src/sigforge/layer5_execution/recovery/fill_recovery.py` | 确认边界即可 | **原则上不改**；仅当测试发现缺口再做最小 bugfix | `record_fill`；自动下单 |
| `src/sigforge/layer5_execution/pipeline.py` | DI 装配 | 增 `recovery_v0`；**重排构造**：OMS→Sync/Recovery→RiskGuard；挂 `position_sync`/`fill_recovery` | `execute_*`；submit 路径；auto recover |
| `src/sigforge/application/factory.py` | 传 flag | `_build_execution_pipeline(... recovery_v0=settings.execution.recovery_v0)` | 工厂内调用 sync/recover |
| `src/sigforge/layer5_execution/exchange/base.py` | Protocol 最小扩展 | `fetch_position_size(symbol) -> Decimal` | 新 PositionProvider |
| `src/sigforge/layer5_execution/exchange/binance.py` | 实现仓位查询 | `fetch_position_size` via 既有 ccxt 封装 | 直连 CLI→ccxt |
| `src/sigforge/layer5_execution/exchange/fake.py` | 测试用仓位 | `fetch_position_size` + 可设仓位表 | — |
| `src/sigforge/layer5_execution/risk/guard.py` | — | **不改**（已支持注入） | 规则矩阵 |
| `src/sigforge/cli/admin.py` | 注册命令 | `native-recovery` parser + dispatch | trade / execute |
| `src/sigforge/cli/admin_native_recovery.py`（新建） | Thin Wrapper | recover→sync→report→exit code | scheduler；下单 |
| `tests/test_native_recovery_wiring.py`（新建） | 验收 A–H | DI / Fail-Closed / CLI | — |
| `tests/test_position_sync_blocks_open.py` | 回归适配 | initial blocked + RecoveryState 断言更新 | 放宽安全语义 |
| `docs/ops/native-shadow-testnet-live-runbook.md` | Day0/Restart | native-recovery + `--all-symbols` | 改 Promotion Gate 公式 |
| `docs/ops/ov03c-native-soak-readiness.md` | Readiness | PositionSync/Recovery → READY（实现后） | — |
| `scripts/native_soak_trade.py` | 文档提示 | Day0 先 recovery | 内嵌 auto recover |

---

## B. 构造链修改方案（仅 DI，非执行流）

### 当前（错误顺序导致无法注入 Sync）

```
RiskEngine → RiskGuard → PositionSizer → OMS → …
```

### 目标（Composition Root DI）

```
RiskEngine
  → OMS
  → PositionSync(oms, recovery_v0, mode)
  → FillRecovery(oms, exchange, recovery_v0)
  → RiskGuard(..., recovery_v0, position_sync=position_sync)
  → PositionSizer
  → ApprovalManager
  → Protector
```

**说明：** 仅改变 `__init__` 成员创建顺序与注入；**不**改变 `execute_intent` / Approval / submit / `record_fill` 运行时顺序。

**`recovery_v0=False`：** `position_sync=None`、`fill_recovery=None`；RiskGuard `recovery_v0=False`（与今日一致）。

---

## C. PositionSync + RecoveryState

### RecoveryState（运营观测，不替代 `opens_blocked`）

```python
class RecoveryState(StrEnum):
    INIT_REQUIRED = "init_required"  # testnet/live + recovery_v0 初始
    SYNCED = "synced"                # sync matched
    MISMATCH = "mismatch"            # sync mismatch
    FAILED = "failed"                # sync 异常或 CLI 标记 recover 失败
```

| 事件 | `opens_blocked` | `recovery_state` |
|------|-----------------|------------------|
| `__init__` recovery off | False | （可不设 / 忽略） |
| `__init__` recovery on + testnet/live | **True** | `INIT_REQUIRED` |
| `__init__` recovery on + paper/dry_run | False | 非 INIT_REQUIRED（建议不强制 blocked） |
| `sync` matched | False | `SYNCED` |
| `sync` mismatch | True | `MISMATCH` |
| `sync` 抛错后（CLI catch） | True | `FAILED` |
| CLI `mark_failed(reason)`（recover 失败） | True（保持） | `FAILED` |

**RiskGuard：** 只读 `opens_blocked`；**不**读取 `RecoveryState`。

---

## D. Fail-Closed 实现契约

### Initial

```text
if recovery_v0 and mode in {"testnet", "live"}:
    opens_blocked = True
    recovery_state = INIT_REQUIRED
else:
    opens_blocked = False
```

### 解除 blocked（允许 OPEN）的唯一运营路径

```text
CLI native-recovery:
  1) FillRecovery.recover_open_orders() 成功（无异常；count>=0 合法）
  2) Active Exposure（或 --all-symbols）逐 symbol:
       venue_size = exchange.fetch_position_size(symbol)
       PositionSync.sync(symbol, venue_size=..., mode=...)
  3) 全部 matched（或 empty-exposure pass）→ opens_blocked=False
```

若步骤 1 失败 → `mark_failed` + exit 1，**不得** clear block。  
若步骤 2 mismatch → exit 2，`opens_blocked=True`。  
若步骤 2 异常 → `FAILED` + exit 1，保持 blocked。

### Empty Active Exposure

Active set 为空且 recover 成功：执行 empty-exposure pass → `opens_blocked=False`，`recovery_state=SYNCED`（OMS 无敞口）。**不**证明 venue 无孤儿仓；Day0/Promotion 仍要求 `--all-symbols`。

---

## E. Recovery CLI

**命令：** `sig-forge admin native-recovery`

**模块：** `src/sigforge/cli/admin_native_recovery.py`

**流程：**

1. `build_testnet_app` / `build_live_app`（按 `--mode` 或默认 testnet；`--config-dir` / `--data-dir`）
2. 断言 `backend=="native"` 且 `signal_bridge is None`（否则 ERROR）
3. 断言 `recovery_v0` 与 `pipeline.position_sync` / `fill_recovery` 存在（否则 ERROR）
4. `recover_count = fill_recovery.recover_open_orders()`（除非 `--skip-recover`）
5. 构建 symbol set：默认 Active Exposure；`--all-symbols` → `settings.symbols`
6. 逐 symbol sync
7. 写 `data/ops/recovery-report-{ts}.json`
8. Exit：`0` PASS / `1` ERROR / `2` BLOCKED（`opens_blocked`）

**禁止：** `TradeService`、`execute_intent`、`submit_order`、daemon、scheduler。

---

## F. ExchangeClient 扩展

**增加：**

```python
def fetch_position_size(self, symbol: str) -> Decimal:
    """Signed net position size for symbol (long+, short-, flat=0)."""
    ...
```

| 实现 | 行为 |
|------|------|
| `BinanceExchange` | 经 `_exchange`（已有 ccxt 封装）查持仓；无仓 → `0` |
| `FakeExchange` | 读内部 `_positions: dict[str, Decimal]`，默认 0 |

**PositionSync：** 仍只收 `venue_size: Decimal`；**不** import Exchange。

**不**新增 `PositionProvider`。

---

## G. 测试计划（必须覆盖）

| # | 用例 | 期望 |
|---|------|------|
| 1 | `recovery_v0=True` DI | `pipeline.position_sync` / `fill_recovery` 非 None；同引用注入 RiskGuard |
| 2 | testnet/live 未 sync | OPEN → RiskGuard 拒绝（POSITION_SYNC） |
| 3 | sync matched | OPEN 允许 |
| 4 | mismatch | OPEN 禁止 |
| 5 | FillRecovery 无 venue fill | 不写 `record_fill`（wrote=0） |
| 6 | `recovery_v0=False` | 无 DI 对象或 no-op；行为同 baseline |
| 7 | paper/dry_run + recovery_v0 | **不** initial blocked |
| 8 | CLI report + exit code | PASS=0 / BLOCKED=2 / ERROR=1 |

回归：`test_position_sync_blocks_open.py`、`test_fill_recovery.py`、`test_wp_g01b_golden_chain.py`、`test_live_mvp_flags_default_off.py`。

---

## H. 风险检查清单（Plan 完成自检）

| 风险 | Plan 是否引入？ | 缓解 |
|------|-----------------|------|
| 新抽象层 PositionProvider | **否** | 仅扩 ExchangeClient |
| Pipeline 膨胀 / 业务 Owner | **否** | 只 DI；无 auto recover |
| Recovery 自动化副作用 | **否** | Explicit CLI only |
| OMS 旁路写入 | **否** | 仅 `record_fill` |
| 风控逻辑扩散进 CLI/Pipeline | **否** | RiskGuard 只读 `opens_blocked` |
| Flag explosion | **否** | 单一 `recovery_v0` |

---

## File Map（实施）

| 角色 | 路径 |
|------|------|
| Sync 状态机 | `src/sigforge/layer5_execution/recovery/position_sync.py` |
| Fill recover | `src/sigforge/layer5_execution/recovery/fill_recovery.py`（尽量不动） |
| DI | `src/sigforge/layer5_execution/pipeline.py` |
| Flag 传递 | `src/sigforge/application/factory.py` |
| Protocol | `src/sigforge/layer5_execution/exchange/base.py` |
| Adapters | `binance.py`、`fake.py` |
| CLI | `admin.py`、`admin_native_recovery.py` |
| Tests | `tests/test_native_recovery_wiring.py` |
| Docs | runbook、ov03c readiness |

---

### Task 1: PositionSync Fail-Closed + RecoveryState

**Files:**
- Modify: `src/sigforge/layer5_execution/recovery/position_sync.py`
- Modify: `src/sigforge/layer5_execution/recovery/__init__.py`
- Test: `tests/test_native_recovery_wiring.py`（先写本 Task 相关用例）
- Adapt: `tests/test_position_sync_blocks_open.py`（若构造签名变化）

**Interfaces:**
- Produces: `RecoveryState` enum
- Produces: `PositionSync(oms, *, recovery_v0: bool = False, mode: str | TradingMode = "paper")`
- Produces: properties `opens_blocked`, `recovery_state`, `last_alert`
- Produces: `mark_failed(reason: str) -> None`（设 `FAILED`，保持/设 `opens_blocked=True`）
- Consumes: 既有 `sync(symbol, *, venue_size, mode)`

- [ ] **Step 1: Write failing tests**

```python
# tests/test_native_recovery_wiring.py
from decimal import Decimal
from sigforge.contracts.trading_context import TradingMode
from sigforge.layer5_execution.recovery.position_sync import PositionSync, RecoveryState
from sigforge.layer5_execution.oms import OrderManagementSystem
from sigforge.layer5_execution.exchange.fake import FakeExchange
from sigforge.layer5_execution.risk.engine import RiskEngine
from sigforge.layer5_execution.risk.limits import RiskLimits
from sigforge.persistence.repository import Repository


def _oms(tmp_path):
    repo = Repository(tmp_path / "r.db")
    ex = FakeExchange(prices={"BTC/USDT": Decimal("100")})
    return OrderManagementSystem(
        ex, RiskEngine(RiskLimits(
            max_position_pct=0.08, max_risk_per_trade_pct=0.015,
            max_daily_loss_pct=0.03, max_open_positions=3,
            approval_timeout_sec=90, price_drift_pct=0.005,
            max_leverage=3, liquidation_buffer_pct=0.2,
        )),
        repository=repo,
    )


def test_testnet_recovery_starts_blocked(tmp_path):
    sync = PositionSync(_oms(tmp_path), recovery_v0=True, mode=TradingMode.TESTNET)
    assert sync.opens_blocked is True
    assert sync.recovery_state == RecoveryState.INIT_REQUIRED


def test_dry_run_recovery_does_not_start_blocked(tmp_path):
    sync = PositionSync(_oms(tmp_path), recovery_v0=True, mode=TradingMode.DRY_RUN)
    assert sync.opens_blocked is False


def test_sync_matched_clears_block(tmp_path):
    sync = PositionSync(_oms(tmp_path), recovery_v0=True, mode="testnet")
    result = sync.sync("BTC/USDT", venue_size=Decimal("0"), mode=TradingMode.TESTNET)
    assert result.matched is True
    assert sync.opens_blocked is False
    assert sync.recovery_state == RecoveryState.SYNCED


def test_sync_mismatch_blocks(tmp_path):
    sync = PositionSync(_oms(tmp_path), recovery_v0=True, mode="testnet")
    result = sync.sync("BTC/USDT", venue_size=Decimal("1"), mode=TradingMode.TESTNET)
    assert result.matched is False
    assert sync.opens_blocked is True
    assert sync.recovery_state == RecoveryState.MISMATCH
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_native_recovery_wiring.py::test_testnet_recovery_starts_blocked tests/test_native_recovery_wiring.py::test_dry_run_recovery_does_not_start_blocked -v`

Expected: FAIL（无 `RecoveryState` / `mode` 参数 / 初始 blocked）

- [ ] **Step 3: Minimal implementation in position_sync.py**

```python
from enum import StrEnum
from sigforge.contracts.trading_context import TradingMode

class RecoveryState(StrEnum):
    INIT_REQUIRED = "init_required"
    SYNCED = "synced"
    MISMATCH = "mismatch"
    FAILED = "failed"

_BLOCK_MODES = frozenset({TradingMode.TESTNET, TradingMode.LIVE})

class PositionSync:
    def __init__(self, oms, *, recovery_v0: bool = False, mode: str | TradingMode = "paper") -> None:
        self.oms = oms
        self.recovery_v0 = bool(recovery_v0)
        mode_enum = mode if isinstance(mode, TradingMode) else TradingMode(str(mode))
        self._mode = mode_enum
        self._last_alert: str | None = None
        if self.recovery_v0 and mode_enum in _BLOCK_MODES:
            self._opens_blocked = True
            self._recovery_state = RecoveryState.INIT_REQUIRED
        else:
            self._opens_blocked = False
            self._recovery_state = RecoveryState.SYNCED  # inactive / non-mandatory modes

    @property
    def recovery_state(self) -> RecoveryState:
        return self._recovery_state

    def mark_failed(self, reason: str) -> None:
        self._last_alert = reason
        self._recovery_state = RecoveryState.FAILED
        if self.recovery_v0 and self._mode in _BLOCK_MODES:
            self._opens_blocked = True

    def sync(self, symbol: str, *, venue_size: Decimal, mode: TradingMode) -> PositionSyncResult:
        # existing recovery_v0=False early return unchanged
        # on matched: clear_open_block(); self._recovery_state = SYNCED
        # on mismatch: self._opens_blocked = True; self._recovery_state = MISMATCH
        ...
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/test_native_recovery_wiring.py -k "starts_blocked or dry_run or matched_clears or mismatch_blocks" -v`

Expected: PASS

- [ ] **Step 5: Fix `test_position_sync_blocks_open.py` constructors**

Pass `mode=TradingMode.TESTNET` where `recovery_v0=True`；更新「flag off」用例仍不 blocked。

- [ ] **Step 6: Commit**

```bash
git add src/sigforge/layer5_execution/recovery/position_sync.py src/sigforge/layer5_execution/recovery/__init__.py tests/test_native_recovery_wiring.py tests/test_position_sync_blocks_open.py
git commit -m "feat: PositionSync fail-closed initial block and RecoveryState"
```

---

### Task 2: ExchangeClient.fetch_position_size

**Files:**
- Modify: `src/sigforge/layer5_execution/exchange/base.py`
- Modify: `src/sigforge/layer5_execution/exchange/fake.py`
- Modify: `src/sigforge/layer5_execution/exchange/binance.py`
- Test: `tests/test_native_recovery_wiring.py`

**Interfaces:**
- Produces: `ExchangeClient.fetch_position_size(symbol: str) -> Decimal`（signed；flat=0）
- Consumes: Binance/Fake 既有客户端

- [ ] **Step 1: Write failing test (Fake)**

```python
def test_fake_fetch_position_size_default_zero():
    ex = FakeExchange(prices={"BTC/USDT": Decimal("100")})
    assert ex.fetch_position_size("BTC/USDT") == Decimal("0")

def test_fake_fetch_position_size_settable():
    ex = FakeExchange(prices={"BTC/USDT": Decimal("100")})
    ex.set_position_size("BTC/USDT", Decimal("0.001"))  # helper for tests
    assert ex.fetch_position_size("BTC/USDT") == Decimal("0.001")
```

- [ ] **Step 2: Run test — expect FAIL**

Run: `pytest tests/test_native_recovery_wiring.py::test_fake_fetch_position_size_default_zero -v`

- [ ] **Step 3: Implement Protocol + Fake + Binance**

`base.py` 增加方法签名。  
`fake.py`：`self._position_sizes: dict[str, Decimal] = {}` + getter/setter。  
`binance.py`：用既有 `self._exchange` 查询 USDT-M 持仓 contracts（signed）；无仓返回 `0`。**禁止**在 PositionSync 内调用 ccxt。

- [ ] **Step 4: Run tests — PASS**

- [ ] **Step 5: Commit**

```bash
git add src/sigforge/layer5_execution/exchange/base.py src/sigforge/layer5_execution/exchange/fake.py src/sigforge/layer5_execution/exchange/binance.py tests/test_native_recovery_wiring.py
git commit -m "feat: add ExchangeClient.fetch_position_size for recovery sync"
```

---

### Task 3: Pipeline DI + factory recovery_v0

**Files:**
- Modify: `src/sigforge/layer5_execution/pipeline.py`（`__init__` 构造区 ~156–200）
- Modify: `src/sigforge/application/factory.py`（`_build_execution_pipeline`）
- Test: `tests/test_native_recovery_wiring.py`

**Interfaces:**
- Consumes: `PositionSync`, `FillRecovery`, `settings.execution.recovery_v0`
- Produces: `pipeline.recovery_v0`, `pipeline.position_sync`, `pipeline.fill_recovery`
- Produces: `RiskGuard(..., recovery_v0=..., position_sync=...)`

- [ ] **Step 1: Write failing DI tests**

```python
from pathlib import Path
from sigforge.core.config.settings import load_sigforge_settings
from sigforge.application.factory import build_testnet_app

def test_build_testnet_app_injects_recovery_when_flag_on(tmp_path):
    settings = load_sigforge_settings(Path("config/soak_testnet"))
    # ensure recovery_v0 True in soak config; if not, model_copy update
    settings = settings.model_copy(deep=True)
    settings.execution = settings.execution.model_copy(update={"recovery_v0": True})
    app = build_testnet_app(config_dir=Path("config/soak_testnet"), data_dir=tmp_path, settings=settings)
    pipe = app.pipeline
    assert pipe.position_sync is not None
    assert pipe.fill_recovery is not None
    assert pipe.risk_guard.position_sync is pipe.position_sync
    assert pipe.position_sync.opens_blocked is True  # testnet mode

def test_build_testnet_app_no_recovery_when_flag_off(tmp_path):
    settings = load_sigforge_settings(Path("config"))
    settings = settings.model_copy(deep=True)
    settings.execution = settings.execution.model_copy(update={
        "recovery_v0": False,
        "backend": "native",  # factory forces native anyway on testnet
    })
    app = build_testnet_app(config_dir=Path("config"), data_dir=tmp_path, settings=settings)
    assert app.pipeline.position_sync is None
    assert app.pipeline.fill_recovery is None
```

- [ ] **Step 2: Run — expect FAIL（未注入）**

- [ ] **Step 3: Implement DI reorder in pipeline.py**

伪代码顺序（完整实现时粘贴进 `__init__`）：

```python
self.recovery_v0 = bool(recovery_v0)
# ... risk_engine as today ...
self.oms = OrderManagementSystem(...)
if self.recovery_v0:
    self.position_sync = PositionSync(self.oms, recovery_v0=True, mode=self.mode)
    self.fill_recovery = FillRecovery(self.oms, exchange, recovery_v0=True)
else:
    self.position_sync = None
    self.fill_recovery = None
self.risk_guard = RiskGuard(
    self.risk_engine,
    kill_switch_v0=self.kill_switch_v0,
    execution_quote_v0=self.execution_quote_v0,
    recovery_v0=self.recovery_v0,
    position_sync=self.position_sync,
    capital_thin_limits_v0=self.capital_thin_limits_v0,
    capital_thin_limits=self.capital_thin_limits,
    repository=repository,
)
# then position_sizer, approval_manager, protector — unchanged behavior
```

**禁止：** 在 `__init__` 末尾调用 `sync` / `recover_open_orders`。

factory:

```python
recovery_v0=settings.execution.recovery_v0,
```

- [ ] **Step 4: Run DI tests — PASS**

- [ ] **Step 5: RiskGuard OPEN blocked without sync**

```python
def test_open_blocked_before_sync_via_guard(tmp_path):
    # build pipeline/app recovery_v0=True testnet
    # RiskGuard.pre(OPEN_LONG) → passed False, POSITION_SYNC in reasons
```

- [ ] **Step 6: Commit**

```bash
git add src/sigforge/layer5_execution/pipeline.py src/sigforge/application/factory.py tests/test_native_recovery_wiring.py
git commit -m "feat: inject PositionSync and FillRecovery via Pipeline DI"
```

---

### Task 4: CLI `admin native-recovery`

**Files:**
- Create: `src/sigforge/cli/admin_native_recovery.py`
- Modify: `src/sigforge/cli/admin.py`（register + dispatch）
- Test: `tests/test_native_recovery_wiring.py`

**Interfaces:**
- Produces: `cmd_native_recovery(args) -> int` with exit `0|1|2`
- Produces: report dict written under `data_dir/ops/recovery-report-*.json`
- Consumes: `build_testnet_app` / `build_live_app`, `fill_recovery`, `position_sync`, `exchange.fetch_position_size`

- [ ] **Step 1: Write failing CLI unit tests（Fake app 或 tmp data_dir）**

```python
def test_native_recovery_exit_blocked_when_mismatch(tmp_path, monkeypatch):
    # Arrange FakeExchange position != OMS; recovery_v0 on
    # Act cmd_native_recovery(...)
    # Assert exit_code == 2; report["opens_blocked"] is True

def test_native_recovery_exit_pass_when_flat(tmp_path):
    # OMS flat + venue 0 → exit 0

def test_native_recovery_does_not_call_execute_intent(tmp_path, monkeypatch):
    # spy execute_intent / TradeService — never called
```

- [ ] **Step 2: Run — FAIL（命令不存在）**

- [ ] **Step 3: Implement Thin Wrapper**

`admin_native_recovery.py` 核心逻辑：

```python
def run_native_recovery(*, config_dir, data_dir, mode="testnet",
                        all_symbols=False, skip_recover=False, skip_sync=False) -> tuple[int, dict]:
    app = build_testnet_app(...) if mode == "testnet" else build_live_app(...)
    pipe = app.pipeline
    if pipe is None or app.settings.execution.backend != "native" or pipe.signal_bridge is not None:
        return 1, {"verdict": "ERROR", "reason": "not_native_path"}
    if not pipe.recovery_v0 or pipe.position_sync is None or pipe.fill_recovery is None:
        return 1, {"verdict": "ERROR", "reason": "recovery_not_wired"}
    recover_count = 0
    if not skip_recover:
        try:
            recover_count = pipe.fill_recovery.recover_open_orders()
        except Exception as exc:
            pipe.position_sync.mark_failed(f"fill_recovery_failed: {exc}")
            return 1, {"verdict": "ERROR", "recover_error": str(exc), "opens_blocked": True}
    # Active Exposure set from repo open positions + recoverable orders
    # or settings.symbols if all_symbols
    symbol_rows = []
    if not skip_sync:
        for symbol in symbols:
            venue = pipe.oms.exchange.fetch_position_size(symbol)
            result = pipe.position_sync.sync(symbol, venue_size=venue, mode=TradingMode(app.mode))
            symbol_rows.append({...})
            if not result.matched:
                break
    report = {..., "opens_blocked": pipe.position_sync.opens_blocked, "verdict": ...}
    # write JSON under data_dir/ops/
    if report get error: return 1
    if pipe.position_sync.opens_blocked: return 2, report
    return 0, report
```

Active Exposure helper（同文件私有函数）：

```python
def _active_exposure_symbols(repo) -> list[str]:
    symbols = {p.symbol for p in repo.list_open_positions() if p.size != 0}
    for row in repo.list_orders(statuses={OrderStatus.SUBMITTED, OrderStatus.PARTIAL_FILLED}):
        symbols.add(row["symbol"])
    return sorted(symbols)
```

- [ ] **Step 4: Register in `admin.py`**

```python
native_recovery = _add("native-recovery", help=f"{prefix}Explicit Native fill recover + position sync")
native_recovery.add_argument("--config-dir", default="config")
native_recovery.add_argument("--data-dir", default="data")
native_recovery.add_argument("--mode", choices=["testnet", "live"], default="testnet")
native_recovery.add_argument("--all-symbols", action="store_true")
native_recovery.add_argument("--skip-recover", action="store_true")
native_recovery.add_argument("--skip-sync", action="store_true")
native_recovery.add_argument("--json", action="store_true")
# dispatch: return cmd_native_recovery(args)
```

- [ ] **Step 5: FillRecovery no false fill test**

```python
def test_fill_recovery_no_venue_fill_writes_nothing(tmp_path):
    # OMS SUBMITTED order; Fake fills_stream empty → recover_order returns 0
```

（若已有 `test_fill_recovery.py` 覆盖，本步引用回归即可。）

- [ ] **Step 6: Run full new suite — PASS**

Run: `pytest tests/test_native_recovery_wiring.py tests/test_fill_recovery.py tests/test_position_sync_blocks_open.py -q`

- [ ] **Step 7: Commit**

```bash
git add src/sigforge/cli/admin_native_recovery.py src/sigforge/cli/admin.py tests/test_native_recovery_wiring.py
git commit -m "feat: add admin native-recovery explicit CLI thin wrapper"
```

---

### Task 5: Docs + Soak Day0 对齐 + 风险回归

**Files:**
- Modify: `docs/ops/native-shadow-testnet-live-runbook.md`
- Modify: `docs/ops/ov03c-native-soak-readiness.md`
- Modify: `scripts/native_soak_trade.py`（文档字符串 / 打印提醒）
- Modify: `docs/superpowers/specs/2026-07-22-native-recovery-wiring-design.md` Status → Accepted（实现完成后）

- [ ] **Step 1: Runbook 增加 Restart / Day0**

```markdown
### Restart / Day0 Recovery（Mandatory）

1. sig-forge admin native-recovery --config-dir config/soak_testnet --data-dir data/soak_testnet --all-symbols
2. 确认 exit 0 且 opens_blocked=false
3. 再开始 trade / soak
```

- [ ] **Step 2: 全量回归**

Run:

```bash
pytest tests/test_native_recovery_wiring.py \
       tests/test_position_sync_blocks_open.py \
       tests/test_fill_recovery.py \
       tests/test_oms_lifecycle_wiring.py \
       tests/test_live_mvp_flags_default_off.py \
       tests/integration/test_wp_g01b_golden_chain.py -q
```

Expected: all PASS

- [ ] **Step 3: Risk checklist（人工勾选）**

- [ ] 无 PositionProvider
- [ ] Pipeline `__init__` 无 sync/recover 调用
- [ ] 无 `execute_intent` 改动
- [ ] 无 `record_fill` 签名改动
- [ ] RiskGuard 无新规则分支（仅 DI）
- [ ] CLI 无 trade

- [ ] **Step 4: Commit**

```bash
git add docs/ops/native-shadow-testnet-live-runbook.md docs/ops/ov03c-native-soak-readiness.md scripts/native_soak_trade.py docs/superpowers/specs/2026-07-22-native-recovery-wiring-design.md
git commit -m "docs(ops): Day0 native-recovery mandatory before soak trade"
```

---

## Spec Coverage（自检）

| Spec 要求 | Task |
|-----------|------|
| Pipeline DI / 构造顺序 | Task 3 |
| Explicit Recovery | Task 4（无 Task 3 自动触发） |
| Fail-Closed initial blocked | Task 1 |
| RecoveryState | Task 1 |
| `recovery_v0` 总开关 | Task 3 |
| FillRecovery 边界 | Task 4 + 既有 fill_recovery tests |
| CLI + exit codes | Task 4 |
| Active Exposure + `--all-symbols` | Task 4 |
| ExchangeClient 扩展、无 PositionProvider | Task 2 |
| paper/dry_run 不 blocked | Task 1 |
| Day0 Runbook | Task 5 |
| 测试 A–H | Tasks 1–4 |

## Placeholder Scan

无 TBD/TODO 实施步骤；协议缺口由 Task 2 明确实现。

## Type Consistency

- `RecoveryState` / `opens_blocked` / `mark_failed` 在 Task 1 定义，Task 4 CLI 使用同名。
- `fetch_position_size(symbol) -> Decimal` 在 Task 2 定义，Task 4 调用。
- `pipeline.position_sync` / `fill_recovery` 在 Task 3 定义，Task 4 消费。

---

## Plan Review 门禁（编码前）

等待用户 **Plan Review Approve** 后，方可：

1. Subagent-Driven（推荐）或 Inline Execution  
2. 按 Task 1→5 顺序 TDD 实施  

**本文件本身不包含代码修改。**
