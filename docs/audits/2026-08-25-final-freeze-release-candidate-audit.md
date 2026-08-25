# Final Freeze / Release Candidate Audit

- 日期：2026-08-25（Asia/Shanghai）
- 基线：`master` @ `e17c64d`（含 entry 修复）
- 性质：只读收口审计 + 最终判定。不新增功能、不扩展研究。

## 0. 最终判定

```text
SAFE_TO_FREEZE = YES
```

前提：`CERTIFIED_CANDIDATE = NONE` 是外部研究条件（尚无通过 22bps+50+正净边缘的
真实信号），不是工程 blocker。工程面已无 MUST_FIX。

## 1. 刚修复的 entry 语义验证（本轮重点）

缺陷：`StrategyEngine._build_open` 把 `entry_price_basis=research.probability`，
`strategy_decision_to_intent` 据此 emit `EntrySpec(type="limit", price=probability)`，
会进入 OMS 以概率值覆盖市场价、错误放量下单。

修复（`e17c64d`）：
- `engine.py`：移除 `entry_price_basis=context.research.probability`。
- `intent_adapter.py`：`type="market"`、`price=None`（真实成交价在 confirm 时由
  `exchange.fetch_ticker_price` 解析）。
- 回归测试 `test_entry_never_uses_probability_as_price` 断言概率永不进入 entry price。

验证：`oms.execute_intent` 中 `price = confirm_price or context.current_price`，
`intent.entry.price is None` 时不再覆盖；`order_type="market"`，`amount =
equity * size_pct_equity / price`（size_pct_equity = position_size =
risk_budget_pct / stop_pct，语义正确）。

## 2. 模块真实工作状态（区分 Pilot/HUMAN 与 Alpha 证据）

| 模块 | 状态 | 证据 |
| --- | --- | --- |
| Research/Candidate/Certification | WIRED_NOT_EXERCISED | 无 certified candidate；链已接线 fail-closed |
| StrategyEngine | WIRED_NOT_EXERCISED | 认证/方向/仓位逻辑已实现，未以真实 alpha 触发 |
| strategy_decision_to_intent | TEST_VERIFIED（曾 BROKEN，已修复） | 修复 + 回归测试 |
| HITL / ApprovalManager | REAL_MAINNET_VERIFIED | Pilot round-trip（单胜者防重放） |
| OMS / Venue submission | REAL_MAINNET_VERIFIED | Pilot round-trip |
| Protection（STOP+TP reduceOnly） | REAL_MAINNET_VERIFIED | Pilot round-trip 实时核验 |
| Exit（reduce-only） | REAL_MAINNET_VERIFIED | Pilot round-trip |
| Reconciliation / Truth | REAL_MAINNET_VERIFIED | flat_verified=True |
| Ledger / Evidence | REAL_MAINNET_VERIFIED | 三方证明 |
| Outcome / Attribution / Evolution | WIRED_NOT_EXERCISED | 无真实 alpha outcome |

禁止混淆：以上 Pilot/HUMAN round-trip 只证明「执行面」；Alpha 面（candidate →
StrategyEngine → TradeIntent）是 TEST_VERIFIED，且 entry 语义缺陷已修复。

## 3. Authority / Fail-closed / 幂等 / 状态机 / 安全边界

| 项 | 状态 |
| --- | --- |
| authority ownership | 单一（PortfolioEngine / OMS / Venue / Submission / Final-flat / Approval / Safety） |
| fail-closed | 是（无 candidate → NO-INTENT → NO-ORDER；无 evidence → None） |
| 状态机 | approval/order/safety/submission 清晰 |
| 幂等/重复下单 | single-flight + client_order_id + approval 单胜者防重放 |
| 价格/数量 | entry 修复后 market@confirm_price；size_pct_equity = risk_budget_pct/stop_pct |
| 保护单 | STOP+TP reduceOnly positionSide（Pilot 已验证） |
| 退出/flat | reduce-only + 三方 flat 验证 |
| reconciliation/ledger/evidence | 单一权威，WORM/FAIL |
| 凭据隔离 | 多环境 fail-closed |

## 4. QuantDinger final blind-spot

未发现真实交易安全/correctness blocker。StrategyManifest / idempotency contract /
AI risk_level 等均记录为 post-freeze 治理项，不影响冻结，不实施。

## 5. 工具与测试证据

- CodeGraph：`strategy_decision_to_intent` blast radius = 1 生产 caller
  （StrategyIntentResolver）+ 1 测试，最小。
- Semgrep（p/security-audit）：strategy_engine 无安全发现。
- vulture：仅 2 个既有未使用 import（engine.py datetime/timezone，非本次引入）。
- py_compile：通过。
- 测试：155 个相关通过（strategy/candidate/authorization/OMS/approval/sizing/
  safety/pilot/protection/evidence-provider/E2E）。
- Frozen Zone：0 diff（跨 origin/master..HEAD 及工作区）。
- production code diff：仅 engine.py + intent_adapter.py + 测试文件。

## 6. 冻结边界

`layer5_execution/**`、`core/config/binance_env.py`、`core/secrets`、
`live_preflight`、`config/small_live|soak_demo`、HITL/Safety/OMS/Reconciliation/
Ledger/Evidence 语义、22bps/50/confidence 等 gate、`REAL_TRADING_ELIGIBLE`/
`CERTIFIED_CANDIDATE`/R3、Pilot/HUMAN 与 Alpha evidence 隔离。

## 7. 结论

```text
SAFE_TO_FREEZE = YES
REAL_ALPHA_TRADING_STATUS = ENGINEERING_READY_BLOCKED_BY_EXTERNAL（无 candidate）
MUST_FIX_REMAINING = NONE
EXECUTION_OS_STATUS = REAL_MAINNET_VERIFIED
ALPHA_ENTRY_STATUS = FIXED_AND_TEST_VERIFIED
ARCHITECTURE_STATUS = SOUND_WITH_DEBT（candidate 双 DTO 等，非阻塞）
```

完成审计后停止，不创建新 Wave/Sprint/backlog，不扩展研究。
