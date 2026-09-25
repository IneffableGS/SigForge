# P0-D Implementation Plan — Decision Fusion + Risk-based Sizing

> **Status:** DRAFT — 等待批准后实施（本文件不授权代码修改）
> **Date:** 2026-08-11
> **Base:** [P0 roadmap](../plans/2026-08-11-production-alpha-p0-roadmap.md) P0-D + [Takeover](../audits/2026-08-11-production-alpha-architecture-takeover.md) §8 P0-D + P0-C `99c155c` + P0-E `21b84da`
> **Method:** codebase-design（deep module / seam）+ domain-modeling（fusion / sizing 词汇）

---

## 1. Objective

方向不再来自固定 LONG 或单一 PM 加权阈值，而是 **Alpha + Forecast + Regime + Risk + Cross-sectional ranking 的确定性融合**（LONG/SHORT/FLAT）；仓位 = **measured edge + volatility + risk budget + hard cap** 的确定性风险公式，产出 proposal 后仍由 **FROZEN PortfolioEngine 作为唯一硬真相**。融合与 sizing 的完整依据写入 P0-E `DecisionProvenance.direction_reason / sizing_rationale`。

```text
CandidateSelection（P0-C）＋ forecast ＋ alpha authority ＋ regime ＋ risk
  → FusionEngine → FusionVerdict{direction, confidence, direction_reason}
  → RiskBasedSizer → SizingVerdict{size_pct, sizing_rationale}
  → TradeDecision(action/size/SL/TP) → TradeIntent
  → build_provenance(direction_reason, sizing_rationale) → validate(structural)
  → publish → RiskGuard pre/size/post → PortfolioEngine（hard）→ L5
```

## 2. 现有能力盘点（复用，禁止重复实现）

| 能力 | 模块 | 复用方式 |
| --- | --- | --- |
| 方向/大小载体 | `layer4_decision/schema.py::TradeDecision`（action/confidence/position_size/SL/TP/leverage/rationale/reasoning_chain） | 复用为融合输出载体 |
| 现有 PM 启发式 | `layer4_decision/agents/portfolio_manager.py::decide`（加权阈值 + event_risk veto + risk.approved veto + size=min(max_position_pct, 0.03+conf*0.02)） | **flag 关闭时保持字节级不变**；融合开启时替换其方向/size 计算 |
| 策略选择（advisory） | `alpha/strategy_selection.py`、`alpha/regime_routing.py`、`shadow_evaluation.py` | 融合的 evidence 输入（可选） |
| 决策边界（advisory） | `alpha/capital_allocator.py::CapitalAllocationConstraint`（min/max size、leverage cap、risk_budget dict） | 复用作 size 边界约束语义 |
| 风控硬门（FROZEN） | `layer5_execution/risk/engine.py`、`risk/guard.py` | **不改**；仅消费其通过/否决 |
| 硬 sizing（FROZEN） | `layer5_execution/portfolio/engine.py::PortfolioEngine`（equity_pct → quantity） | **唯一硬真相**；只消费不修改 |
| 风控限额 | `config/sigforge_risk.yaml`（max_position_pct=0.08、max_risk_per_trade_pct=0.015、max_leverage=3）→ `RiskLimits` | 复用为 sizing 输入 |
| Forecast | forecast.direction_prob/confidence/forecast_return（v2） | 融合输入 |
| Alpha authority | `AlphaAuthorityDecision.edge_bps`（实测 edge）/ signal bias | 融合输入（仅 ENHANCE_ACTIVE 实测 edge） |
| Regime | state 单标签（router / engine_v2）；event_risk 语义 | 融合 gate/权重（PIT 收敛 = P1） |
| P0-C 候选 | `CandidateSelection/CandidateOpportunity`（candidate_rank/composite_score/selection_reason） | 融合输入（机会强度，不决定方向） |
| P0-E provenance | `build_provenance(..., direction_reason, sizing_rationale)`（seam 已存在） | 融合/sizing 结果写入 |

## 3. P0-C → P0-D → P0-E 接口闭合分析

| 环节 | 现状态 | P0-D 闭合 |
| --- | --- | --- |
| P0-C → analyze | CandidateSelection 无消费者 | analyze 增加可选 `candidate_selection` seam（默认 None）；flag 开启时注入 |
| P0-D → TradeDecision | PM 启发式直接产出 | flag 开启时 FusionEngine 产出 direction/confidence，RiskBasedSizer 产出 size；SL/TP 沿用 ATR 动态止损（复用） |
| TradeDecision → intent | intent_builder 读 action/position_size/SL/TP | 不变（载体复用） |
| intent → provenance | P0-E build 已支持 direction_reason/sizing_rationale | analyze 传 fusion/sizing 结果 |
| provenance → ledger/attribution | P0-E 已闭合 | 不变 |
| proposal → hard sizing | RiskGuard pre/size/post + PortfolioEngine | 不变（FROZEN） |

## 4. Capability Contract（v1，flag 门控）

### Settings

- `AnalysisProfileSettings.decision_fusion_v0: bool = False`（默认关 → 现有 PM 路径字节级不变；开启才走融合）。

### Deep Module：`layer4_decision/fusion.py`

```python
@dataclass(frozen=True)
class FusionSignal:
    source: str            # "forecast" | "alpha" | "regime" | "candidate" | "risk"
    direction: Literal["long", "short", "neutral"]
    strength: float        # 有符号贡献（[-1,1]）
    weight: float
    detail: str

@dataclass(frozen=True)
class FusionVerdict:
    action: Literal["open_long", "open_short", "hold"]
    direction: Literal["long", "short", "neutral"]
    confidence: float
    direction_reason: str        # 人类可读 + 可审计的证据摘要（进 DecisionProvenance）
    signals: tuple[FusionSignal, ...]
    recommendation_only: bool = True

def fuse_decision(
    *,
    forecast,                          # direction_prob / confidence / forecast_return
    alpha_edge_bps: float | None = None,   # 仅实测 edge（authority ENHANCE_ACTIVE）
    alpha_bias: str | None = None,         # "long" | "short"（来自 production signal）
    regime: str = "",
    regime_probability: dict[str, float] | None = None,
    risk_approved: bool = True,
    candidate_rank: int | None = None,     # 机会强度，不决定方向
    weights: dict[str, float] | None = None,
) -> FusionVerdict
```

**规则（v1，确定性、可解释）**：
- forecast 贡献：`(direction_prob - 0.5) * 2 * confidence`（有符号）。
- alpha 贡献：`sign(alpha_bias) * clamp(edge_bps / 50, -1, 1)`，仅实测 edge 存在时；无 edge → None（不虚构）。
- candidate 贡献：top-k 且 `rank_top_k` → 强度权重加成（只放大 confidence，不改变方向符号）。
- regime：`event_risk` → **FLAT 否决**（沿用现有语义）；`high_volatility` → confidence 上限 0.6；其余只作权重修饰。
- risk：`risk_approved=False` → **FLAT**（沿用现有语义）。
- 加权和 → `|score| > threshold` → long/short，否则 hold；`direction_reason` 序列化所有 signals（source/strength/weight/detail）。

### Deep Module：`layer4_decision/sizing.py`

```python
@dataclass(frozen=True)
class SizingVerdict:
    size_pct_equity: float
    method: str                        # "risk_budget_v0"
    risk_budget: dict                  # risk_per_trade / volatility / hard_cap
    sizing_rationale: dict             # 进 DecisionProvenance.sizing_rationale
    recommendation_only: bool = True

def risk_based_size(
    *,
    risk_limits,                       # RiskLimits（max_position_pct / max_risk_per_trade_pct）
    volatility_pct: float,             # 20-bar 收盘实现波动（复用 snapshot/ohlcv_features）
    edge_bps: float | None = None,     # 仅实测 edge
    stop_loss_pct: float,              # ATR 动态止损（复用 PM._dynamic_stops）
    confidence: float,
    min_size_pct: float = 0.01,
    leverage_cap: int = 1,
) -> SizingVerdict
```

**公式（v1，确定性）**：
```text
vol_scale = max(volatility_pct, stop_loss_pct, 0.01)
base      = risk_limits.max_risk_per_trade_pct / vol_scale          # 风险预算 → 仓位
edge_tilt = 1 + 2 * clamp(max(edge_bps, 0) / 10000, 0, 0.1)          # 仅正实测 edge；无 edge=1
size      = clamp(base * edge_tilt * confidence, min_size_pct, risk_limits.max_position_pct)
```
- `sizing_rationale` 记录 method/risk_budget/volatility/edge_bps/stop_loss/confidence/hard_cap/最终 size。
- **PortfolioEngine 仍是唯一硬真相**：proposal 进 `EntrySpec.size_pct_equity` 后由 RiskGuard + PortfolioEngine 校验/换算（FROZEN 不变）；本模块不碰 OMS/risk/order。

## 5. 接线（flag 开启时）

1. `analyze`（factory.py）：可选 `candidate_selection` 参数；flag 开启时在 forecast+alpha+regime+risk 齐备后调用 `fuse_decision`，替换 PM 方向；调用 `risk_based_size` 产出 size。
2. TradeDecision 由 fusion/sizing 结果构建（SL/TP 沿用 ATR 动态止损）；flag 关闭 → 现有 PM 路径不动。
3. `build_provenance(..., direction_reason=verdict.direction_reason, sizing_rationale=verdict.sizing_rationale)` → structural validate → publish。

## 6. 职责边界与不实现项

- **FROZEN 零接触**：`layer5_execution/**`（RiskEngine/RiskGuard/PortfolioEngine/OMS/approval/safety/truth）、`binance_env.py`、`secrets/`、`live_preflight.py`、`config/small_live`、`config/soak_demo`、凭据。
- 不实现：regime PIT 标签（P1）、multi-asset 组合优化/HRP/相关性（P2）、bandit production selection（P1）、online learning、futures 数据、H07 validation/IC/Claim。
- 不创建第二套 sizing engine：`risk_based_size` 只产 proposal；PortfolioEngine 唯一硬真相。
- 默认路径不变：flag 关 → PM 启发式字节级一致（回归锁定）。
- 不做全量 pytest + coverage。

## 7. TDD 矩阵

| 文件 | 覆盖 |
| --- | --- |
| `tests/test_fusion_direction.py` | forecast-only long/short；阈值 hold；alpha edge 翻转/封顶；event_risk → FLAT；risk 否决 → FLAT；candidate 只改 confidence 不改方向；direction_reason 含全部 signals；确定性 |
| `tests/test_risk_based_sizing.py` | 上下界（≥min、≤max_position_pct）；vol 缩放；edge_tilt 仅正实测 edge（无 edge=1）；sizing_rationale 字段完整；确定性 |
| `tests/test_fusion_intent_integration.py` | flag on → intent.decision_provenance 含 direction_reason/sizing_rationale 且 structural pass；flag off → 与现有 PM 输出字节级一致 |
| `tests/test_fusion_p0c_e2e.py` | CandidateSelection（top rank）→ fusion → intent；candidate_rank 进 provenance；全链（含 RiskGuard/PortfolioEngine 消费不修改） |
| 受影响回归 | `test_portfolio_manager*`、council/orchestrator、`test_alpha_decision*`、`test_alpha_authority_binding`、`test_provenance_*`、`test_risk_guard*`/`test_pew*`、intent builder |

## 8. Gate / Commit / 回滚

- **Gate（P0-D）**：flag-on 路径产出的 intent 必须通过 `validate_provenance(structural)` 且 `direction_reason/sizing_rationale` 非 None；PortfolioEngine 仍为最终；Frozen Zone diff=0。
- **Commit**：`feat(alpha): decision fusion and risk-based sizing`（独立 Major Module commit）。
- **回滚**：`git revert` 粒度到 commit；flag 默认 False，回滚 = 置 false。

## 9. Glossary 增补（domain-modeling，实施时写入 CONTEXT.md）

- **Decision Fusion**：把 forecast/alpha/regime/risk/candidate 的确定性证据加权合成 LONG/SHORT/FLAT 的规则。
- **FusionVerdict / direction_reason**：融合输出与可审计的方向依据（P0-E 载体）。
- **Risk-based sizing / sizing_rationale**：按风险预算+波动率+实测 edge 的仓位 proposal 与其完整依据；PortfolioEngine 为唯一硬真相。
