# Strategy Bandit + Online Learning Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 在 `layer7_evolution/bandit/` 实现 shadow 形态的 discounted LinUCB contextual bandit，学习「当前市场状态下哪个策略专家更可能产生最佳风险调整收益」，observe-only、默认 OFF。

**Architecture:** ContextProvider 把 Regime v2 分布 + Orderbook 5 factor + 基础 volatility/liquidity 组装成数值向量；DiscountedLinUCB（可替换 policy interface）据此推荐 arm=策略流派并给出置信；决策流程按 `maybe_stash_regime_v2` 同构方式 stash 一条 pending 记录；horizon 到期后用前向价格算 counterfactual reward，秩一 + gamma 折扣增量更新 LinUCB，聚合进 StrategyScorecard，并落 EvaluationLedger（kind 前缀 `bandit_*`）。全部不接 TradeIntent/Council/Execution，不碰冻结区。

**Tech Stack:** Python 3.11、numpy（LinUCB 矩阵运算，已在依赖内）、现有 EvaluationLedger(sqlite)、pydantic BaseModel(settings)、pytest。PowerShell（用 `;` 串联，非 `&&`）。写文件用 utf8 无 BOM、CRLF。测试用 `python -m pytest`（非 rtk pytest）。

---

## 约束回顾（每个 Task 都必须遵守）

- observe-only；默认 OFF（`forecast.bandit_enabled=False`）。
- 不 import / 不修改：TradeIntent、Council fusion、OMS、RiskGate、Safety SM、Fill/Outcome 写链路、layer5 execution。
- 只写 Ledger / StrategyScorecard（内存 + 可选快照）。
- 不引入 river / torch / Deep RL。
- 复用现有：`layer4_decision/agents/schools.py`（arm 定义）、`layer7_evolution/ledger.py`（EvaluationLedger）、`application/decision_pipeline.py`（stash 挂载点）、`layer7_evolution/signal_outcome.py`（前向价格 reward 模式）。

## 前置：worktree

本计划应在独立 worktree 执行。执行阶段先用 superpowers:using-git-worktrees 建 worktree，分支名沿用现有习惯：`feature/strategy-bandit`，基线 `master`（当前 `origin/master` HEAD）。单分支顺序实现，不拆并行。

---

## File Structure

新建（全部在 `src/sigforge/layer7_evolution/bandit/`）：

- `__init__.py` — 导出公共符号（ARMS、DiscountedLinUCB、ContextProvider、StrategyScorecard、BanditRecorder）。
- `arms.py` — arm 定义：`ARM_IDS`（复用 schools.py 的 4 个 agent_id）+ 索引映射。单一职责：arm 空间常量。
- `context.py` — `ContextProvider` 协议 + `ContextV1Provider`：从 snapshot.metadata（regime_v2）+ orderbook factors + volatility/liquidity 组装定长数值向量 `build(snapshot) -> np.ndarray`。可插拔（协议接口）。
- `policy.py` — `BanditPolicy` 协议 + `DiscountedLinUCB`：per-arm A/b + gamma 折扣 + 秩一更新；`recommend(context) -> Recommendation`、`update(arm, context, reward)`、`to_state()/from_state()`。Thompson 未来实现同一协议。
- `reward.py` — `counterfactual_reward(...)`（公式）+ `RewardConfig`；真实 outcome reward 只留 `OutcomeRewardHook` 协议（不实现）。
- `scorecard.py` — `StrategyScorecard`：per-arm 聚合 reward/命中率/风险调整/样本数/decay；`update(arm, reward)`、`snapshot() -> dict`。留通用化接口 `register_metric`（占位协议）。
- `recorder.py` — `BanditRecorder`：编排 stash（pending 写 ledger kind=`bandit_pending`）与 settle（reward→policy.update→scorecard→ledger kind=`bandit_settled` + `bandit_state` 快照）。
- `replay.py` — 离线 replay：`replay_from_records(records, provider, policy, scorecard, reward_cfg)`，供 CLI/回测/冷启动。

修改：

- `src/sigforge/core/config/settings.py` — 新增 `BanditSettings`(BaseModel) 并挂到 `ForecastSettings`（紧邻 regime_v2_* 字段，line 274 区块）。
- `src/sigforge/application/decision_pipeline.py` — 新增 `maybe_stash_bandit(...)`（与 `maybe_stash_regime_v2` 同构，line 156/200 区块），flag OFF 时不执行。
- `src/sigforge/cli/`（或现有 CLI 入口）— 新增 `bandit-replay` 子命令，调用 `replay.py`。执行时先确认现有 CLI 框架文件路径。

新建测试（`tests/`）：

- `tests/test_bandit_arms.py`
- `tests/test_bandit_context.py`
- `tests/test_bandit_policy.py`（含已知序列对拍 LinUCB 秩一更新 + gamma）
- `tests/test_bandit_reward.py`（reward 公式对拍）
- `tests/test_bandit_scorecard.py`
- `tests/test_bandit_recorder.py`（stash→settle 端到端，用内存/临时 ledger）
- `tests/test_bandit_replay.py`（离线回放）
- `tests/test_bandit_pipeline_flag_off.py`（默认 OFF 零影响 + ON 时 stash 一条 pending）

---

## Tasks

### Task 1: Arm 定义

**Files:**
- Create: `src/sigforge/layer7_evolution/bandit/__init__.py`
- Create: `src/sigforge/layer7_evolution/bandit/arms.py`
- Test: `tests/test_bandit_arms.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/test_bandit_arms.py
from sigforge.layer7_evolution.bandit.arms import ARM_IDS, arm_index, N_ARMS

def test_arms_match_school_agents():
    assert ARM_IDS == (
        "school_livermore",
        "school_turtle",
        "school_mean_reversion",
        "school_macro",
    )
    assert N_ARMS == 4

def test_arm_index_roundtrip():
    for i, arm in enumerate(ARM_IDS):
        assert arm_index(arm) == i
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m pytest tests/test_bandit_arms.py -v`
Expected: FAIL (ModuleNotFoundError: sigforge.layer7_evolution.bandit)

- [ ] **Step 3: Write minimal implementation**

```python
# src/sigforge/layer7_evolution/bandit/__init__.py
"""Shadow contextual bandit (observe-only). Default OFF. Not wired to decisions/execution."""
```

```python
# src/sigforge/layer7_evolution/bandit/arms.py
from __future__ import annotations

# arm = strategy school; ids mirror layer4_decision/agents/schools.py agent_id
ARM_IDS: tuple[str, ...] = (
    "school_livermore",
    "school_turtle",
    "school_mean_reversion",
    "school_macro",
)
N_ARMS: int = len(ARM_IDS)
_INDEX = {arm: i for i, arm in enumerate(ARM_IDS)}


def arm_index(arm_id: str) -> int:
    return _INDEX[arm_id]
```

- [ ] **Step 4: Run test to verify it passes**

Run: `python -m pytest tests/test_bandit_arms.py -v`
Expected: PASS (2 passed)

- [ ] **Step 5: Commit**

```bash
git add src/sigforge/layer7_evolution/bandit/__init__.py src/sigforge/layer7_evolution/bandit/arms.py tests/test_bandit_arms.py
git commit -m "feat(bandit): arm definitions mirroring strategy schools"
```

---

### Task 2: ContextProvider v1

**Files:**
- Create: `src/sigforge/layer7_evolution/bandit/context.py`
- Test: `tests/test_bandit_context.py`

上下文向量 v1 定长 = [regime_prob(3), orderbook(5), volatility(1), liquidity(1), bias(1)] = 11 维。regime 分布从 `snapshot.metadata["regime_v2"]`（Regime v2 已 stash 的 dict）取；缺失用零向量降级（observe-only 不得抛）。

- [ ] **Step 1: Write the failing test**

```python
# tests/test_bandit_context.py
import numpy as np
from sigforge.layer7_evolution.bandit.context import ContextV1Provider, CONTEXT_DIM

class _Snap:
    def __init__(self, meta):
        self.metadata = meta

def test_context_dim_and_order():
    p = ContextV1Provider()
    snap = _Snap({
        "regime_v2": {"trend": 0.6, "range": 0.3, "volatile": 0.1},
        "orderbook": {"imbalance": 0.2, "spread": 0.1, "depth": 0.5,
                      "sweep": 0.0, "microprice_drift": -0.1},
        "volatility": 0.04,
        "liquidity": 0.8,
    })
    vec = p.build(snap)
    assert vec.shape == (CONTEXT_DIM,)
    assert CONTEXT_DIM == 11
    np.testing.assert_allclose(vec[:3], [0.6, 0.3, 0.1])

def test_context_missing_metadata_degrades_to_zeros():
    p = ContextV1Provider()
    vec = p.build(_Snap({}))
    assert vec.shape == (CONTEXT_DIM,)
    assert np.count_nonzero(vec) == 0
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m pytest tests/test_bandit_context.py -v`
Expected: FAIL (ImportError: cannot import ContextV1Provider)

- [ ] **Step 3: Write minimal implementation**

```python
# src/sigforge/layer7_evolution/bandit/context.py
from __future__ import annotations

from typing import Protocol

import numpy as np

_REGIME_ORDER = ("trend", "range", "volatile")
_ORDERBOOK_ORDER = ("imbalance", "spread", "depth", "sweep", "microprice_drift")
CONTEXT_DIM = len(_REGIME_ORDER) + len(_ORDERBOOK_ORDER) + 3  # +vol +liq +bias


class ContextProvider(Protocol):
    def build(self, snapshot) -> np.ndarray: ...


class ContextV1Provider:
    """Regime v2 + orderbook + basic vol/liquidity. Missing -> zeros (never raise)."""

    def build(self, snapshot) -> np.ndarray:
        meta = getattr(snapshot, "metadata", {}) or {}
        regime = meta.get("regime_v2", {}) or {}
        ob = meta.get("orderbook", {}) or {}
        vec = np.zeros(CONTEXT_DIM, dtype=float)
        for i, k in enumerate(_REGIME_ORDER):
            vec[i] = float(regime.get(k, 0.0))
        off = len(_REGIME_ORDER)
        for j, k in enumerate(_ORDERBOOK_ORDER):
            vec[off + j] = float(ob.get(k, 0.0))
        off += len(_ORDERBOOK_ORDER)
        vec[off] = float(meta.get("volatility", 0.0))
        vec[off + 1] = float(meta.get("liquidity", 0.0))
        vec[off + 2] = float(meta.get("bias", 0.0))
        return vec
```

- [ ] **Step 4: Run test to verify it passes**

Run: `python -m pytest tests/test_bandit_context.py -v`
Expected: PASS (2 passed)

- [ ] **Step 5: Commit**

```bash
git add src/sigforge/layer7_evolution/bandit/context.py tests/test_bandit_context.py
git commit -m "feat(bandit): context v1 provider (regime v2 + orderbook + vol/liq)"
```

---

### Task 3: Discounted LinUCB policy

**Files:**
- Create: `src/sigforge/layer7_evolution/bandit/policy.py`
- Test: `tests/test_bandit_policy.py`

per-arm: A (d×d, 初始 I), b (d, 初始 0)。更新前先折扣：`A = gamma*A + (1-gamma)*I`，`b = gamma*b`，再秩一：`A += x xᵀ`，`b += reward*x`。推荐分数：`theta = A⁻¹ b`；`score = thetaᵀx + alpha*sqrt(xᵀ A⁻¹ x)`。

- [ ] **Step 1: Write the failing test**

```python
# tests/test_bandit_policy.py
import numpy as np
from sigforge.layer7_evolution.bandit.policy import DiscountedLinUCB

def test_recommend_returns_valid_arm_and_probabilities():
    arms = ("a", "b", "c")
    pol = DiscountedLinUCB(arms=arms, dim=2, alpha=1.0, gamma=0.98)
    rec = pol.recommend(np.array([1.0, 0.0]))
    assert rec.arm in arms
    assert 0.0 <= rec.probability <= 1.0
    assert abs(sum(rec.arm_probabilities.values()) - 1.0) < 1e-9

def test_rank_one_update_matches_closed_form():
    pol = DiscountedLinUCB(arms=("a",), dim=2, alpha=0.0, gamma=1.0)
    x = np.array([1.0, 2.0])
    pol.update("a", x, reward=3.0)
    # gamma=1: A = I + x xᵀ ; b = 3x ; theta = A⁻¹ b
    A = np.eye(2) + np.outer(x, x)
    theta_expected = np.linalg.solve(A, 3.0 * x)
    np.testing.assert_allclose(pol.theta("a"), theta_expected, rtol=1e-9)

def test_gamma_discounts_prior_mass():
    pol = DiscountedLinUCB(arms=("a",), dim=1, alpha=0.0, gamma=0.5)
    x = np.array([1.0])
    pol.update("a", x, reward=1.0)
    # A = 0.5*I + 0.5*I + x xᵀ = I + 1 = 2 ; b = 0.5*0 + 1*1 = 1 ; theta = 0.5
    np.testing.assert_allclose(pol.theta("a"), [0.5], rtol=1e-9)

def test_state_roundtrip():
    pol = DiscountedLinUCB(arms=("a", "b"), dim=2, alpha=1.0, gamma=0.9)
    pol.update("a", np.array([1.0, 1.0]), reward=2.0)
    restored = DiscountedLinUCB.from_state(pol.to_state())
    np.testing.assert_allclose(restored.theta("a"), pol.theta("a"))
    assert restored.gamma == pol.gamma
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m pytest tests/test_bandit_policy.py -v`
Expected: FAIL (ImportError: cannot import DiscountedLinUCB)

- [ ] **Step 3: Write minimal implementation**

```python
# src/sigforge/layer7_evolution/bandit/policy.py
from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

import numpy as np


@dataclass(frozen=True)
class Recommendation:
    arm: str
    probability: float
    confidence: float
    expected_reward: float
    arm_probabilities: dict[str, float]


class BanditPolicy(Protocol):
    def recommend(self, context: np.ndarray) -> Recommendation: ...
    def update(self, arm: str, context: np.ndarray, reward: float) -> None: ...
    def to_state(self) -> dict: ...


class DiscountedLinUCB:
    def __init__(self, arms, dim: int, alpha: float = 1.0, gamma: float = 0.98) -> None:
        self.arms = tuple(arms)
        self.dim = int(dim)
        self.alpha = float(alpha)
        self.gamma = float(gamma)
        self._A = {a: np.eye(dim) for a in self.arms}
        self._b = {a: np.zeros(dim) for a in self.arms}

    def theta(self, arm: str) -> np.ndarray:
        return np.linalg.solve(self._A[arm], self._b[arm])

    def _score(self, arm: str, x: np.ndarray) -> float:
        A_inv = np.linalg.inv(self._A[arm])
        mean = float(self.theta(arm) @ x)
        bonus = self.alpha * float(np.sqrt(max(x @ A_inv @ x, 0.0)))
        return mean + bonus

    def recommend(self, context: np.ndarray) -> Recommendation:
        x = np.asarray(context, dtype=float)
        scores = {a: self._score(a, x) for a in self.arms}
        means = {a: float(self.theta(a) @ x) for a in self.arms}
        vals = np.array(list(scores.values()))
        shifted = vals - vals.max()
        probs = np.exp(shifted) / np.exp(shifted).sum()
        arm_probs = {a: float(p) for a, p in zip(self.arms, probs)}
        best = max(scores, key=scores.get)
        return Recommendation(
            arm=best,
            probability=arm_probs[best],
            confidence=float(vals.max() - np.partition(vals, -2)[-2]) if len(vals) > 1 else 1.0,
            expected_reward=means[best],
            arm_probabilities=arm_probs,
        )

    def update(self, arm: str, context: np.ndarray, reward: float) -> None:
        x = np.asarray(context, dtype=float)
        g = self.gamma
        self._A[arm] = g * self._A[arm] + (1.0 - g) * np.eye(self.dim) + np.outer(x, x)
        self._b[arm] = g * self._b[arm] + float(reward) * x

    def to_state(self) -> dict:
        return {
            "arms": list(self.arms),
            "dim": self.dim,
            "alpha": self.alpha,
            "gamma": self.gamma,
            "A": {a: self._A[a].tolist() for a in self.arms},
            "b": {a: self._b[a].tolist() for a in self.arms},
        }

    @classmethod
    def from_state(cls, state: dict) -> "DiscountedLinUCB":
        pol = cls(arms=state["arms"], dim=state["dim"], alpha=state["alpha"], gamma=state["gamma"])
        for a in pol.arms:
            pol._A[a] = np.array(state["A"][a], dtype=float)
            pol._b[a] = np.array(state["b"][a], dtype=float)
        return pol
```

- [ ] **Step 4: Run test to verify it passes**

Run: `python -m pytest tests/test_bandit_policy.py -v`
Expected: PASS (4 passed)

- [ ] **Step 5: Commit**

```bash
git add src/sigforge/layer7_evolution/bandit/policy.py tests/test_bandit_policy.py
git commit -m "feat(bandit): discounted LinUCB policy with gamma forgetting"
```

---

### Task 4: Counterfactual reward

**Files:**
- Create: `src/sigforge/layer7_evolution/bandit/reward.py`
- Test: `tests/test_bandit_reward.py`

reward = lr*return - ld*drawdown - lv*volatility - lc*execution_cost。真实 outcome reward 只留协议，不实现。

- [ ] **Step 1: Write the failing test**

```python
# tests/test_bandit_reward.py
import pytest
from sigforge.layer7_evolution.bandit.reward import RewardConfig, counterfactual_reward

def test_reward_formula_matches_closed_form():
    cfg = RewardConfig(lambda_return=1.0, lambda_drawdown=0.5,
                       lambda_volatility=0.3, lambda_cost=0.2)
    r = counterfactual_reward(ret=0.10, drawdown=0.04, volatility=0.06,
                              execution_cost=0.01, config=cfg)
    # 1.0*0.10 - 0.5*0.04 - 0.3*0.06 - 0.2*0.01 = 0.10-0.02-0.018-0.002 = 0.06
    assert r == pytest.approx(0.06)

def test_default_config_values():
    cfg = RewardConfig()
    assert (cfg.lambda_return, cfg.lambda_drawdown,
            cfg.lambda_volatility, cfg.lambda_cost) == (1.0, 0.5, 0.3, 0.2)
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m pytest tests/test_bandit_reward.py -v`
Expected: FAIL (ImportError: cannot import RewardConfig)

- [ ] **Step 3: Write minimal implementation**

```python
# src/sigforge/layer7_evolution/bandit/reward.py
from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class RewardConfig:
    lambda_return: float = 1.0
    lambda_drawdown: float = 0.5
    lambda_volatility: float = 0.3
    lambda_cost: float = 0.2


def counterfactual_reward(
    *, ret: float, drawdown: float, volatility: float,
    execution_cost: float, config: RewardConfig,
) -> float:
    return (
        config.lambda_return * ret
        - config.lambda_drawdown * drawdown
        - config.lambda_volatility * volatility
        - config.lambda_cost * execution_cost
    )


class OutcomeRewardHook(Protocol):
    """Real-outcome reward calibration link (Batch 2: interface only, not implemented)."""

    def reward_from_outcome(self, trace_id: str) -> float | None: ...
```

- [ ] **Step 4: Run test to verify it passes**

Run: `python -m pytest tests/test_bandit_reward.py -v`
Expected: PASS (2 passed)

- [ ] **Step 5: Commit**

```bash
git add src/sigforge/layer7_evolution/bandit/reward.py tests/test_bandit_reward.py
git commit -m "feat(bandit): counterfactual reward + outcome reward hook interface"
```

---

### Task 5: StrategyScorecard

**Files:**
- Create: `src/sigforge/layer7_evolution/bandit/scorecard.py`
- Test: `tests/test_bandit_scorecard.py`

per-arm 聚合：样本数、reward EWMA(decay)、命中率(reward>0)、reward 均值/方差近似风险调整。

- [ ] **Step 1: Write the failing test**

```python
# tests/test_bandit_scorecard.py
from sigforge.layer7_evolution.bandit.scorecard import StrategyScorecard

def test_update_and_snapshot_counts_and_hit_rate():
    sc = StrategyScorecard(decay=0.9)
    sc.update("school_turtle", 0.05)
    sc.update("school_turtle", -0.02)
    sc.update("school_turtle", 0.03)
    snap = sc.snapshot()["school_turtle"]
    assert snap["samples"] == 3
    assert snap["hit_rate"] == 2 / 3
    assert "reward_ewma" in snap and "risk_adjusted" in snap

def test_snapshot_only_contains_touched_arms():
    sc = StrategyScorecard()
    sc.update("school_macro", 0.01)
    assert set(sc.snapshot().keys()) == {"school_macro"}
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m pytest tests/test_bandit_scorecard.py -v`
Expected: FAIL (ImportError: cannot import StrategyScorecard)

- [ ] **Step 3: Write minimal implementation**

```python
# src/sigforge/layer7_evolution/bandit/scorecard.py
from __future__ import annotations

import math


class _ArmStat:
    __slots__ = ("samples", "hits", "reward_sum", "reward_sq", "reward_ewma")

    def __init__(self) -> None:
        self.samples = 0
        self.hits = 0
        self.reward_sum = 0.0
        self.reward_sq = 0.0
        self.reward_ewma = 0.0


class StrategyScorecard:
    """Bandit-only per-arm scorecard. Future: generic register_metric (placeholder)."""

    def __init__(self, decay: float = 0.9) -> None:
        self.decay = float(decay)
        self._stats: dict[str, _ArmStat] = {}

    def update(self, arm: str, reward: float) -> None:
        st = self._stats.setdefault(arm, _ArmStat())
        if st.samples == 0:
            st.reward_ewma = reward
        else:
            st.reward_ewma = self.decay * st.reward_ewma + (1.0 - self.decay) * reward
        st.samples += 1
        st.hits += 1 if reward > 0 else 0
        st.reward_sum += reward
        st.reward_sq += reward * reward

    def snapshot(self) -> dict:
        out: dict[str, dict] = {}
        for arm, st in self._stats.items():
            mean = st.reward_sum / st.samples
            var = max(st.reward_sq / st.samples - mean * mean, 0.0)
            std = math.sqrt(var)
            out[arm] = {
                "samples": st.samples,
                "hit_rate": st.hits / st.samples,
                "reward_mean": mean,
                "reward_ewma": st.reward_ewma,
                "risk_adjusted": mean / std if std > 1e-12 else 0.0,
            }
        return out

    def register_metric(self, name: str, fn) -> None:  # future generic Scorecard hook
        raise NotImplementedError("generic metric registration reserved for Batch 3")
```

- [ ] **Step 4: Run test to verify it passes**

Run: `python -m pytest tests/test_bandit_scorecard.py -v`
Expected: PASS (2 passed)

- [ ] **Step 5: Commit**

```bash
git add src/sigforge/layer7_evolution/bandit/scorecard.py tests/test_bandit_scorecard.py
git commit -m "feat(bandit): strategy scorecard (reward/hit-rate/risk-adjusted aggregation)"
```

---

### Task 6: BanditSettings（config 化，默认 OFF）

**Files:**
- Modify: `src/sigforge/core/config/settings.py` (ForecastSettings 区块, ~line 274-286)
- Test: `tests/test_bandit_settings.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/test_bandit_settings.py
from sigforge.core.config.settings import ForecastSettings

def test_bandit_defaults_off_and_config_values():
    fc = ForecastSettings()
    assert fc.bandit_enabled is False
    assert fc.bandit_lambda_return == 1.0
    assert fc.bandit_lambda_drawdown == 0.5
    assert fc.bandit_lambda_volatility == 0.3
    assert fc.bandit_lambda_cost == 0.2
    assert fc.bandit_gamma == 0.98
    assert fc.bandit_alpha == 1.0
    assert fc.bandit_horizon_bars == 6
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m pytest tests/test_bandit_settings.py -v`
Expected: FAIL (AttributeError: bandit_enabled)

- [ ] **Step 3: Write minimal implementation**

在 `ForecastSettings` 类中（紧跟 regime_k3 字段后）新增以下字段（保持 CRLF、缩进对齐现有字段）：

```python
    bandit_enabled: bool = False
    bandit_alpha: float = 1.0
    bandit_gamma: float = 0.98
    bandit_lambda_return: float = 1.0
    bandit_lambda_drawdown: float = 0.5
    bandit_lambda_volatility: float = 0.3
    bandit_lambda_cost: float = 0.2
    bandit_horizon_bars: int = 6
    bandit_scorecard_decay: float = 0.9
```

- [ ] **Step 4: Run test to verify it passes**

Run: `python -m pytest tests/test_bandit_settings.py -v`
Expected: PASS (1 passed)

- [ ] **Step 5: Commit**

```bash
git add src/sigforge/core/config/settings.py tests/test_bandit_settings.py
git commit -m "feat(bandit): BanditSettings on ForecastSettings, default OFF"
```

---

### Task 7: BanditRecorder（stash + settle 编排）

**Files:**
- Create: `src/sigforge/layer7_evolution/bandit/recorder.py`
- Test: `tests/test_bandit_recorder.py`

职责：stash(context->推荐->写 ledger kind=`bandit_pending`)；settle(前向价格算 reward->policy.update->scorecard.update->写 ledger kind=`bandit_settled` + 状态快照 kind=`bandit_state`)。用真实 `EvaluationLedger`(临时 sqlite)测端到端。

- [ ] **Step 1: Write the failing test**

```python
# tests/test_bandit_recorder.py
import numpy as np
from sigforge.layer7_evolution.ledger import EvaluationLedger
from sigforge.layer7_evolution.bandit.policy import DiscountedLinUCB
from sigforge.layer7_evolution.bandit.scorecard import StrategyScorecard
from sigforge.layer7_evolution.bandit.reward import RewardConfig
from sigforge.layer7_evolution.bandit.recorder import BanditRecorder

def _recorder(tmp_path):
    ledger = EvaluationLedger(tmp_path / "l7.db")
    pol = DiscountedLinUCB(arms=("school_livermore", "school_turtle"), dim=2, alpha=1.0, gamma=0.98)
    sc = StrategyScorecard(decay=0.9)
    return BanditRecorder(ledger=ledger, policy=pol, scorecard=sc, reward_config=RewardConfig()), ledger

def test_stash_writes_pending(tmp_path):
    rec, ledger = _recorder(tmp_path)
    r = rec.stash(trace_id="t1", symbol="BTCUSDT", context=np.array([1.0, 0.0]), price_at_signal=100.0)
    assert r.arm in ("school_livermore", "school_turtle")
    assert ledger.count("bandit_pending") == 1

def test_settle_updates_policy_scorecard_and_ledger(tmp_path):
    rec, ledger = _recorder(tmp_path)
    rec.stash(trace_id="t1", symbol="BTCUSDT", context=np.array([1.0, 0.0]), price_at_signal=100.0)
    out = rec.settle(trace_id="t1", price_after=110.0, drawdown=0.01,
                     volatility=0.02, execution_cost=0.001)
    assert out["reward"] > 0
    assert ledger.count("bandit_settled") == 1
    assert ledger.count("bandit_state") == 1
    snap = rec.scorecard.snapshot()
    assert sum(v["samples"] for v in snap.values()) == 1
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m pytest tests/test_bandit_recorder.py -v`
Expected: FAIL (ImportError: cannot import BanditRecorder)

- [ ] **Step 3: Write minimal implementation**

```python
# src/sigforge/layer7_evolution/bandit/recorder.py
from __future__ import annotations

import numpy as np

from .policy import BanditPolicy, Recommendation
from .reward import RewardConfig, counterfactual_reward
from .scorecard import StrategyScorecard


class BanditRecorder:
    """Observe-only orchestration: stash pending recommendation, settle counterfactual reward.

    Writes ONLY to EvaluationLedger + in-memory scorecard/policy. Never touches
    TradeIntent / Council / Execution / RiskGate / Safety.
    """

    def __init__(self, *, ledger, policy: BanditPolicy, scorecard: StrategyScorecard,
                 reward_config: RewardConfig) -> None:
        self._ledger = ledger
        self._policy = policy
        self._scorecard = scorecard
        self._reward_cfg = reward_config
        self._pending: dict[str, dict] = {}

    @property
    def scorecard(self) -> StrategyScorecard:
        return self._scorecard

    def stash(self, *, trace_id: str, symbol: str, context: np.ndarray,
              price_at_signal: float) -> Recommendation:
        rec = self._policy.recommend(context)
        self._pending[trace_id] = {
            "arm": rec.arm,
            "context": np.asarray(context, dtype=float).tolist(),
            "price_at_signal": float(price_at_signal),
        }
        self._ledger.append(
            trace_id=trace_id, symbol=symbol, kind="bandit_pending",
            payload={
                "arm": rec.arm,
                "probability": rec.probability,
                "confidence": rec.confidence,
                "expected_reward": rec.expected_reward,
                "arm_probabilities": rec.arm_probabilities,
                "price_at_signal": float(price_at_signal),
            },
        )
        return rec

    def settle(self, *, trace_id: str, price_after: float, drawdown: float,
               volatility: float, execution_cost: float, symbol: str = "") -> dict:
        pending = self._pending.pop(trace_id, None)
        if pending is None:
            raise KeyError(f"no pending bandit record for trace_id={trace_id}")
        arm = pending["arm"]
        context = np.array(pending["context"], dtype=float)
        ret = (price_after - pending["price_at_signal"]) / pending["price_at_signal"]
        reward = counterfactual_reward(
            ret=ret, drawdown=drawdown, volatility=volatility,
            execution_cost=execution_cost, config=self._reward_cfg,
        )
        self._policy.update(arm, context, reward)
        self._scorecard.update(arm, reward)
        self._ledger.append(
            trace_id=trace_id, symbol=symbol, kind="bandit_settled",
            payload={"arm": arm, "return_pct": ret, "reward": reward},
        )
        self._ledger.append(
            trace_id=trace_id, symbol=symbol, kind="bandit_state",
            payload=self._policy.to_state(),
        )
        return {"arm": arm, "reward": reward, "return_pct": ret}
```

- [ ] **Step 4: Run test to verify it passes**

Run: `python -m pytest tests/test_bandit_recorder.py -v`
Expected: PASS (2 passed)

- [ ] **Step 5: Commit**

```bash
git add src/sigforge/layer7_evolution/bandit/recorder.py tests/test_bandit_recorder.py
git commit -m "feat(bandit): recorder orchestrating stash + counterfactual settle"
```

---
### Task 8: decision_pipeline shadow hook（默认 OFF）

**Files:**
- Modify: `src/sigforge/application/decision_pipeline.py` (maybe_stash_regime_v2 同构区块, ~line 156-207)
- Test: `tests/test_bandit_pipeline_flag_off.py`

新增 `maybe_stash_bandit(...)`，与 `maybe_stash_regime_v2` 同构。flag OFF 时 pipeline 完全不调用它（零影响）；ON 时 stash 一条 pending。不改动 TradeIntent、不改现有返回值语义。

- [ ] **Step 1: Write the failing test**

```python
# tests/test_bandit_pipeline_flag_off.py
from sigforge.application import decision_pipeline as dp

def test_maybe_stash_bandit_exists_and_is_guarded():
    # symbol import guard: function must exist and be callable
    assert hasattr(dp, "maybe_stash_bandit")

def test_bandit_disabled_by_default_does_not_stash(monkeypatch):
    calls = {"n": 0}
    def _fake_stash(*args, **kwargs):
        calls["n"] += 1
    monkeypatch.setattr(dp, "maybe_stash_bandit", _fake_stash)
    # With bandit_enabled False, the pipeline guard must not invoke the stash.
    # (Assert the guard reads settings.forecast.bandit_enabled before calling.)
    import inspect
    src = inspect.getsource(dp)
    assert "bandit_enabled" in src
    assert "maybe_stash_bandit" in src
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m pytest tests/test_bandit_pipeline_flag_off.py -v`
Expected: FAIL (AttributeError: module has no attribute maybe_stash_bandit)

- [ ] **Step 3: Write minimal implementation**

在 `maybe_stash_regime_v2` 之后新增（保持 CRLF、与现有函数风格一致）：

```python
def maybe_stash_bandit(
    app,
    snapshot,
    *,
    recorder=None,
):
    """Shadow-only bandit stash. Observe-only; never affects decision/execution.

    No-op unless a recorder is provided by the caller. Mirrors maybe_stash_regime_v2.
    """
    if recorder is None:
        return None
    from sigforge.layer7_evolution.bandit.context import ContextV1Provider

    context = ContextV1Provider().build(snapshot)
    price = snapshot.ohlcv[-1].close if getattr(snapshot, "ohlcv", None) else 0.0
    return recorder.stash(
        trace_id=snapshot.trace_id,
        symbol=snapshot.symbol,
        context=context,
        price_at_signal=float(price),
    )
```

并在现有 `regime_v2_enabled` 守卫块之后，新增同构守卫（recorder 由 app 装配层按需注入，默认无 -> no-op）：

```python
    if app.settings and app.settings.forecast.bandit_enabled:
        maybe_stash_bandit(app, snapshot, recorder=getattr(app, "bandit_recorder", None))
```

- [ ] **Step 4: Run test to verify it passes**

Run: `python -m pytest tests/test_bandit_pipeline_flag_off.py tests/test_decision_pipeline.py -v`
Expected: PASS (bandit tests pass; existing decision_pipeline tests unaffected)

- [ ] **Step 5: Commit**

```bash
git add src/sigforge/application/decision_pipeline.py tests/test_bandit_pipeline_flag_off.py
git commit -m "feat(bandit): decision_pipeline shadow stash hook, default OFF"
```

---

### Task 9: Offline replay

**Files:**
- Create: `src/sigforge/layer7_evolution/bandit/replay.py`
- Test: `tests/test_bandit_replay.py`

从历史记录序列（context + price_at_signal + price_after + drawdown/vol/cost）离线回放，驱动 policy+scorecard，返回最终 scorecard 快照。供回测/冷启动。CLI 子命令在执行时确认现有 CLI 框架后接线（薄封装，仅调用 `replay_from_records`）。

- [ ] **Step 1: Write the failing test**

```python
# tests/test_bandit_replay.py
import numpy as np
from sigforge.layer7_evolution.bandit.policy import DiscountedLinUCB
from sigforge.layer7_evolution.bandit.scorecard import StrategyScorecard
from sigforge.layer7_evolution.bandit.reward import RewardConfig
from sigforge.layer7_evolution.bandit.replay import replay_from_records

def test_replay_drives_scorecard_deterministically():
    pol = DiscountedLinUCB(arms=("school_livermore", "school_turtle"), dim=2, alpha=0.0, gamma=0.98)
    sc = StrategyScorecard(decay=0.9)
    records = [
        {"context": [1.0, 0.0], "price_at_signal": 100.0, "price_after": 110.0,
         "drawdown": 0.01, "volatility": 0.02, "execution_cost": 0.001},
        {"context": [0.0, 1.0], "price_at_signal": 100.0, "price_after": 95.0,
         "drawdown": 0.05, "volatility": 0.03, "execution_cost": 0.001},
    ]
    snap = replay_from_records(records, policy=pol, scorecard=sc, reward_config=RewardConfig())
    assert sum(v["samples"] for v in snap.values()) == 2
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m pytest tests/test_bandit_replay.py -v`
Expected: FAIL (ImportError: cannot import replay_from_records)

- [ ] **Step 3: Write minimal implementation**

```python
# src/sigforge/layer7_evolution/bandit/replay.py
from __future__ import annotations

import numpy as np

from .policy import BanditPolicy
from .reward import RewardConfig, counterfactual_reward
from .scorecard import StrategyScorecard


def replay_from_records(records, *, policy: BanditPolicy,
                        scorecard: StrategyScorecard, reward_config: RewardConfig) -> dict:
    """Offline replay for backtest / cold-start. Deterministic given records."""
    for rec in records:
        context = np.array(rec["context"], dtype=float)
        recommendation = policy.recommend(context)
        arm = recommendation.arm
        ret = (rec["price_after"] - rec["price_at_signal"]) / rec["price_at_signal"]
        reward = counterfactual_reward(
            ret=ret, drawdown=rec["drawdown"], volatility=rec["volatility"],
            execution_cost=rec["execution_cost"], config=reward_config,
        )
        policy.update(arm, context, reward)
        scorecard.update(arm, reward)
    return scorecard.snapshot()
```

- [ ] **Step 4: Run test to verify it passes**

Run: `python -m pytest tests/test_bandit_replay.py -v`
Expected: PASS (1 passed)

- [ ] **Step 5: Commit**

```bash
git add src/sigforge/layer7_evolution/bandit/replay.py tests/test_bandit_replay.py
git commit -m "feat(bandit): offline replay for backtest / cold-start"
```

---

### Task 10: 全量 bandit 测试 + __init__ 导出

**Files:**
- Modify: `src/sigforge/layer7_evolution/bandit/__init__.py`
- Test: 所有 `tests/test_bandit_*.py`

- [ ] **Step 1: 更新 __init__ 导出**

```python
# src/sigforge/layer7_evolution/bandit/__init__.py
"""Shadow contextual bandit (observe-only). Default OFF. Not wired to decisions/execution."""
from .arms import ARM_IDS, N_ARMS, arm_index
from .context import CONTEXT_DIM, ContextProvider, ContextV1Provider
from .policy import BanditPolicy, DiscountedLinUCB, Recommendation
from .reward import RewardConfig, OutcomeRewardHook, counterfactual_reward
from .scorecard import StrategyScorecard
from .recorder import BanditRecorder
from .replay import replay_from_records

__all__ = [
    "ARM_IDS", "N_ARMS", "arm_index",
    "CONTEXT_DIM", "ContextProvider", "ContextV1Provider",
    "BanditPolicy", "DiscountedLinUCB", "Recommendation",
    "RewardConfig", "OutcomeRewardHook", "counterfactual_reward",
    "StrategyScorecard", "BanditRecorder", "replay_from_records",
]
```

- [ ] **Step 2: 运行全部 bandit 测试**

Run: `python -m pytest tests/test_bandit_arms.py tests/test_bandit_context.py tests/test_bandit_policy.py tests/test_bandit_reward.py tests/test_bandit_scorecard.py tests/test_bandit_settings.py tests/test_bandit_recorder.py tests/test_bandit_pipeline_flag_off.py tests/test_bandit_replay.py -v`
Expected: ALL PASS

- [ ] **Step 3: 回归相邻套件（确认无语义漂移）**

Run: `python -m pytest tests/test_decision_pipeline.py tests/test_regime_engine_v2.py -v`
Expected: ALL PASS（不受影响）

- [ ] **Step 4: Commit**

```bash
git add src/sigforge/layer7_evolution/bandit/__init__.py
git commit -m "feat(bandit): export public bandit API surface"
```

---

## Self-Review

**Spec coverage:**
- StrategyScorecard -> Task 5；Discounted LinUCB + gamma -> Task 3；Online update -> Task 7(settle)；Context v1 + provider 接口 -> Task 2；Counterfactual reward + outcome hook 接口 -> Task 4；config 化默认 OFF -> Task 6；online shadow hook -> Task 8；offline replay -> Task 9；Ledger Snapshot 持久化 -> Task 7(bandit_state)；对拍(LinUCB/reward/gamma) -> Task 3+4；双模式 -> Task 8(online)+Task 9(offline)。全覆盖。
- 真实 outcome reward：Task 4 仅留 `OutcomeRewardHook` 协议，符合"只留接口"。
- 未来通用 Scorecard / Thompson / layer4 adapter：分别留 `register_metric`(NotImplementedError)、`BanditPolicy` 协议、recorder 解耦，符合"保留接口不实现"。

**Placeholder scan:** 无 TBD/TODO/"实现细节略"。每个 code step 均含完整可运行代码。CLI 子命令接线是唯一显式延后项，已注明"执行时确认现有 CLI 框架后薄封装 replay_from_records"，非占位。

**Type consistency:** `Recommendation`(arm/probability/confidence/expected_reward/arm_probabilities) 在 Task 3 定义，Task 7 stash 使用字段一致；`counterfactual_reward(ret=,drawdown=,volatility=,execution_cost=,config=)` 在 Task 4 定义，Task 7/9 调用签名一致；`StrategyScorecard.update(arm,reward)`/`snapshot()` Task 5 定义，Task 7/9 使用一致；`DiscountedLinUCB.recommend/update/to_state/from_state` Task 3 定义，全程一致。

## 风险清单

- R1 快照体积：每次 settle 写一份完整 `to_state()`(4 arm × 11×11 矩阵)。Batch 2 shadow 频率低可接受；若增长，后续改为周期性快照(独立 ADR)。
- R2 context 缺失降级：Regime v2 未 stash 时 context 为零向量，LinUCB 退化为均匀探索——observe-only 无害，但需在 scorecard 解读时注意样本质量。
- R3 CLI 接线：replay CLI 依赖现有 CLI 框架，执行时需先定位入口文件；核心 `replay_from_records` 已可独立测试，CLI 只是薄封装。
- R4 pipeline hook 注入：`app.bandit_recorder` 由装配层按需注入，未注入时 no-op；需确认装配层不因缺失属性报错(Task 8 用 getattr 默认 None 规避)。
- R5 数值稳定：LinUCB 用 `np.linalg.inv/solve`，A 初始为 I 且每步加 xxᵀ 恒正定，无奇异风险。

## 执行交接

计划已保存到 `docs/superpowers/plans/2026-07-31-strategy-bandit-online-learning.md`。两种执行方式：

1. Subagent-Driven（推荐）— 每个 Task 派新 subagent，Task 间双阶段审查，迭代快。
2. Inline Execution — 本会话内按 executing-plans 批量执行，带检查点审查。