# P0-E Implementation Plan — TradeIntent Provenance Contract

> **Status:** DRAFT — 等待批准后实施（本文件不授权代码修改）
> **Date:** 2026-08-11
> **Base:** [P0 roadmap](../plans/2026-08-11-production-alpha-p0-roadmap.md) P0-E + [Takeover](../audits/2026-08-11-production-alpha-architecture-takeover.md) §8 P0-E + [P0-C plan](../plans/2026-08-11-p0-c-implementation-plan.md)（已落地 commit 99c155c）
> **Method:** codebase-design（deep module / seam / interface）+ domain-modeling（词汇）

---

## 1. Objective

让 TradeIntent 成为整条决策链的审计锚点：**P0-C CandidateSelection / council 决策 / alpha authority / ledger / attribution / learning 全部经一个 canonical provenance 契约贯通**，并在发布前 fail-closed 校验。

```text
CandidateSelection（P0-C，99c155c）
  + council decision（direction/sizing/regime）
  + alpha authority（alpha_ref/decision_id/strategy_id/edge）
  → build_provenance(intent, ...)  →  TradeIntent.decision_provenance（canonical）
  → validate_provenance(structural) →  不通过则 BLOCK publish
  → TRADE_INTENT ledger payload（canonical 全字段）
  → OUTCOME（alpha_ref/decision_id refs）
  → attribution trace resolver（canonical 优先，legacy 回退）
  → learning / P0-D fusion 消费
```

## 2. P0-C → P0-E 接口闭合审计（现状）

### 已有 provenance 载体（复用）

| 载体 | 写者 | 读者 |
| --- | --- | --- |
| `TradeIntent.alpha_ref` | `propagate_alpha_ref`（runtime_factory，已提交） | `AlphaTraceResolver`（trace.py：TRADE_INTENT payload.alpha_ref） |
| `TradeIntent.strategy_source`（dict） | `intent_builder`（hypothesis_id/agent_id）；`bind_authority_to_intent`（alpha_authority 块）；`run_alpha_decision` enhance（strategy_id/decision_id） | 无结构读者（attribution 只读 alpha_ref） |
| DecisionLedger stages | `trade_service._record_analysis_decisions`（PREDICTION/TRADE_INTENT）、`_record_order_decisions`（ORDER_RESULT/OUTCOME） | `AlphaTraceResolver`、attribution、learning loop |
| P0-C `CandidateSelection` / `UniverseProvenance` / `CandidateOpportunity` | `opportunity_service`（99c155c） | **当前无人消费**（未连 analyze/trade） |

### 缺口（G1–G5）

| ID | 缺口 | 现状 | P0-E v1 处理 |
| --- | --- | --- | --- |
| G1 | 无单一装配模块 | provenance 散布于 intent_builder / factory / decision_service | 新增 deep module `layer4_decision/provenance.py`：`build_provenance` + `validate_provenance` |
| G2 | P0-C 未接入 intent | CandidateSelection 无消费者 | `build_provenance` 接收 opportunity（CandidateOpportunity + UniverseProvenance）→ 映射 canonical |
| G3 | 缺失字段 | 无 decision_id（非 enhance）、edge、regime、direction_reason、sizing_rationale、data_provenance、model_version、candidate_rank | 新增 `contracts/provenance.py::DecisionProvenance`（全字段，None 显式缺省） |
| G4 | 无 fail-closed 校验 | 发布无 provenance gate | `validate_provenance(intent, mode="structural")`；不通过 → BLOCK publish（P0-E 接线） |
| G5 | P0-D 字段未定型 | direction_reason / sizing_rationale 无 schema | **P0-E 现在就定义 schema**（v1=None）；P0-D 之后填充；structural 不要求，P0-H full 才要求 |

### 生命周期与冻结

`analyze` 装配（build）→ **publish 前冻结（validate + ledger）** → approval/order/fill 随 intent 原样携带 → OUTCOME 携带 alpha_ref/decision_id refs → evaluation（live_alpha）→ attribution（canonical 优先）→ learning。**publish 后不可变**：canonical 只在 publish 前一次性写入，任何下游不得改写。

### Fail-closed 边界

- build：**绝不虚构**——来源缺失 → 显式 None；来源冲突 → 显式优先级（explicit > intent 字段 > legacy strategy_source），不静默合并。
- validate（structural）：类型/枚举/NaN/空串/一致性（alpha_ref 字段 vs canonical 块；candidate_rank 存在 ⇒ universe ref 存在；edge 存在 ⇒ alpha_ref 存在）；失败 → BLOCK。
- validate（full，P0-H 预览）：必填矩阵（alpha_ref/decision_id/strategy_id/hypothesis_id/candidate_rank/selection_reason/direction_reason/sizing_rationale/data_provenance/universe ref）——**本次不接线**，仅实现并测试。
- ledger/attribution：TRADE_INTENT payload 必须与校验后 intent 一致；resolver 解析不到 → None（既有 fail-closed 语义）。

## 3. Deep Module 设计（codebase-design）

### Module：`layer4_decision/provenance.py`

**小接口、深实现**：

```python
def build_provenance(
    intent: TradeIntent,
    *,
    decision: TradeDecision | None = None,     # council：direction/size/sl/tp/regime
    alpha: AlphaAuthorityDecision | None = None,  # authority：alpha_ref/edge
    decision_id: str | None = None,
    strategy_id: str | None = None,
    opportunity: CandidateOpportunity | None = None,
    universe_provenance: UniverseProvenance | None = None,
    model_version: str = "",
) -> TradeIntent

def validate_provenance(
    intent: TradeIntent,
    *,
    mode: Literal["structural", "full"] = "structural",
) -> ProvenanceVerdict
```

内部隐藏：字段归一化、来源优先级、absent-marker 策略、legacy strategy_source 镜像、version 语义、structural 一致性规则。

**Seam 位置**：装配 seam = `factory.analyze`（council + alpha + opportunity 齐备后、publish 前）；校验 seam = `_publish_trade_intent`（发布前唯一入口）。读取 seam = `AlphaTraceResolver`（扩展 canonical 优先）。

**深度**：一个 module 收拢全部装配/校验行为（N 个写者→1 个权威写者），调用方只学 2 个函数；内部可拆小纯函数（normalize/precedence/consistency），不暴露。

### Contract：`contracts/provenance.py`（依赖自由）

```python
class UniverseRef(BaseModel):          # P0-C UniverseProvenance 的轻量子集（contracts 不依赖 layer2）
    universe_version: str
    fingerprint: str
    exchange: str
    market_type: str
    fresh: bool = False

class DecisionProvenance(BaseModel):
    version: str = "1"
    decision_id: str | None = None
    strategy_id: str | None = None
    hypothesis_id: str | None = None
    agent_id: str | None = None
    alpha_ref: str | None = None
    expected_edge_bps: float | None = None
    regime: str | None = None
    candidate_rank: int | None = None
    selection_reason: str | None = None
    universe_provenance: UniverseRef | None = None
    direction_reason: str | None = None          # P0-D 填充
    sizing_rationale: dict[str, Any] | None = None  # P0-D 填充
    data_provenance: dict[str, Any] = Field(default_factory=dict)
    model_version: str | None = None

class ProvenanceVerdict(BaseModel):
    passed: bool
    mode: str
    reasons: list[str] = Field(default_factory=list)
```

**TradeIntent 扩展**：新增可选 `decision_provenance: DecisionProvenance | None = None`（向后兼容，pydantic 默认 None）；`strategy_source` 保留为 legacy 载体（不再新增写者）。

## 4. 与 P0-D 的依赖关系

- P0-E 定义 `direction_reason` / `sizing_rationale` schema（v1=None）；**P0-D 之后填充**，structural 校验不要求，P0-H full 才要求。
- P0-D fusion 消费 P0-C 的 `composite_score/factors/candidate_rank` 与 canonical 的 `expected_edge_bps/regime`；P0-E 只做载体与校验，不实现 fusion。
- 顺序：P0-E（契约先行，可独立实施）→ P0-D（填字段）→ P0-H（full 门）。与 P0-B 无耦合（alpha 字段 None 时 structural 仍通过）。

## 5. TDD 测试矩阵

| 文件 | 覆盖 |
| --- | --- |
| `tests/test_provenance_contract.py` | TradeIntent 序列化含 decision_provenance；contract 字段往返；UniverseRef 映射 |
| `tests/test_provenance_build.py` | council-only → canonical 全 None + legacy 保留；+alpha → 字段填充；+opportunity → candidate/universe 映射；来源优先级（explicit > intent > legacy）；绝不虚构（来源缺失 → None）；确定性 |
| `tests/test_provenance_validate.py` | structural：pass（well-formed）；fail（NaN/空串/alpha_ref 不一致/candidate 无 universe/edge 无 alpha）；council-only pass；full：缺必填矩阵 → fail（P0-H 预览） |
| `tests/test_provenance_e2e.py` | analyze 装配 → publish 前 validate → TRADE_INTENT payload 含 canonical；OUTCOME 带 alpha_ref/decision_id；`AlphaTraceResolver` canonical 优先、legacy 回退 |
| 回归 | `test_alpha_traceability_hardening.py`、`test_alpha_authority_binding.py`、`test_alpha_decision_p0_integration.py`、`test_alpha_outcome_closure.py`、`test_opportunity_e2e.py` |

## 6. Implementation Steps（Major Module 粒度）

1. **Step A — Contract**：`contracts/provenance.py`（DecisionProvenance / UniverseRef / ProvenanceVerdict）+ TradeIntent 可选字段。TDD：contract 测试。
2. **Step B — Deep Module**：`layer4_decision/provenance.py`（build + validate，structural/full）。TDD：build/validate 测试。
3. **Step C — Wiring**：factory.analyze 装配（council+alpha+opportunity seam）、`_publish_trade_intent` structural 校验、`AlphaTraceResolver` canonical 优先；ledger/OUTCOME 投影验证。TDD：e2e + 回归。
4. **Step D — 收口**：P0-E targeted regression → `git diff --check` → Frozen Zone diff=0 → scope audit → 独立 commit `feat(alpha): tradeintent provenance contract`。

## 7. 明确不实现（边界）

- 不实现 P0-D fusion / sizing；不实现 P0-H full 门接线（仅实现 full 校验函数供测试/后续）；不实现 P0-F/G。
- 不改 L5 / OMS / approval / risk / live_preflight / small_live / soak_demo / 凭据（Frozen Zone 零接触）。
- 不改 P0-C 已有契约（只读复用 + UniverseRef 适配）；不触发 H07 validation/IC/Claim；不采集数据。
- 不做全量 pytest + coverage。

## 8. Glossary 增补（domain-modeling，实施时写入 CONTEXT.md）

- **TradeIntent Provenance**：一笔 TradeIntent 携带的可审计决策链事实（decision/alpha/universe/sizing/model），发布后不可变。
- **DecisionProvenance**：canonical provenance 块（本 plan §3）。
- **candidate_rank / selection_reason / universe provenance**：P0-C 产出、P0-E 载入 intent 的候选选择事实。
- **structural vs full validation**：结构/一致性校验（P0-E）vs 首笔 live 必填矩阵（P0-H）。

## 9. Gate / Commit / 回滚

- **Gate（P0-E）**：`validate_provenance(structural)` 不通过 → intent 不进 L5；TRADE_INTENT payload 含 canonical；attribution canonical 可解析。
- **Commit**：`feat(alpha): tradeintent provenance contract`（独立 Major Module commit）。
- **回滚**：`git revert` 粒度到 commit；新字段默认 None，不影响既有路径（analyze 默认无 opportunity 时 canonical 全 None 仍 structural pass）。
