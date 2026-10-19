# Formal Sign-off Drafts — HD-07/08/09(READY FOR HUMAN SIGN-OFF)

> 依据 `human-approval-record-template.md`。审批字段(标 `________`)必须由有权主体本人填写;未填写前本文件不构成批准。签署后在 `approval-decision-register.md` 对应 PAD 行回填 RESULT。

## 草案 1 — HD-07 / PAD-15 / D-14:Market provider(方案 A)

- **决策问题:** StrategyContext 权威 Market snapshot provider 与 scope 契约。
- **批准范围(方案 A):** 指定 MarketSnapshot/AnalyzeService measured 管线为权威 Market 来源;经 `build_market_context`(`strategy_decision_coordinator.py`)构造 MarketContext;保留 symbol/timestamp/provenance 透传。
- **不包含:** regime 权威来源裁决(见 HD-07-REGIME-AUTHORITY-OPTIONS.md,单独裁决);freshness/as-of 具体数值(需 owner 附加定义);production caller 激活;任何 venue/交易。
- **依据与权衡:** measured provenance 管线既有;适配层已实现并测试;无并行市场数据定义。
- **依赖:** 无未决上游。
- **实施与测试证据:** `build_market_context` 6 项上下文/整合测试;真实 MarketSnapshot 合同整合(见 continuous-dev-acceptance-2026-10-12 目录)。
- **审批人身份:** ________ **权限依据:** ________ **审批时间:** ________
- **签署后登记步骤:** PAD-15 行回填 RESULT/APPROVER;HD-07 状态更新;DEV-09 解锁记录。

## 草案 2 — HD-08 / PAD-16 / D-15:Risk provider(方案 A)

- **决策问题:** 权威 Risk snapshot provider/provenance。
- **批准范围(方案 A):** 指定既有账户权威接口(`exchange.fetch_balance_usdt` + `repo` 持仓)为 RiskContext 事实来源;经 `build_risk_context_from_account` 透传;权益 UNKNOWN fail-closed。
- **不包含:** equity 口径裁决(free vs total——见 HD-08-EQUITY-SEMANTICS-OPTIONS.md,单独裁决);风险限额/杠杆策略定义;生产执行边界。
- **依据与权衡:** 既有账户接口为唯一账户事实来源;适配器零发明。
- **依赖:** 无未决上游;equity 口径裁决为**并行待决项**(不阻塞 provider 指定本身,但阻塞 sizing 语义最终确认)。
- **实施与测试证据:** `build_risk_context_from_account` + 账户接口整合测试(权益 UNKNOWN fail-closed 等)。
- **审批人身份:** ________ **权限依据:** ________ **审批时间:** ________

## 草案 3 — HD-09 / PAD-17 / D-16:Composition owner(方案 A)

- **决策问题:** StrategyContext 组合根(coordinator)指定。
- **批准范围(方案 A):** 指定 `strategy_decision_coordinator.orchestrate_*` 为唯一正式 StrategyDecision 编排入口;职责=引擎+M06 gate+producer+持久化+回读。
- **不包含:** production caller 激活;G-07/G-08/G-19 关闭;D8/OMS/Risk/HITL/Frozen Zone 变更;真实交易。
- **依据与权衡:** 唯一编排调用者(rg 全仓核验);职责分离清晰;无第二套组装。
- **依赖:** 无未决上游。
- **实施与测试证据:** 15 项 coordinator/整合/上下文测试(本轮 149 套件包含)。
- **审批人身份:** ________ **权限依据:** ________ **审批时间:** ________
