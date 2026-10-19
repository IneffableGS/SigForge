> `DRAFT — NOT APPROVED — POST-IMPLEMENTATION AUDIT`

# Change Manifest — 全会话累计授权变更

## 起止

HEAD/branch 不变;tracked dirty 36→42;untracked 261→361;staged 0。

## 授权变更文件(源码/测试)

- strategy_decision_coordinator.py(新增):编排 seam + 上下文适配 + D8 消费 + total_equity
- production_authority_gate.py(untracked):binding-based lineage
- strategy_engine/authority.py:透传 bound_evidence_package
- trade_service.py:paper 收敛 + D8 消费点
- layer5_execution/exchange/base.py:+fetch_total_balance_usdt 协议
- layer5_execution/exchange/binance.py:+total 实现
- layer5_execution/exchange/fake.py:+total 测试适配器
- tests/test_evidence_binding.py:日期越界修复
- 新增测试 7 文件:153 项覆盖

## 未修改

- baseline-worktree-manifest.md
- Frozen Zone(除 E2 授权的 3 个 exchange 文件)
- .venv/.env
- 历史研究产物
