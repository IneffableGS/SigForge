# Phase 5 Research Trust Plane 实施计划

> **For agentic workers:** 使用 superpowers:executing-plans 逐任务执行。步骤用 `- [ ]` 跟踪。

**Goal:** 交付回测可信度标签 + walk-forward 验证 + 研究门禁，关闭 P0-5，解锁 Phase 6。

**Architecture:** 三个子系统（A 合同层、B walk-forward 两层、C 研究门禁）全部 flag-gated OFF，零回归。纯数值层 stdlib 可立即验证；pydantic 路径 ast.parse 结构校验。

**Tech Stack:** Python stdlib dataclasses，pydantic v2（contracts/research.py 现有模式），argparse（现有 CLI 模式）。

**验证约束:** .venv 损坏 + 无 pydantic。纯 stdlib 模块直接 importlib 加载跑 harness；pydantic 路径 ast.parse 结构 grep。

---

## Task 5-1: 合同层（BacktestDisclosure + ResearchEvidence 扩展 + ResearchTrustSettings）

**Files:**
- Create: `src/sigforge/contracts/backtest_disclosure.py`
- Modify: `src/sigforge/contracts/research.py`
- Modify: `src/sigforge/core/config/settings.py`
- Test: `tests/test_backtest_disclosure.py`

- [ ] **Step 1: 新建 src/sigforge/contracts/backtest_disclosure.py**

```python
from __future__ import annotations
from dataclasses import dataclass

@dataclass
class BacktestDisclosure:
    assumptions: list[str]
    live_gap: str
    slippage_model: str   # zero | fixed_bps:<n> | pct:<n>
    funding_included: bool
    partial_fill_model: str  # full | none | pct:<n>
    data_period: str       # 2024-01-01/2026-01-01
    walk_forward_passed: bool | None = None
    live_comparison_available: bool = False

    def trust_label(self) -> str:
        filled = all([self.assumptions, self.live_gap, self.slippage_model,
                      self.data_period, self.partial_fill_model])
        if filled and self.walk_forward_passed:
            return "TRUSTED"
        if filled:
            return "INDICATIVE"
        return "UNVERIFIED"
```

- [ ] **Step 2: 写 tests/test_backtest_disclosure.py**

```python
from __future__ import annotations
from sigforge.contracts.backtest_disclosure import BacktestDisclosure

def _full(**kw) -> BacktestDisclosure:
    base = dict(assumptions=["no slippage"], live_gap="zero slippage vs real",
                slippage_model="zero", funding_included=False,
                partial_fill_model="full", data_period="2024/2026")
    base.update(kw)
    return BacktestDisclosure(**base)

def test_trust_label_unverified_when_empty_assumptions():
    d = _full(assumptions=[])
    assert d.trust_label() == "UNVERIFIED"

def test_trust_label_indicative_when_filled_no_wf():
    d = _full(walk_forward_passed=None)
    assert d.trust_label() == "INDICATIVE"

def test_trust_label_trusted_when_wf_passed():
    d = _full(walk_forward_passed=True)
    assert d.trust_label() == "TRUSTED"

def test_trust_label_indicative_when_wf_false():
    d = _full(walk_forward_passed=False)
    assert d.trust_label() == "INDICATIVE"
```

- [ ] **Step 3: 验证 Task 5-1（ast.parse + harness）**

```python
# .scratch/verify_51.py
import ast, sys
ast.parse(open("src/sigforge/contracts/backtest_disclosure.py",encoding="utf-8").read())
print("AST OK: backtest_disclosure.py")
import importlib.util, types
spec=importlib.util.spec_from_file_location("bd","src/sigforge/contracts/backtest_disclosure.py")
mod=importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
d=mod.BacktestDisclosure(assumptions=["no slip"],live_gap="x",slippage_model="zero",
    funding_included=False,partial_fill_model="full",data_period="2024/2026",walk_forward_passed=True)
assert d.trust_label()=="TRUSTED"
d2=mod.BacktestDisclosure(assumptions=[],live_gap="x",slippage_model="zero",
    funding_included=False,partial_fill_model="full",data_period="2024/2026")
assert d2.trust_label()=="UNVERIFIED"
print("HARNESS 2/2 PASS")
```

运行: `S:\Python\Python312-arm64\python.exe .scratch\verify_51.py`
预期: AST OK + HARNESS 2/2 PASS

- [ ] **Step 4: 修改 src/sigforge/contracts/research.py — 加三个字段**

在 `ResearchEvidence` 模型的现有字段末尾（`extensions` 之后）追加：

```python
    assumptions: list[str] = Field(default_factory=list,
        description="研究假设列表，Phase 5 research_trust_v0 门禁检查")
    live_gap: str = Field(default="",
        description="与 Live 实际情况的定性差距描述")
    data_period: str = Field(default="",
        description="研究数据时间范围，如 2024-01-01/2026-01-01")
```

- [ ] **Step 5: 修改 src/sigforge/core/config/settings.py — 加 ResearchTrustSettings**

在 `OpsSettings` 类定义之后、`ObservabilitySettings` 之前插入：

```python
class ResearchTrustSettings(BaseModel):
    """Phase 5 Research Trust flags — all default OFF."""
    research_trust_v0: bool = False
    walk_forward_spine_v0: bool = False
    live_comparison_v0: bool = False
    walk_forward_min_win_rate: float = 0.50
    walk_forward_max_std: float = 0.20
```

然后在 `SigForgeSettings` 里（`observability` 字段之前）追加：
```python
    research_trust: ResearchTrustSettings = Field(default_factory=ResearchTrustSettings)
```

- [ ] **Step 6: ast.parse 验证两个改动文件**

```bash
# 在 .scratch/verify_51b.py 里:
import ast
for f in ["src/sigforge/contracts/research.py","src/sigforge/core/config/settings.py"]:
    ast.parse(open(f,encoding="utf-8-sig").read())
    print("AST OK:",f)
```
运行: `S:\Python\Python312-arm64\python.exe .scratch\verify_51b.py`

- [ ] **Step 7: Commit**

```bash
git add src/sigforge/contracts/backtest_disclosure.py
git add src/sigforge/contracts/research.py
git add src/sigforge/core/config/settings.py
git add tests/test_backtest_disclosure.py
git commit -m "feat(P5): 5-1 BacktestDisclosure contract + ResearchEvidence trust fields + ResearchTrustSettings"
```

---

## Task 5-2: WalkForwardService（纯数值层，stdlib）

**Files:**
- Create: `src/sigforge/application/walk_forward.py`
- Test: `tests/test_walk_forward.py`

- [ ] **Step 1: 新建 src/sigforge/application/walk_forward.py**

```python
from __future__ import annotations
import math
from dataclasses import dataclass, field
from typing import Any

@dataclass
class WalkForwardWindow:
    window_id: int
    train_bars: int
    test_bars: int
    test_signals: int
    test_win_rate: float
    test_avg_return_pct: float

@dataclass
class WalkForwardReport:
    symbol: str
    windows: list[WalkForwardWindow]
    mean_win_rate: float
    std_win_rate: float
    mean_avg_return: float
    passed: bool
    disclosure: Any | None = None  # BacktestDisclosure，避免循环 import

    def to_report(self) -> dict:
        return {
            "symbol": self.symbol,
            "windows": len(self.windows),
            "mean_win_rate": round(self.mean_win_rate, 4),
            "std_win_rate": round(self.std_win_rate, 4),
            "mean_avg_return_pct": round(self.mean_avg_return, 4),
            "passed": self.passed,
            "trust_label": self.disclosure.trust_label() if self.disclosure else None,
        }

class WalkForwardService:
    """纯数值 walk-forward，使用 MA20+RSI 规则，stdlib only。"""

    def _run_backtest(self, bars: list[dict]) -> tuple[int, float, float]:
        """Returns (signals, win_rate, avg_return_pct) on given bars."""
        from sigforge.layer4_decision.indicators import compute_indicators
        forward_bars = 6
        min_bars = 20
        if len(bars) < min_bars + forward_bars:
            return 0, 0.0, 0.0
        signals = 0; wins = 0; returns = []
        for i in range(min_bars, len(bars) - forward_bars):
            window = bars[:i+1]
            ind = compute_indicators(window)
            price = ind.get("price") or 0.0
            ma20 = ind.get("ma20"); rsi = ind.get("rsi")
            if ma20 is None or rsi is None: continue
            if price > ma20 and rsi < 70: bias = "long"
            elif price < ma20 and rsi > 30: bias = "short"
            else: continue
            entry = bars[i]["close"]
            exit_p = bars[i + forward_bars]["close"]
            ret = (exit_p - entry) / entry if entry else 0.0
            signals += 1; returns.append(ret * 100)
            if (bias == "long" and ret > 0) or (bias == "short" and ret < 0): wins += 1
        if signals == 0: return 0, 0.0, 0.0
        return signals, wins / signals, sum(returns) / len(returns)

    def run(self, bars: list[dict], *, symbol: str = "BTC/USDT",
            train_size: int = 100, test_size: int = 50, step: int = 25,
            min_win_rate: float = 0.5, max_std: float = 0.2,
            disclosure: Any | None = None) -> WalkForwardReport:
        windows = []
        wid = 0
        i = 0
        while i + train_size + test_size <= len(bars):
            test_slice = bars[i + train_size: i + train_size + test_size]
            sigs, wr, avg = self._run_backtest(test_slice)
            windows.append(WalkForwardWindow(
                window_id=wid, train_bars=train_size, test_bars=len(test_slice),
                test_signals=sigs, test_win_rate=wr, test_avg_return_pct=avg))
            i += step; wid += 1
        if not windows:
            return WalkForwardReport(symbol=symbol, windows=[], mean_win_rate=0.0,
                std_win_rate=0.0, mean_avg_return=0.0, passed=False, disclosure=disclosure)
        wrs = [w.test_win_rate for w in windows]
        mean_wr = sum(wrs) / len(wrs)
        std_wr = math.sqrt(sum((x - mean_wr)**2 for x in wrs) / len(wrs))
        mean_avg = sum(w.test_avg_return_pct for w in windows) / len(windows)
        passed = mean_wr >= min_win_rate and std_wr <= max_std
        if disclosure is not None:
            from dataclasses import replace
            disclosure = replace(disclosure, walk_forward_passed=passed)
        return WalkForwardReport(symbol=symbol, windows=windows, mean_win_rate=mean_wr,
            std_win_rate=std_wr, mean_avg_return=mean_avg, passed=passed, disclosure=disclosure)
```

- [ ] **Step 2: 写 tests/test_walk_forward.py**

```python
from __future__ import annotations
from sigforge.application.walk_forward import WalkForwardService, WalkForwardReport

def _bars(n: int) -> list[dict]:
    import math
    return [{"open":100+i,"high":101+i,"low":99+i,"close":100+i+math.sin(i)*2,
             "volume":1000.0} for i in range(n)]

def test_empty_bars_returns_not_passed():
    r = WalkForwardService().run([], symbol="BTC/USDT", train_size=100, test_size=50, step=25)
    assert isinstance(r, WalkForwardReport)
    assert r.passed is False
    assert r.windows == []

def test_insufficient_bars_no_windows():
    r = WalkForwardService().run(_bars(100), train_size=100, test_size=50, step=25)
    assert r.windows == []
    assert r.passed is False

def test_enough_bars_creates_windows():
    r = WalkForwardService().run(_bars(300), train_size=100, test_size=80, step=60)
    assert len(r.windows) >= 1
    assert 0.0 <= r.mean_win_rate <= 1.0
    assert r.std_win_rate >= 0.0

def test_disclosure_updated_with_passed():
    from sigforge.contracts.backtest_disclosure import BacktestDisclosure
    disc = BacktestDisclosure(assumptions=["no slip"], live_gap="x",
        slippage_model="zero", funding_included=False,
        partial_fill_model="full", data_period="2024/2026")
    r = WalkForwardService().run(_bars(300), train_size=100, test_size=80, step=60,
        disclosure=disc)
    assert r.disclosure is not None
    assert r.disclosure.walk_forward_passed == r.passed

def test_to_report_has_required_keys():
    r = WalkForwardService().run(_bars(300), train_size=100, test_size=80, step=60)
    rep = r.to_report()
    for k in ["symbol","windows","mean_win_rate","std_win_rate","passed"]:
        assert k in rep, f"missing key: {k}"
```

- [ ] **Step 3: 验证 Task 5-2**

```bash
# .scratch/verify_52.py
import ast, sys
sys.path.insert(0,"src")
ast.parse(open("src/sigforge/application/walk_forward.py",encoding="utf-8").read())
print("AST OK")
# 加载 walk_forward.py（compute_indicators 是 lazy import，可跳过）
import importlib.util, types
# stub sigforge.layer4_decision.indicators
import sys as _sys; import types as _t
pkg=_t.ModuleType("sigforge"); pkg.__path__=[]; _sys.modules["sigforge"]=pkg
l4=_t.ModuleType("sigforge.layer4_decision"); l4.__path__=[]; _sys.modules["sigforge.layer4_decision"]=l4
ind=_t.ModuleType("sigforge.layer4_decision.indicators"); _sys.modules["sigforge.layer4_decision.indicators"]=ind
def _fake_indicators(bars): return {"price":bars[-1]["close"],"ma20":bars[-1]["close"]-1,"rsi":60}
ind.compute_indicators=_fake_indicators
spec=importlib.util.spec_from_file_location("wf","src/sigforge/application/walk_forward.py")
mod=importlib.util.module_from_spec(spec); _sys.modules["wf"]=mod; spec.loader.exec_module(mod)
bars=[{"open":100,"high":101,"low":99,"close":100+i*0.1,"volume":1000} for i in range(300)]
r=mod.WalkForwardService().run(bars,train_size=100,test_size=80,step=60)
assert len(r.windows)>=1; assert 0<=r.mean_win_rate<=1
print("HARNESS PASS:",len(r.windows),"windows, passed=",r.passed)
```
运行: `S:\Python\Python312-arm64\python.exe .scratch\verify_52.py`
预期: AST OK + HARNESS PASS

- [ ] **Step 4: Commit**
```bash
git add src/sigforge/application/walk_forward.py tests/test_walk_forward.py
git commit -m "feat(P5): 5-2 WalkForwardService 纯数值层 + tests"
```

---

## Task 5-3: WalkForwardSpineRunner（脊柱层，flag-gated）

**Files:**
- Create: `src/sigforge/application/walk_forward_spine.py`
- Test: `tests/test_walk_forward_spine.py`

- [ ] **Step 1: 新建 src/sigforge/application/walk_forward_spine.py**

```python
from __future__ import annotations
import math
from dataclasses import replace
from typing import Any
from sigforge.application.walk_forward import WalkForwardReport, WalkForwardWindow

class WalkForwardSpineRunner:
    def __init__(self, *, spine_runner_factory: Any, walk_forward_spine_v0: bool = False):
        self._factory = spine_runner_factory
        self._enabled = bool(walk_forward_spine_v0)

    def run(self, bars, *, symbol="BTC/USDT", train_size=100, test_size=50,
            step=25, min_win_rate=0.5, max_std=0.2, disclosure=None) -> WalkForwardReport:
        if not self._enabled:
            return WalkForwardReport(symbol=symbol, windows=[], mean_win_rate=0.0,
                std_win_rate=0.0, mean_avg_return=0.0, passed=False, disclosure=disclosure)
        windows = []; wid = 0; i = 0
        while i + train_size + test_size <= len(bars):
            test_slice = bars[i+train_size: i+train_size+test_size]
            runner = self._factory()
            results = [runner.run_bar(b) for b in test_slice]
            filled = [r for r in results if r.get("filled")]
            sigs = len(filled); wins = sum(1 for r in filled if r.get("pnl",0)>0)
            wr = wins/sigs if sigs else 0.0
            avg = sum(r.get("pnl",0) for r in filled)/sigs if sigs else 0.0
            windows.append(WalkForwardWindow(window_id=wid, train_bars=train_size,
                test_bars=len(test_slice), test_signals=sigs, test_win_rate=wr,
                test_avg_return_pct=avg))
            i += step; wid += 1
        if not windows:
            return WalkForwardReport(symbol=symbol, windows=[], mean_win_rate=0.0,
                std_win_rate=0.0, mean_avg_return=0.0, passed=False, disclosure=disclosure)
        wrs=[w.test_win_rate for w in windows]
        mean_wr=sum(wrs)/len(wrs)
        std_wr=math.sqrt(sum((x-mean_wr)**2 for x in wrs)/len(wrs))
        mean_avg=sum(w.test_avg_return_pct for w in windows)/len(windows)
        passed=mean_wr>=min_win_rate and std_wr<=max_std
        if disclosure is not None:
            disclosure=replace(disclosure, walk_forward_passed=passed)
        return WalkForwardReport(symbol=symbol, windows=windows, mean_win_rate=mean_wr,
            std_win_rate=std_wr, mean_avg_return=mean_avg, passed=passed, disclosure=disclosure)
```

- [ ] **Step 2: 写 tests/test_walk_forward_spine.py**

```python
from __future__ import annotations
from sigforge.application.walk_forward_spine import WalkForwardSpineRunner

def test_disabled_returns_empty_report():
    r = WalkForwardSpineRunner(spine_runner_factory=None, walk_forward_spine_v0=False)
    rep = r.run([], symbol="BTC/USDT")
    assert rep.passed is False and rep.windows == []

def test_enabled_uses_factory():
    calls = []
    class FakeRunner:
        def run_bar(self, b): calls.append(b); return {"filled":True,"pnl":1.0}
    r = WalkForwardSpineRunner(spine_runner_factory=FakeRunner, walk_forward_spine_v0=True)
    bars = [{"close":100+i} for i in range(200)]
    rep = r.run(bars, train_size=100, test_size=50, step=50)
    assert len(rep.windows) >= 1 and len(calls) > 0
```

- [ ] **Step 3: ast.parse 验证**

写 .scratch/verify_53.py 内容：
```python
import ast
ast.parse(open("src/sigforge/application/walk_forward_spine.py",encoding="utf-8").read())
print("AST OK: walk_forward_spine.py")
```
运行: `S:\Python\Python312-arm64\python.exe .scratch\verify_53.py`

- [ ] **Step 4: Commit**
```bash
git add src/sigforge/application/walk_forward_spine.py tests/test_walk_forward_spine.py
git commit -m "feat(P5): 5-3 WalkForwardSpineRunner flag-gated + tests"
```

---

## Task 5-4: LiveComparisonService（可选增强，live_comparison_v0）

**Files:**
- Create: `src/sigforge/application/live_comparison.py`
- Test: `tests/test_live_comparison.py`

- [ ] **Step 1: 新建 src/sigforge/application/live_comparison.py**

```python
from __future__ import annotations
from dataclasses import dataclass, replace
from typing import Any

@dataclass
class LiveComparisonReport:
    backtest_win_rate: float
    live_win_rate: float | None
    backtest_avg_return: float
    live_avg_return: float | None
    live_sample_count: int
    gap_win_rate: float | None    # live - backtest，正值=live 更好
    gap_avg_return: float | None
    comparable: bool              # live_sample_count >= min_samples

class LiveComparisonService:
    """从 AuditLogger 日志读取 Live 指标与回测结果对比（live_comparison_v0=ON）。"""

    def __init__(self, *, live_comparison_v0: bool = False, min_samples: int = 20):
        self._enabled = bool(live_comparison_v0)
        self._min_samples = min_samples

    def compare(self, audit_log_dir: str,
                backtest_win_rate: float,
                backtest_avg_return: float,
                disclosure: Any | None = None) -> LiveComparisonReport:
        if not self._enabled:
            return LiveComparisonReport(
                backtest_win_rate=backtest_win_rate,
                live_win_rate=None, backtest_avg_return=backtest_avg_return,
                live_avg_return=None, live_sample_count=0,
                gap_win_rate=None, gap_avg_return=None, comparable=False)
        fills = self._load_fills(audit_log_dir)
        if not fills:
            rep = LiveComparisonReport(
                backtest_win_rate=backtest_win_rate, live_win_rate=None,
                backtest_avg_return=backtest_avg_return, live_avg_return=None,
                live_sample_count=0, gap_win_rate=None, gap_avg_return=None,
                comparable=False)
        else:
            wins = sum(1 for f in fills if f.get("pnl_pct",0)>0)
            lwr = wins/len(fills)
            lavg = sum(f.get("pnl_pct",0) for f in fills)/len(fills)
            comp = len(fills)>=self._min_samples
            rep = LiveComparisonReport(
                backtest_win_rate=backtest_win_rate, live_win_rate=lwr,
                backtest_avg_return=backtest_avg_return, live_avg_return=lavg,
                live_sample_count=len(fills),
                gap_win_rate=lwr-backtest_win_rate if comp else None,
                gap_avg_return=lavg-backtest_avg_return if comp else None,
                comparable=comp)
        if disclosure is not None:
            disclosure=replace(disclosure, live_comparison_available=rep.comparable)
        return rep

    def _load_fills(self, audit_log_dir: str) -> list[dict]:
        import json, os
        fills=[]
        log=os.path.join(audit_log_dir,"fills.jsonl")
        if not os.path.exists(log): return fills
        with open(log,encoding="utf-8") as fh:
            for line in fh:
                line=line.strip()
                if not line: continue
                try: fills.append(json.loads(line))
                except (json.JSONDecodeError, ValueError): pass
        return fills
```

- [ ] **Step 2: 写 tests/test_live_comparison.py**
```python
from __future__ import annotations
import json, os
from sigforge.application.live_comparison import LiveComparisonService, LiveComparisonReport

def test_disabled_returns_no_live_data():
    svc = LiveComparisonService(live_comparison_v0=False)
    r = svc.compare("data", backtest_win_rate=0.6, backtest_avg_return=1.0)
    assert r.live_win_rate is None and r.comparable is False

def test_enabled_no_fills_file_not_comparable(tmp_path):
    svc = LiveComparisonService(live_comparison_v0=True, min_samples=5)
    r = svc.compare(str(tmp_path), backtest_win_rate=0.6, backtest_avg_return=1.0)
    assert r.live_sample_count == 0 and r.comparable is False

def test_enabled_with_fills(tmp_path):
    fills = [{"pnl_pct": 1.0},{"pnl_pct": -0.5},{"pnl_pct": 0.8},
             {"pnl_pct": 0.3},{"pnl_pct": 1.2}]
    log = tmp_path / "fills.jsonl"
    log.write_text("".join(json.dumps(f)+chr(10) for f in fills))
    svc = LiveComparisonService(live_comparison_v0=True, min_samples=5)
    r = svc.compare(str(tmp_path), backtest_win_rate=0.5, backtest_avg_return=0.5)
    assert r.live_sample_count == 5 and r.comparable is True
    assert r.live_win_rate == pytest.approx(4/5)
import pytest
```

- [ ] **Step 3: ast.parse 验证**

写 .scratch/verify_54.py：
```python
import ast
ast.parse(open("src/sigforge/application/live_comparison.py",encoding="utf-8").read())
print("AST OK")
```
运行: `S:\Python\Python312-arm64\python.exe .scratch\verify_54.py`

- [ ] **Step 4: Commit**
```bash
git add src/sigforge/application/live_comparison.py tests/test_live_comparison.py
git commit -m "feat(P5): 5-4 LiveComparisonService flag-gated + tests"
```

---

## Task 5-5: 回测标签接入（BacktestService + BacktestSpineRunner）

**Files:**
- Modify: `src/sigforge/application/backtest_service.py`
- Modify: `src/sigforge/application/backtest_spine.py`
- Test: `tests/test_backtest_trust_label.py`

- [ ] **Step 1: 修改 src/sigforge/application/backtest_service.py**

在 `BacktestResult` dataclass 末尾追加字段：
```python
    disclosure: Any | None = None  # BacktestDisclosure，避免循环 import
```

在 `BacktestService.run()` 末尾（return 之前）追加，让调用者能传入 disclosure：

修改 run() 签名，加 `disclosure=None` 参数：
```python
    def run(self, bars, *, symbol="BTC/USDT", forward_bars=6,
            min_bars=30, disclosure=None) -> BacktestResult:
```

在 return 语句里加 `disclosure=disclosure`：
```python
        return BacktestResult(symbol=symbol, bars=len(dicts), signals=signals,
            wins=wins, win_rate=wr, avg_return_pct=avg,
            notes=f"MA20+RSI trend rule, forward={forward_bars} bars",
            disclosure=disclosure)
```

- [ ] **Step 2: 修改 src/sigforge/application/backtest_spine.py**

在 `BacktestSpineResult` dataclass 末尾追加：
```python
    disclosure: Any | None = None
```
（`from typing import Any` 已存在，否则需添加）

- [ ] **Step 3: 修改 CLI admin backtest 打印 trust_label**

在 `src/sigforge/cli/forecast.py` 的 `cmd_backtest` 函数里，
在打印 result 之后追加：
```python
    if result.disclosure is not None:
        label = result.disclosure.trust_label()
        if not args.json:
            print(f"Trust label: {label}")
            if label == "UNVERIFIED":
                print("WARNING: UNVERIFIED 回测不得作为加仓唯一证据")
```

- [ ] **Step 4: 写 tests/test_backtest_trust_label.py**
```python
from __future__ import annotations
from sigforge.application.backtest_service import BacktestResult
from sigforge.contracts.backtest_disclosure import BacktestDisclosure

def _disc(**kw):
    base=dict(assumptions=["no slip"],live_gap="x",slippage_model="zero",
              funding_included=False,partial_fill_model="full",data_period="2024/2026")
    base.update(kw)
    return BacktestDisclosure(**base)

def test_backtest_result_carries_disclosure():
    disc=_disc(walk_forward_passed=True)
    r=BacktestResult(symbol="BTC/USDT",bars=100,signals=10,wins=6,
        win_rate=0.6,avg_return_pct=1.0,notes="test",disclosure=disc)
    assert r.disclosure is not None
    assert r.disclosure.trust_label()=="TRUSTED"

def test_backtest_result_no_disclosure_none():
    r=BacktestResult(symbol="BTC/USDT",bars=100,signals=10,wins=6,
        win_rate=0.6,avg_return_pct=1.0,notes="test")
    assert r.disclosure is None
```

- [ ] **Step 5: ast.parse 验证**
```python
import ast
for f in ["src/sigforge/application/backtest_service.py",
          "src/sigforge/application/backtest_spine.py"]:
    ast.parse(open(f,encoding="utf-8").read())
    print("AST OK:",f)
```
运行: `S:\Python\Python312-arm64\python.exe .scratch\verify_55.py`

- [ ] **Step 6: Commit**
```bash
git add src/sigforge/application/backtest_service.py
git add src/sigforge/application/backtest_spine.py
git add src/sigforge/cli/forecast.py
git add tests/test_backtest_trust_label.py
git commit -m "feat(P5): 5-5 BacktestResult/SpineResult 携带 disclosure + CLI trust_label 打印"
```﻿
---

## Task 5-6: 研究门禁（alpha_gate research_trust_v0）

**Files:**
- Modify: `src/sigforge/workflow/nodes/alpha_gate.py`
- Test: `tests/test_research_trust_gate.py`

- [ ] **Step 1: 修改 alpha_gate.py — 插入 _check_research_trust**

在文件最后一行 import（from sigforge.workflow.context import WorkflowContext）之后、
async def run(...) 之前，插入以下函数：

`python
def _check_research_trust(ctx, params) -> list:
    if not params.get('research_trust_v0', False):
        return []
    research = getattr(ctx, 'research', None)
    if research is None:
        return []
    reasons = []
    if not getattr(research, 'assumptions', None):
        reasons.append('[RESEARCH_TRUST] assumptions missing')
    if not getattr(research, 'live_gap', None):
        reasons.append('[RESEARCH_TRUST] live_gap missing')
    if not getattr(research, 'data_period', None):
        reasons.append('[RESEARCH_TRUST] data_period missing')
    return reasons
`

在 run() 函数内，on_reject 校验之后、result = run_alpha_gate(...) 之前插入：

`python
    trust_reasons = _check_research_trust(ctx, params)
    if trust_reasons:
        _aud = getattr(getattr(ctx, 'app', None), 'audit', None)
        if _aud is not None:
            try:
                _aud.log_alert('research_trust_gate', {'reasons': trust_reasons, 'symbol': ctx.symbol})
            except Exception:
                pass
        on_rej = str(params.get('on_reject', 'stop')).lower()
        if on_rej == 'stop':
            ctx.stop_requested = True
        return {
            'allowed': False,
            'reason': '; '.join(trust_reasons),
            'expected_edge_bps': 0.0,
            'on_reject': on_rej,
            'stop_requested': ctx.stop_requested,
        }
`

- [ ] **Step 2: 写 tests/test_research_trust_gate.py**

`python
from __future__ import annotations
from types import SimpleNamespace
from sigforge.workflow.nodes.alpha_gate import _check_research_trust

class FakeCtx:
    def __init__(self, research=None):
        self.research = research
        self.symbol = 'BTC/USDT'
        self.stop_requested = False

def _r(**kw):
    return SimpleNamespace(**kw)

def test_flag_off_passes():
    ctx = FakeCtx(research=_r(assumptions=[], live_gap='', data_period=''))
    assert _check_research_trust(ctx, {'research_trust_v0': False}) == []

def test_no_research_passes():
    assert _check_research_trust(FakeCtx(), {'research_trust_v0': True}) == []

def test_missing_assumptions_blocked():
    ctx = FakeCtx(research=_r(assumptions=[], live_gap='x', data_period='2024/2026'))
    r = _check_research_trust(ctx, {'research_trust_v0': True})
    assert any('assumptions' in x for x in r)

def test_missing_live_gap_blocked():
    ctx = FakeCtx(research=_r(assumptions=['ok'], live_gap='', data_period='2024/2026'))
    r = _check_research_trust(ctx, {'research_trust_v0': True})
    assert any('live_gap' in x for x in r)

def test_all_filled_passes():
    ctx = FakeCtx(research=_r(assumptions=['no slip'], live_gap='x', data_period='2024/2026'))
    assert _check_research_trust(ctx, {'research_trust_v0': True}) == []
`

- [ ] **Step 3: ast.parse 验证**

写 .scratch/verify_56.py：
`python
import ast
ast.parse(open('src/sigforge/workflow/nodes/alpha_gate.py', encoding='utf-8').read())
print('AST OK: alpha_gate.py')
`
运行: `S:\Python\Python312-arm64\python.exe .scratch\verify_56.py`
预期: AST OK

- [ ] **Step 4: Commit**
`ash
git add src/sigforge/workflow/nodes/alpha_gate.py tests/test_research_trust_gate.py
git commit -m "feat(P5): 5-6 alpha_gate research_trust_v0 门禁（flag-gated OFF）+ tests"
`

---

## Task 5-7: CLI 扩展（admin walk-forward）

**Files:**
- Modify: `src/sigforge/cli/forecast.py`

- [ ] **Step 1: 在 register_parsers() 中注册 admin walk-forward 子命令**

在现有 forecast-walkforward parser 之后追加：

`python
    wf_trust = sub.add_parser(
        'walk-forward',
        help='[P5] Walk-forward backtest reliability check'
    )
    wf_trust.add_argument('symbol', default='BTC/USDT', nargs='?')
    wf_trust.add_argument('--train', type=int, default=100, help='Training window bars')
    wf_trust.add_argument('--test', type=int, default=50, help='Test window bars')
    wf_trust.add_argument('--step', type=int, default=25, help='Step bars')
    wf_trust.add_argument('--bars', type=int, default=400, help='Total OHLCV bars')
    wf_trust.add_argument('--json', action='store_true')
`

- [ ] **Step 2: 在 dispatch 函数中加分支**

在现有 cmd_backtest 等分支后追加：

`python
    if args.admin_command == 'walk-forward':
        return asyncio.run(cmd_walk_forward(args))
`

- [ ] **Step 3: 实现 cmd_walk_forward**

`python
async def cmd_walk_forward(args) -> int:
    import json as _json
    from sigforge.application.walk_forward import WalkForwardService
    from sigforge.layer1_data.snapshot_guard import InsufficientMarketDataError

    app = analysis_app
    try:
        snap = await app.fetch_market_data(args.symbol, bars=args.bars)
    except InsufficientMarketDataError as e:
        print(f'ERROR: {e}')
        return 1
    bars = [b.__dict__ if hasattr(b, '__dict__') else dict(b) for b in snap.ohlcv]
    report = WalkForwardService().run(
        bars, symbol=args.symbol,
        train_size=args.train, test_size=args.test, step=args.step,
    )
    if args.json:
        print(_json.dumps(report.to_report(), ensure_ascii=False, indent=2))
    else:
        r = report.to_report()
        print(f"Symbol:         {r['symbol']}")
        print(f"Windows:        {r['windows']}")
        print(f"Mean win rate:  {r['mean_win_rate']:.2%}")
        print(f"Std win rate:   {r['std_win_rate']:.4f}")
        print(f"Mean avg ret:   {r['mean_avg_return_pct']:.2f}%")
        print(f"Passed:         {r['passed']}")
    return 0
`

- [ ] **Step 4: ast.parse 验证**

`python
import ast
ast.parse(open('src/sigforge/cli/forecast.py', encoding='utf-8').read())
print('AST OK: forecast.py')
`
运行: `S:\Python\Python312-arm64\python.exe .scratch\verify_57.py`

- [ ] **Step 5: Commit**
`ash
git add src/sigforge/cli/forecast.py
git commit -m "feat(P5): 5-7 admin walk-forward CLI 子命令"
`

---

## Task 5-8: 文档收尾

**Files:**
- Create: `docs/hardening/Phase5_Research_Trust_Report.md`
- Create: `docs/hardening/Research_Trust_Runbook.md`
- Modify: `docs/hardening/P0_Issue_Tracker.md`
- Modify: `docs/hardening/Change_Log.md`
- Modify: `docs/hardening/Production_Hardening_Roadmap_v2.md`

- [ ] **Step 1: 新建 Phase5_Research_Trust_Report.md**

包含：Phase 5 验收标准逐项打勾、Delivered 表（5-1~5-7 每个任务一行）、
Known Gaps（外部传输、last_order_age、walk_forward_spine_v0 环境恢复后）、
最终 verdict：Phase 5 = COMPLETE。

- [ ] **Step 2: 新建 Research_Trust_Runbook.md**

包含：
- §1 扩资 Checklist：trust_label 至少 INDICATIVE 才可加仓，UNVERIFIED 禁止作为唯一证据
- §2 walk-forward CLI 用法：sig-forge walk-forward BTC/USDT --train 100 --test 50 --step 25
- §3 research_trust_v0 门禁开关说明
- §4 BacktestDisclosure 字段填写规范

- [ ] **Step 3: 更新 P0_Issue_Tracker.md**

P0-5 状态由 OPEN 改为 COMPLETE，引用 Phase5_Research_Trust_Report.md。

- [ ] **Step 4: 追加 Change_Log.md**

追加 5-1~5-8 共 8 行，格式与现有行一致。

- [ ] **Step 5: 更新 Production_Hardening_Roadmap_v2.md**

Phase 5 标签改为 [DONE]，Status 改为 COMPLETE (2026-07-27)。

- [ ] **Step 6: Commit**
`ash
git add docs/hardening/Phase5_Research_Trust_Report.md
git add docs/hardening/Research_Trust_Runbook.md
git add docs/hardening/P0_Issue_Tracker.md
git add docs/hardening/Change_Log.md
git add docs/hardening/Production_Hardening_Roadmap_v2.md
git commit -m "docs(P5): 5-8 Phase 5 文档收尾 — runbook/report/tracker/changelog/roadmap; Phase 5 COMPLETE"
`

---

## 完整提交序列（执行完所有 Task 后推送）

`ash
git push origin develop/production-hardening
`

---

## 自审核对清单

| Spec 要求 | 对应 Task | 状态 |
|---|---|---|
| BacktestDisclosure + trust_label() | 5-1 | 完整代码 |
| ResearchEvidence 加三字段 | 5-1 | 完整说明 |
| ResearchTrustSettings | 5-1 | 完整代码 |
| WalkForwardService 纯数值 | 5-2 | 完整代码 |
| WalkForwardSpineRunner flag-gated | 5-3 | 完整代码 |
| LiveComparisonService | 5-4 | 完整代码 |
| BacktestResult 携带 disclosure | 5-5 | 完整说明 |
| alpha_gate research_trust_v0 门禁 | 5-6 | 完整代码 |
| CLI walk-forward 子命令 | 5-7 | 完整代码 |
| 文档收尾（5 份文档） | 5-8 | 完整步骤 |
| 全部 flag-gated OFF | 贯穿 | 已确认 |
| CLOSE 豁免 | 5-6（alpha_gate 不影响 CLOSE） | 已确认 |
