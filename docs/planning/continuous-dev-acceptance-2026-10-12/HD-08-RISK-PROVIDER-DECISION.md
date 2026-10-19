# HD-08 — Risk Provider 决策材料（DRAFT — NOT APPROVED）

> PAD-16 · 决策包 D-15 · 状态：OPEN / owner UNKNOWN · 决策建议，非批准。

## 1. 原始问题

权威 Risk snapshot provider 与账户/risk provenance、as-of/scope 契约。

## 2. 当前实现事实

- 引擎输入契约：`RiskContext`（equity_usdt 必需、exposure/leverage/limits，`strategy_engine/contract.py:118-133`）。
- 既有权威来源：pipeline repo 账户状态（`trade_service.py:462` open position 查询；`_account_equity` 账户权益）；`production_simulation/chain.py` 有 risk 上下文先例。
- 引擎自身风险拒绝：equity≤0 / exposure≠0 / leverage 非法 / max_position 超限（`engine.py:89-109`），fail-closed。
- 适配层：coordinator 直接接收 `RiskContext`（透传，未发明限额）。

## 3. 方案 A：由现有账户权威来源构造 RiskContext（推荐）

- equity/exposure 来自既有 repo/账户状态；RiskContext 透传；不发明新限额。
- 缺口（需裁决）：① equity 的权威口径（available vs total）；② exposure 聚合范围（单 symbol vs 组合）；③ as-of 时效。
- 验收：owner 指定来源口径；测试：账户状态 → RiskContext → 引擎风险拒绝路径真实触发。

## 4. 方案 B：独立 risk service

- 现有账户 repo + 引擎风险拒绝已覆盖决策需求；独立服务引入数据一致性/部署/权威边界成本，无真实业务需求证据。反对。

## 5. 推荐：方案 A。最强反对理由：账户 repo 的组合级 exposure 聚合口径未定义——需 owner 明确，不得默认。

## 6. 影响

- 批准后：DEV-09 真实 Risk 数据流接入；G-06 Risk 半边闭合。
- 不批准：现状保持；前端/上游伪造 RiskContext 的风险由透传边界+后续 D8 消费点共同约束（D8 risk_valid 未实现前不构成完整防线——已登记）。
