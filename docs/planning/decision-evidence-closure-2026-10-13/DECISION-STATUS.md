> `DRAFT — NOT APPROVED — DECISION EVIDENCE CLOSURE`

# Decision Status - 最小人类决定清单

## 必须由您签署(不可由 Codex 代替)

| # | 签署 | 影响 | 草案位置 |
|---|---|---|---|
| 1 | HD-07 Market provider(方案 A + R1 regime) | DEV-09 真实 Market 数据流 | FORMAL-SIGNOFF-DRAFTS.md 草案 1 |
| 2 | HD-08 Risk provider(方案 A + available/total 分离) | DEV-09 RiskContext 一致性 | FORMAL-SIGNOFF-DRAFTS.md 草案 2 |
| 3 | HD-09 Composition owner(方案 A coordinator) | DEV-10 编排归属 | FORMAL-SIGNOFF-DRAFTS.md 草案 3 |
| 4 | HD-04b D8 消费位置(coordinator 后置) | DEV-12 D8 接线 | 决策包 |

## 可由证据推导(建议确认，非强制)

| # | 确认项 | 推荐值 | 依据 |
|---|---|---|---|
| 5 | equity 口径 = free USDT(E1) | 与既有 pipeline 一致 | Frozen Zone 代码已确立 |
| 6 | venue_valid = run_venue_readiness().ready | 既有权威来源 | venue_readiness.py 已实现 |

## 可延后(不阻塞 DEV-09/10/12)

| # | 事项 | 原因 |
|---|---|---|
| 7 | HD-01 WIP 归属 | 不阻塞技术实现 |
| 8 | HD-06 研究 slice | 需要研究运行授权 |
| 9 | HD-10 G-20 verifier 契约 | 需真实 fill 验证 |
| 10 | HD-15 隔离仿真范围 | 需要运行授权 |
| 11 | HD-18 Handoff 契约 | 需要正式批准 |

## 技术实现完成清单(全部有测试证据)

| 项 | 文件 | 测试 |
|---|---|---|
| M06 binding-based lineage | production_authority_gate.py | 6 项 gate 测试 |
| DEV-09 R1 regime 派生 | strategy_decision_coordinator.py | 3 项整合 |
| DEV-09 正向全通(60 样本) | test_strategy_decision_coordinator_integration.py | 1 项整合 |
| DEV-10 编排幂等 | test_coordinator_idempotency.py | 1 项 |
| DEV-11 paper 收敛 | trade_service.py + test_paper_persisted_id_convergence.py | 3 项 |
| E2 total 接口 | base.py/binance.py/fake.py | fake 分离读取 |
| D8 消费点接线 | trade_service.py:368-378 | 28 项消费侧 |
| HD-01 fixture 修复 | test_evidence_binding.py | 33 项 |
| HD-08 available 透传 | strategy_decision_coordinator.py | 4 项真实合同 |
| HD-04c venue_valid 权威 | venue_readiness.py(既有) | 5 项既有测试 |
