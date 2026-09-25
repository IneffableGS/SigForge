# Experiment 0 — Implementation Plan（Repository-Verified）

```text
READ-ONLY PLANNING DOCUMENT
IMPLEMENTATION NOT PERFORMED
TRADING = ZERO
COMMIT = NONE
PUSH = NONE
```

## 1. Planning Baseline

```text
UTC     = 2026-09-07T15:15:47Z（+本轮验证）
HEAD    = 369f9065815dea0f5bcfba59e7e12391651fcb9d
branch  = master
User WIP（7 files）UNCHANGED（audit 前后一致，未触碰）
```

## 2. Specification Authority

- `docs/audits/2026-09-07-experiment-0-implementation-specification.md`
  （8.4A-10 + 8.4A-10-SPEC-FIX-1）
- 冻结语义（不再重新设计）：BTCUSDT / 5m / MA5/MA20 event cross / leverage 5x /
  margin ≤ 10 USDT / notional ≤ 50 USDT / TP +1% / SL −0.5% / Max Hold 30min /
  one-shot；closed-candle boundary = `candle_close_time <= observed_now`
  （禁止 `observed_now − 5m`）。

## 3. Repository Findings

### 3.1 Max Hold 30min —— 已实际验证
```text
Position.expected_horizon: int | None        position_lifecycle.py:71
begin_entry(expected_horizon: int | None)    position_lifecycle.py:115
ExitController.register_open_from_fill:
    expected_horizon=int(horizon)            exit_controller.py:68
ExitTriggerEvaluator deadline:
    opened_at + timedelta(seconds=int(pos.expected_horizon) * 3600)
                                             exit_triggers.py:79
ExitReason.MAX_HOLDING 存在                 position_lifecycle.py:24
```
结论：`0.5 * 3600` 不可行——字段为 int（小时），`int(0.5)=0` → 无 deadline；
无秒级 capability；`ExitReason.TIME_STOP`/`MAX_HOLDING` 中 evaluator 只触发
TIME_STOP（hours）。

```text
MAX_HOLD_30M: BLOCKED（现状）
EXACT REASON: expected_horizon 为 hours-only int；无 seconds 字段/路径
MINIMAL FIX (additive，不进 Frozen Zone):
  - Position 增加 max_holding_seconds: int | None（默认 None）
  - begin_entry / ExitController.register_open_from_fill 透传
    （来源：intent.strategy_source["max_holding_seconds"]，由实验 producer 写）
  - ExitTriggerEvaluator：max_holding_seconds 存在 → deadline =
    opened_at + timedelta(seconds=max_holding_seconds)；否则沿用 hours 路径
  - trigger 使用 ExitReason.MAX_HOLDING（语义比 TIME_STOP 更精确）
```

### 3.2 Exit Race / Idempotency —— 已实际验证
```text
PositionState: FLAT→ENTRY_PENDING→OPEN→EXIT_PENDING→CLOSED（position_lifecycle.py:10-51）
request_exit（position_lifecycle.py:178-222）已实现：
  - CLOSED → ALREADY_CLOSED（rejected）
  - EXIT_PENDING + 同/低优先级 → DUPLICATE_OR_LOWER_PRIORITY_EXIT（rejected）
  - EXIT_PENDING + 更高优先级 → 覆盖（唯一 winner 提升）
  - protection_executed → record_only（venue 已平仓）
  - OPEN → EXIT_PENDING（close）
register_open（:136-165）：无 protection 不允许 OPEN（PROTECTION_REQUIRED）
complete_exit（:224-235）：EXIT_PENDING→CLOSED（单次）
ExitController.handle_exit_trigger（exit_controller.py:81-111）→ OMS
  execute_reduce_only_close（oms.py:228+）
```
结论：TP/SL/MaxHold 的「single exit winner / duplicate no-op / 二次触发拒绝」
已由 PositionManager 仲裁覆盖。Experiment 缺口 = **触发源接入点**：
TP/SL 由 Protector/venue conditional 触发（protection_executed），MaxHold 由
扩展后的 ExitTriggerEvaluator 触发；二者都汇聚到同一
`ExitController.handle_exit_trigger`。

### 3.3 TP/SL / Protector —— 已实际验证
```text
Protector._ensure_stop_loss/_ensure_take_profit/_cancel_protection
                                             protector.py:354-405
STOP_MARKET/TAKE_PROFIT_MARKET reduceOnly 校验  oms.py:958-1065
Binance stop/take helpers（reduceOnly）        exchange/binance.py:410-439
pipeline.run_protector / protector_stops_v0   pipeline.py:292-294,1237
```
实验计划：entry fill 后由 Protector/OMS 建立 venue-side conditional（基准 =
真实 fill price）；protection 建立失败 → FAIL CLOSED（position 保持
ENTRY_PENDING，按 register_open 语义不得 OPEN；立即走既有 escalation/
reduce-only close 路径，禁止裸仓）。

### 3.4 L1 Data Seam —— 已实际验证（同 8.4A-8）
```text
MarketDataHub.get_snapshot（hub.py:174）/ SnapshotQuery（models.py:31）
DataQuery(timeframe, limit≤1000)（models.py:23）
OHLCVBar.is_closed（models.py:41-51）——REST 末根被标 True（public_binance.py:42）
5m 在 _INTERVAL_MAP（public_binance.py:8-15）与 VALID_TIMEFRAMES（timeframe.py:3）
ccxt fallback 不填 is_closed → 必须 closed-only 守卫
```

### 3.5 Guard 模板 —— 已实际验证
`research_advisory/bridge.py:19 guard_research_advisory_intent(intent, approval)`
只做 source/provenance/structure；持久化 approval 由 Store/exec 层负责。
Experiment Guard 采用同一分层：Guard 不证明 persistence，不承担 Certification。

### 3.6 现有“experiment”抽象 —— 不可复用
```text
layer7_evolution/alpha/experiment.py（B3 research scheduler；研究面）
layer7_evolution/rl/experiment.py（FinRL research）
pilot/*（Human Pilot；SOL/USDT；evidence 隔离）
advisory（proposal→approval→RESEARCH_ADVISORY intent）
```
均不是「frozen mechanical strategy → 单次 Mainnet round-trip」的 live 实验抽象；
无现成 `src/sigforge/experiments/` namespace。

## 4. Architecture Delta

新增（最小）：
```text
src/sigforge/experiments/__init__.py
src/sigforge/experiments/contracts.py      （定义/状态/快照/决策 typed models +
                                            canonical/fingerprint helper）
src/sigforge/experiments/data_adapter.py   （closed-5m consumer）
src/sigforge/experiments/strategy.py       （MA5/20 producer + fingerprints）
src/sigforge/experiments/store.py          （append-only admission store）
src/sigforge/experiments/guard.py          （intent guard）
src/sigforge/experiments/lifecycle.py      （one-shot state machine + exit 协调）
```
Additive（已有文件，仅加值/字段，不改既有语义）：
```text
contracts/intent_source.py        + IntentSource.EXPERIMENTAL
strategy_engine/position_lifecycle.py  + Position.max_holding_seconds（additive）
strategy_engine/exit_controller.py     + register_open_from_fill 透传（additive）
strategy_engine/exit_triggers.py       + seconds deadline 分支（additive）
layer7_evolution/ledger.py（仅 kind 常量） + "experimental_strategy_outcome"
```

为什么不新增 `contracts.py` 之外更多文件：canonical/fingerprint 工具并入
contracts.py（复用 repo 既有“模块内 _sha256+canonical”惯例，如
research_certification.py / exploration_accounting.py），不建共享 util 层。

## 5. Exact File Mapping

| 用途 | File（新增/修改） | 备注 |
| --- | --- | --- |
| typed models/fingerprints | `experiments/contracts.py`（新） | Definition/Snapshot/Decision/状态 |
| L1 closed-5m | `experiments/data_adapter.py`（新） | 只读消费 MarketDataHub |
| MA producer | `experiments/strategy.py`（新） | 不触碰 StrategyEngine |
| admission store | `experiments/store.py`（新） | JSONL append-only（advisory store 模式） |
| intent guard | `experiments/guard.py`（新） | 仿 advisory guard 分层 |
| lifecycle | `experiments/lifecycle.py`（新） | one-shot + tick |
| enum | `contracts/intent_source.py`（改：additive） | +EXPERIMENTAL |
| seconds max-hold | `strategy_engine/{position_lifecycle,exit_controller,exit_triggers}.py`（改：additive） | 非 Frozen |
| eval kind | `layer7_evolution/ledger.py`（改：additive kind） | 不改语义 |

## 6. Interface Mapping

```text
Adapter   : ExperimentalMarketDataSnapshot(build(closed_bars,…)) 只读
Producer  : ExperimentalStrategyDecision | HOLD（fingerprint 覆盖）
Intent    : TradeIntent(IntentSource.EXPERIMENTAL,
            strategy_source={experiment_id, strategy_fingerprint,
            decision_fingerprint, market_data_fingerprint,
            signal_identity, max_holding_seconds, …})
Guard     : guard_experimental_intent(intent, admission) -> list[str]
Propose   : pipeline.propose(intent, trace_id=…)
Confirm   : pipeline.confirm_and_execute(approval_id, trace_id=…)   (Human HITL)
Fill      : OrderResult（真实 fill truth）→ lifecycle.ENTERED
Exit      : ExitController.handle_exit_trigger（TP/SL/MaxHold 唯一仲裁）
Eval      : EvaluationLedger.append(kind="experimental_strategy_outcome", …)
```

## 7. Data Adapter Plan

- 每次评估冻结单一 `observed_now`（t0）：所有 bar 用同一 t0 判
  `close_time <= t0`；不允许逐 bar 换 now。
- 连续性：`closed_bars[i+1].timestamp - closed_bars[i].timestamp == 300_000 ms`
  且 `close_time = timestamp + 300_000`；任何 gap/dup/out-of-order/invalid OHLC/
  wrong symbol/wrong timeframe → `DATA_INVALID`（禁止 auto-fill/sort/dedupe）。
- 需要 ≥21 consecutive closed bars（MA20 current + previous state），不足 →
  `INSUFFICIENT_HISTORY`；无数据/源不可用 → `DATA_UNAVAILABLE`；最后 closed bar
  过旧（阈值待定，默认 >2×interval）→ `STALE_DATA`。全部 → NO DECISION。
- fingerprint：canonical(symbol,timeframe,closed_bars,source)，**不含 observed_at**；
  同一 closed-bar 状态 → 同一 fingerprint。

## 8. Strategy Plan

- `experiments/strategy.py`：纯函数 `evaluate(closed_bars, definition) ->
  ExperimentalStrategyDecision | None(HOLD)`；MA5/MA20 event cross 逻辑按 spec §2；
  每根新 closed candle 至多一个 decision。
- 禁止：调用 StrategyEngine / certification / account / position-aware / ticker
  信号 / AI / retrain / adaptive。

## 9. Intent Plan

- 仅 LONG/SHORT 生成 `TradeIntent(EXPERIMENTAL)`；HOLD 无 intent；signal identity
  去重（store/lifecycle 层记录 consumed signals）。
- `IntentSource.EXPERIMENTAL`：
  - exact file：`src/sigforge/contracts/intent_source.py`
  - exact symbol：`EXPERIMENTAL = "EXPERIMENTAL"`（additive）
  - compatibility：既有值/caller 不变；新增 guard 校验该值
  - test impact：新增 guard/桥接测试；既有 advisory/pilot tests 不受影响

## 10. Guard Plan

- 位置：`TradeIntent 生成后 → ExecutionPipeline.propose 前`（仿 advisory CLI 调用点
  `cli/research_advisory.py:168`）。
- 检查（全部 fail-closed）：source==EXPERIMENTAL；store 有 approved Human
  admission；experiment_id/strategy_fingerprint/decision_fingerprint/
  market_data_fingerprint 存在且格式合法；signal identity 未消费；experiment
  未 completed/未 expired；leverage/margin/notional caps 合法。
- 不承担：Certification / Candidate eligibility / Production Authority / 25-key。

## 11. Entry Plan

- exact existing entry point：`ExecutionPipeline.propose`
  （`layer5_execution/pipeline.py:1085`）→ approval → `confirm_and_execute`
  （`pipeline.py:1234`，Human HITL）。
- exact new caller：`experiments/lifecycle.py::request_entry(decision)` 经 Guard 后
  调 `pipeline.propose`；approval 后由 Human CLI confirm。
- ENTERED 仅由真实 entry fill（OrderResult.success + fill truth）驱动
  （register_open_from_fill / ExitController，exit_controller.py:44-79）。
- venue caps 无法同时满足 margin≤10/notional≤50/5x → FAIL CLOSED（不自动放大）。

## 12. TP/SL Plan

- entry fill 后：真实 fill price → TP/SL（±1% / −0.5% LONG；SHORT 反向）→
  venue precision/tick/quantity 校验 → Protector/OMS venue conditional
  reduce-only（STOP_MARKET / TAKE_PROFIT_MARKET）。
- 建立失败 → FAIL CLOSED：position 不得进入无保护 OPEN；走既有 reduce-only
  close/escalation；记录 failure；reconciliation 以 fill truth 为准。

## 13. Max Hold Plan

- 采用 §3.1 additive（`max_holding_seconds=1800`）→ `ExitTriggerEvaluator`
  deadline = `opened_at + 1800s` → `handle_exit_trigger(MAX_HOLDING)` →
  ExitController → OMS reduce-only。
- `opened_at` 来自真实 entry fill 注册；不是 signal/order 时间。
- 驱动：Experiment lifecycle `tick()`（operator/CLI 或既有 Task Scheduler 入口
  周期性调用，如 p0/forward-collector monitor 模式）；不新建 scheduler framework。

## 14. Exit Race / Idempotency Plan

状态转换表（Experiment instance state ↔ PositionManager state）：

| Experiment State | Trigger | Condition | Action | Next State | Duplicate | Failure |
| --- | --- | --- | --- | --- | --- | --- |
| EXPERIMENT_NOT_STARTED | admission | approved+frozen | 就绪 | SIGNAL_DETECTED | 忽略 | no admission → no start |
| SIGNAL_DETECTED | decision LONG/SHORT | 数据有效+未消费 | intent+guard | ENTRY_PENDING | DUPLICATE_SIGNAL | DATA_* → NO DECISION |
| ENTRY_PENDING | propose/confirm | HITL+risk+policy | confirm_and_execute | ENTERED(fill) | 二次 intent 拒绝 | fill 失败 → 停（可重试仅限同 intent 未消费；不自动新建） |
| ENTERED | TP/SL/MaxHold | PositionManager OPEN | handle_exit_trigger | EXIT_PENDING | EXIT_PENDING 中低优先级 no-op；高优先级覆盖 | 无 protection → PROTECTION_REQUIRED |
| EXIT_PENDING | exit fill | OMS close success | complete_exit | EXITED | ALREADY_CLOSED rejected | close 失败 → 保留 EXIT_PENDING + escalation |
| EXITED | reconciliation | fills/OMS/position 一致 | RECONCILIATION | OUTCOME | no-op | FAIL → EXPERIMENT_COMPLETED_WITH_RECONCILIATION_FAILURE |
| OUTCOME | realized pnl（real fills） | recon PASS | eval append | EVALUATION_LEDGER | no-op | 缺 fill/fee → 不产出 |
| EVALUATION_LEDGER | append kind experimental | status=EXPERIMENTAL | — | EXPERIMENT_COMPLETED | no-op | ledger 写失败 → 保留证据状态并报告 |

TP/SL/MaxHold 竞争：全部汇聚 `ExitController.handle_exit_trigger` →
PositionManager.request_exit 唯一仲裁（已实现）；保护取消与实际 exit fill 一致
（Protector._cancel_protection + reconcile_with_truth）。

## 15. Reconciliation Plan

复用 `application/post_trade_closure.py`（M3）：exit fill 后写 RECONCILIATION；
entry/exit fill truth + OMS/position truth + experimental intent 一致性校验；
PASS → Outcome；FAIL → failure 状态保留（不伪造）。

## 16. Outcome Plan

复用 `application/outcome.py`（ensure_outcome_published）：仅真实 entry/exit fill +
实际 fees/funding；禁止 signal/candle/backtest P&L。

## 17. EvaluationLedger Plan

- additive kind `"experimental_strategy_outcome"`（`layer7_evolution/ledger.py`
  kind 常量/append payload；不改现有 kind/schema 语义）。
- payload：experiment_id / strategy_id / strategy_fingerprint /
  decision_fingerprint / entry fill truth / exit fill truth / exit reason /
  realized outcome / reconciliation status / experimental status=EXPERIMENTAL。

## 18. Governance Isolation Plan

静态（AST/import guard，仿现有 module-isolation tests）：
```text
experiments.* 不得 import：
  research_certification / certification_decision / candidate_lifecycle /
  strategy_engine.engine(StrategyEngine.decide) / layer5_execution.pipeline /
  OMS / Binance adapter / EvaluationLedger 写路径 / evidence_envelope
```
运行时：
```text
Experiment outcome → 永不产生 AlphaEvidence/Candidate/CertificationDecision；
experimental status 恒 EXPERIMENTAL；不改变 REAL_TRADING_ELIGIBLE。
```

## 19. Test Plan（未来实现；本轮不写）

每个未来 Commit 的测试集按 spec §23/§24 展开，含：
Data Adapter（closed/open/boundary/dup/order/gap/history/stale/unavailable/
invalid/wrong symbol/wrong tf/fingerprint deterministic）；Strategy（cross/
equality/repeat/fingerprint）；Intent（LONG/SHORT/HOLD/dedupe）；Guard（identity/
fingerprint/duplicate/completed/expired/caps）；Risk/Policy（5x/10USDT/50USDT
fail-closed）；Lifecycle（entry rejected/filled、TP、SL、MaxHold、race×3、
exit rejected/filled、recon PASS/FAIL、outcome、eval）；Governance isolation
（AST + runtime）。既有回归：advisory/pilot/execution sole path/
post_trade_closure/round-trip evidence/certification tests。

## 20. Commit A–F Detailed Plan

### Commit A — Experimental Market Data Seam
```text
Purpose: closed-5m BTCUSDT consumer + immutable snapshot + fingerprints
Files add: experiments/__init__.py, experiments/contracts.py（snapshot+canonical 部分）,
           experiments/data_adapter.py
Files modify: none（不碰 L1）
Forbidden: pipeline/OMS/ledger/certification/strategy_engine
Tests: adapter matrix；Frozen Zone check
Human Gate: NO · Trading: NO
```

### Commit B — Experimental Strategy + Decision Contract
```text
Purpose: frozen MA5/20 event-cross producer + definition/decision fingerprints
Files add: experiments/strategy.py；contracts.py 增补定义/决策模型
Files modify: none production
Tests: cross/equality/repeat/fingerprint; AST isolation（不 import certification）
Human Gate: NO · Trading: NO
```

### Commit C — Experimental Intent + Guard
```text
Purpose: EXPERIMENTAL intent production + admission store + guard
Files add: experiments/store.py, experiments/guard.py
Files modify: contracts/intent_source.py（+EXPERIMENTAL，additive）
Tests: guard matrix + store append-only + dedupe; advisory regression
Human Gate: NO（无交易）· Trading: NO
```

### Commit D — Experiment Lifecycle / Entry / Exit（最详细）
```text
Purpose: one-shot lifecycle；entry via pipeline；TP/SL/MaxHold + race 幂等
Files add: experiments/lifecycle.py
Files modify (additive, non-Frozen):
  strategy_engine/position_lifecycle.py（Position.max_holding_seconds,
    begin_entry 参数）
  strategy_engine/exit_controller.py（register_open_from_fill 透传 seconds）
  strategy_engine/exit_triggers.py（seconds deadline 分支；MAX_HOLDING trigger）
Forbidden: pipeline.py/OMS/binance/risk/policy（Frozen，零 diff）
Tests: §14 状态表全路径 + race + idempotency；exit_controller/position_lifecycle
      既有回归（test_pilot_*, test_alpha_traceability, test_protector_*）
Human Gate: NO（paper 验证）· Trading: NO
```

### Commit E — Reconciliation / Outcome / EvaluationLedger Integration
```text
Purpose: 真实 exit fill → RECONCILIATION → OUTCOME → EvaluationLedger
        （experimental kind）
Files modify: layer7_evolution/ledger.py（kind additive）
Files add: none（复用 M3/M4）
Tests: recon PASS/FAIL；outcome real-fill-only；eval payload/status；
       round-trip evidence 回归
Human Gate: NO · Trading: NO
```

### Commit F — Full Experiment 0 Validation
```text
Purpose: paper E2E 全链 + governance isolation + live dry-run 预演
Files add: tests（experiment0 paper e2e）
Tests: 全链状态机 + AST guard + paper FakeExchange E2E（含真实 fill 模拟）
Human Gate: YES（live authorization 前最后 gate）· Trading: NO（paper only）
```

## 21. Human Gates

```text
Admission Gate: Human 批准 Experiment 0 definition/fingerprint/参数 caps/
                one-shot（进入 Commit A–F 实施的前提）
Final Live Human Gate: AUTHORIZE EXPERIMENT 0 MAINNET ROUND-TRIP
                       （Commit F paper E2E + dry-run 通过后）
两者独立、均 fail-closed；本 Plan 不消耗任何 Gate。
```

## 22. Frozen Zone Impact

```text
FROZEN（0 diff）：layer5_execution/pipeline.py、oms.py、exchange/*、
risk/*、approval_policy.py、contracts/execution.py、certification_decision.py、
research_certification.py、candidate_lifecycle.py、strategy_engine/engine.py、
authority.py、persistence/decision_ledger.py、EvaluationLedger 本体语义、
BBO-CD 相关全部。
Additive（非 Frozen）：intent_source enum；Position/exit seconds 字段与分支；
EvaluationLedger kind；experiments/*。
```

## 23. Risks / Blockers

```text
BLOCKER-1: Experiment 0 Governance/Human Admission + Live Authorization 未发生
  WHY: 真实 Mainnet round-trip 必须先 Human 批准定义与 live
  MINIMAL CHANGE: 两个独立 Human Gate（§21）
  HUMAN DECISION REQUIRED: YES
BLOCKER-2: MaxHold 30min 现状不可表达（hours-only int）
  WHY: position_lifecycle.py:71/115；exit_controller.py:68；exit_triggers.py:79
  MINIMAL CHANGE: additive max_holding_seconds（§3.1）
  HUMAN DECISION REQUIRED: NO（实施期设计已定，仍需 Human 批准 plan）
BLOCKER-3: spec §11 的“MaxHold → TradeIntent”与 repo 既有“单 Exit Authority
  （ExitController）”表述需对齐
  WHY: exit_controller.py docstring 声明唯一 exit authority；Pilot 已用同一路径
  MINIMAL CHANGE: Plan 采用 ExitController.handle_exit_trigger(MAX_HOLDING)
    作为 MaxHold 出口（复用而非新建 CLOSE intent 第二路径）
  HUMAN DECISION REQUIRED: YES（对 spec 表述的 repo 对齐决定）
BLOCKER-4: Protection attach seam（entry fill 后立即建立 venue conditional）
  现有 Protector 由 pipeline.run_protector 周期性驱动；实验需 entry 后尽快建立
  MINIMAL CHANGE: lifecycle ENTERED 回调调用既有 protector/OMS 路径；失败 FAIL
  CLOSED（不进 Frozen）
```

## 24. End-to-End Chain

```text
L1 MarketDataHub                  existing
  → Experimental Data Adapter     NEW
  → ExperimentalMarketDataSnapshot NEW
  → Experimental MA5/20 Strategy  NEW
  → StrategyDecision              NEW(shape=existing contract)
  → TradeIntent(EXPERIMENTAL)     NEW(enum additive)
  → Experimental Guard            NEW
  → ExecutionPipeline.propose     existing FROZEN
  → Risk/Policy/Human Approval    existing FROZEN
  → confirm_and_execute→OrderCommand→OMS→Binance Mainnet  existing FROZEN
  → Entry Fill Truth              existing
  → Protector TP/SL (venue cond)  existing
  → MaxHold (ExitTriggerEvaluator) existing + additive seconds
  → Exit Fill Truth               existing
  → Reconciliation (M3)           existing
  → Outcome                       existing
  → EvaluationLedger(experimental kind) existing + additive kind
  → Experiment Completed          NEW
```

## 25. Implementation Readiness Verdict

```text
IMPLEMENTATION PLAN: READY_WITH_BLOCKERS
PRODUCTION CODE: UNCHANGED
CONFIG: UNCHANGED
TESTS: UNCHANGED
GOVERNANCE: UNCHANGED
FROZEN ZONE: UNCHANGED
USER WIP: UNCHANGED
TRADING: ZERO
COMMIT: NONE
PUSH: NONE

NEXT STEP:
  Human review / approval of Implementation Plan
  →（含 BLOCKER-3 spec/仓库对齐决定）
  → Phase 8.4A-12 implementation（Commit A→F，TDD，每步独立 commit）
```
