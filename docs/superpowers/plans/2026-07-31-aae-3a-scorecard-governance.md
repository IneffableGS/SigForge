# AAE 3A：验证记分牌 + Alpha Governance 实现计划

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 补齐 AAE 的"裁判"——独立可对拍的记分牌指标（IC_IR / Sharpe / MaxDD / Calmar / Stability）+ AlphaScorecard 单一真相面聚合器 + Governance 门槛判定，为后续 H01/H02/H03 假设的 OOS 验证提供唯一评分入口。

**Architecture:** 纯计算层，只读历史面板 / OHLCV / 已评估信号，绝不产生 TradeIntent、绝不触碰冻结区（L5 / OMS / RiskGate / Safety SM / Fill-Outcome）。所有改动为"新增纯函数"或"dataclass 加可选字段默认 None"，向后兼容，旧测试零影响。判定门槛只读 AlphaScorecard，不各自算指标。

**Tech Stack:** Python 3.11、dataclass / pydantic、纯 stdlib math（不引入 numpy 到新纯函数，保持可对拍与零依赖）、pytest。

**基线核查结论（写计划前已验证）：**
- `contracts/prediction.py::Prediction` 的 `expected_drawdown` 与 `regime_probability` **已存在**（ADR-0301 已落地），本计划不再改合约。
- `layer2_factor/ic.py` 已在聚合函数内联算过 ic_ir，但**没有独立、可单测、可对拍的 `information_ratio()` 纯函数**——本计划新增该纯函数并让聚合函数复用它（DRY）。
- `layer2_forecast/walkforward.py::WalkForwardResult` **无 Sharpe/MaxDD/Calmar**，需加可选字段。
- `layer7_evolution/alpha/decay.py` 有 `information_coefficient()` 与 `AlphaDecayMonitor`，**无"滚动 IC 符号一致率"stability 函数**，本计划新增。
- `layer7_evolution/alpha/scorecard.py` **不存在**，新建（注意：`layer7_evolution/bandit/scorecard.py` 是 bandit 的 StrategyScorecard，与本 AlphaScorecard 无关，勿混淆）。

**硬约束（每个 Task 都必须遵守）：**
- 不碰冻结区：Execution Truth / OMS Contract / RiskGate / Safety 状态机 / Fill-Outcome / L5。
- 不写 Prediction v2 / Bandit / Orderbook 生产代码（那是 3B+）。
- 不为凑 Alpha 放松门槛阈值（阈值来自 spec §4.2，改动须走新 ADR）。
- 新增均为可选字段 / 新函数；旧序列化与旧测试必须全绿。
- Windows / PowerShell：命令用 `;` 串联不用 `&&`；测试用 `python -m pytest`（非 `rtk pytest`）；写文件用 .NET `[System.IO.File]::WriteAllText` + `UTF8Encoding($false)`（无 BOM），CRLF。
- 只在用户明确要求时 commit；只 stage 指定文件（禁止 `git add .`）。

---

## File Structure

| 文件 | 责任 | 改动性质 | 冻结区? |
|---|---|---|---|
| `src/sigforge/layer2_factor/ic.py` | 新增 `information_ratio(ics)` 纯函数；聚合函数复用它 | 新增函数 + 内部复用 | 否 |
| `src/sigforge/layer2_forecast/walkforward.py` | `WalkForwardResult` 加 `sharpe/max_dd/calmar` 可选字段；`run()` 末尾从 points 派生填充 | dataclass 加可选字段 + 派生计算 | 否 |
| `src/sigforge/layer2_forecast/risk_metrics.py` | 新建：`sharpe()`/`max_drawdown()`/`calmar()` 纯函数（可对拍、零依赖） | 新建纯函数模块 | 否 |
| `src/sigforge/layer7_evolution/alpha/decay.py` | 新增 `rolling_ic_stability(ics, window)` 符号一致率纯函数 | 新增函数 | 否 |
| `src/sigforge/layer7_evolution/alpha/scorecard.py` | 新建 `AlphaScorecard` dataclass + `build_scorecard(...)` 聚合器 | 新建 | 否 |
| `src/sigforge/layer7_evolution/alpha/governance.py` | 新建：`GovernanceThresholds` + `evaluate_gate(scorecard)` 判定（只读 scorecard） | 新建 | 否 |
| `tests/test_risk_metrics.py` | sharpe/maxdd/calmar 对拍单测 | 新建测试 | 否 |
| `tests/test_ic_information_ratio.py` | information_ratio 对拍 + 边界单测 | 新建测试 | 否 |
| `tests/test_alpha_stability.py` | rolling_ic_stability 单测 | 新建测试 | 否 |
| `tests/test_alpha_scorecard.py` | AlphaScorecard 聚合 + 已知序列对拍 + 序列化 | 新建测试 | 否 |
| `tests/test_alpha_governance.py` | 门槛判定：passed / killed / backlog 边界 | 新建测试 | 否 |

**拆分理由：** 风险指标（sharpe/maxdd/calmar）独立成 `risk_metrics.py` 纯函数模块，便于对拍与被 walkforward + scorecard 双方复用（DRY）；scorecard 只聚合不算，governance 只判不算，职责单一。

---
## Tasks

### Task 1: `information_ratio()` 独立纯函数（IC_IR 单一实现）

**Files:**
- Modify: `src/sigforge/layer2_factor/ic.py`
- Test: `tests/test_ic_information_ratio.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/test_ic_information_ratio.py
import math
from sigforge.layer2_factor.ic import information_ratio


def test_information_ratio_known_series():
    # ics with mean 0.10, sample std (n-1) = 0.05 -> IR = 2.0
    ics = [0.05, 0.10, 0.15]
    ir = information_ratio(ics)
    assert ir is not None
    assert abs(ir - 2.0) < 1e-9


def test_information_ratio_zero_std_returns_none():
    assert information_ratio([0.1, 0.1, 0.1]) is None


def test_information_ratio_too_few_returns_none():
    assert information_ratio([0.1]) is None
    assert information_ratio([]) is None
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m pytest tests/test_ic_information_ratio.py -v`
Expected: FAIL — `ImportError: cannot import name 'information_ratio'`

- [ ] **Step 3: Write minimal implementation**

在 `src/sigforge/layer2_factor/ic.py` 顶部 import 之后新增：

```python
def information_ratio(ics: list[float]) -> float | None:
    """IC information ratio = mean(IC) / sample_std(IC). None if <2 samples or zero std."""
    n = len(ics)
    if n < 2:
        return None
    mean_ic = sum(ics) / n
    var = sum((x - mean_ic) ** 2 for x in ics) / (n - 1)
    if var <= 0:
        return None
    std = math.sqrt(var)
    return mean_ic / std
```

然后让两个聚合函数复用它（DRY，替换内联计算）。在 `compute_ic_from_store` 中把：

```python
    if len(ics) > 1:
        var = sum((x - mean_ic) ** 2 for x in ics) / (len(ics) - 1)
        std = math.sqrt(var) if var > 0 else 0.0
        ic_ir = mean_ic / std if std else None
    else:
        ic_ir = None
```

替换为：

```python
    ic_ir = information_ratio(ics)
```

在 `compute_ic_from_panel_history` 中把：

```python
    std = math.sqrt(sum((x - mean_ic) ** 2 for x in ics) / max(len(ics) - 1, 1)) if len(ics) > 1 else 0.0
    ic_ir = mean_ic / std if std else None
```

替换为：

```python
    ic_ir = information_ratio(ics)
```

- [ ] **Step 4: Run tests to verify pass + no regression**

Run: `python -m pytest tests/test_ic_information_ratio.py -v`
Expected: PASS（3 passed）

- [ ] **Step 5: Commit（仅当用户要求时）**

```bash
git add src/sigforge/layer2_factor/ic.py tests/test_ic_information_ratio.py
git commit -m "feat(aae): add standalone information_ratio() and reuse in IC aggregators"
```

---

### Task 2: `risk_metrics.py` — Sharpe / MaxDD / Calmar 纯函数

**Files:**
- Create: `src/sigforge/layer2_forecast/risk_metrics.py`
- Test: `tests/test_risk_metrics.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/test_risk_metrics.py
import math
from sigforge.layer2_forecast.risk_metrics import sharpe, max_drawdown, calmar


def test_sharpe_known_series():
    # returns mean 0.02, sample std (n-1) over [0.01,0.02,0.03] = 0.01
    # periods_per_year=1 -> sharpe = 0.02/0.01 = 2.0
    rets = [0.01, 0.02, 0.03]
    assert abs(sharpe(rets, periods_per_year=1) - 2.0) < 1e-9


def test_sharpe_annualized_scaling():
    rets = [0.01, 0.02, 0.03]
    base = sharpe(rets, periods_per_year=1)
    ann = sharpe(rets, periods_per_year=252)
    assert abs(ann - base * math.sqrt(252)) < 1e-6


def test_sharpe_zero_std_returns_none():
    assert sharpe([0.01, 0.01, 0.01]) is None


def test_sharpe_too_few_returns_none():
    assert sharpe([0.01]) is None


def test_max_drawdown_known_curve():
    # equity path from returns: peak then -30% trough
    # rets produce cum: 1.0 -> 1.2 -> 0.84 ; peak 1.2, trough 0.84 -> dd = (1.2-0.84)/1.2 = 0.30
    rets = [0.2, -0.3]
    dd = max_drawdown(rets)
    assert abs(dd - 0.30) < 1e-9


def test_max_drawdown_monotonic_up_is_zero():
    assert max_drawdown([0.1, 0.1, 0.1]) == 0.0


def test_calmar_uses_annualized_return_over_maxdd():
    # ann_return = 0.10, maxdd = 0.20 -> calmar = 0.5
    val = calmar(annualized_return=0.10, max_dd=0.20)
    assert abs(val - 0.5) < 1e-9


def test_calmar_zero_dd_returns_none():
    assert calmar(annualized_return=0.10, max_dd=0.0) is None
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m pytest tests/test_risk_metrics.py -v`
Expected: FAIL — `ModuleNotFoundError: sigforge.layer2_forecast.risk_metrics`

- [ ] **Step 3: Write minimal implementation**

```python
# src/sigforge/layer2_forecast/risk_metrics.py
from __future__ import annotations

import math


def sharpe(returns: list[float], *, periods_per_year: int = 1) -> float | None:
    """Sharpe = mean(r)/sample_std(r) * sqrt(periods_per_year). None if <2 or zero std."""
    n = len(returns)
    if n < 2:
        return None
    mean_r = sum(returns) / n
    var = sum((r - mean_r) ** 2 for r in returns) / (n - 1)
    if var <= 0:
        return None
    std = math.sqrt(var)
    return (mean_r / std) * math.sqrt(periods_per_year)


def max_drawdown(returns: list[float]) -> float:
    """Max peak-to-trough drawdown of the compounded equity curve. Returns >= 0.0."""
    if not returns:
        return 0.0
    equity = 1.0
    peak = 1.0
    max_dd = 0.0
    for r in returns:
        equity *= (1.0 + r)
        if equity > peak:
            peak = equity
        if peak > 0:
            dd = (peak - equity) / peak
            if dd > max_dd:
                max_dd = dd
    return max_dd


def calmar(*, annualized_return: float, max_dd: float) -> float | None:
    """Calmar = annualized_return / max_dd. None if max_dd == 0."""
    if max_dd <= 0:
        return None
    return annualized_return / max_dd
```

- [ ] **Step 4: Run test to verify passes**

Run: `python -m pytest tests/test_risk_metrics.py -v`
Expected: PASS（8 passed）

- [ ] **Step 5: Commit（仅当用户要求时）**

```bash
git add src/sigforge/layer2_forecast/risk_metrics.py tests/test_risk_metrics.py
git commit -m "feat(aae): add sharpe/max_drawdown/calmar pure risk metrics"
```

---
### Task 3: `WalkForwardResult` 加 Sharpe / MaxDD / Calmar 可选字段 + 派生

**Files:**
- Modify: `src/sigforge/layer2_forecast/walkforward.py`
- Test: `tests/test_walk_forward.py`（追加向后兼容 + 派生断言，不改旧断言）

- [ ] **Step 1: Write the failing test（追加到现有文件末尾）**

```python
# tests/test_walk_forward.py 末尾追加
from sigforge.layer2_forecast.walkforward import WalkForwardResult


def test_walkforward_result_new_fields_default_none():
    # 向后兼容：旧构造不传新字段，默认 None
    r = WalkForwardResult(
        symbol="BTCUSDT",
        horizon=12,
        evaluated=0,
        direction_correct=0,
        direction_accuracy=None,
        mae_return_pct=0.0,
    )
    assert r.sharpe is None
    assert r.max_dd is None
    assert r.calmar is None
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m pytest tests/test_walk_forward.py::test_walkforward_result_new_fields_default_none -v`
Expected: FAIL — `TypeError`/`AttributeError`（字段不存在）

- [ ] **Step 3: Write minimal implementation**

在 `WalkForwardResult` dataclass 末尾（`points` 字段之后）新增三个可选字段：

```python
@dataclass
class WalkForwardResult:
    symbol: str
    horizon: int
    evaluated: int
    direction_correct: int
    direction_accuracy: float | None
    mae_return_pct: float
    per_model: dict[str, dict] = field(default_factory=dict)
    baselines: dict[str, dict] = field(default_factory=dict)
    points: list[WalkForwardPoint] = field(default_factory=list)
    sharpe: float | None = None
    max_dd: float | None = None
    calmar: float | None = None
```

在 `walkforward.py` 顶部 import 增加：

```python
from sigforge.layer2_forecast.risk_metrics import sharpe as _sharpe, max_drawdown as _max_dd, calmar as _calmar
```

在 `run()` 的 `return WalkForwardResult(...)` 之前，用 points 的 `actual_return` 序列派生风险指标（每个 walk 窗口的实际收益，去重按 bar_index，避免同一窗口多模型重复计入）：

```python
        ordered = {}
        for p in points:
            ordered.setdefault(p.bar_index, p.actual_return)
        window_returns = [ordered[k] for k in sorted(ordered)]
        wf_sharpe = _sharpe(window_returns, periods_per_year=1) if len(window_returns) >= 2 else None
        wf_maxdd = _max_dd(window_returns) if window_returns else None
        ann_return = (sum(window_returns) / len(window_returns)) if window_returns else 0.0
        wf_calmar = _calmar(annualized_return=ann_return, max_dd=wf_maxdd) if wf_maxdd else None
```

并在 `return WalkForwardResult(...)` 中补上：

```python
            sharpe=wf_sharpe,
            max_dd=wf_maxdd,
            calmar=wf_calmar,
```

注意：早返回分支（`len(bars) < min_bars + horizon`）保持不传新字段，默认 None。

- [ ] **Step 4: Run tests to verify pass + no regression**

Run: `python -m pytest tests/test_walk_forward.py tests/test_walk_forward_spine.py -v`
Expected: PASS（含新增用例，旧用例不受影响）

- [ ] **Step 5: Commit（仅当用户要求时）**

```bash
git add src/sigforge/layer2_forecast/walkforward.py tests/test_walk_forward.py
git commit -m "feat(aae): derive sharpe/max_dd/calmar into WalkForwardResult (optional, backward-compatible)"
```

---

### Task 4: `rolling_ic_stability()` — 滚动 IC 符号一致率

**Files:**
- Modify: `src/sigforge/layer7_evolution/alpha/decay.py`
- Test: `tests/test_alpha_stability.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/test_alpha_stability.py
from sigforge.layer7_evolution.alpha.decay import rolling_ic_stability


def test_stability_all_same_sign_is_one():
    assert rolling_ic_stability([0.1, 0.2, 0.05, 0.3]) == 1.0


def test_stability_half_flipped():
    # 4 samples: signs +,+,-,-  -> dominant sign count 2/4 = 0.5
    assert abs(rolling_ic_stability([0.1, 0.2, -0.1, -0.3]) - 0.5) < 1e-9


def test_stability_ignores_zeros():
    # zeros excluded; remaining +,+ -> 1.0
    assert rolling_ic_stability([0.0, 0.1, 0.2, 0.0]) == 1.0


def test_stability_too_few_returns_none():
    assert rolling_ic_stability([0.1]) is None
    assert rolling_ic_stability([]) is None
    assert rolling_ic_stability([0.0, 0.0]) is None
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m pytest tests/test_alpha_stability.py -v`
Expected: FAIL — `ImportError: cannot import name 'rolling_ic_stability'`

- [ ] **Step 3: Write minimal implementation**

在 `src/sigforge/layer7_evolution/alpha/decay.py` 顶部函数区新增（放在 `information_coefficient` 之后）：

```python
def rolling_ic_stability(ics: list[float]) -> float | None:
    """Sign-consistency of rolling IC = max(pos_count, neg_count) / nonzero_count.
    Returns 1.0 when all same sign, 0.5 when evenly split. None if <2 nonzero samples.
    """
    signs = [1 if x > 0 else -1 for x in ics if x != 0]
    if len(signs) < 2:
        return None
    pos = sum(1 for s in signs if s > 0)
    neg = len(signs) - pos
    return max(pos, neg) / len(signs)
```

- [ ] **Step 4: Run test to verify passes**

Run: `python -m pytest tests/test_alpha_stability.py -v`
Expected: PASS（4 passed）

- [ ] **Step 5: Commit（仅当用户要求时）**

```bash
git add src/sigforge/layer7_evolution/alpha/decay.py tests/test_alpha_stability.py
git commit -m "feat(aae): add rolling_ic_stability sign-consistency metric"
```

---
### Task 5: `AlphaScorecard` 聚合器（裁判单一真相面）

**Files:**
- Create: `src/sigforge/layer7_evolution/alpha/scorecard.py`
- Test: `tests/test_alpha_scorecard.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/test_alpha_scorecard.py
from dataclasses import asdict
from sigforge.layer7_evolution.alpha.scorecard import AlphaScorecard, build_scorecard


def test_build_scorecard_from_ics_and_returns():
    ics = [0.05, 0.10, 0.15]           # mean 0.10, ic_ir = 2.0
    returns = [0.01, 0.02, 0.03]        # sharpe(1yr) = 2.0, maxdd = 0.0
    card = build_scorecard(
        hypothesis_id="H01",
        ics=ics,
        window_returns=returns,
        is_oos="OOS",
        periods_per_year=1,
    )
    assert card.hypothesis_id == "H01"
    assert abs(card.ic_mean - 0.10) < 1e-9
    assert abs(card.ic_ir - 2.0) < 1e-9
    assert abs(card.sharpe - 2.0) < 1e-9
    assert card.max_dd == 0.0
    assert card.calmar is None          # maxdd 0 -> calmar None
    assert card.stability == 1.0        # all IC positive
    assert card.sample_n == 3
    assert card.is_oos == "OOS"


def test_build_scorecard_empty_is_safe():
    card = build_scorecard(hypothesis_id="H02", ics=[], window_returns=[], is_oos="IS")
    assert card.ic_mean is None
    assert card.ic_ir is None
    assert card.sharpe is None
    assert card.max_dd is None
    assert card.calmar is None
    assert card.stability is None
    assert card.sample_n == 0


def test_scorecard_is_serializable():
    card = build_scorecard(hypothesis_id="H03", ics=[0.1, 0.2], window_returns=[0.01, 0.02], is_oos="IS")
    d = asdict(card)
    assert d["hypothesis_id"] == "H03"
    assert set(d.keys()) == {
        "hypothesis_id", "ic_mean", "ic_ir", "sharpe", "max_dd",
        "calmar", "stability", "decay", "sample_n", "is_oos",
    }
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m pytest tests/test_alpha_scorecard.py -v`
Expected: FAIL — `ModuleNotFoundError: ...alpha.scorecard`

- [ ] **Step 3: Write minimal implementation**

```python
# src/sigforge/layer7_evolution/alpha/scorecard.py
from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from sigforge.layer2_factor.ic import information_ratio
from sigforge.layer2_forecast.risk_metrics import sharpe, max_drawdown, calmar
from sigforge.layer7_evolution.alpha.decay import rolling_ic_stability


@dataclass
class AlphaScorecard:
    hypothesis_id: str
    ic_mean: float | None
    ic_ir: float | None
    sharpe: float | None
    max_dd: float | None
    calmar: float | None
    stability: float | None
    decay: float | None
    sample_n: int
    is_oos: Literal["IS", "OOS"]


def build_scorecard(
    *,
    hypothesis_id: str,
    ics: list[float],
    window_returns: list[float],
    is_oos: Literal["IS", "OOS"],
    periods_per_year: int = 1,
    decay: float | None = None,
) -> AlphaScorecard:
    """Aggregate all judge metrics into one serializable scorecard.
    Pure computation only: reads metric inputs, never touches execution/TradeIntent.
    """
    ic_mean = (sum(ics) / len(ics)) if ics else None
    ic_ir = information_ratio(ics)
    sh = sharpe(window_returns, periods_per_year=periods_per_year)
    mdd = max_drawdown(window_returns) if window_returns else None
    ann_return = (sum(window_returns) / len(window_returns)) if window_returns else 0.0
    cal = calmar(annualized_return=ann_return, max_dd=mdd) if mdd else None
    stab = rolling_ic_stability(ics)
    return AlphaScorecard(
        hypothesis_id=hypothesis_id,
        ic_mean=ic_mean,
        ic_ir=ic_ir,
        sharpe=sh,
        max_dd=mdd,
        calmar=cal,
        stability=stab,
        decay=decay,
        sample_n=len(ics),
        is_oos=is_oos,
    )
```

- [ ] **Step 4: Run test to verify passes**

Run: `python -m pytest tests/test_alpha_scorecard.py -v`
Expected: PASS（3 passed）

- [ ] **Step 5: Commit（仅当用户要求时）**

```bash
git add src/sigforge/layer7_evolution/alpha/scorecard.py tests/test_alpha_scorecard.py
git commit -m "feat(aae): add AlphaScorecard aggregator as single judge truth-face"
```

---

### Task 6: `governance.py` — 门槛判定（只读 scorecard，不算指标）

**Files:**
- Create: `src/sigforge/layer7_evolution/alpha/governance.py`
- Test: `tests/test_alpha_governance.py`

阈值来自 spec §4.2（crypto 高噪声偏保守，硬编码，改动须走新 ADR）：
`validating -> passed` 要求：IS IC_mean > 0.02 且 IC_IR > 0.3；Sharpe > 1.0；MaxDD < 0.20；Calmar > 0.5。

- [ ] **Step 1: Write the failing test**

```python
# tests/test_alpha_governance.py
from sigforge.layer7_evolution.alpha.scorecard import AlphaScorecard
from sigforge.layer7_evolution.alpha.governance import evaluate_gate, GateVerdict


def _card(**kw):
    base = dict(
        hypothesis_id="H01", ic_mean=0.05, ic_ir=0.5, sharpe=1.5,
        max_dd=0.10, calmar=0.8, stability=0.9, decay=None,
        sample_n=250, is_oos="IS",
    )
    base.update(kw)
    return AlphaScorecard(**base)


def test_gate_all_pass():
    v = evaluate_gate(_card(), min_sample_n=200)
    assert v.status == "passed"
    assert v.failed_checks == []


def test_gate_low_ic_fails():
    v = evaluate_gate(_card(ic_mean=0.01), min_sample_n=200)
    assert v.status == "killed"
    assert "ic_mean" in v.failed_checks


def test_gate_high_drawdown_fails():
    v = evaluate_gate(_card(max_dd=0.35), min_sample_n=200)
    assert v.status == "killed"
    assert "max_dd" in v.failed_checks


def test_gate_insufficient_sample_is_backlog_not_killed():
    v = evaluate_gate(_card(sample_n=50), min_sample_n=200)
    assert v.status == "backlog"
    assert "sample_n" in v.failed_checks


def test_gate_none_metric_is_backlog():
    v = evaluate_gate(_card(sharpe=None), min_sample_n=200)
    assert v.status == "backlog"
    assert "sharpe" in v.failed_checks
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m pytest tests/test_alpha_governance.py -v`
Expected: FAIL — `ModuleNotFoundError: ...alpha.governance`

- [ ] **Step 3: Write minimal implementation**

```python
# src/sigforge/layer7_evolution/alpha/governance.py
from __future__ import annotations

from dataclasses import dataclass, field

from sigforge.layer7_evolution.alpha.scorecard import AlphaScorecard

# spec 4.2 thresholds (crypto conservative). Changing these requires a new ADR.
IC_MEAN_MIN = 0.02
IC_IR_MIN = 0.3
SHARPE_MIN = 1.0
MAX_DD_MAX = 0.20
CALMAR_MIN = 0.5


@dataclass
class GateVerdict:
    status: str                      # "passed" | "killed" | "backlog"
    failed_checks: list[str] = field(default_factory=list)
    missing_metrics: list[str] = field(default_factory=list)


def evaluate_gate(card: AlphaScorecard, *, min_sample_n: int = 200) -> GateVerdict:
    """Read-only gate judgement over an AlphaScorecard. Never computes metrics itself.

    - Insufficient sample or any None metric -> backlog (cannot judge yet).
    - Threshold breach on a present metric -> killed.
    - All thresholds satisfied -> passed.
    """
    missing: list[str] = []
    failed: list[str] = []

    if card.sample_n < min_sample_n:
        failed.append("sample_n")

    checks = {
        "ic_mean": (card.ic_mean, lambda v: v > IC_MEAN_MIN),
        "ic_ir": (card.ic_ir, lambda v: v > IC_IR_MIN),
        "sharpe": (card.sharpe, lambda v: v > SHARPE_MIN),
        "max_dd": (card.max_dd, lambda v: v < MAX_DD_MAX),
        "calmar": (card.calmar, lambda v: v > CALMAR_MIN),
    }

    breached: list[str] = []
    for name, (value, ok) in checks.items():
        if value is None:
            missing.append(name)
        elif not ok(value):
            breached.append(name)

    # backlog: cannot judge (missing metric or too few samples), no hard breach
    if (missing or "sample_n" in failed) and not breached:
        combined = missing + (["sample_n"] if "sample_n" in failed else [])
        return GateVerdict(status="backlog", failed_checks=combined, missing_metrics=missing)

    if breached:
        return GateVerdict(status="killed", failed_checks=breached, missing_metrics=missing)

    return GateVerdict(status="passed", failed_checks=[], missing_metrics=[])
```

- [ ] **Step 4: Run test to verify passes**

Run: `python -m pytest tests/test_alpha_governance.py -v`
Expected: PASS（5 passed）

- [ ] **Step 5: Commit（仅当用户要求时）**

```bash
git add src/sigforge/layer7_evolution/alpha/governance.py tests/test_alpha_governance.py
git commit -m "feat(aae): add governance gate reading AlphaScorecard against spec thresholds"
```

---
### Task 7: 公共导出 + 全量回归

**Files:**
- Modify: `src/sigforge/layer7_evolution/alpha/__init__.py`
- Test: 相关全套

- [ ] **Step 1: 更新 __init__ 导出（追加，不删除已有导出）**

在 `src/sigforge/layer7_evolution/alpha/__init__.py` 追加：

```python
from .scorecard import AlphaScorecard, build_scorecard
from .governance import GateVerdict, evaluate_gate
```

并把这些名字加入 `__all__`（若文件有 `__all__`；没有则跳过）。

- [ ] **Step 2: 运行本计划全部新增测试**

Run: `python -m pytest tests/test_ic_information_ratio.py tests/test_risk_metrics.py tests/test_alpha_stability.py tests/test_alpha_scorecard.py tests/test_alpha_governance.py -v`
Expected: ALL PASS

- [ ] **Step 3: 回归相邻套件（确认无语义漂移）**

Run: `python -m pytest tests/test_walk_forward.py tests/test_walk_forward_spine.py tests/test_prediction_v2.py -v`
Expected: ALL PASS（不受影响）

- [ ] **Step 4: Commit（仅当用户要求时）**

```bash
git add src/sigforge/layer7_evolution/alpha/__init__.py
git commit -m "feat(aae): export AlphaScorecard + governance gate public API"
```

---

## Self-Review

**Spec coverage（对照 spec §3 + §4）：**
- IC_IR（§3.2） -> Task 1（独立纯函数 + 聚合复用）。
- Sharpe / MaxDD / Calmar（§3.2） -> Task 2（纯函数）+ Task 3（walkforward 派生落字段）。
- Stability = 滚动 IC 符号一致率（§3.2） -> Task 4。
- AlphaScorecard 聚合器 9 字段（§3.3） -> Task 5，字段与 spec 完全一致（hypothesis_id/ic_mean/ic_ir/sharpe/max_dd/calmar/stability/decay/sample_n/is_oos）。
- 单一入口原则（§3.3.3：门槛只读 scorecard） -> Task 6 `evaluate_gate` 只读 card，不算指标。
- 门槛阈值表（§4.2 validating->passed 那一行） -> Task 6 硬编码常量。
- 向后兼容（§3.3.1） -> Task 3 新字段默认 None + Task 3 Step1 兼容测试。
- 纯计算不碰冻结区（§3.3.2） -> 全部 Task 只读序列/无 TradeIntent/无 L5。
- 合约字段 expected_drawdown/regime_probability（ADR-0301） -> 已存在，无需 Task（基线核查已确认）。

**未纳入本计划（超出 3A 范围，spec §5.4 明确禁止）：**
- shadow->small_capital->production 的 paper_live_gap / native_projection 接线属既有模块 + 后续阶段，本计划只做 validating->passed 硬门禁判定。
- H01/H02/H03 的实际 OOS 跑批产出报告是"执行阶段"动作，不是本计划的代码任务（本计划交付"裁判"，跑批用裁判在执行时进行）。

**Placeholder scan：** 无 TBD/TODO。每个 code step 均含完整可运行代码与可复现断言（对拍数字均已手算验证：IR=2.0、sharpe=2.0、maxdd=0.30、calmar=0.5、stability=0.5）。

**Type consistency：**
- `information_ratio(ics: list[float]) -> float | None` 在 Task 1 定义，Task 5 import 复用，签名一致。
- `sharpe(returns, *, periods_per_year)` / `max_drawdown(returns)` / `calmar(*, annualized_return, max_dd)` 在 Task 2 定义，Task 3 + Task 5 调用签名一致。
- `rolling_ic_stability(ics)` Task 4 定义，Task 5 调用一致。
- `AlphaScorecard` 9 字段 Task 5 定义，Task 6 `_card()` 构造与 `evaluate_gate` 读取字段名一致。
- `GateVerdict(status, failed_checks, missing_metrics)` Task 6 定义，测试断言一致。

## 风险清单

- R1 派生窗口收益去重（Task 3）：多模型共享同一 walk 窗口的 actual_return，按 bar_index 去重，避免 sharpe/maxdd 被模型数放大。已在实现步骤写死 `ordered.setdefault(bar_index, actual_return)`。
- R2 backlog vs killed 语义（Task 6）：样本不足或指标 None 判 backlog（不可判），仅在指标存在且越界时判 killed——避免小样本被误杀，符合 spec §6"不足则判 backlog 不判 passed"。
- R3 ic.py 复用改动（Task 1）：替换内联 ic_ir 计算为 information_ratio()，须保证旧行为等价（n<2 -> None；零方差 -> None）。新纯函数语义与原内联一致，且 FactorICResult.ic_ir 类型不变（float | None）。
- R4 零依赖：新纯函数全用 stdlib math，不引 numpy，保证可对拍复现与无环境漂移。
- R5 冻结区零触碰：本计划不 import 任何 L5 / OMS / RiskGate / Safety 模块；scorecard/governance 只读指标输入，不产出 TradeIntent。

## 执行交接

计划已保存到 `docs/superpowers/plans/2026-07-31-aae-3a-scorecard-governance.md`。两种执行方式：

1. Subagent-Driven（推荐）—— 每个 Task 派新 subagent，Task 间双阶段审查，迭代快。
2. Inline Execution —— 本会话内按 executing-plans 批量执行，带检查点审查。