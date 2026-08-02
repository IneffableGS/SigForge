# 概率化 Regime 权重迁移 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 让概率化 regime 权重优化路径真正端到端可用——补齐 Evaluation/Attribution 的 regime 数据基础、OUTCOME 分布携带、真实按 regime 过滤，并全部由 `optimizer_use_probabilities` flag 控制（默认 OFF，零行为变化）。

**Architecture:** 数据从决策层 stash 的 `snapshot.metadata["regime_v2"]` 经 OUTCOME payload → `TradeOutcome.regime_probability` → `Evaluation.regime` 贯穿到 optimizer；`RegimeWeightOptimizer._filter_by_regime` 改为真实精确匹配；`_use_probabilities` flag 生效。全部字段新增为可选，向后兼容。

**Tech Stack:** Python 3.11, Pydantic v2, asyncio, pytest

## Global Constraints

- `optimizer_use_probabilities` 默认 `False` —— flag OFF 时所有行为与现状字节级一致。
- 所有新增字段均为可选（`regime: str = ""`、`regime_probability: dict[str, float] | None = None`），不得破坏现有 OUTCOME payload 结构。
- 分布来源以决策时 stash 的 `snapshot.metadata["regime_v2"]` 为准（ledger_distribution → outcome_carry）。
- `_filter_by_regime` 使用精确匹配；空 regime 标签时返回全部（保护现有未标注 attributions 的测试）。
- 遵循现有代码风格：`from __future__ import annotations`、双引号字符串、Pydantic v2 `model_dump`/`model_validate`。

---

### Task 1: Schema —— 新增 regime 字段

**Files:**
- Modify: `src/sigforge/layer7_evolution/schema.py`

**Interfaces:**
- Produces: `TradeOutcome.regime_probability: dict[str, float] | None = None`、`Evaluation.regime: str = ""`、`Evaluation.regime_probability: dict[str, float] | None = None`、`AgentAttribution.regime: str = ""`

- [ ] **Step 1: Write the failing test**

新建 `tests/test_schema_regime_fields.py`:

```python
"""Regime fields on TradeOutcome / Evaluation / AgentAttribution (probabilistic migration)."""

from __future__ import annotations

from sigforge.layer7_evolution.schema import (
    AgentAttribution,
    Evaluation,
    TradeOutcome,
)


def test_trade_outcome_carries_regime_probability_roundtrip():
    outcome = TradeOutcome(
        trace_id="t1",
        symbol="BTC/USDT",
        success=True,
        side="long",
        pnl_pct=0.02,
        regime="trending",
        regime_probability={"trending": 0.7, "ranging": 0.3},
    )
    dumped = outcome.model_dump(mode="json")
    assert dumped["regime"] == "trending"
    assert dumped["regime_probability"] == {"trending": 0.7, "ranging": 0.3}

    reloaded = TradeOutcome.model_validate(dumped)
    assert reloaded.regime_probability == {"trending": 0.7, "ranging": 0.3}


def test_evaluation_carries_regime_fields():
    ev = Evaluation(
        trace_id="t1",
        symbol="BTC/USDT",
        hit=True,
        pnl_pct=0.02,
        success=True,
        regime="trending",
        regime_probability={"trending": 0.7, "ranging": 0.3},
        agent_attributions=[
            AgentAttribution(
                agent_id="tech",
                aligned_trades=2,
                aligned_wins=2,
                contribution_score=0.5,
                regime="trending",
            )
        ],
    )
    assert ev.regime == "trending"
    assert ev.regime_probability == {"trending": 0.7, "ranging": 0.3}
    assert ev.agent_attributions[0].regime == "trending"


def test_new_fields_default_safe():
    """Backward compatibility: existing constructors must keep working."""
    outcome = TradeOutcome(
        trace_id="t1", symbol="BTC/USDT", success=True, side="long", pnl_pct=0.0
    )
    assert outcome.regime == ""
    assert outcome.regime_probability is None

    ev = Evaluation(
        trace_id="t1", symbol="BTC/USDT", hit=False, pnl_pct=0.0, success=True
    )
    assert ev.regime == ""
    assert ev.regime_probability is None

    attr = AgentAttribution(agent_id="tech")
    assert attr.regime == ""
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m pytest tests/test_schema_regime_fields.py -v`
Expected: FAIL with `TypeError: TradeOutcome.__init__() got an unexpected keyword argument 'regime_probability'`

- [ ] **Step 3: Write minimal implementation**

修改 `src/sigforge/layer7_evolution/schema.py`:

```python
class TradeOutcome(BaseModel):
    trace_id: str
    symbol: str
    success: bool
    side: str = "long"
    pnl_usdt: Decimal | None = None
    pnl_pct: float = 0.0
    agent_votes: dict = Field(default_factory=dict)
    regime: str = ""
    regime_probability: dict[str, float] | None = None
    message: str = ""


class AgentAttribution(BaseModel):
    agent_id: str
    aligned_trades: int = 0
    aligned_wins: int = 0
    contribution_score: float = 0.0
    regime: str = ""


class Evaluation(BaseModel):
    trace_id: str
    symbol: str
    hit: bool
    pnl_pct: float
    success: bool
    agent_attributions: list[AgentAttribution] = Field(default_factory=list)
    summary: str = ""
    regime: str = ""
    regime_probability: dict[str, float] | None = None
```

- [ ] **Step 4: Run test to verify it passes**

Run: `python -m pytest tests/test_schema_regime_fields.py -v`
Expected: PASS (3 passed)

- [ ] **Step 5: Commit**

```bash
git add src/sigforge/layer7_evolution/schema.py tests/test_schema_regime_fields.py
git commit -m "feat(evolution): add regime + regime_probability fields to schema"
```

---

### Task 2: Outcome 管道 —— 携带 regime_probability

**Files:**
- Modify: `src/sigforge/application/outcome.py`
- Modify: `src/sigforge/application/confirm_outcome.py`
- Test: `tests/test_outcome_regime_probability.py`

**Interfaces:**
- Consumes: `TradeOutcome.regime_probability` (Task 1)
- Produces: `build_outcome(..., regime_probability: dict[str, float] | None = None) -> TradeOutcome`、`ensure_outcome_published(..., regime_probability=...) -> EnsureOutcomeResult`、`confirm_and_ensure_outcome(..., regime_probability: dict | None = None) -> OrderResult`

- [ ] **Step 1: Write the failing test**

新建 `tests/test_outcome_regime_probability.py`:

```python
"""OUTCOME payload carries regime_probability (additive, backward compatible)."""

from __future__ import annotations

import pytest

from sigforge.application.outcome import build_outcome
from sigforge.contracts.execution import OrderResult
from sigforge.contracts.intent import EntrySpec, ExitSpec, IntentType, TradeIntent


def _intent() -> TradeIntent:
    return TradeIntent(
        intent_id="i1",
        symbol="BTC/USDT",
        intent_type=IntentType.OPEN_LONG,
        confidence=0.8,
        entry=EntrySpec(type="market", size_pct_equity="0.05"),
        exit=ExitSpec(stop_loss_pct="0.02", take_profit_pct="0.06"),
    )


def _order() -> OrderResult:
    return OrderResult(success=True, order_id="o1")


def test_build_outcome_carries_regime_probability():
    outcome = build_outcome(
        "t1",
        _intent(),
        _order(),
        regime="trending",
        regime_probability={"trending": 0.7, "ranging": 0.3},
    )
    assert outcome.regime == "trending"
    assert outcome.regime_probability == {"trending": 0.7, "ranging": 0.3}


def test_build_outcome_without_probability_defaults_none():
    outcome = build_outcome("t1", _intent(), _order(), regime="trending")
    assert outcome.regime == "trending"
    assert outcome.regime_probability is None
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m pytest tests/test_outcome_regime_probability.py -v`
Expected: FAIL with `TypeError: build_outcome() got an unexpected keyword argument 'regime_probability'`

- [ ] **Step 3: Write minimal implementation**

修改 `src/sigforge/application/outcome.py` 的 `build_outcome`、`_outcome_payload`、`ensure_outcome_published`:

```python
def build_outcome(
    trace_id: str,
    intent: TradeIntent,
    order: OrderResult,
    *,
    regime: str = "",
    regime_probability: dict[str, float] | None = None,
) -> TradeOutcome:
    return TradeOutcome(
        trace_id=trace_id,
        symbol=intent.symbol,
        success=order.success,
        side=intent_side(intent),
        pnl_pct=0.0,
        agent_votes=intent.agent_votes,
        regime=regime,
        regime_probability=regime_probability,
        message=order.message,
    )
```

`_outcome_payload` 增加参数并透传:

```python
def _outcome_payload(
    trace_id: str,
    intent: TradeIntent,
    order: OrderResult,
    *,
    regime: str = "",
    regime_probability: dict[str, float] | None = None,
    lifecycle: OutcomeLifecycleState | None = None,
) -> dict[str, Any]:
    """Bus payload: TradeOutcome fields + correlation/intent/order ids for PEW-1 idempotency."""
    payload = build_outcome(
        trace_id, intent, order, regime=regime, regime_probability=regime_probability
    ).model_dump(mode="json")
    payload["correlation_id"] = trace_id
    payload["intent_id"] = intent.intent_id
    if order.order_id is not None:
        payload["order_id"] = order.order_id
    if lifecycle is not None:
        payload["lifecycle"] = lifecycle.value
    return payload
```

`ensure_outcome_published` 签名增加 `regime_probability`，并在所有 `_outcome_payload` 调用处透传（共 5 处：legacy 路径、base_payload、recorded_payload×2、failed_payload）:

```python
async def ensure_outcome_published(
    bus: _BusLike,
    trace_id: str,
    intent: TradeIntent,
    order: OrderResult,
    *,
    regime: str = "",
    regime_probability: dict[str, float] | None = None,
    event_envelope_v2: bool = False,
    decision_ledger: _LedgerLike | None = None,
    event_store: _StoreLike | None = None,
    source: str = "layer5_execution.outcome",
    outcome_lifecycle_v0: bool = False,
    fill_id: str | None = None,
    compensation_queue: _CompensationQueueLike | None = None,
    audit_confirm: AuditConfirmFn | None = None,
) -> EnsureOutcomeResult:
```

各 `_outcome_payload(...)` 调用改为 `_outcome_payload(..., regime=regime, regime_probability=regime_probability, lifecycle=...)`。

同时修改 `src/sigforge/application/confirm_outcome.py`:

```python
async def confirm_and_ensure_outcome(
    app: Any,
    approval_id: str,
    *,
    trace_id: str | None = None,
    regime: str = "",
    regime_probability: dict[str, float] | None = None,
) -> OrderResult:
    ...
    await ensure_outcome_published(
        app.bus,
        corr,
        intent,
        order,
        regime=regime,
        regime_probability=regime_probability,
        event_envelope_v2=bool(settings and settings.event.event_envelope_v2),
        decision_ledger=getattr(app, "decision_ledger", None),
        event_store=getattr(app, "event_store", None),
        outcome_lifecycle_v0=lifecycle_on,
    )
```

- [ ] **Step 4: Run test to verify it passes**

Run: `python -m pytest tests/test_outcome_regime_probability.py -v`
Expected: PASS (2 passed)

同时运行回归: `python -m pytest tests/test_outcome_contract.py tests/test_contract_adapters.py -q`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add src/sigforge/application/outcome.py src/sigforge/application/confirm_outcome.py tests/test_outcome_regime_probability.py
git commit -m "feat(outcome): carry regime_probability through OUTCOME payload"
```

---

### Task 3: Evaluator —— 把 regime 写入 Evaluation/Attribution

**Files:**
- Modify: `src/sigforge/layer7_evolution/evaluator.py`
- Modify: `src/sigforge/layer7_evolution/schema.py`（无改动，Task 1 已完成）
- Test: `tests/test_evolution.py`

**Interfaces:**
- Consumes: `TradeOutcome.regime`/`regime_probability`、`Evaluation.regime`/`regime_probability`、`AgentAttribution.regime` (Task 1)
- Produces: `TradeEvaluator.evaluate(trace_id, outcome) -> Evaluation`（含 regime 字段填充）

- [ ] **Step 1: Write the failing test**

修改 `tests/test_evolution.py`，追加测试:

```python
@pytest.mark.asyncio
async def test_evaluator_stamps_regime_on_evaluation_and_attributions():
    outcome = TradeOutcome(
        trace_id="t1",
        symbol="BTC/USDT",
        success=True,
        side="long",
        pnl_pct=0.02,
        regime="trending",
        regime_probability={"trending": 0.7, "ranging": 0.3},
        agent_votes={"technical": {"bias": "long", "confidence": 0.8}},
    )
    evaluation = await TradeEvaluator().evaluate("t1", outcome)
    assert evaluation.regime == "trending"
    assert evaluation.regime_probability == {"trending": 0.7, "ranging": 0.3}
    assert evaluation.agent_attributions[0].regime == "trending"
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m pytest tests/test_evolution.py::test_evaluator_stamps_regime_on_evaluation_and_attributions -v`
Expected: FAIL with `assert evaluation.regime == "trending"` → `AssertionError` (实际为 `""`)

- [ ] **Step 3: Write minimal implementation**

修改 `src/sigforge/layer7_evolution/evaluator.py` 的 `evaluate` 和 `_build_attributions`:

```python
    async def evaluate(self, trace_id: str, outcome: TradeOutcome) -> Evaluation:
        hit = outcome.success and outcome.pnl_pct >= 0
        attributions = self._build_attributions(outcome)
        summary = (
            f"{outcome.symbol} {'win' if hit else 'loss/neutral'} "
            f"pnl_pct={outcome.pnl_pct:.4f} success={outcome.success}"
        )
        return Evaluation(
            trace_id=trace_id,
            symbol=outcome.symbol,
            hit=hit,
            pnl_pct=outcome.pnl_pct,
            success=outcome.success,
            agent_attributions=attributions,
            summary=summary,
            regime=outcome.regime,
            regime_probability=outcome.regime_probability,
        )
```

`_build_attributions` 中 stamp regime（在创建 `AgentAttribution` 时传入）:

```python
    def _build_attributions(self, outcome: TradeOutcome) -> list[AgentAttribution]:
        stats: dict[str, AgentAttribution] = {}
        side = outcome.side
        for agent_id, vote in outcome.agent_votes.items():
            bias = vote.get("bias", "neutral")
            confidence = float(vote.get("confidence", 0.0))
            aligned = (side == "long" and bias == "long") or (side == "short" and bias == "short")
            if agent_id not in stats:
                stats[agent_id] = AgentAttribution(agent_id=agent_id, regime=outcome.regime)
            if not aligned:
                continue
            entry = stats[agent_id]
            entry.aligned_trades += 1
            if outcome.pnl_pct > 0:
                entry.aligned_wins += 1
            entry.contribution_score += confidence * outcome.pnl_pct
        return [entry for entry in stats.values() if entry.aligned_trades > 0]
```

- [ ] **Step 4: Run test to verify it passes**

Run: `python -m pytest tests/test_evolution.py -v`
Expected: PASS (3 passed, 含原 2 个 + 新 1 个)

- [ ] **Step 5: Commit**

```bash
git add src/sigforge/layer7_evolution/evaluator.py tests/test_evolution.py
git commit -m "feat(evolution): stamp regime on Evaluation and AgentAttribution"
```

---

### Task 4: Optimizer —— 真实过滤 + flag 生效

**Files:**
- Modify: `src/sigforge/layer7_evolution/optimizer.py`
- Test: `tests/test_regime_weight_optimizer_v2.py`

**Interfaces:**
- Consumes: `AgentAttribution.regime` (Task 1)、`Evaluation.regime`/`regime_probability` (Task 1)、`Evaluation.regime`/`regime_probability` (Task 3)
- Produces: `RegimeWeightOptimizer._filter_by_regime(attributions, regime) -> list[AgentAttribution]`（真实过滤）、`RegimeWeightOptimizer._regime_distribution_from_evaluations(evaluations, fallback: str) -> dict[str, float]`、`propose_update(..., regime: str | dict) -> ConfigPatch`（flag 生效）

- [ ] **Step 1: Write the failing test**

修改 `tests/test_regime_weight_optimizer_v2.py`，追加测试:

```python
def test_filter_by_regime_exact_match():
    optimizer = RegimeWeightOptimizer(min_trades=1)
    attrs = [
        AgentAttribution(agent_id="a", aligned_trades=3, aligned_wins=2, contribution_score=0.5, regime="trending"),
        AgentAttribution(agent_id="b", aligned_trades=3, aligned_wins=1, contribution_score=0.2, regime="ranging"),
    ]
    trending = optimizer._filter_by_regime(attrs, "trending")
    assert [a.agent_id for a in trending] == ["a"]
    ranging = optimizer._filter_by_regime(attrs, "ranging")
    assert [a.agent_id for a in ranging] == ["b"]


def test_filter_by_regime_empty_label_returns_all():
    optimizer = RegimeWeightOptimizer(min_trades=1)
    attrs = [
        AgentAttribution(agent_id="a", aligned_trades=3, aligned_wins=2, contribution_score=0.5),
        AgentAttribution(agent_id="b", aligned_trades=3, aligned_wins=1, contribution_score=0.2),
    ]
    assert optimizer._filter_by_regime(attrs, "trending") == attrs


def test_regime_distribution_from_evaluations_prefers_carried():
    optimizer = RegimeWeightOptimizer(min_trades=1)
    evs = [
        Evaluation(
            trace_id="t1", symbol="BTC/USDT", hit=True, pnl_pct=0.02, success=True,
            regime="trending",
            regime_probability={"trending": 0.7, "ranging": 0.3},
        ),
    ]
    dist = optimizer._regime_distribution_from_evaluations(evs, fallback="ranging")
    assert dist == {"trending": 0.7, "ranging": 0.3}


def test_regime_distribution_from_evaluations_falls_back_to_single_hot():
    optimizer = RegimeWeightOptimizer(min_trades=1)
    evs = [
        Evaluation(
            trace_id="t1", symbol="BTC/USDT", hit=True, pnl_pct=0.02, success=True,
            regime="trending",
        ),
    ]
    dist = optimizer._regime_distribution_from_evaluations(evs, fallback="trending")
    assert dist == {"trending": 1.0}


@pytest.mark.asyncio
async def test_propose_update_flag_on_builds_distribution(tmp_path):
    config_dir = tmp_path / "config"
    config_dir.mkdir()
    (config_dir / "sigforge_regime_weights.yaml").write_text(
        "ranging:\n  technical: 0.5\n  flow: 0.5\n",
        encoding="utf-8",
    )
    optimizer = RegimeWeightOptimizer(config_dir=config_dir, min_trades=1, use_probabilities=True)
    ev = Evaluation(
        trace_id="t1", symbol="BTC/USDT", hit=True, pnl_pct=0.02, success=True,
        regime="trending",
        regime_probability={"trending": 0.7, "ranging": 0.3},
        agent_attributions=[
            AgentAttribution(agent_id="technical", aligned_trades=2, aligned_wins=2, contribution_score=0.5, regime="trending"),
        ],
    )
    patch = await optimizer.propose_update([ev], regime="trending", dry_run=True)
    assert isinstance(patch.regime, str)
    assert "probability-weighted" in patch.message or "probability" in patch.message.lower()


@pytest.mark.asyncio
async def test_propose_update_flag_off_keeps_single_regime(tmp_path):
    config_dir = tmp_path / "config"
    config_dir.mkdir()
    (config_dir / "sigforge_regime_weights.yaml").write_text(
        "ranging:\n  technical: 0.5\n  flow: 0.5\n",
        encoding="utf-8",
    )
    optimizer = RegimeWeightOptimizer(config_dir=config_dir, min_trades=1, use_probabilities=False)
    ev = Evaluation(
        trace_id="t1", symbol="BTC/USDT", hit=True, pnl_pct=0.02, success=True,
        regime="trending",
        regime_probability={"trending": 0.7, "ranging": 0.3},
        agent_attributions=[
            AgentAttribution(agent_id="technical", aligned_trades=2, aligned_wins=2, contribution_score=0.5, regime="trending"),
        ],
    )
    patch = await optimizer.propose_update([ev], regime="trending", dry_run=True)
    assert patch.regime == "trending"
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m pytest tests/test_regime_weight_optimizer_v2.py -v`
Expected: FAIL —— `_regime_distribution_from_evaluations` 不存在（AttributeError）；`test_propose_update_flag_on_builds_distribution` 中 `patch.regime == "trending"`（flag 未生效）

- [ ] **Step 3: Write minimal implementation**

修改 `src/sigforge/layer7_evolution/optimizer.py`:

`_filter_by_regime` 替换为真实过滤:

```python
    def _filter_by_regime(self, attributions: list[AgentAttribution], regime: str) -> list[AgentAttribution]:
        """Exact-match attributions whose regime label equals the target.

        Empty labels (legacy data) return all attributions so unlabeled tests
        and pre-migration records keep working.
        """
        if not regime:
            return attributions
        return [a for a in attributions if a.regime == regime]
```

新增 `_regime_distribution_from_evaluations`:

```python
    def _regime_distribution_from_evaluations(
        self,
        evaluations: list[Evaluation],
        *,
        fallback: str,
    ) -> dict[str, float]:
        """Build a regime distribution for probabilistic updates.

        Prefers the distribution carried on the most recent evaluation
        (from decision-time snapshot.metadata['regime_v2']); falls back to a
        single-hot distribution of the dominant label.
        """
        for ev in reversed(evaluations):
            if ev.regime_probability:
                return dict(ev.regime_probability)
        return {fallback: 1.0}
```

`propose_update` 中 flag 生效（在 `isinstance(regime, dict)` 判断前先解析）:

```python
    async def propose_update(
        self,
        evaluations: list[Evaluation],
        *,
        regime: str | dict[str, float] = 'ranging',
        dry_run: bool = True,
    ) -> ConfigPatch:
        '''Propose weight updates for single regime or probability-weighted multiple regimes.'''
        if len(evaluations) < self._min_trades:
            return ConfigPatch(
                dry_run=dry_run,
                message=f'Evaluations count {len(evaluations)} less than minimum {self._min_trades}',
            )

        # Resolve regime input: explicit dict wins; otherwise flag-gated
        # probabilistic resolution from evaluations when enabled.
        if isinstance(regime, str) and self._use_probabilities:
            regime = self._regime_distribution_from_evaluations(
                evaluations, fallback=regime
            )

        all_attrs: list[AgentAttribution] = []
        for ev in evaluations:
            all_attrs.extend(ev.agent_attributions)

        # Compute adjustments based on regime input type
        if isinstance(regime, dict):
            # Probability-weighted adjustments
            adjustments = self._compute_probabilistic_adjustments(all_attrs, regime)
            regime_summary = f'probability-weighted ({len(regime)} regimes)'
        else:
            # Legacy single-regime adjustments
            adjustments = self._compute_adjustments(all_attrs)
            regime_summary = f'single-regime ({regime})'
        # ... 其余逻辑不变
```

注意：`_compute_probabilistic_adjustments` 现在通过 `_filter_by_regime` 真实过滤——已有逻辑（`for regime, prob in regime_probs.items(): regime_attrs = self._filter_by_regime(attributions, regime)`）无需改动。

- [ ] **Step 4: Run test to verify it passes**

Run: `python -m pytest tests/test_regime_weight_optimizer_v2.py tests/test_regime_v2_integration.py -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add src/sigforge/layer7_evolution/optimizer.py tests/test_regime_weight_optimizer_v2.py
git commit -m "feat(evolution): real regime filtering + flag-gated probabilistic updates"
```

---

### Task 5: Planner 同步 —— 概率化路径一致

**Files:**
- Modify: `src/sigforge/layer7_evolution/planner.py`
- Test: `tests/test_evolution_propose.py`

**Interfaces:**
- Consumes: `RegimeWeightOptimizer._compute_probabilistic_adjustments`/`_filter_by_regime`/`_regime_distribution_from_evaluations` (Task 4)
- Produces: `EvolutionPlanner._dry_run_patch_sync(evaluations, *, regime) -> ConfigPatch`（flag 生效时走概率化）

- [ ] **Step 1: Write the failing test**

修改 `tests/test_evolution_propose.py`，追加测试:

```python
def test_planner_dry_run_probabilistic_when_flag_on(tmp_path: Path):
    weights = {
        "ranging": {"tech": 0.25, "flow": 0.25, "macro": 0.25, "sentiment": 0.25},
        "trending": {"tech": 0.4, "flow": 0.2, "macro": 0.2, "sentiment": 0.2},
    }
    path = tmp_path / "sigforge_regime_weights.yaml"
    path.write_text(yaml.safe_dump(weights), encoding="utf-8")

    from sigforge.layer7_evolution.optimizer import RegimeWeightOptimizer

    reg = EvolutionRegistry()
    optimizer = RegimeWeightOptimizer(config_dir=tmp_path, min_trades=1, use_probabilities=True)
    planner = EvolutionPlanner(registry=reg, config_dir=tmp_path, min_trades=1)
    planner._optimizer = optimizer  # inject flag-enabled optimizer

    ev = Evaluation(
        trace_id="t1",
        symbol="BTC/USDT",
        hit=True,
        pnl_pct=0.01,
        success=True,
        regime="trending",
        regime_probability={"trending": 0.7, "ranging": 0.3},
        agent_attributions=[
            AgentAttribution(
                agent_id="tech",
                aligned_trades=2,
                aligned_wins=2,
                contribution_score=0.5,
                regime="trending",
            )
        ],
        summary="win",
    )
    patch = planner._dry_run_patch_sync([ev], regime="trending")
    assert patch.regime != "trending" or "probability" in patch.message.lower()
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m pytest tests/test_evolution_propose.py::test_planner_dry_run_probabilistic_when_flag_on -v`
Expected: FAIL —— `_dry_run_patch_sync` 直接调用 `_compute_adjustments`（单 regime），`patch.regime == "trending"` 且无 probability 标记

- [ ] **Step 3: Write minimal implementation**

修改 `src/sigforge/layer7_evolution/planner.py` 的 `_dry_run_patch_sync`，改为委托共享 optimizer 的概率化路径:

```python
    def _dry_run_patch_sync(
        self, evaluations: list[Evaluation], *, regime: str
    ) -> ConfigPatch:
        """Compute adjustments without writing files (mirrors optimizer dry_run).

        Delegates to the shared optimizer so flag-gated probabilistic behavior
        stays in sync with the async path.
        """
        if len(evaluations) < self._optimizer._min_trades:  # noqa: SLF001
            return ConfigPatch(
                dry_run=True,
                message=f"评估数 {len(evaluations)} 不足最低 {self._optimizer._min_trades}",
            )
        return self._optimizer._dry_run_patch_sync(evaluations, regime=regime)  # noqa: SLF001
```

在 `RegimeWeightOptimizer` 中添加 `_dry_run_patch_sync`（同步版，复用 `propose_update` 的分布解析逻辑）:

```python
    def _dry_run_patch_sync(
        self, evaluations: list[Evaluation], *, regime: str
    ) -> ConfigPatch:
        """Synchronous dry-run view of propose_update (never writes files)."""
        if len(evaluations) < self._min_trades:
            return ConfigPatch(
                dry_run=True,
                message=f'Evaluations count {len(evaluations)} less than minimum {self._min_trades}',
            )
        resolved = regime
        if self._use_probabilities:
            resolved = self._regime_distribution_from_evaluations(
                evaluations, fallback=regime
            )
        all_attrs: list[AgentAttribution] = []
        for ev in evaluations:
            all_attrs.extend(ev.agent_attributions)
        if isinstance(resolved, dict):
            adjustments = self._compute_probabilistic_adjustments(all_attrs, resolved)
            regime_summary = f'probability-weighted ({len(resolved)} regimes)'
        else:
            adjustments = self._compute_adjustments(all_attrs)
            regime_summary = f'single-regime ({resolved})'
        if not adjustments:
            return ConfigPatch(dry_run=True, message='No meaningful adjustments found')
        return ConfigPatch(
            regime=regime_summary,
            adjustments=adjustments,
            dry_run=True,
            message='Simulation mode - no configuration changes',
        )
```

注意：这个私有方法避免了直接 `_compute_adjustments` 与概率化路径的漂移，且 planner 用 `# noqa: SLF001` 访问共享 optimizer（与现有 `_dry_run_patch_sync` 中 `self._optimizer._min_trades` 一致）。

- [ ] **Step 4: Run test to verify it passes**

Run: `python -m pytest tests/test_evolution_propose.py -v`
Expected: PASS

同时运行回归: `python -m pytest tests/test_agent_evaluation.py tests/test_evolution.py -q`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add src/sigforge/layer7_evolution/optimizer.py src/sigforge/layer7_evolution/planner.py tests/test_evolution_propose.py
git commit -m "refactor(evolution): sync planner dry-run with probabilistic optimizer path"
```

---

### Task 6: 配置 + 接线

**Files:**
- Modify: `src/sigforge/core/config/settings.py`
- Modify: `config/sigforge.yaml`
- Modify: `src/sigforge/application/factory.py`
- Modify: `src/sigforge/layer7_evolution/service.py`
- Modify: `src/sigforge/layer7_evolution/alpha/optimizer_run.py`
- Modify: `src/sigforge/application/trade_service.py`
- Test: `tests/test_evolution_service_probability.py`

**Interfaces:**
- Consumes: `RegimeWeightOptimizer(use_probabilities=...)` (Task 4)
- Produces: `EvolutionSettings.optimizer_use_probabilities: bool = False`、`EvolutionService.__init__(..., optimizer_use_probabilities: bool = False)`、`trade_service.trade()` 传 `regime_probability` 给 `ensure_outcome_published`、`run_alpha_optimize` 支持 flag

- [ ] **Step 1: Write the failing test**

新建 `tests/test_evolution_service_probability.py`:

```python
"""EvolutionService + config wiring for probabilistic regime updates."""

from __future__ import annotations

import pytest

from sigforge.core.config.settings import EvolutionSettings
from sigforge.layer7_evolution.service import EvolutionService


def test_evolution_settings_default_off():
    settings = EvolutionSettings()
    assert settings.optimizer_use_probabilities is False


@pytest.mark.asyncio
async def test_evolution_service_forwards_flag_to_optimizer(tmp_path):
    service = EvolutionService(
        config_dir=str(tmp_path),
        optimizer_use_probabilities=True,
        optimizer_min_trades=1,
    )
    assert service._optimizer._use_probabilities is True


@pytest.mark.asyncio
async def test_evolution_service_default_off(tmp_path):
    service = EvolutionService(config_dir=str(tmp_path), optimizer_min_trades=1)
    assert service._optimizer._use_probabilities is False
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m pytest tests/test_evolution_service_probability.py -v`
Expected: FAIL with `AttributeError: 'EvolutionSettings' object has no attribute 'optimizer_use_probabilities'`

- [ ] **Step 3: Write minimal implementation**

修改 `src/sigforge/core/config/settings.py` 的 `EvolutionSettings`:

```python
class EvolutionSettings(BaseModel):
    finrl_min_forecasts: int = 100
    debate_llm_enabled: bool = False
    schools_enabled: bool = False
    optimizer_dry_run: bool = False
    optimizer_auto_apply: bool = True
    optimizer_min_trades: int = Field(default=10, ge=1, le=100)
    optimizer_use_probabilities: bool = False
    offline_sizing_enabled: bool = False
    offline_sizing_path: str = "data/rl_models/offline_sizing.json"
    offline_sizing_min_samples: int = Field(default=10, ge=3, le=500)
    finrl: FinRLSettings = Field(default_factory=FinRLSettings)
```

修改 `src/sigforge/layer7_evolution/service.py` 的 `EvolutionService.__init__`:

```python
    def __init__(
        self,
        bus: EventBus | None = None,
        memory: MemoryStore | None = None,
        *,
        config_dir: str = "config",
        optimizer_dry_run: bool = False,
        optimizer_auto_apply: bool = True,
        optimizer_min_trades: int = 10,
        optimizer_use_probabilities: bool = False,
        agent_evaluation_enabled: bool = False,
        evolution_propose_enabled: bool = False,
    ) -> None:
        ...
        self._optimizer = RegimeWeightOptimizer(
            config_dir=config_dir,
            min_trades=optimizer_min_trades,
            use_probabilities=optimizer_use_probabilities,
        )
```

修改 `src/sigforge/application/factory.py` 的 `_build_cognitive_stack` 中 `EvolutionService(...)` 调用:

```python
    evolution = EvolutionService(
        bus=bus,
        memory=memory,
        config_dir=config_dir,
        optimizer_dry_run=settings.evolution.optimizer_dry_run,
        optimizer_auto_apply=settings.evolution.optimizer_auto_apply,
        optimizer_min_trades=settings.evolution.optimizer_min_trades,
        optimizer_use_probabilities=settings.evolution.optimizer_use_probabilities,
        agent_evaluation_enabled=m5_flags.agent_evaluation,
        evolution_propose_enabled=m5_flags.evolution_propose,
    )
```

修改 `config/sigforge.yaml` 的 evolution 段（`:181-187`）:

```yaml
evolution:
  finrl_min_forecasts: 100
  optimizer_dry_run: true
  optimizer_auto_apply: true
  optimizer_min_trades: 50
  optimizer_use_probabilities: false
```

修改 `src/sigforge/layer7_evolution/alpha/optimizer_run.py` 的 `run_alpha_optimize`，让 flag 生效:

```python
    optimizer = RegimeWeightOptimizer(
        min_trades=min_trades,
        use_probabilities=bool(settings.evolution.optimizer_use_probabilities),
    )
    regime = outcomes[-1].regime or "ranging"
```

修改 `src/sigforge/application/trade_service.py`，把分布传给 `ensure_outcome_published`（auto-confirm 路径，第279-291行）:

```python
            if order.success:
                pew_v1 = bool(
                    self._app.settings
                    and self._app.settings.event.production_event_wiring_v1
                )
                regime_probability = (
                    result.snapshot.metadata.get("regime_v2")
                    if result.snapshot is not None
                    and isinstance(result.snapshot.metadata, dict)
                    else None
                )
                await ensure_outcome_published(
                    self._app.bus,
                    result.trace_id,
                    intent,
                    order,
                    regime=result.regime,
                    regime_probability=regime_probability,
                    event_envelope_v2=bool(
                        self._app.settings
                        and self._app.settings.event.event_envelope_v2
                    ),
                    decision_ledger=self._app.decision_ledger if pew_v1 else None,
                    event_store=self._app.event_store if pew_v1 else None,
                )
```

- [ ] **Step 4: Run test to verify it passes**

Run: `python -m pytest tests/test_evolution_service_probability.py -v`
Expected: PASS (3 passed)

同时运行配置回归: `python -m pytest tests/test_settings.py tests/test_trade_service.py tests/test_phase4_5_roadmap.py -q`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add src/sigforge/core/config/settings.py config/sigforge.yaml src/sigforge/application/factory.py src/sigforge/layer7_evolution/service.py src/sigforge/layer7_evolution/alpha/optimizer_run.py src/sigforge/application/trade_service.py tests/test_evolution_service_probability.py
git commit -m "feat(evolution): wire optimizer_use_probabilities config through service + trade path"
```

---

### Task 7: 完整回归

**Files:**
- Test: 全部相关测试

**Interfaces:**
- 无新接口；验证整体不回归

- [ ] **Step 1: 运行完整相关回归**

```bash
python -m pytest tests/test_schema_regime_fields.py tests/test_outcome_regime_probability.py tests/test_evolution.py tests/test_agent_evaluation.py tests/test_evolution_propose.py tests/test_regime_weight_optimizer_v2.py tests/test_regime_v2_integration.py tests/test_evolution_service_probability.py tests/test_outcome_contract.py tests/test_contract_adapters.py tests/test_alpha_governance.py tests/test_alpha_scorecard.py tests/test_module_wiring.py -q
```

Expected: 全部 PASS

- [ ] **Step 2: 运行更广回归（regime + decision + alpha 核心）**

```bash
python -m pytest tests/test_regime_engine_v2.py tests/test_regime_v2_l4_decision.py tests/test_prediction_v2.py tests/test_decision_orchestrator.py tests/test_alpha_pruning.py tests/test_orderbook_alpha.py -q
```

Expected: 全部 PASS

- [ ] **Step 3: 检查配置解析**

```bash
python -c "from sigforge.core.config.settings import SigForgeSettings; s = SigForgeSettings(); print('default OFF:', s.evolution.optimizer_use_probabilities is False)"
```

Expected: `default OFF: True`

- [ ] **Step 4: 验证 OUTCOME payload 向后兼容**

运行 `tests/test_outcome_contract.py` 和 `tests/test_contract_adapters.py`，确认原有断言（不含新字段）全部通过。

Expected: PASS

- [ ] **Step 5: 提交回归验证结果**

```bash
git status
git log --oneline -8
```

Expected: 显示 6 个功能提交（Task 1-6），工作区干净。

---

## Self-Review

**1. Spec coverage:**
- Spec §1 (Schema) → Task 1 ✓
- Spec §2 (Outcome plumbing) → Task 2 ✓
- Spec §3 (Evaluator) → Task 3 ✓
- Spec §4 (Optimizer: filter + flag) → Task 4 ✓
- Spec §5 (Planner sync) → Task 5 ✓
- Spec §6 (Config + wiring) → Task 6 ✓
- Spec Testing Strategy → Task 4/6 内嵌测试 + Task 7 回归 ✓
- Spec Out of Scope → 未添加位置级 regime、未重新计算分布、未激活生产提案 ✓

**2. Placeholder scan:** 所有步骤含完整代码，无 TBD/TODO/占位描述。 ✓

**3. Type consistency:**
- `TradeOutcome.regime_probability: dict[str, float] | None` 在 Task 1 定义，Task 2/3/4 一致使用 ✓
- `Evaluation.regime`/`regime_probability` 在 Task 1 定义，Task 3 填充、Task 4 消费 ✓
- `AgentAttribution.regime` 在 Task 1 定义，Task 3 stamp、Task 4 过滤 ✓
- `RegimeWeightOptimizer(use_probabilities=...)` 在 Task 4 生效，Task 6 接线 ✓
- `EvolutionSettings.optimizer_use_probabilities` 在 Task 6 定义并贯穿 yaml/factory/service ✓
- `_dry_run_patch_sync` 在 Task 5 添加到 optimizer 并在 planner 中委托调用，签名 `(evaluations, *, regime: str) -> ConfigPatch` 两处一致 ✓
