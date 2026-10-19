# VS-01C Implementation Record — TradeIntent -> C06/C07/C08 -> OMS

> Status: VS-01C = PASS（focused 范围）. No commit, no push. No real Binance order.

## 脊柱映射（只读结论）

| 问题 | 答案 | 证据 |
|---|---|---|
| C06 entry | `StrategyDecisionToTradeIntentAdapter.adapt`（sole owner）+ `TradeIntentProvenanceResolver.resolve`（逆向） | `strategy_decision_to_intent.py:31` |
| C06 输入/输出 | persisted Decision + D7 → canonical TradeIntent（Provenance v2 + authorization_id，strategy_source=None） | `_build_intent` |
| C07 唯一 gate | `ProductionCanonicalTradeIntentGate.validate`（source/provenance/D7 linkage/id + C06 逆解析） | `production_canonical_gate.py` |
| C08 | `ProductionExecutionAuthority`（生产模式强制 gate；paper 模式直通）+ `classify_c08_path`（alternate seams 归类） | `production_execution_authority.py` |
| OMS 边界 | `OrderManagementSystem.execute_intent/execute_command`，唯一 owner；调用方仅 pipeline 内部两处 | `oms.py:556,742`；调用点 `pipeline.py:492,1085` |
| reserve/consumed | RESERVED 不消费；SUBMITTING/SUBMITTED/ABORTED/COMPLETE 消费；consumed>=cap 即拒 | `attempt_ledger.py`；verifier |
| 生产侧 reserve 调用 | 无（提交缝此前只存在于测试装配中） | 全仓 grep：src 内零 reserve/mark/consumed_count 调用 |
| OMS 失败 | 结果 success=False → 记 ABORTED（消费掉单次 attempt，不自动重试） | 本缝实现 + T9 |
| Retry | 无安全 retry 语义 → 耗尽后明确 BLOCKED，重试需新 human authorization | T10 |
| 绕过 | 不存在 canonical 绕过：legacy helper 遇 STRATEGY_DECISION 返 None；非 canonical source 被 gate 拒 | T6/T11 |

## What changed

| Area | Change | Owner |
|---|---|---|
| C06 | 无修改（只消费） | - |
| C07 | 无修改（只消费） | - |
| C08 | 无修改（fake pipeline 注入驱动） | - |
| OMS | 无修改（未调用真实边界；fake 止于 authority 层） | - |
| Attempt | NEW `application/canonical_submission.py`（`submit_canonical_intent`：gate→reserve→propose→confirm→mark；失败记 ABORTED；零新规则） | 缝拥有者：VS-01C |
| Tests | NEW `tests/test_vs01c_spine_to_oms.py`（T1-T11，10 tests） | - |

## 关键发现（既有行为，未改）

重放在 C07 即被拒：reverse resolver 每次 fresh 重验 D7 绑定（含消费计数），
consumed>=cap 时以 C06_REVERSE_PROVENANCE_FAILED 拒绝，第二 submit 连 reserve
都到不了。这是纵深防御（C07-resolve + adapter-verify 双层查 ledger），T8/T10
以此为准断言。

## Tests

- Focused（NEW）：10 passed。
- Regression：VS-01A+VS-01B 32 passed；C07 gate 15 passed；D7 41 passed；C06 20 passed。
- Full pytest：NOT RUN。C07R assembly 大套件超出窗口未取数，不声称。

## Boundary

Frozen Zone ZERO-DIFF；C06/C07/C08/D7/Certification/REAL_TRADING_ELIGIBLE unchanged；
Binance：零接触（fake pipeline，无 testnet/mainnet）；legacy untouched；无新 namespace/Gate。

## Remaining blocker（VS-01D）

`OMS submission boundary REACHED（fake）`；下一步 VS-01D = 真实边界 →
Binance Demo → ExecutionTruth（fill 回灌、fee/funding/slippage 真实化）。
