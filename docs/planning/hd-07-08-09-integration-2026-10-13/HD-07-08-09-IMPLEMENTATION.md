# HD-07/08/09 Implementation — Plan A 适配实现(2026-10-13)

## HD-07 Market provider(方案 A)

- 既有:`build_market_context`(`strategy_decision_coordinator.py`)— `MarketSnapshot`→`MarketContext` 透传(symbol/timestamp/funding_rate/regime),缺失 symbol/timestamp fail-closed(ENGINE_MARKET_*)。
- 本轮:真实合同整合测试证实 `MarketSnapshot`(真实 pydantic 合同)→ 适配 → coordinator → 引擎全链可用(见 TEST-EVIDENCE)。
- **阻塞项(regime 权威来源):** 既有合同未定义 regime 权威来源;适配器不发明——无 regime 时透传 None,真实引擎 REGIME_UNSUPPORTED 拒绝(已测试固化)。待 HD-07 签署时指定。

## HD-08 Risk provider(方案 A)

- 新增:`build_risk_context_from_account(*, equity_usdt, existing_exposure_usdt=None)` — 由既有账户权威事实(`exchange.fetch_balance_usdt` + `repo.get_open_position_for_symbol`)透传构造 `RiskContext`;权益 UNKNOWN fail-closed(ENGINE_RISK_EQUITY_MISSING,与 `_account_equity` 语义一致);不发明 max_position/max_loss/杠杆限额(保持 RiskContext 契约缺省)。
- 缺口(待 HD-08 签署):equity 口径、组合 exposure 聚合范围。

## HD-09 Composition owner(方案 A)

- coordinator 为唯一编排入口(rg 全仓核验,无第二 StrategyContext 组装/produce 调用者);authority 暂存清除→producer 重绑定语义经严格审查确认安全(producer 全量 fail-closed 校验 + 同源 registry 二次解析)。
- 边界:批准归属 ≠ production caller 激活;≠ G-07/08/19 关闭。

## 调用路径(已验证)

```
MarketSnapshot ──build_market_context──▶ MarketContext ─┐
账户余额接口 ──build_risk_context_from_account──▶ RiskContext ─┤
BoundEvidence + registry ────────────────────────────────┤
                                                        coordinator
                          → decide_with_canonical_authority(真实引擎+M06 gate)
                          → produce_from_evidence(权威绑定+校验)
                          → StrategyDecisionStore.write
                          → find_by_id 回读
```
