# Fail-Closed and Side-Effect Audit — 2026-10-13

## 拒绝路径(全部 0 持久化、0 外部副作用;测试断言覆盖)

| 路径 | 边界 | 测试 |
|---|---|---|
| MarketSnapshot 缺失/symbol 缺失/timestamp 缺失 | `build_market_context` ENGINE_MARKET_* | 上下文整合套件 |
| regime 缺失 | 引擎 REGIME_UNSUPPORTED(真实拒绝,适配器不发明) | test_regime_authority_source_blocked |
| 权益 UNKNOWN | `build_risk_context_from_account` ENGINE_RISK_EQUITY_MISSING | test_account_equity_unknown |
| RiskContext 对象缺失 | coordinator ENGINE_CONTEXT_MISSING | 同上 |
| symbol/scope 不匹配 | 真实引擎拒绝(`_evidence_scope_matches`) | test_symbol_mismatch |
| M06 lineage(binding 缺失/非 canonical/candidate/fp 不匹配) | gate(Plan A 语义,6 用例) | lineage gate 套件 |
| evidence binding 不匹配 / substrate 不一致 / trace 不匹配 | produce fail-closed(既有) | producer 套件 |
| 持久化失败 / 回读失败 | producer/coordinator fail-closed | coordinator 套件 |
| REJECT 短路 | coordinator 零写入 | coordinator 套件 |

## 副作用审计(真实事实)

- 未连接任何交易所/外部 API;未启动服务/研究/采集/推理;未执行交易;
- 全部测试使用 tmp_path 临时存储;
- Frozen Zone 0 触碰;`baseline-worktree-manifest.md` 未动;
- 无 stage/commit/push/reset/restore/clean/stash;
- 写入范围:coordinator 模块(HD-08 适配)、3 个测试文件(本轮 1 新增+2 上轮)、本目录文档——均在授权范围内。
