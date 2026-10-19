# Factual Acceptance — DEV-09 / DEV-10 / DEV-11（2026-10-12）

> 证据等级区分：fixture 验证（合成数据、真实代码路径）≠ 真实来源证据 ≠ 生产环境验证 ≠ 生产授权。

## DEV-09 — Market/Risk context integration（SP-A3）

- **实现状态：** 已实现至授权边界。`build_strategy_candidate`（经既有 canonical confidence/economics producers 派生）、`build_market_context`（MarketSnapshot 透传适配）、`orchestrate_from_engine_context`（真实引擎 + M06 gate + producer seam）。
- **测试状态：** 6/6 上下文整合测试通过（本轮复验）；真实引擎 REJECT 路径（INSUFFICIENT_SAMPLE / REGIME_UNSUPPORTED）与 0 持久化已断言。
- **正向路径：** 60 样本（生产风格阈值）真实引擎 → gate → producer 持久化 → store 回读 round-trip **已在 fixture 级验证**（`test_strategy_decision_coordinator_integration.py::test_coordinator_full_positive_path_real_engine_persists`）。
- **证据强度：** fixture 验证（合成 substrate 数据，诚实标注）；非真实来源/生产验证。
- **未验证：** 真实 Market/Risk provider 数据流（HD-07/08/09 未决）；生产环境。
- **阻塞：** HD-07/08/09（provider/composition 归属）；HD-01 剩余范围（若需进一步 fixture 扩展）。

## DEV-10 — canonical StrategyDecision orchestration（SP-A3）

- **实现状态：** coordinator 为唯一编排 seam（`orchestrate_canonical_strategy_decision` + `orchestrate_from_engine_context`）；无重复实现（rg 全仓核验：无其他 produce_from_evidence 调用者，`StrategyEngine.decide` 在 engine/coordinator 之外无生产调用）。
- **测试状态：** 5 单元（REJECT 短路/委托透传/回读 fail-closed）+ 3 真实持久化整合（persist + find_by_id 回读 + 失败闭合）本轮复验通过。
- **权威边界核验（严格审查项）：** authority 暂存字段清除（`authority_id/strategy_identity/certification_decision_ref`）→ producer 从其自身 registry 解析重新绑定。安全性依据：① producer 对 evidence binding/身份/经济学一致性执行完整 fail-closed 校验；② gate 与 producer 的 authority 解析同源（同一 registry），TOCTOU 窗口内的 authority 失效会被 producer 再次解析捕获并 fail-closed；③ 清除的三个字段由 producer 从同一 certification_decision 输入重新绑定。**残余风险：** 双重解析增加一次 registry 查询（性能，非安全）。
- **阻塞：** 生产 caller 激活须 G-19→G-07→G-08 + HD-18。

## DEV-11 — persisted-ID consumer / paper 收敛（SP-A3/A4 边界）

- **实现状态：** `trade_service.py:465-471` — 携带 `strategy_decision_id` 的 trade 在所有模式路由至 canonical persisted-ID seam；无 ID 保持 legacy candidate/resolver 路径。
- **测试状态：** 3/3 收敛测试（paper+ID→canonical seam；paper 无 ID→legacy 且 canonical 零触发；live 路由不变）+ API paper 流回归 38 passed（本轮）。
- **授权/拒绝语义核验：** canonical seam 内 C06 要求 D7（缺即 `CANONICAL_PRODUCTION_BLOCKED` fail-closed）；venue gate 仅 live；`production_auto_confirm_forbidden` 仅约束 live/testnet 的开放类 intent（paper 的 auto-confirm 为既有 paper 语义，未被本变更改变）。
- **证据强度：** seam 单元/路由验证；非 G-09 关闭证据（真实调用链运行时验证仍缺）。
- **阻塞：** G-09 关闭需获批隔离运行时验证；legacy 无 ID 路径的最终退役策略需 owner 决定。
