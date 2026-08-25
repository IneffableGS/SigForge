# Production Trading Readiness / First-Principles System Audit

- 日期：2026-08-25（Asia/Shanghai）
- 基线：`master` @ `4332084`（生产代码 0 diff，Frozen Zone 0 diff）
- 性质：只读审计。不修改 code/config/contracts/gate/Frozen Zone。

## 0. 结论先行

发现一个真实的正确性缺陷（MUST_FIX_BEFORE_REAL_ALPHA_TRADE），位于 Alpha 驱动
入场路径（非 Frozen Zone），当前因无 certified candidate 而未触发，但一旦出现真实
candidate 就会被触发：

`StrategyEngine._build_open` 把 `entry_price_basis=context.research.probability`
（概率，0–1），`strategy_decision_to_intent` 据此构造 `EntrySpec(type="limit",
price=probability)`，`OMS.execute_intent` 用 `intent.entry.price` 覆盖真实市场价、
并以 `order_type="limit"` 下单。结果是「以概率值（如 0.7）为价格、数量被错误放大约
130 倍」的 limit 单。

该缺陷是 Alpha 路径特有的：Pilot 路径用 `type="market"` + `notional_usdt`，已通过
真实 Mainnet round-trip 验证，故未受影响、也未被发现。

## 1. REAL-TRADE BLOCKERS 与 BLOCKING_CHAIN

```text
BLOCKING_CHAIN =
Research/R3 evidence
  -> candidate -> certification -> StrategyEngine -> StrategyIntentResolver
  -> TradeIntent(entry.type="limit", entry.price=probability)   <-- BUG 在此
  -> HITL -> OMS.execute_intent(price=probability, order_type="limit")
  -> venue submission（错误价格/错误数量的 limit 单）
```

当前实际停住点：`CERTIFIED_CANDIDATE = NONE`（外部研究条件，正确 fail-closed）。
但这掩盖了后面的 `entry` 语义缺陷——它不是 blocker 的原因，只是「尚未触发」。

| 节点 | 分类 | 证据 |
| --- | --- | --- |
| CERTIFIED_CANDIDATE=NONE | 正确业务/安全 Gate + 外部条件不足 | R3/R4 全 hypothesis 未过 22bps 门 |
| R2/R3 evidence | 外部条件不足 | r3_evaluation_h24.json 全 certified=false |
| P0-B evidence_provider | 已完成、fail-closed | 57dfe58 |
| StrategyEngine / StrategyIntentResolver | 已接线 | Readiness 审计 §4 |
| TradeIntent entry 语义 | correctness bug | engine.py:157 + intent_adapter.py:42-43 + oms.py:544-581 |
| HITL / Risk / Safety / OMS / Protection / Exit / Truth / Reconciliation / Ledger | 单一权威、已接线 | 收口审计 |
| Outcome / Attribution / Evolution | 已接线、advisory | Post-Mainnet 审计 §7 |

## 2. REAL TRADING LOGIC CORRECTNESS（逐节点）

唯一正确性缺陷在 strategy decision → TradeIntent entry 这一节点，其余节点均
fail-closed 且单一权威。

| 步骤 | 输入 | 唯一权威 | 输出 | fail-closed | 重复/丢失/错单/phantom |
| --- | --- | --- | --- | --- | --- |
| certification | ResearchResult | certify_candidate(22bps+50+正净) | StrategyCandidate | 是 | 否 |
| strategy decision | StrategyCandidate | StrategyEngine.decide | StrategyDecision(OPEN/REJECT) | 是 | 否 |
| intent adapter | StrategyDecision | strategy_decision_to_intent | TradeIntent(entry limit@probability) | 否（语义错误） | 会产生错误价格/数量 limit 单 |
| HITL | TradeIntent | ApprovalManager | PendingApproval | 是（单胜者防重放） | 否 |
| OMS | TradeIntent+approval | OMS.execute_intent | OrderResult | 是（safety+risk） | 否（除 entry 价格错误） |
| venue submission | OrderCommand | Binance adapter | exchange order | 是（single-flight） | 否 |
| fill/position/protection/exit/flat | 见 §3 | OMS/Truth/Reconciliation | 闭环 | 是 | 否 |

## 3. MAINNET ROUND-TRIP 反向审计

| 逻辑 | 状态 | 证据 |
| --- | --- | --- |
| entry（Pilot 路径 type=market + notional） | REAL_MAINNET_VERIFIED | 0.06 SOL @ 94.18 |
| protection（STOP+TP, reduceOnly） | REAL_MAINNET_VERIFIED | 实时 venue 核验 |
| exit（sanctioned reduce-only） | REAL_MAINNET_VERIFIED | 0.06 @ 95.51 |
| flat（venue+OMS+reconciliation） | REAL_MAINNET_VERIFIED | flat_verified=True |
| Alpha 路径 entry（strategy_decision_to_intent → OMS） | TEST_VERIFIED_ONLY（且含 bug） | 仅 dry-run 测试 |
| Outcome→Attribution→Evolution | WIRED_NOT_EXERCISED | 无真实 alpha outcome |

关键区分：Execution 下游（OMS/保护/退出/对账）已真实验证；Alpha 上游的入场语义
（strategy_decision_to_intent）只被 dry-run 覆盖，且存在 bug。

## 4. ARCHITECTURE SOUNDNESS

| 维度 | 判定 | 说明 |
| --- | --- | --- |
| authority ownership | KEEP | 执行事实单一权威，无重复 |
| contract spine | KEEP | TradeIntent→PolicyVerdict→OrderCommand 完整 |
| state machine | KEEP | approval/order/safety/submission 状态机清晰 |
| dependency direction | KEEP | cognition→policy→execution→venue |
| execution/safety boundary | KEEP | OMS + SafetyGate 分离 |
| evidence/provenance | KEEP | WORM/FAIL + AlphaEvidence |
| entry 语义（strategy→TradeIntent） | ADAPT（含 MUST_FIX） | entry.type/price 语义错误 |
| single-instance assumptions | KEEP | 单进程，single-flight 充分 |

## 5. 模块真实工作状态（节选关键）

| Module | 责任 | 真实 caller | 持久化/证据 | 测试 | Mainnet | 状态 |
| --- | --- | --- | --- | --- | --- | --- |
| StrategyEngine | 认证+方向+仓位 | StrategyIntentResolver | decision ledger | 是 | 否 | WIRED_NOT_EXERCISED |
| strategy_decision_to_intent | 决策→TradeIntent | TradeService | decision ledger | dry-run | 否 | WIRED_NOT_EXERCISED（含 bug） |
| ApprovalManager | HITL 授权 | pipeline | approval store | 是 | 是(Pilot) | REAL_WORKING |
| OMS.execute_intent | 下单+成交 | pipeline | submission ledger | 是 | 是(Pilot) | REAL_WORKING |
| Protection/Exit/Truth/Reconciliation | 保护/退出/对账 | trading runtime | ledger | 是 | 是(Pilot) | REAL_WORKING |
| Attribution/Evolution | 归因/进化 | runtime resolver | eval ledger | 是 | 否 | ADVISORY_ONLY |
| P0-B evidence provider | symbol→evidence | trade callers | eval ledger | 是 | 否 | WIRED_NOT_EXERCISED |

## 6. 真实交易风险审计

| 风险点 | 判定 |
| --- | --- |
| entry 价格/类型（Alpha 路径） | MUST_FIX_BEFORE_LIVE（probability 当价格） |
| position sizing / risk_budget_pct | SHOULD_FIX（PortfolioEngine 算了 risk-budget sizing 但 OMS 未消费） |
| leverage / reduceOnly / stop / protection | ACCEPTABLE（Pilot 真实验证） |
| rounding / minNotional / lotSize / tickSize | ACCEPTABLE（pilot -4164 修复已落地） |
| duplicate submission / approval replay / timeout | ACCEPTABLE（single-flight + client_order_id + 单胜者） |
| exchange rejection / partial fill / cancel-retry / stale position / recovery | ACCEPTABLE（恢复/对账已接线） |
| flat verification / emergency flatten | ACCEPTABLE（Pilot flat_verified + safety 状态机） |

## 7. QuantDinger 第二轮对照（只问 blind spot）

| Q 能力 | SigForge 现状 | 真实 gap | 判定 | 影响交易安全 |
| --- | --- | --- | --- | --- |
| StrategyManifest | 双 DTO | 身份分散 | FUTURE RESEARCH | 否 |
| research→backtest→paper→live 身份连续 | 契约脊 + SignalBridge | 不共享单一身份 | FUTURE RESEARCH | 否 |
| lifecycle/state machine | approval/order/safety 状态机 | 无 | KEEP | 否 |
| idempotency/concurrency | single-flight + approval replay | 散点未成文 | FUTURE RESEARCH | 否 |
| AI tool risk boundary | AI 不下单 + HITL | 权威强，工具面未标注 | KEEP | 否 |
| experiment/provenance | AlphaEvidence + WORM | 无 | KEEP | 否 |
| portfolio/risk separation | PortfolioEngine + RiskGuard | 无 | KEEP | 否 |
| execution orchestration | serve vs serve-trading | 无 | KEEP | 否 |

结论：QuantDinger 未暴露新的真实交易安全盲区。本次发现的 entry 语义缺陷是 SigForge
自身 Alpha 路径未被真实数据触发所致，与 QuantDinger 无关。

## 8. FINAL VERDICT

```text
CURRENT_REAL_TRADING_STATUS =
  BLOCKED_CORRECTLY（无 candidate）
  但存在「一旦 candidate 出现即触发」的 entry 语义 MUST_FIX

REAL_TRADING_BLOCKERS =
  1. CERTIFIED_CANDIDATE=NONE（外部研究条件，非工程）
  2. Alpha 路径 entry.type="limit" + entry.price=probability（correctness bug）

MUST_FIX_BEFORE_REAL_ALPHA_TRADE =
  strategy_decision_to_intent 的 entry 语义：
  entry.type 应为 "market"、entry.price 应为 None（或真实市场价）

NOT_BLOCKING =
  candidate 外部条件、R3/R4 研究、candidate 双 DTO、strategy_source dict、
  idempotency 成文化、AI risk_level、StrategyManifest

ARCHITECTURE_STATUS =
  SOUND_WITH_DEBT

MODULE_REALITY =
  PARTIAL（Execution 下游 REAL_WORKING；Alpha 上游 entry 含 bug）

QUANTDINGER_VALUE =
  无真实交易安全盲区；仅 3 个 post-freeze 治理方向，均非 MUST_FIX
```

## 9. 关键问题回答

「如果明天出现一个满足 22bps+50+正净边缘的 certified candidate，SigForge 是否有
任何工程原因仍不能安全完成第一笔 Alpha-driven Mainnet trade？」

答案：YES。具体定位：

- src/sigforge/application/strategy_engine/engine.py:157
  entry_price_basis=context.research.probability（概率当价格）
- src/sigforge/application/strategy_engine/intent_adapter.py:42-43
  entry=EntrySpec(type="limit", price=decision.entry_price_basis)
- src/sigforge/layer5_execution/oms.py:544-581
  price=intent.entry.price（概率覆盖市场价）+ order_type="limit" 下单

后果：错误价格（概率值）+ 错误数量（equity*size_pct/概率）的 limit 单。Pilot 路径
（type="market" + notional_usdt）不受影响且已 Mainnet 验证，所以该缺陷此前未被触发。

这是唯一的 MUST_FIX；其余均为外部条件或 post-freeze 治理项，不是工程缺陷。

## 10. PRODUCTION_TRADING_READINESS_CHECKPOINT

```text
CURRENT_REAL_TRADING_STATUS    = BLOCKED_CORRECTLY (plus latent entry MUST_FIX)
EXECUTION_OS                   = REAL_MAINNET_VERIFIED (Pilot path)
ALPHA_ENTRY_PATH               = WIRED_NOT_EXERCISED + MUST_FIX (entry price bug)
MUST_FIX_BEFORE_REAL_ALPHA     = strategy_decision_to_intent entry semantics
FROZEN_ZONE                    = INTACT (0 diff)
IMMEDIATE_CODE_CHANGE          = NONE (audit only; fix not applied)
PRODUCTION_READINESS_VERDICT   = NOT_READY_FOR_ALPHA_DRIVEN_TRADE (until entry bug fixed)
```

本审计只诊断，不修复。完成审计后停止。
