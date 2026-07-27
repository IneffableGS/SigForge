# SigForge Production Hardening Roadmap v2

| Field | Value |
|---|---|
| **Status** | **FROZEN** · AUTHORITATIVE for Phase 1+ |
| **Freeze** | Phase 0.8 · [`Architecture_Freeze_Confirmation.md`](./Architecture_Freeze_Confirmation.md) |
| **Canonical Spec** | [`../architecture/Production_Architecture_Specification.md`](../architecture/Production_Architecture_Specification.md) |
| **Supersedes** | [`Production_Hardening_Roadmap.md`](./Production_Hardening_Roadmap.md)（Phase 0 记录保留；Phase 1+ 以本文件为准） |
| **Review** | [`Production_Architecture_Review.md`](./Production_Architecture_Review.md) |
| **Baseline** | `v0.1.0-audit-baseline` |
| **Branch** | `develop/production-hardening` |
| **Target A (180d)** | Production Grade Personal Quant Trading System |
| **Target B (365d)** | Small Prop Desk Architecture |
| **Non-Goals** | Multi-Venue · Multi-Book · Institution Grade |

```text
Production Hardening Roadmap v2 = FROZEN
```
Amendment requires dated Architecture Freeze Amendment — no silent schedule changes during implementation.

---

## Why v2

原 Phase 划分按 P0 Issue 瀑布推进，存在依赖倒置：

- Live Safety Gate 单独先行 → 易成清单剧场
- Kill Switch 过晚 → Gate/日亏缺少安全收敛点
- Position Sync 与 Fill Reconciliation 未强制同平面设计
- Risk 被当作“第三阶段才系统设计” → 接口漂移

v2 改为 **Trading Planes**：先设计平面合同，再分波交付。

---

## Phase Map（Overview）

```text
Phase 0    Audit Baseline                         [DONE]
Phase 0.8  Production Architecture Freeze         [DONE / FROZEN]
Phase 1    Execution Truth Plane                  [DONE — 1C-R Re-Verification PASS]
Phase 2    Safety Control Plane                   [DONE — 2B-1..2B-5; Kill · Gate · Flatten · Safety Layer]
Phase 3    Risk Control Plane                     [DONE — 3A→3F COMPLETE · Daily-Loss/DD/Exposure closed-loop · P0-1 + P0-3 CLOSED]
Phase 4    Operational Reliability Plane        [DONE — runner+auto-close+block_open gate · deferred: external transport/last_order_age]
Phase 5    Research Trust Plane                [DONE — BacktestDisclosure+WalkForward+ResearchTrustGate]
Phase 6    Small Capital Validation Plane         → Personal Production Grade (≤180d)
Phase 7    Prop Desk Evolution                    (181–365d)
```

```text
Phase 0 → 0.8 → 1 → 2 → 3 → 6
                     ↘ 4（可与 3 部分并行）
                           ↘ 5（可与 6 部分并行；阻塞扩资）
                                                → 7（365d）
```

---

## Phase 0 — Audit Baseline & Hardening Preparation

**Status:** DONE

### Objective

建立版本基线、审计文档、hardening 分支与治理规范。

### Acceptance Criteria

- [x] Tag `v0.1.0-audit-baseline`
- [x] Branch `develop/production-hardening`
- [x] `docs/audit/` + `docs/hardening/` 治理文档

---

## Phase 1 — Execution Truth Plane

**Status:** DONE (1A design frozen · 1B/1D implemented · 1C-R Re-Verification PASS)

### Objective

建立 **可交易真相**：没有真相，不允许认为系统“可 Live”。

### Problems Solved

- P0-2 Position Sync（核心）
- Fill Reconciliation / Fill Confirmation
- Startup Recovery
- State Persistence（trading/recovery 状态）

### Design Rule

**Position Sync · Fill Reconciliation · Startup Recovery · OMS Position Projection 必须同一设计包。**  
允许子 PR 交付，禁止语义分叉。

### Implementation（合同级，非本阶段写代码）

- OMS：accepted ≠ filled；fill 不可变
- Restart/Promotion：Sync Mandatory；不一致 → fail-closed（仅 CLOSE/REDUCE/RECOVERY）
- Reconciliation 报告：orders / fills / positions vs Venue
- 冷启动默认安全态；未恢复禁止开仓
- 明确禁止：用钱包余额冒充合约仓位

### Acceptance Criteria

- [ ] 不一致时 OPEN/ADD/REVERSE 100% 拒绝（自动化测试）
- [ ] Fill 与 Venue 差异可检测、可报告
- [ ] Restart Drill：未 recovery 前无法开仓；recovery 后行为可证明
- [ ] 状态重启后可恢复（recovery/trading state）
- [ ] 文档与 Change Log 更新

### Exit → Phase 2

Truth 未过，不得宣称 Gate 有效。

---

## Phase 2 — Safety Control Plane

**Status:** DONE (2A design frozen · 2B-1..2B-5 implemented; 65 tests passed)

### Objective

建立 **可停机、可准入** 的安全原语。

### Problems Solved

- P0-4 Kill Switch（提前：原 Phase 3 → 现 Phase 2）
- P0-6 Live Safety Gate（不再孤立先行）
- Emergency Flatten（最小可用）
- Block-Open 与安全态持久化

### Design Rule

Gate **检查** Safety 原语；Kill/Flatten **实现** 安全态。二者同 Phase 设计。

### Implementation（合同级）

- Kill Switch：独立于策略；进入 HALTED/安全态；审计日志
- Live Safety Gate v1：mode · keys · Truth-OK · Kill-armed · risk config present · capital limits present
- Emergency Flatten v0：受控减仓/平仓；失败告警；不静默
- 恢复手续：显式、可测试、可审计

### Acceptance Criteria

- [ ] Kill 触发后新开仓全拒
- [ ] Gate 在 Truth 失败或 Kill 未就绪时拒绝升档/Live
- [ ] Flatten 演练在 Testnet 可复现
- [ ] 恢复路径不会“悄悄恢复开仓”

### 对原问题的回答

| 问题 | v2 答案 |
|---|---|
| P0-3 Stop Loss 是否应属 Phase 1？ | **否** → Phase 3（依赖真相与下单能力） |
| Kill 是否应提前？ | **是** → Phase 2 |
| Sync 是否应与 Reconciliation 一起？ | **是** → Phase 1 同平面 |

---

## Phase 3 — Risk Control Plane

**Status:** DONE (3A→3F COMPLETE · Daily-Loss + Max-DD + Exposure closed-loop → Safety HALT, non-bypassable · P0-3 Protective Stops graded escalation COMPLETE · P0-1 + P0-3 CLOSED)

### Objective

建立 **强制风险闭环**（Personal Grade 核心）。

### Problems Solved

- P0-1 Daily Loss Risk
- Drawdown Control
- Equity Service
- Position / Exposure Limits
- P0-3 Stop Loss / Protective Exits
- Risk 与 Kill/Flatten 联动

### Design Rule

**Risk Plane 一次性设计、分波实现。**  
禁止只加配置项不接强制后果。

### Implementation（合同级）

- Equity Service：单一权威权益 + 降级策略（降级时 fail-closed 或只减不加）
- Daily Loss / Drawdown：超限 → block-open →（策略）Kill 或 Flatten
- Limits：单标的 / 名义 / 杠杆 / 瘦资本 clamp
- Protective Stops：持仓保护路径（exchange-side 或 system watchdog）；失败告警
- 所有触发写审计

### Acceptance Criteria

- [x] 超日亏/回撤无法继续开仓（无旁路） — Phase 3E
- [x] Equity 数据源与降级行为有测试 — Phase 3B/3E fail-closed
- [x] 保护性退出演练通过 — Phase 3F（演练清单已归档；test_protector_stops_integration.py）
- [x] Tracker：P0-1、P0-3 达关闭条件 — Phase 3E / 3F

---

## Phase 4 — Operational Reliability Plane

**Status:** COMPLETE (2026-07-27) — 关键失败告警 + Health 评分/block_open + Incident 记录（per-check 自动关闭 auto:recovered）+ `auto:ops` 升级（flag-gated, 单一 HALT 权威）+ `/health` 面板 + Restart/Kill 演练模板 + 库式 runner tick + `admin ops-health-tick` CLI + `ops_block_open_v0` 开仓硬门禁（CLOSE 豁免）. 延后: 外部告警传输 / last_order_age. 证据: `docs/hardening/Phase4_Operational_Reliability_Report.md`.

### Objective

故障可发现、可响应、可复盘。

### Problems Solved

- Monitoring / Metrics / Alerting
- Health Score ↔ 交易阻断耦合
- Watchdog / Circuit Breaker
- Dashboard / Operational Status
- Incident Management

### Parallelism

可与 Phase 3 **部分并行**，但不得替代 Risk 强制项。

### Acceptance Criteria

- [x] 关键失败（Sync/Kill/下单/行情心跳）必告警 — Phase 4（audit 恒开；OpsReliabilityService + Notifier）
- [x] Health 恶化可触发 block-open 或升级告警（合同明确）— Phase 4（OpsHealth.block_open + ops_escalate；flag ops_stops_v0 / ops_block_open_v0）
- [x] Incident：级别、记录、关闭条件 — Phase 4（IncidentLog SEV1–3 OPEN/CLOSED；Runbook §3/§6 关闭条件）
- [x] Restart / Kill Drill 有运维记录模板 — Phase 4（docs/hardening/Ops_Reliability_Runbook.md §5–§7）

---

## Phase 5 — Research Trust Plane

### Objective

研究结论诚实、可声明、可对比 Live；**阻塞扩资，不阻塞“极小资金安全验证”的最低门槛**（最低披露仍要有）。

### Problems Solved

- P0-5 Backtest Reliability
- Slippage / Funding / Partial Fill 合同
- Walk-forward / Robustness（Personal 最低集）
- Experiment / Evaluation 透明度

### Acceptance Criteria

- [ ] 可信回测入口或分级标签存在
- [ ] 报告强制披露假设与 Live 差距
- [ ] 扩资 Checklist 引用本 Phase 门槛
- [ ] 禁止未披露回测作为加仓唯一证据

---

## Phase 6 — Small Capital Live Validation

### Objective

Testnet → **Small Capital Live** 受控验证；达成 **Personal Production Grade**。

### Preconditions

- Phase 1–4 关键验收通过
- Phase 5 最低披露完成（完整稳健性可继续增强）
- 书面：本金上限、日亏、退出、负责人

### Acceptance Criteria

- [ ] Gate 证据包 + 书面批准
- [ ] 观察窗无未解释 Truth/Risk 事故
- [ ] No-Go 可立即 Kill 并保留审计
- [ ] 宣布 Personal Production Grade 的 Go/No-Go 文档归档

---

## Phase 7 — Prop Desk Evolution（181–365 Days）

### Objective

演进到 **Small Prop Desk Architecture**（仍非 Institution）。

### Scope

- Multi Strategy Isolation
- Strategy-level limits / kill
- Capital Allocation
- Portfolio Risk Management
- 仍：**Single Account · Single Primary Venue（Binance）**

### Non-Scope

- Multi-Venue
- Multi-Book
- Institution Grade Infra

### Acceptance Criteria

- [ ] 策略可独立停机而不必然销毁账户级安全态合同
- [ ] 组合层敞口/配额可强制
- [ ] 扩资与策略上线有 Desk 级规程

---

## P0 Remapping（Tracker 对齐建议）

| ID | Issue | v2 Phase |
|---|---|---|
| P0-1 | Daily Loss Risk | Phase 3 |
| P0-2 | Position Sync | Phase 1（Truth Cluster） |
| P0-3 | Stop Loss Protection | Phase 3 |
| P0-4 | Kill Switch | Phase 2（提前） |
| P0-5 | Backtest Reliability | Phase 5 |
| P0-6 | Live Safety Gate | Phase 2（与 Kill 同平面） |
| （新增合同） | Fill Reconciliation + Startup Recovery | Phase 1 |
| （新增合同） | Emergency Flatten | Phase 2 |
| （新增合同） | Equity Service | Phase 3 |

> Tracker 文件更新应在进入 Phase 1 实现前完成；本文件为架构合同，本阶段不改代码。

---

## 30 / 90 / 180 / 365 对齐

| Horizon | Phases | Outcome |
|---|---|---|
| 30 Days | 1 + 2 启动并完成 Truth；Safety 达可用 | Testnet 真相+可停机 |
| 90 Days | 2 完成 + 3 + 4 MVP | Testnet Ready；Risk 强制 |
| 180 Days | 5 最低 + 6 | **Personal Production Grade** |
| 365 Days | 7 | **Small Prop Desk**（非 Institution） |

---

## Hard Rules

1. 所有实现仅在 `develop/production-hardening`
2. 未完成 Phase 1–2，不得 Small Capital Live
3. 未完成 Phase 3–4，不得宣称 Production Ready
4. 未完成 Phase 6 Go，不得扩大资金
5. 禁止以 Institution Grade 范围稀释 180 天 Personal 目标
6. **本文件生效后，禁止回到“按单个 P0 散修”模式**

---

## Document Control

| Version | Date | Note |
|---|---|---|
| 2.0 | 2026-07-25 | Plane-based roadmap；A→B 目标；Kill/Gate 前移；Truth 同平面 |
