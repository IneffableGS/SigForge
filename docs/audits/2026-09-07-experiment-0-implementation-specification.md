# Experiment 0 — Implementation Specification / Repository Mapping

```text
READ-ONLY SPECIFICATION
IMPLEMENTATION NOT PERFORMED
TRADING = ZERO
COMMIT = NONE
PUSH = NONE
```

- Phase: 8.4A-10
- Date (UTC): 2026-09-07T15:15:47Z
- Status: SPECIFICATION ONLY（不改 production code / config / tests / governance / Frozen Zone）

## 1. Baseline

```text
UTC     = 2026-09-07T15:15:47Z
HEAD    = 369f9065815dea0f5bcfba59e7e12391651fcb9d
branch  = master
```

User WIP（unchanged，仅记录）：

```text
docs/audits/2026-08-27-cryptohftdata-e2e/e2e_report.json
docs/ops/native-soak-incident-log.md
scripts/chd_build_canonical.py
src/sigforge/application/confirm_outcome.py
src/sigforge/cli/main.py
src/sigforge/layer2_factor/engine.py
tests/test_native_alpha_projection.py
```

Runtime note：BBO-CD collector STOPPED（2026-09-07 07:40Z heartbeat 后无进程）——
与 Experiment 0 数据 seam 无关（Experiment 0 使用 MarketDataHub REST klines，不复用
BBO raw collector）。

## 2. Current Architecture Map

```text
L1 Data:      MarketDataHub.get_snapshot(SnapshotQuery) → DataQuery(kind=OHLCV,
              timeframe) → source registry → Binance USDT-M futures klines
              (keyless REST) / vision / ccxt fallback
              (layer1_data/hub.py:174,206,217; sources/registry.py:247,415;
               sources/public_binance.py:48-60; _INTERVAL_MAP 含 "5m":8-15)
Research:     layer7_evolution/research/*（validation/governance/wave*/evidence；
              Observation/Exploration 层 8.1A-1）
Decision:     layer4_decision（council/fusion/regime）
Strategy:     application/strategy_engine/{contract,intent_adapter,engine,
              exit_controller,exit_triggers,position_lifecycle}.py
Execution:    layer5_execution/pipeline.py（FROZEN）propose→approval→
              confirm_and_execute→OrderCommand→OMS→Binance adapter
Evolution:    layer7_evolution/ledger.py（EvaluationLedger）;
              alpha/evidence_envelope.py（正式 AlphaEvidence）
Certification: contracts/certification_decision.py + application/
              research_certification.py（单一权威）
Provenance:   persistence/decision_ledger.py（STRATEGY_DECISION/TRADE_INTENT/
              OUTCOME/RECONCILIATION stages）
Pilot:        pilot/*（Human Pilot 隔离；P3/P4；evidence 隔离；cert 恒 None）
```

## 3. Existing Reusable Components

### 3.1 L1（复用）
- `MarketDataHub.get_snapshot` / `SnapshotQuery(symbol, timeframe="5m",
  ohlcv_limit)`（`hub.py:174`）→ `OHLCVBar`（`models.py:41`，含 `is_closed`）。
- `DataQuery.limit` max 1000；`application/timeframe.py` VALID_TIMEFRAMES 含 `"5m"`。
- **注意**：REST 源把末根也标记 `is_closed=True`
  （`public_binance.py:42`），ccxt 源不回填 → **不能信任末根**，consumer 必须
  closed-only 守卫：`close_time <= observed_now`（已批准语义）。未收盘末根的
  close_time = open_time + 5m > observed_now，会被自动排除；不再额外扣除
  5m margin，因此最新一根已收盘 K 线在收盘瞬间即可被合法使用。

### 3.2 实时价格 / 执行报价（复用）
- Adapter interface `fetch_ticker_price(symbol)`（`layer5_execution/exchange/base.py:19`；
  Binance 实现 `binance.py:233-235` ticker["last"]）。
- `ExecutionQuote`（`contracts/execution_quote.py`）+ `fetch_execution_quote`
  （`exchange/execution_quotes.py:33`）+ stale gate（5s）。
- Pipeline `_context` 用 adapter price 构造 `RiskContext.current_price`
  （`pipeline.py:340-348`）；`_ensure_execution_quote`
  （`pipeline.py:1003-1019`，仅 `execution_quote_v0 ∧ allow_real_order`）。

### 3.3 Decision/Intent（复用输出契约）
- `StrategyDecision` dataclass（`strategy_engine/contract.py:140+`；
  `max_holding_seconds/expiry` 字段存在）。
- `strategy_decision_to_intent(decision, symbol, intent_source=…)`
  （`strategy_engine/intent_adapter.py`）——producer-agnostic 映射。
- `TradeIntent`（`contracts/intent.py`）`strategy_source` dict 可承载 experiment
  provenance。

### 3.4 Exit / Protection / OMS（复用，FROZEN）
- `OMS.execute_reduce_only_close`（`layer5_execution/oms.py:228+`）；
  STOP_MARKET / TAKE_PROFIT_MARKET reduceOnly 校验
  （`oms.py:958-1065`）；Binance stop/take helper
  （`exchange/binance.py:410-439`）。
- `Protector`：`_ensure_stop_loss/_ensure_take_profit/_cancel_protection`
  （`layer5_execution/protector.py:354-405`）。
- `ExitController` / `ExitReason.TIME_STOP`（`strategy_engine/exit_controller.py:102`；
  `position_lifecycle.py:18-23`）；`exit_triggers.py:58-85` 已有 time-stop
  deadline = `pos.opened_at + expected_horizon*3600`。
- Pilot 已示范整条真实退出链：`pilot/harness.py:201,227-312`
  （confirm → ExitController.handle_exit_trigger → evidence）。

### 3.5 Reconciliation / Outcome / Evidence（复用）
- M3 `RECONCILIATION` stage（`application/post_trade_closure.py`）。
- M4 `strategy_outcome` → `EvaluationLedger`（`layer7_evolution/ledger.py`）。
- M5 `FirstStrategyRoundTripEvidence` 校验器（`contracts/…evidence.py` +
  `application/first_strategy_round_trip.py`）。
- Advisory 模式（`research_advisory/{proposal_store,bridge,eligibility}.py`）
  是「persisted store → bridge → guard → TradeIntent」的现成模板。

## 4. Frozen Zone Map

```text
FROZEN / MUST NOT MODIFY:
  layer5_execution/pipeline.py（propose/confirm/risk/policy 编排）
  layer5_execution/oms.py · exchange/binance.py · exchange/base.py
  layer5_execution/risk/* · approval_policy.py
  contracts/execution.py · contracts/intent.py（可加字段?——见 5.3，
    仅 IntentSource 枚举可扩展，其余不改）
  contracts/certification_decision.py · application/research_certification.py
  application/candidate_lifecycle.py · strategy_engine/engine.py / authority.py
  layer7_evolution/ledger.py（EvaluationLedger 本体）
  persistence/decision_ledger.py
  BBO-CD config/launcher/collector

EXTENSION POINT（新增文件/新增 additive 枚举，不改 frozen 语义）:
  src/sigforge/experiments/**（新命名空间）
  contracts/intent_source.py 增加 EXPERIMENTAL（additive enum value）
  EvaluationLedger payload kind 新增 "experimental_strategy_outcome"
    （append-only 新 kind，不改现有 kind）
```

结论：Experiment 0 **可以不修改 Frozen Execution Spine 核心语义接入**
（所有执行/风险/政策/OMS 均走既有入口；新增对象全部位于实验命名空间）。

## 5. Experimental Extension Points

5.1 新命名空间建议：`src/sigforge/experiments/`（最小；不允许第二套
Execution/OMS/Ledger/Certification）。
5.2 建议新增对象（后续 Commit 计划）：
`data_adapter.py`（closed-5m consumer）、`strategy.py`（frozen mechanical
producer）、`contracts.py`（ExperimentalStrategyDefinition/Decision/…）、
`guard.py`、`lifecycle.py`（one-shot state machine）、`store.py`（append-only
definitions + Human admission）。
5.3 `IntentSource.EXPERIMENTAL`：当前枚举
`SIGNAL/AI/HUMAN/EXTERNAL/RESEARCH_ADVISORY`
（`contracts/intent_source.py`）——**不存在 EXPERIMENTAL**；需要 additive
value + 对应 guard 测试；不改任何既有值/调用。

## 6. Data Adapter Specification

```text
MarketDataHub.get_snapshot(BTCUSDT, 5m, limit=100)
  → ExperimentalStrategyDataAdapter（新增、只读）
      - closed-only：仅 `close_time <= observed_now` 的 bars（已批准边界；
        未收盘 bar 的 close_time 在未来 → 自动排除；无需额外 -5m margin，
        最新 closed bar 收盘后立即可用）
      - monotonic timestamp / duplicate detection / continuity（gap）validation
      - freshness（最后 closed bar 不应过期超过阈值）→ STALE_DATA
      - minimum history：至少 21 consecutive closed bars → 不足 INSUFFICIENT_HISTORY
      - source provenance（source_id / fallback 链 id）
      - deterministic fingerprint（canonical over symbol/timeframe/bars/source）
  → ExperimentalMarketDataSnapshot（typed immutable）
```

`ExperimentalMarketDataSnapshot` 至少含：`symbol / timeframe / closed_bars /
latest_closed_open_time / latest_closed_close_time / source /
source_provenance / quality_status / observed_at / fingerprint`。

失败语义：`DATA_UNAVAILABLE / DATA_INVALID / INSUFFICIENT_HISTORY /
STALE_DATA` → **NO DECISION**（不是 HOLD）。HOLD 仅代表数据有效且策略
明确无交叉。

Adapter 禁止：计算 MA / 判断方向 / 创建 Decision/Intent / 调用 Binance /
ExecutionPipeline / Risk / Policy / 写任何 Ledger / 触碰 Certification。

## 7. Strategy Specification

```text
Rule（event-based，frozen）:
  LONG  : MA5(t-1) <= MA20(t-1) AND MA5(t) > MA20(t)
  SHORT : MA5(t-1) >= MA20(t-1) AND MA5(t) < MA20(t)
  HOLD  : 无新 cross
每根新 closed candle 至多 1 个 StrategyDecision。
```

- MA 计算为确定性纯函数（新最小模块；仓库内无通用 MA5/20 可复用——
  仅 `application/backtest_service.py:53-60` 有 legacy 一次性 ma20）。
- 决策输入 = Adapter 输出的 closed bars（21+ 根）；永不使用未收盘 bar。

## 8. StrategyDecision Mapping

可复用 `StrategyDecision` dataclass 形状，但 **不复用 StrategyEngine.decide**
（其 certification coupling 仍存在：非 certified candidate → REJECT，
`application/strategy_engine/engine.py` + `authority.py`）。

Experiment producer 输出同形状对象，至少携带：
```text
experiment_id / strategy_id / strategy_version / strategy_fingerprint
symbol=BTCUSDT / timeframe=5m
signal_candle_open_time / signal_candle_close_time
action LONG|SHORT|HOLD
ma_fast_period=5 / ma_slow_period=20
previous_ma_fast/previous_ma_slow/current_ma_fast/current_ma_slow
reason
```
Decision fingerprint = SHA-256(canonical(strategy_fingerprint +
market_data_fingerprint + signal candle + MA params + MA values + action +
reason))。

## 9. TradeIntent Mapping

```text
LONG/SHORT → strategy_decision_to_intent(decision, symbol, intent_source=
             IntentSource.EXPERIMENTAL) → TradeIntent(strategy_source.exp_type=
             "EXPERIMENTAL", strategy_source.experiment_id/decision_fingerprint)
HOLD       → NO TradeIntent
```

需要 additive 扩展：`IntentSource.EXPERIMENTAL`；`strategy_decision_to_intent`
增加 `intent_source` 透传已支持（参数存在）；TradeIntent.strategy_source 已可
携带 provenance（无需改 schema）。现有 caller 不受影响。

## 10. Experimental Guard Mapping

最小 Guard 挂载层 = **TradeIntent 生成之后、ExecutionPipeline.propose 之前**
（与 advisory guard 同层；`research_advisory/eligibility.py` 为模板）。
职责（fail-closed）：
```text
- intent_source == EXPERIMENTAL
- experiment store 存在 approved Human admission record
- strategy_fingerprint / decision_fingerprint / market_data_fingerprint 齐备
- 未重复 signal（signal identity hash 已见）
- experiment 未完成 / 未超时
```
Guard 不证明 certification、不授予 production 资格；正式 25-key / Candidate /
Certification 完全不在实验路径上。

## 11. Entry Mapping

- Entry = `TradeIntent(EXPERIMENTAL, OPEN_LONG/OPEN_SHORT, market)` 走既有
  `pipeline.propose` → approval（live OPEN 天然 HITL）→ Human confirm →
  `confirm_and_execute`（既有 OrderCommand/OMS/Binance）。
- 参数契约：margin ≤ 10 USDT、leverage=5x、notional ≤ 50 USDT；若 venue
  min-notional/precision 无法同时满足 → **FAIL CLOSED**（不得静默放大资金）。
- 去重：signal identity = SHA-256(experiment_id + strategy_fingerprint +
  market_data_fingerprint + signal_candle_close_time + action)；重复 →
  DUPLICATE SIGNAL → NO intent。
- 一次 entry：`register_open_from_fill`（既有 lifecycle）只在真实 fill 后
  将状态置 ENTERED。

## 12. TP/SL Mapping

- 复用 venue-side conditional reduce-only：`Protector._ensure_stop_loss /
  _ensure_take_profit`（protector.py:354-405）与 OMS/Exchange stop/take
  helpers（oms.py:958-1065；binance.py:410-439）。
- 价格基准 = **真实 Entry Fill Truth 成交价**（LONG TP=fill*1.01 / SL=fill*0.995；
  SHORT 反向）；不得用 signal/klines 价格。
- 需经现有 precision/tick size/venue filters 合法化；合法化后无法保持原语义 →
  FAIL CLOSED。
- 最小扩展点：Protector 目前按 position 状态运行；实验需要「entry fill 后立即
  挂保护」的调用 seam——**新增实验 lifecycle 调用方**（复用 Protector/OMS，
  不修改 frozen 实现）。

## 13. Max Hold Mapping

- 复用 `ExitReason.TIME_STOP` / `exit_triggers.py`（deadline =
  `pos.opened_at + expected_horizon*3600`）与 `ExitController.handle_exit_trigger`
  （pilot/harness.py:227-235 同款路径）。
- `pos.opened_at` 来自真实 entry fill 注册（既有 position lifecycle）→ 满足
  “30 min 从真实 fill timestamp 起算”。
- 需在实现期验证 `expected_horizon` 是否接受 0.5（30min）的小数/秒级表达；
  若仅支持整小时，最小扩展 = 允许秒级 max_holding（additive，不进 Frozen
  Spine）。禁止新建 Time Service / Scheduler。

## 14. Reconciliation Mapping

复用 M3 路径：真实 exit fill 后 `record_post_trade_closure` 写
`RECONCILIATION` stage（`application/post_trade_closure.py`）与既有
Repository/OMS truth。PASS → Outcome；FAIL → 保留 failure state
（实验状态机 `EXPERIMENT_COMPLETED_WITH_RECONCILIATION_FAILURE`），不伪造成功。

## 15. Outcome Mapping

复用既有 outcome publication（`application/outcome.py`，
`ensure_outcome_published`）：真实 entry/exit fill + 真实 fees/funding →
`TradeOutcome`；禁止 theoretical/backtest/signal-price P&L。

## 16. EvaluationLedger Mapping

- 复用 `EvaluationLedger`（layer7_evolution/ledger.py）append-only。
- 新增 payload kind `"experimental_strategy_outcome"`（additive kind），至少关联：
  experiment_id / strategy_id / strategy_fingerprint / decision_fingerprint /
  entry fill truth / exit fill truth / exit reason / realized outcome /
  reconciliation status / experimental status。
- 状态恒 `EXPERIMENTAL`；永不写 `certified`/Candidate/Certification。

## 17. Governance Boundary

```text
ExperimentalStrategy ≠ Certified Candidate ≠ Production Strategy Authority
Experiment evidence ≠ AlphaEvidence / CertificationEvidence
Experiment outcome 不进入 evaluate_certification
Experiment 不改变 REAL_TRADING_ELIGIBLE / 25-key / Certification gates
重复/反手/扩展实验 = 新 Experiment instance（Experiment 1/2/…）需新 Human Admission
```

## 18. Implementation Delta

| Component | Existing | Proposed Change | New File? | Risk | Frozen? |
| --- | --- | --- | --- | --- | --- |
| L1 data | MarketDataHub/klines 5m fetch | 无 L1 修改（直接复用） | NO | 低 | NO |
| Data Adapter | 无 closed-only consumer | 新增 closed/continuity/freshness/fingerprint adapter | YES | 中（look-ahead） | NO |
| Strategy | 无 MA5/20 producer | 新增 deterministic event-cross producer | YES | 低 | NO |
| StrategyDecision | dataclass 可复用形状 | producer 输出同形状（新增字段承载 experiment provenance） | YES(module) | 低 | NO |
| TradeIntent | `strategy_decision_to_intent` 可复用 | `IntentSource.EXPERIMENTAL` additive；strategy_source 填充 | 改 intent_source.py（additive） | 低 | NO（非 frozen） |
| Experimental Guard | advisory guard 模板 | 新增 experiment guard（store approval + fingerprints + dedupe） | YES | 中 | NO |
| Entry | frozen spine propose/confirm | 实验调用方 + FAIL-CLOSED 资金/venue 检查 | 部分 YES | 中 | NO |
| TP/SL | Protector/OMS venue conditional | 实验 lifecycle 在 entry fill 后调保护 | 调用 seam YES | 高（竞态） | NO（frozen 实现不改） |
| Max Hold | TIME_STOP/ExitController | 复用 + 秒级 max-hold 适配（待验证） | 可能小改（additive） | 中 | NO |
| Reconciliation | M3 record_post_trade_closure | 复用（experiment correlation） | NO | 低 | NO |
| Outcome | outcome.py publication | 复用 | NO | 低 | NO |
| EvaluationLedger | 现有 ledger | 新 kind experimental_strategy_outcome（additive） | NO（只加 kind 常量） | 低 | NO（本体 frozen） |

## 19. Test Matrix（未来实现用，本轮未运行/未新增）

- Data Adapter：closed / open / duplicate / out-of-order / gap /
  insufficient history / stale / source unavailable / invalid OHLC /
  boundary（close_time == observed_now → accept；close_time > observed_now
  → reject，即 in-progress bar）/ closed-candle eligibility 与
  fingerprint/time semantics（同一 closed-bar 状态 → 同一 fingerprint；
  observed_at 不进 fingerprint；freshness/eligibility 独立于 fingerprint）/
  wrong symbol / wrong timeframe / deterministic fingerprint。
- Strategy：golden cross / death cross / no cross / equality / repeated
  evaluation / same input → same fingerprint。
- Intent：LONG→EXPERIMENTAL intent；SHORT→EXPERIMENTAL intent；HOLD→无 intent；
  duplicate signal → 无重复 intent。
- Guard：valid / non-experimental / missing experiment_id /
  missing strategy_fingerprint / duplicate entry / already completed。
- Risk/Policy：5x、margin≤10、notional≤50 及 FAIL CLOSED。
- Lifecycle：entry rejected/filled；TP；SL；Max Hold；TP×MaxHold race；
  SL×MaxHold race；exit rejected/filled；Recon PASS/FAIL；Outcome；EvalLedger。
- Governance：Experiment 0 不成为 Candidate/Certified、不改 Authority、
  不绕过 Certification（AST/import guard）。

## 20. Commit Plan（未来；本轮不 commit）

```text
Commit A: experimental market data seam（adapter + snapshot + tests）
Commit B: experimental strategy + decision contract（producer + fingerprints + tests）
Commit C: experimental intent + guard（IntentSource.EXPERIMENTAL + guard + tests）
Commit D: experiment lifecycle / entry / exit（one-shot SM + protection + max-hold + tests）
Commit E: reconciliation / outcome / evidence integration（experimental kind + tests）
Commit F: full Experiment 0 validation（paper E2E + governance isolation + live dry-run gates）
```

## 21. Risks / Blockers

```text
BLOCKER-1（Governance，非代码）
  WHY: 尚无 Human-approved Experimental Strategy governance /
       Experiment 0 definition（margin/leverage/TP/SL/MaxHold 参数仍需正式冻结）
  EXACT FILE: 本 spec + 未来 governance doc（docs/research/...）
  MINIMAL REQUIRED CHANGE: Human 批准 Experiment 0 定义与资金/风险参数；另需
       live authorization（真实 Mainnet round-trip 前的最终 Human Gate）
  GOVERNANCE IMPACT: 不改任何 Certification gate；新增独立实验语义
BLOCKER-2（数据，已定位）
  WHY: REST klines 末根 is_closed=True 不可信；无 closed-only strategy consumer
  EXACT FILE/MODULE: layer1_data/sources/public_binance.py:42（+ ccxt 源缺字段）
  MINIMAL REQUIRED CHANGE: 实验 Data Adapter closed-only 守卫（不改 L1）
BLOCKER-3（Max Hold 表达，待实现期验证）
  WHY: exit_triggers.py:79 deadline = opened_at + expected_horizon*3600；
       30min 需 0.5h 或秒级表达，类型/语义待验证
  MINIMAL REQUIRED CHANGE: 若 int-only → additive 秒级 max_holding（不进 Frozen Spine）
BLOCKER-4（Exit 竞态）
  WHY: TP/SL/MaxHold 并发需幂等 EXIT_PENDING 状态机
  MINIMAL REQUIRED CHANGE: Experiment lifecycle 单实例状态机 + 幂等 guard
       （复用 Protector/ExitController 现有取消保护语义）
```

## 22. Final Recommendation

Experiment 0 在架构上可接入现有 L1 + Frozen Spine + Protector/ExitController +
Reconciliation/Outcome/EvaluationLedger，**无需修改 Frozen Execution Zone**；
必须新增的是实验命名空间内的最小模块与 additive `IntentSource.EXPERIMENTAL`。
真正阻塞前进的是 Human Governance 批准（Experiment 0 参数冻结 + live
authorization），不是代码架构。建议顺序：Human 批准本 spec → writing-plans →
Commit A–F（每步 TDD + governance isolation tests）→ paper E2E → live dry-run
→ 最终 live Human Gate。

```text
IMPLEMENTATION SPEC STATUS: READY_WITH_BLOCKERS
FROZEN ZONE: SAFE
DATA SEAM: READY（thin adapter required, not blocked）
STRATEGY SEAM: READY
INTENT SEAM: READY（additive IntentSource.EXPERIMENTAL required）
EXPERIMENTAL GUARD: READY（new module required; advisory pattern exists）
ENTRY: READY（frozen spine reuse; venue cap FAIL-CLOSED）
EXIT: READY（venue conditional + ExitController reuse; lifecycle seam new）
RECONCILIATION: READY（M3 reuse）
EVALUATION: READY（M4 reuse + additive experimental kind）
GOVERNANCE: BLOCKED（需 Human 批准 Experiment 0 定义与 live 授权）
TRADING: ZERO
IMPLEMENTATION: NOT PERFORMED
```
