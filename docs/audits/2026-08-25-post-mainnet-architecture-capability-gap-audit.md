# Post-Mainnet Architecture & Capability Gap Audit

- 日期：2026-08-25（Asia/Shanghai）
- 基线：`master` @ `82f4422`（= `origin/master`）
- 性质：只读审计。不修改 production code / config / contracts。
- 目的：回答一个问题——「在 SigForge 已能安全完成真实 Mainnet round-trip、且
  Safety/HITL/OMS/Reconciliation/Ledger/Evidence 已形成单一权威边界之后，系统
  距离真正完整的 Production Alpha OS 还缺什么？」

## 0. 证据标记与纪律

- FACT：仓库客观事实（HEAD、文件/行数、类/函数定义）。
- SOURCE EVIDENCE：直接引用的源码/文档片段及路径。
- TOOL FINDING：rg/Get-Content/CodeGraph 实测结果。
- INFERENCE：从源码推导的架构判断。
- HUMAN JUDGMENT：取舍判断。
- RECOMMENDATION：建议（仅记录，不实施）。
- NOT VERIFIED / 模块存在但未闭环：明确标记「能力存在但真实调用链未闭环」。

## 1. 结论先行（Executive Summary）

FACT：SigForge 的执行面（Frozen Zone）已经完整且被首笔 Mainnet round-trip
真实验证；单一权威边界（Safety/HITL/OMS/Reconciliation/Ledger/Evidence）成立。

核心判断（HUMAN JUDGMENT）：SigForge 距离「完整 Production Alpha OS」缺的不是
代码，而是一轮真实的 Alpha 生命周期闭环。具体是：

1. Alpha 生命周期已接线但从未闭环——`CERTIFIED_CANDIDATE = NONE`
   （R3=COMPLETED-NO-CANDIDATE），所以 Research→Candidate→Certification→Signal→
   TradeIntent 这条「Alpha 生产链」在真实运行中每次都在认证门处 fail-closed，
   从未产出过一笔 alpha 驱动的 TradeIntent。
2. 唯一一次真实 Mainnet round-trip 走的是 Pilot 人工路径（`IntentSource.HUMAN`），
   绕过了 candidate/certification/StrategyEngine 整条链，因此
   Outcome→Attribution→Evolution 从未吃到过真实的 alpha 归因数据。
3. 换言之：执行面（Execution OS）已完整，但 Alpha 面（Alpha OS）仍是
   "wired but unproven"。这是一个研究/证据/数据条件（R2/R3/22bps 门要求真实
   边缘证据，尚未满足），不是工程缺口。

真正值得做的工程治理（非必须、不阻塞冻结）是三个：统一 candidate 身份
（`FirstOrderCandidate` vs `StrategyCandidate` 重复 DTO）、把散点幂等/并发规则
成文化、把 AI 工具边界形式化（read-only-first + risk_level）。这些都是 P1 评估级，
不是立即开发。

## 2. 事实基线（复用收口审计）

- FACT：`master @ 82f4422`，`origin/master` 同步，生产代码 0 diff。
- FACT：Frozen Zone = layer5_execution + credential isolation + live_preflight
  + small_live/soak_demo。
- FACT：全量测试 4712 passed / 0 failed。
- FACT：R3=COMPLETED-NO-CANDIDATE；CERTIFIED_CANDIDATE=NONE；
  REAL_TRADING_ELIGIBLE=FALSE；P5=WAITING_FOR_EXTERNAL_CONDITION。

## 3. Alpha 生命周期端到端追踪（第 1 项：是否真正贯通）

### 3.1 正向链：Research → Candidate → Certification → Signal → TradeIntent

- SOURCE EVIDENCE：`layer7_evolution/alpha/strategy_candidate.py`
  - `candidate_from_research(ResearchResult) -> StrategyCandidate`：证据门控
    （`has_sufficient_evidence(min_samples=50)`）。
  - `certify_candidate(candidate, min_net_ci_low_bps=22, min_samples=50)`：认证契约
    = net CI 下界 ≥ 22bps + 样本 ≥ 50 + 正净边缘。
- SOURCE EVIDENCE：`application/strategy_engine/engine.py::StrategyEngine.decide`
  强制 `certification_status == "certified"`、CI low ≥ 22bps、样本 ≥ 50、
  confidence ≥ 0.5、regime 支持、horizon 匹配、evidence scope 匹配、evidence 年龄、
  net edge > 0、流动性、无既有敞口、杠杆、risk-budget sizing、take profit 存在。
- SOURCE EVIDENCE：`application/strategy_engine/strategy_intent_resolver.py::
  StrategyIntentResolver.resolve` 是「唯一桥」：certified `FirstOrderCandidate` →
  `StrategyCandidate` → `evaluate_strategy_authority` → `StrategyEngine.decide` →
  `strategy_decision_to_intent` → `TradeIntent`。
- SOURCE EVIDENCE：`application/trade_service.py` 的 `run_candidate_selection`
  → `bind_trade_candidate_for_symbol` → `recommend_first_order_candidate` →
  `evaluate_authorization_with_candidate` → `candidate_mainline_blocks_execution`
  （无 certified candidate 即阻断）。

结论（INFERENCE）：正向链身份/provenance/evidence/state 完整贯通，且严格
fail-closed。但因为不存在 certified candidate，正向链在真实运行中从未越过
认证门——这是「能力存在但未闭环」的典型形态。

### 3.2 反向链：Outcome → Attribution → Evolution → Candidate

- SOURCE EVIDENCE：`layer7_evolution/alpha/trade_attribution.py::
  compute_trade_attribution`：fail-closed TCA（fee+funding+slippage+spread 全部
  known 才 `cost_complete`）；`is_strategy_alpha = not is_operational`。
- SOURCE EVIDENCE：`layer7_evolution/alpha/attribution.py::
  build_alpha_attribution`：只读地把 `EvaluationLedger` 的 `live_alpha`/`paper_alpha`
  按 `alpha_ref` 聚合为 win-rate/pnl；`AlphaTraceResolver` 用 decision ledger 链把
  `correlation_id` 解析回 `alpha_ref`。
- SOURCE EVIDENCE：`layer7_evolution/bandit/recorder.py::BanditRecorder.
  settle_from_outcome`：真实 outcome reward 覆盖反事实 reward，更新 policy/scorecard；
  但明确 observe-only，绝不触 TradeIntent/Execution/RiskGate/Safety。
- SOURCE EVIDENCE：`layer7_evolution/alpha/learning_driver.py::run_learning_
  loop_driver` → `run_learning_loop_triggers` → 产出 advisory「HUMAN ACTION REQUIRED」
  标记，人工执行 suspend/retire/revalidate/retrain。

结论（INFERENCE）：反向链是真实存在、可验证、但 advisory + 人工门控的闭环。
「Evolution → Candidate」方向不是自动晋升，而是「人类依据归因/健康/衰减证据做
治理动作」——这符合 ADR-0303（在线学习延迟）、ADR-0307（持续剪枝）的治理模型。
但同样因为无 certified candidate、无真实 alpha outcome，反向链从未吃到真实数据。

### 3.3 关键事实：Pilot 路径绕过 Alpha 链

- SOURCE EVIDENCE：`pilot/harness.py` docstring 明言「The only path used is
  Human CLI → PilotHarness → TradeIntent(IntentSource.HUMAN) → propose → HITL →
  confirm_and_execute → OMS → Binance」，且「NEVER imports TradeService /
  StrategyEngine / candidate selection / first_order_authorization / certification」。
- HUMAN JUDGMENT：这是有意为之的隔离（pilot 是执行验证，不是 alpha），正确且安全；
  但它意味着「执行面」和「Alpha 面」是两个尚未在真实数据上合流的路径。

## 4. Authority / Ownership 审计（第 2 项）

| 对象 | 权威 | 状态 | 判断 |
| --- | --- | --- | --- |
| Strategy 执行决策 | StrategyEngine（strategy_engine/engine.py） | 单一，fail-closed | KEEP |
| Candidate 经济机会 | StrategyCandidate（alpha）+ FirstOrderCandidate（contracts） | 双 DTO，手工转换 | SIMPLIFY |
| Alpha 信号治理 | alpha/authority.py::evaluate_alpha_authority | 单一 | KEEP |
| Strategy 权威 | strategy_engine/authority.py::evaluate_strategy_authority | 单一 | KEEP |
| Strategy 选择建议 | StrategySelectionEngine（advisory） | 单一，recommendation_only | KEEP |
| 遗留 PM 决策 | LegacyPortfolioDecisionAdapter（LEGACY_UNVALIDATED） | 显式降级，永不伪造证据 | KEEP |
| 仓位真相 | PortfolioEngine | 单一 | KEEP |
| OMS/Venue/Ledger/Reconciliation/Evidence | 各单一权威 | 单一 | KEEP |

核心发现（HUMAN JUDGMENT）：执行事实（position/order/fill/truth）无重复权威。
真正的权威隐患是两个 candidate 类型 + 两个「authority」模块命名：

- `FirstOrderCandidate`（Pydantic，契约层）与 `StrategyCandidate`（frozen dataclass，
  进化层）表达同一领域对象，`StrategyIntentResolver` 逐字段手工转换——这是契约脊上的
  一处重复 DTO + 隐式转换，长期维护有漂移风险。
- `strategy_engine/authority.py`（策略级 OPEN/REJECT）与 `alpha/authority.py`
  （信号级 approved/shadow）分处不同层级，语义不同但命名易混。

## 5. Data & Contract Spine 审计（第 3 项）

- FACT：核心对象（TradeIntent/PendingApproval/OrderCommand/Order/Fill/Position/
  Outcome）都经显式 contract 传递，契约脊完整。
- SOURCE EVIDENCE：`intent_adapter.py::strategy_decision_to_intent` 把
  `StrategyDecision` 映射为 `TradeIntent`，其中 `strategy_source` 是一个松散的
  dict（非 typed contract），承载 candidate/evidence/model/feature/edge/regime
  归因元数据——这是唯一一处「归因身份」未类型化表达。
- TOOL FINDING：`provider_contract.py::AlphaProvider` 是 Protocol
  （`__call__(symbol,horizon,regime)->list[AlphaSignal]`）；但 `runtime_factory.py`
  内另有 `_to_gate_input` 把 `ProductionAlphaSignal` 再转成 `AlphaSignalInput`——
  存在「协议 + 再转换」的两段式。
- HUMAN JUDGMENT：契约脊健康，旁路/legacy bridge 均已显式标记（
  `LegacyPortfolioDecisionAdapter`、`workflow/bridge_paper`、`policy_spine_v1`）。
  主要债务是 candidate 双 DTO 与 `strategy_source` 松散 dict。

## 6. Research → Production Continuity 审计（第 4 项）

- FACT：存在多套 runtime：`analyze/trade` 主链、`backtest_spine`、
  `execution_backtest`、`workflow bridge_paper`、`pilot`。
- SOURCE EVIDENCE：SigForge 的「单契约驱动 backtest + live」对应物是 `contracts/`
  契约脊 + `SignalBridge`；但「单一策略身份」被拆成 strategy / alpha / candidate
  三处。
- HUMAN JUDGMENT：研究路径（R2/R3、backtest、paper）与生产路径（candidate →
  StrategyEngine → HITL → OMS）共享底层契约（TradeIntent 等），但不共享一个
  单一的策略身份清单——这正是 QuantDinger `StrategyManifest` 思想对 SigForge 的
  价值所在（见 §10），而非缺契约本身。

## 7. Alpha / Evolution 闭环审计（第 5 项）

- FACT：Outcome → Attribution → Alpha health → lifecycle registry → advisory
  trigger → 人工治理，这条链的每一环都有真实源码、真实调用者、真实 ledger 持久化。
- FACT：Bandit 是 observe-only，绝不自动交易（符合 ADR-0303）。
- 模块存在但未闭环：整条 Evolution 闭环从未处理过真实 alpha 归因数据——因为
  (a) 无 certified candidate，(b) 唯一真实 round-trip 是 pilot（`is_operational`
  → 不进 alpha 归因）。因此 win-rate/decay/health 目前都是空转或反事实。
- HUMAN JUDGMENT：这不是缺陷，是「Alpha 尚未出现」这一外部条件的结果。闭环的
  机制已具备且可验证，缺的是真实输入。不要因为机制空转而误判为「能力未完成」，
  也不要因为机制存在而误判为「能力已闭环」。

## 8. AI / Agent Capability Boundary 审计（第 6 项）

- FACT：`intelligence/`（gemini_grounding、llm_client、news、prediction_markets）
  是只读数据/分析；`intelligence/tools/`（builtins/registry/types）是工具注册；
  `layer4_decision/agents/`（analysts/council/debate/PM/risk/supervisor）产出
  TradeIntent，但已被 P1 标注为「legacy L4/PM intent 是 advisory only」。
- FACT：ADR-0002/0205 = AI 永不直接下单；生产权威在 StrategyEngine + 逐笔 HITL。
- HUMAN JUDGMENT：AI 能力边界在权威层面是清晰且强健的（AI → 只读工具 → L4 建议 →
  StrategyEngine/HITL 权威 → OMS）。但工具面尚未形式化「read-only / proposal /
  approval / execution」的显式风险分级——QuantDinger 的
  `risk_level/read_only/safety` 思想可作为参考（BORROW_CONCEPT，不复制 token/flag
  授权模型，不削弱逐笔 HITL）。

## 9. Architecture Debt 审计（第 7 项，Frozen Zone 之外）

| 类别 | 发现 | 严重度 |
| --- | --- | --- |
| duplicate authority | 无（执行事实单一权威） | 无 |
| duplicate runtime | backtest_spine / execution_backtest / bridge_paper / pilot 多路径 | 中（多为能力/实验） |
| duplicate provider/resolver/factory | provider_contract.AlphaProvider + _to_gate_input 两段式；alpha 100+ 文件 | 中 |
| legacy path | LegacyPortfolioDecisionAdapter（显式降级）、workflow 旁路 | 低（已标记） |
| parallel workflow | analyze/trade vs workflow vs pilot | 低（有意隔离） |
| implicit state machine | candidate status / alpha lifecycle 多状态表示 | 中 |
| scattered idempotency/concurrency | single-flight + approval replay 散点，非成文契约 | 中 |
| unnecessary abstraction | strategy_source 松散 dict；candidate 双 DTO | 中 |

HUMAN JUDGMENT：Frozen Zone 之外存在中等程度的架构债，但都已在收口审计中分类为
SIMPLIFY/ADAPT，无 FIX_REQUIRED。它们不阻塞冻结，只是长期维护成本来源。

## 10. QuantDinger Findings Reconciliation（第 9 项）

把上一轮 QuantDinger 研究的候选放回本次审计，逐一按 SigForge 自身缺口重新判断：

| QuantDinger 候选 | SigForge 实际缺口 | 重新判断 |
| --- | --- | --- |
| StrategyManifest | candidate 双 DTO + strategy_source 松散 dict | ADAPT：统一为单一不可变策略/candidate 身份清单有价值；但不改变 R2/R3/22bps 治理 |
| 显式幂等/并发契约 | single-flight + approval replay 是散点 | ADAPT：成文化 + 测试化，落到既有机制上 |
| read-only-first agent tools | 权威边界强但工具面未形式化 risk_level | BORROW_CONCEPT：借 risk_level/read_only/safety 标注 |
| durable command + 租约/fencing | 单进程单实例 | P2：仅当未来离开单实例 |
| 多券商适配器 | 无需求 | REJECT |
| flag/token HITL 替代 | 已有逐笔 HITL | REJECT |

HUMAN JUDGMENT：QuantDinger 候选的真正价值不在「补功能」，而在「把 SigForge 已有的
散点治理显式化」——统一 candidate 身份、成文化幂等契约、形式化 AI 工具边界。这三者
都是「降长期维护成本」，不是「新增能力」。

## 11. 第一性原理分级（第 10 项）

### A. 已经足够成熟、不要动的部分

整个 Frozen Zone（Safety/HITL/OMS/Reconciliation/Ledger/Evidence/PortfolioEngine/
credential isolation）、契约脊、逐笔 HITL、多环境 fail-closed、WORM/FAIL 证据。

### B. 必须补齐的 capability gap

无代码级必须补齐项。唯一的「gap」是：没有一个 certified candidate，导致 Alpha
生命周期空转。这是研究/证据/数据条件（R2/R3/22bps 门未满足），不是工程缺口。
工程上能做的是保证当真实候选出现时，正向链能无缝贯通——而这条链已经具备。

### C. 应该治理但不需要新增功能的 architecture debt

1. 统一 candidate 身份（消除 FirstOrderCandidate / StrategyCandidate 双 DTO 手工转换）。
2. 把散点幂等/并发规则成文 + 测试化。
3. `strategy_source` 从松散 dict 升级为 typed contract。

### D. 值得研究但暂不实施的 architecture evolution

1. read-only-first AI 工具边界（risk_level/read_only/safety 标注）。
2. durable command + 租约/fencing（仅当未来离开单实例）。
3. 单一策略身份清单贯穿 backtest/paper/live（StrategyManifest 式）。

### E. 明确应该拒绝的「漂亮但无价值」重构

1. 用 token/flag 授权替代逐笔 HITL。
2. 用分散适配器/分散对账替代单一 OMS/Reconciliation/Ledger/Evidence 权威。
3. 为「现代化」引入 Celery/Redis/Postgres 分布式栈。
4. 为减少类数量而合并任何 Safety/权威边界。

## 12. Machine-Judged Summary

```text
POST_MAINNET_ARCHITECTURE_STATUS =
  SOUND_WITH_CAPABILITY_GAPS

ALPHA_LIFECYCLE_CLOSURE =
  WIRED_NOT_CLOSED

AUTHORITY_INTEGRITY =
  MINOR_DUPLICATION

RESEARCH_PRODUCTION_CONTINUITY =
  PARTIAL

EVOLUTION_CLOSURE =
  WIRED_HUMAN_GATED

AI_CAPABILITY_GOVERNANCE =
  SOUND_ADVISORY

ARCHITECTURE_DEBT =
  MODERATE

FROZEN_ZONE_STATUS =
  INTACT

IMMEDIATE_CODE_CHANGE =
  NONE

NEXT_EVOLUTION_PRIORITY =
  Establish a certified candidate (R2/R3/22bps evidence) to close the
  alpha lifecycle; then, as governance-only P1: unify candidate identity,
  formalize idempotency contract, formalize read-only-first AI tool boundary.
```

字段语义说明（HUMAN JUDGMENT）：

- `POST_MAINNET_ARCHITECTURE_STATUS = SOUND_WITH_CAPABILITY_GAPS`：执行面完整且
  已验证；Alpha 面接线完整但未经真实数据闭环。不是 MATERIAL_ISSUES，因为无
  FIX_REQUIRED 工程缺陷。
- `ALPHA_LIFECYCLE_CLOSURE = WIRED_NOT_CLOSED`：正向/反向链真实接线、可验证、
  有持久化，但因无 certified candidate 从未闭合。
- `AUTHORITY_INTEGRITY = MINOR_DUPLICATION`：执行事实无重复权威；candidate 双 DTO
  是唯一实质重复。
- `RESEARCH_PRODUCTION_CONTINUITY = PARTIAL`：共享底层契约，但不共享单一策略身份。
- `EVOLUTION_CLOSURE = WIRED_HUMAN_GATED`：闭环真实存在，但 Evolution→Candidate
  是人工治理，且无真实输入。
- `AI_CAPABILITY_GOVERNANCE = SOUND_ADVISORY`：权威边界强健（AI 不下单 + 逐笔 HITL），
  工具面 risk_level 未形式化。
- `ARCHITECTURE_DEBT = MODERATE`：Frozen Zone 外存在中等债务，均为 SIMPLIFY/ADAPT 级。
- `FROZEN_ZONE_STATUS = INTACT`：0 diff，无 correctness/safety 缺陷。
- `IMMEDIATE_CODE_CHANGE = NONE`。

## 13. 合规声明与结束条件

本审计未修改 production code / config / contracts / Safety Gate / HITL / OMS /
Protection / Reconciliation / Ledger / Evidence / REAL_TRADING_ELIGIBLE /
CERTIFIED_CANDIDATE / R3 / P5。未创建 Wave/Sprint/backlog/issue/PR。未为发现问题
而制造问题。当前 Mainline 收口状态不变（SAFE_TO_FREEZE_CURRENT_MAINLINE = YES）。

完成审计后立即停止，不实施任何建议。
