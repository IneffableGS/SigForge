# SigForge Production Hardening Roadmap

> **SUPERSEDED for Phase 1+**  
> 自 2026-07-25 起，Phase 1 及之后以  
> [`Production_Hardening_Roadmap_v2.md`](./Production_Hardening_Roadmap_v2.md)  
> 与 [`Production_Architecture_Review.md`](./Production_Architecture_Review.md) 为准。  
> 本文件保留作为 Phase 0 历史合同；勿再按本文件的 Phase 1–6 排期实施。

| Field | Value |
|---|---|
| **Baseline** | `v0.1.0-audit-baseline` |
| **Branch** | `develop/production-hardening` |
| **Audit** | `docs/audit/Quant_Trading_System_Production_Audit_Report.md` |
| **Tracker** | `docs/hardening/P0_Issue_Tracker.md` |
| **Status** | Phase 0 historical · Phase 1+ superseded by v2 |

---

## Phase 0

**Audit Baseline & Hardening Preparation**

### Objective

建立生产化改造基础：版本基线、审计文档、硬化分支、问题追踪、开发规范。

### Problems Solved

- 审计结果仅存在于聊天/分散文档，无法作为工程合同
- 缺少不可变 audit baseline 与专用 hardening 分支
- 缺少 P0 追踪与变更纪律

### Implementation

- Annotated tag `v0.1.0-audit-baseline`
- Branch `develop/production-hardening`
- `docs/audit/` + `docs/hardening/` 管理文档集
- 禁止本阶段修改交易/策略/OMS/Risk 核心代码

### Acceptance Criteria

- [x] Tag 存在且指向冻结提交
- [x] Hardening 分支存在且为唯一开发面
- [x] 审计报告与 Roadmap / Tracker / Guidelines / Change Log 齐备
- [x] 工作区可进入 Phase 1（文档与治理就绪）

---

## Phase 1

**Live Safety Foundation**

### Objective

建立 Live 安全准入机制；未通过 Gate 不得升档或开启真实资金路径。

### Problems Solved

- P0-6 Live Safety Gate
- 升档依赖人工 Runbook、可被绕过
- 配置/密钥/风控/对账预检未强制串联

### Implementation

- 统一 Live Safety Gate（机器强制 checklist）
- 绑定：Risk limits、Position Sync 状态、Kill Switch 可用性、资本限额、模式标志
- 失败 fail-closed；通过写入审计证据
- 测试 + 文档（Runbook 对齐）

### Acceptance Criteria

- [ ] Live / 升档路径无 Gate 通过则拒绝
- [ ] Gate 各项失败用例有自动化测试
- [ ] 文档说明触发条件与恢复步骤
- [ ] Change Log 记录 Issue `P0-6`

---

## Phase 2

**Execution Reliability**

### Objective

解决 Fill Confirmation、Position Sync、Reconciliation；补齐持仓保护路径。

### Problems Solved

- P0-2 Position Sync
- P0-3 Stop Loss Protection
- P1-1 Fill Confirmation Completeness

### Implementation

- 成交确认与幂等路径硬化
- Promotion/Restart 强制 Sync；不一致阻断开仓
- OMS ↔ Venue Reconciliation 报告与告警
- Stop / reduce-only 保护路径

### Acceptance Criteria

- [ ] Sync 失败时 OPEN/ADD/REVERSE 被拒绝
- [ ] Fill 与 Venue 对账差异可检测并告警
- [ ] 保护性平仓路径有测试覆盖
- [ ] Tracker：P0-2、P0-3 → 可验收状态

---

## Phase 3

**Risk Control System**

### Objective

建立 Equity Tracking、Daily Loss、Drawdown Control、Kill Switch 强制闭环。

### Problems Solved

- P0-1 Daily Loss Risk
- P0-4 Kill Switch

### Implementation

- 权益与日亏连续追踪（可信数据源）
- 触发后仅允许 reduce/close（或规定 flatten 策略）
- Kill Switch 与日亏/回撤联动；状态持久化与审计
- 运营恢复规程

### Acceptance Criteria

- [ ] 超限必定阻断新开仓（无可旁路路径）
- [ ] Kill Switch 可一键进入安全态并留下审计
- [ ] 恢复需显式手续且可测试
- [ ] Tracker：P0-1、P0-4 关闭条件满足

---

## Phase 4

**Operational Reliability**

### Objective

建立 Monitoring、Alerting、Recovery 的最小生产运维能力。

### Problems Solved

- P1-2 Observability & Alerting Gaps
- 故障发现与恢复过度依赖人工 checklist

### Implementation

- 关键路径健康探针与告警升级
- Recovery / Restart Drill 自动化或半自动
- Dashboard / 日报与 Incident Log 合同化
- SLO 初稿（可用性、同步延迟、告警 MTTA）

### Acceptance Criteria

- [ ] 关键失败必告警（可演示）
- [ ] Recovery Drill 可按 Runbook 复现且有记录
- [ ] 运维文档与代码行为一致

---

## Phase 5

**Backtest & Research Upgrade**

### Objective

建立可信回测系统，使研究结论可声明假设、可对比 Live，不可静默污染决策。

### Problems Solved

- P0-5 Backtest Reliability
- 多语义回测导致高估 Alpha

### Implementation

- 统一回测合同与成本/滑点模型
- 数据 provenance 与防污染规则
- Research vs Live 差异显式报告
- 回归测试锁定关键假设

### Acceptance Criteria

- [ ] 单一「可信回测」入口或明确分级标签
- [ ] 报告强制披露假设与 Live 差距
- [ ] P0-5 达到审计关闭标准

---

## Phase 6

**Production Trading Validation**

### Objective

Testnet → Small Capital Live 的受控验证，而非扩大功能面。

### Problems Solved

- 「Soak 通过」被误读为「可上真实资金」
- 缺少小资金实盘验收合同

### Implementation

- 仅在 Phase 1–5 关键 P0 关闭后启动
- 小资金、严格限额、Kill Switch 待命
- 固定观察窗口与退出条件
- 显式 Go / No-Go 裁决文档

### Acceptance Criteria

- [ ] 书面批准 + Gate 全绿证据包
- [ ] 观察窗口内无未解释的 Sync/风控事故
- [ ] No-Go 时可立即停机并保留审计

---

## Phase Dependency

```text
Phase 0 → Phase 1 → Phase 2 → Phase 3
                ↘         ↘
                 Phase 4（可与 2/3 部分并行，不得削弱安全项）
                              → Phase 5 → Phase 6
```

**硬规则：** 未完成 Phase 1，不得进入 Phase 6；未关闭 P0-1…P0-6，不得扩大 Live 资金。
