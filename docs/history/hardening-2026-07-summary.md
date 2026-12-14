# 2026-07 系统加固阶段历史总结（Hardening Summary）

> **文档角色**：提炼并替代 `docs/hardening/` 中 21 份 2026-07 过程性阶段报告及同日重复生成的 8 份门禁快照日志。原始文件可在 Git 历史中追溯。
> **承重保留说明**：`src/sigforge/application/live_gate.py` 与 `tests/test_live_gate.py` 依赖 `docs/hardening/` 中的 9 份核心验收报告（按 glob 匹配），这些文件保留原路径不动。

## 1. 加固主线与核心成果（2026-07）

| 阶段 | 核心目标 | 关键落地成果 | 保留的承重报告 |
|---|---|---|---|
| **Execution Truth（Phase 1B–1D）** | 成交与持仓不可变真相、执行对账硬化 | 引入不可变成交回执（`fill_immutable_v0`）、主备对账与真相校验 | `Phase1C_Execution_Truth_Verification_Report.md`、`Phase1D_Truth_Hardening_Report.md` |
| **Safety Control Plane（Phase 2B1–2B5）** | 交易安全门、状态机、Kill Switch 与紧急平仓 | 实现安全状态机、交易安全门（`emergency_gate_v0` / `live_safety_gate`）、Kill Switch、Emergency Flatten 与集成验证 | `Phase2B3_Kill_Switch_Implementation_Report.md`、`Safety_Control_Plane_Verification_Report.md` |
| **Risk Control Plane（Phase 3A–3F）** | 风控状态、规则引擎、敞口保证金与保护性止损 | 完成风险设计审查、风控状态、规则验证、敞口与保证金约束、集成验证及保护性止损 | `Phase3A_Risk_Design_Review.md`、`Phase3E_Integration_Report.md` |
| **Operational Reliability（Phase 4）** | 运行时告警、熔断与运维可靠性 | 落地运维告警（`ops_alerts_v0`）与运维熔断（`ops_stops_v0`） | `Phase4_Operational_Reliability_Report.md` |
| **Research Trust（Phase 5）** | 研究可信度门禁与防过拟合规则 | 落地 `research_trust_v0` 检查与研究可信度运行手册（2026-11-04 按现状同步更新） | `Phase5_Research_Trust_Report.md`、`Research_Trust_Runbook.md` |
| **Engineering & Go/No-Go（Phase 6）** | 汇总门禁与 Go/No-Go 模板 | 落地 `sf admin live-gate` 检查框架（仅作加固清单报告，不直接授予实盘交易权限） | 已由 `live_gate.py` 代码固化，8 份 `20260727` 过程日志已清理 |

## 2. 经验与现行治理边界

1. **`live-gate` ≠ 实盘授权**：`sf admin live-gate` 仅是工程加固检查清单，不在 `/trade` 真实下单路径上；真实下单必须满足持久化 canonical `Decision` + D7 + C06/C07/C08 + attempt + venue readiness + 人工批准（或处于有效期内的限时实验交易器范围例外）。
2. **开关与实现强绑定**：2026-11-04 清理了无对应实现的旧开关 `walk_forward_spine_v0` 与 `live_comparison_v0`，防止门禁对已删除能力误报 `PASS`（守护测试：`tests/test_live_gate.py`）。
3. **文档引用守护**：`tests/test_live_gate.py::test_every_evidence_doc_the_live_gate_requires_exists_in_the_repo` 强制校验 `docs/hardening/` 下 5 组 glob 对应的 9 份保留文件存在。
