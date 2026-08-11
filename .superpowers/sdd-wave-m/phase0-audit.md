# Wave M Phase 0 — Multi-Alpha Combination & Decision Context Audit

> Type: read-only architecture audit (Superpowers SDD Phase 0 artifact)
> HEAD: `2cc2df6` (Wave L Phase 3)
> Method: real code + CodeGraph + tests; no writes, no commits.

## 1. 真实 E2E 调用图（current runtime）

```
ProductionAlphaSignal (edge=None)
  └─ runtime_factory._to_gate_input → AlphaSignalInput
       └─ AlphaRuntimeResolver.resolve ─▶ ResolvedAlphaSignals
            ├─ eligible: tuple[ {alpha_ref, signal}, ... ]   ← 多信号已可能
            └─ attach_resolved_alpha → state.alpha_signals[] + alpha_shadow
                 └─ match_alpha_ref → 取【第一个】匹配信号 → intent.alpha_ref（单信号）

AlphaGate 输入（与 alpha 组合无关）：
  forecast.direction_prob/confidence ─▶ compute_expected_edge_bps ─▶ gate.allow
  （Wave K：ENHANCE_ACTIVE 时 authority.edge_bps 单信号替换）

Strategy selection（组合原语，但数据源是历史 ledger，非运行时信号）：
  EvaluationLedger shadow_alpha ─▶ ShadowEvaluationPipeline.score_set
     ─▶ AlphaScoreSet(family→score) ─▶ StrategySelectionEngine.select
        (+ BanditPriorAdapter.from_alpha_scores / route_alpha_by_regime)
        ─▶ StrategySelection(weights) ─▶ run_alpha_decision（audit_only 默认）

Ensemble（模型级，非 alpha 级）：
  layer2_forecast engine._ensemble(raws, symbol, model_health)
    ─▶ model_weights/health 加权 ─▶ 合并 Forecast

Portfolio（symbol 空间，advisory）：
  closes ─▶ layer4 PortfolioAdvisor.advise(closes) ─▶ symbol_weights（ADR-0304）
  closes ─▶ layer7 portfolio_advisory.build_portfolio_advisory(returns) ─▶ 软建议
```

## 2. 已有能力 / 缺口

| 组件 | 现状 | 证据 |
|---|---|---|
| 多信号 resolver 输出 | ✅ 已可能（eligible 为 tuple，可含多个） | [runtime_resolver.py](D:/SigForge/src/sigforge/layer7_evolution/alpha/lifecycle_governance/runtime_resolver.py:78) |
| 单信号传播 | ⚠️ `match_alpha_ref` 只取第一个 | [runtime_factory.py](D:/SigForge/src/sigforge/layer7_evolution/alpha/runtime_factory.py:155) |
| 多信号→gate 过滤原语 | ✅ `bridge.gate_inputs(symbol, regime)`（仅 shadow 消费） | [runtime_bridge.py](D:/SigForge/src/sigforge/layer7_evolution/alpha/runtime_bridge.py:85) |
| 组合/加权原语 | ⚠️ `StrategySelectionEngine.select`（基于**历史 ledger family scores**，非运行时信号） | [strategy_selection.py](D:/SigForge/src/sigforge/layer7_evolution/alpha/strategy_selection.py:61) |
| regime 条件加权 | ✅ `route_alpha_by_regime`（advisory prior） | [regime_routing.py](D:/SigForge/src/sigforge/layer7_evolution/alpha/regime_routing.py:42) |
| 单信号 composite 原语 | ⚠️ `AlphaRuntimeScoreAdapter.composite_score`（edge*factor，**零生产消费者**） | [runtime_score.py](D:/SigForge/src/sigforge/layer7_evolution/alpha/runtime_score.py:32) |
| 模型 ensemble | ✅ 模型级 forecast 合并（非 alpha） | [engine.py](D:/SigForge/src/sigforge/layer2_forecast/engine.py:151) |
| Portfolio advisory | ✅ symbol 空间软建议（ADR-0304，非 alpha 空间） | [portfolio_advisor.py](D:/SigForge/src/sigforge/layer4_decision/portfolio_advisor.py:12) |
| **Multi-alpha → decision 生产 seam** | ❌ **不存在** | 全仓无组合后进入 DecisionContext/AlphaGate 的路径 |

## 3. 关键结论

1. **不存在生产级 multi-alpha combination seam**：resolver 可输出多信号，但后续只做（a）shadow 对比、（b）单信号 alpha_ref 传播、（c）单信号 authority edge——**没有任何函数把多个 eligible AlphaSignalInput 组合成决策输入**。
2. 最接近的组合原语 `StrategySelectionEngine` 输入是 **EvaluationLedger 的 shadow_alpha family 分数**，与运行时 resolver 信号（AlphaSignalInput）**不同数据源、不同 key**（family vs alpha_ref）——不能直接复用为运行时组合。
3. 可复用的**零件**：`bridge.gate_inputs`（多信号 symbol/regime 过滤）、`route_alpha_by_regime`（regime 条件权重）、`AlphaRuntimeScoreAdapter`（per-signal composite 计算）、`StrategySelectionEngine` 的 `_softmax/_normalize`（纯函数加权）。
4. **禁止事项确认**：portfolio→capital→execution 不存在且本 Wave 不得建立（ADR-0304）；L5/Frozen 不可触碰。

## 4. 最小 additive seam（设计方向，Phase 1 实施）

新增纯函数模块 `layer7_evolution/alpha/combination.py`：

```
combine_alpha_signals(
    *,
    signals: list[AlphaSignalInput],      # resolver-eligible（多信号）
    regime: str,
    weights: dict[str, float] | None,      # alpha_ref -> weight（显式/来自路由）
    min_score: float | None = None,
) -> AlphaCombination | None              # combined score + selected refs + weights
```

- 输入必须来自 resolver-eligible（已过 health/decay/evidence/symbol/regime 门）。
- 输出：`selected_alpha_refs`、`weights`（softmax/显式）、`combined_score`、`regime`、`sources`、fail-closed（无信号 → None）。
- **不产生 expected_edge_bps**：组合只做决策 context（advisory），不替换 AlphaGate 的单信号 edge 语义。
- 复用：`bridge.gate_inputs` 过滤语义、`route_alpha_by_regime` 权重、`StrategySelectionEngine` 的 softmax 纯逻辑、`AlphaRuntimeScoreAdapter.composite_score` 计算。
- 不新增 registry/ledger/persistence。

## 5. Dependency Graph

```
Wave K authority（P1–P5，单信号）──▶ Wave M combination（P1 纯函数）
  ├─ resolver-eligible 多信号输出（已存在）──▶ 组合输入
  ├─ regime routing（已存在）──▶ 组合权重条件
  └─ AlphaGate 单信号语义（不变）──▶ 组合只进 Decision Context，不进 gate edge
Wave L learning（P1–P3）──▶ 组合的 evidence 来源（attribution/health 每 alpha）
Wave M 之后：组合 → Decision Context → （未来显式 enhance 才影响决策）
```

## 6. Phase 1–N 实施计划（边界草案）

- **Phase 1**：`combination.py` 纯函数核心（多信号 → combined score/weights/selected，fail-closed）+ tests。不接 runtime。
- **Phase 2**：Decision Context seam——`DecisionState.alpha_combination`（advisory）+ orchestrator attach（默认 None 零变化）。
- **Phase 3**：regime/权重来源接线——`route_alpha_by_regime` / 显式 weights 注入；production-path 测试。
- **Phase 4**：shadow-vs-combined 对比（复用 ShadowComparison/AuthorityComparison 模式）；只读报告。
- **Phase 5**：readiness gate（复用 Wave K readiness 模式；Production Enablement 默认 BLOCKED，禁止自动启用）。

## 7. Scope Boundary（明确）

- ✅ 只做 alpha 级组合 + decision context（advisory/shadow）。
- ❌ 不建立 portfolio→capital→execution 接口（ADR-0304）。
- ❌ 不触碰 L5/OMS/Safety/HITL/live_preflight/Frozen Zone。
- ❌ 不新增 registry/ledger/persistence。
- ❌ 不改变 AlphaGate 默认语义（组合不进 gate edge）。
- ❌ 不实现 bandit/RL/online learning/HMM。
- ✅ 默认（无 provider / audit_only）路径零变化。

## 8. 复用量表

| 复用组件 | 用途 |
|---|---|
| `AlphaSignalRuntimeBridge.gate_inputs` | 多信号 symbol/regime 过滤 |
| `AlphaRuntimeResolver` / `attach_resolved_alpha` | 多信号 eligible 输入 |
| `route_alpha_by_regime` | regime 条件组合权重 |
| `StrategySelectionEngine._softmax/_normalize` | 组合加权纯逻辑 |
| `AlphaRuntimeScoreAdapter.composite_score` | per-signal composite 计算 |
| Wave K authority/readiness 模式 | Phase 4/5 对比与 readiness |
| Wave L learning assessment | 组合的 per-alpha evidence |
