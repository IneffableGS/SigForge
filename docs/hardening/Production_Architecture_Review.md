# SigForge Production Architecture Review

| Field | Value |
|---|---|
| **Document ID** | SIGFORGE-PROD-ARCH-REVIEW-2026-07 |
| **Role** | CTO / Principal Quant Engineer / Risk & Trading Systems Architect |
| **Date** | 2026-07-25 |
| **Baseline** | `v0.1.0-audit-baseline` (`f41b7c1`) |
| **Branch** | `develop/production-hardening` |
| **Code change** | **None** — architecture review only |
| **Target A (180d)** | Production Grade **Personal** Quant Trading System |
| **Target B (365d)** | Small Prop Desk Architecture（仍非 Institution Grade） |
| **Out of scope** | Multi-Venue · Multi-Book · Institution Grade Infra |

**Authoritative roadmap for Phase 1+:** [`Production_Hardening_Roadmap_v2.md`](./Production_Hardening_Roadmap_v2.md)

---

## 0. Executive Verdict

SigForge 不是“差一个 Gate 就能上真钱”的系统，也不是需要推倒重做的玩具。

它是一个 **认知能力偏强、交易真相与安全闭环尚未产品化** 的 Crypto Alpha OS。

| 维度 | 裁决 |
|---|---|
| 当前等级 | **MVP → Production Candidate 过渡带**（功能面广，生产闭环未闭合） |
| 180 天目标 | **Production Grade Personal**（单账户 / 单主 Venue Binance / Native OMS） |
| 365 天目标 | **Small Prop Desk**（多策略隔离 / 组合风控 / 资金分配） |
| 是否 Institution Grade | **否，明确不做** |
| 是否建议真实资金 | **现在：NO**。满足 A 的 Checklist 后：仅 Small Capital，受 Gate 约束 |
| 改造方式 | **禁止按 Bug 清单散修**；按 **Trading Planes** 建设 |

### 三种改造路径（已选）

| 路径 | 做法 | 结论 |
|---|---|---|
| A. P0 散修瀑布 | 按 Issue 独立修 Gate / Sync / Kill… | **拒绝** — 会产生假安全与接口漂移 |
| B. 交易平面建设（推荐） | Truth → Safety → Risk → Ops → Research → Validate | **采纳** — 匹配 A→B，180 天可完成 Personal Grade |
| C. 内核重写（Nautilus 式） | 重做事件驱动交易内核 | **拒绝** — 超出 Personal/Small Prop 目标与 180 天约束 |

---

# 1. Production Grade Quant Trading System Definition

## 1.1 MVP

**定义：** 主链路能跑通（信号→下单→有仓），有部分风控/门禁/回测，但生产闭环可被旁路或未强制。

| 特征 | 表现 |
|---|---|
| 真相 | OMS / Venue 偶发不一致，依赖人工 Runbook |
| 风控 | flag 存在，触发/恢复合同不完整 |
| 运维 | checklist + 手工值守为主 |
| 研究 | 多套回测语义，易高估 Alpha |
| 资金 | **不得**用于真实资金（除非明确实验且可接受全损） |

**SigForge 今天大部分能力停在这里，并局部摸到 Candidate。**

## 1.2 Production Candidate

**定义：** Testnet / Shadow 可连续运行；关键安全能力已接线；仍缺强制闭环与可证明验收。

| 特征 | 表现 |
|---|---|
| 真相 | Sync / Recovery 存在，覆盖与强制仍有洞 |
| 风控 | Kill / Daily Loss / Limits 部分存在，未形成不可旁路平面 |
| 运维 | 有健康分/日报，告警与事故合同不完整 |
| 资金 | 仅允许 Paper / Shadow / Testnet Soak |

## 1.3 Production Grade（本项目定义 = **Personal Production Grade**）

**不是** Institution Grade。本项目的 Production Grade 指：

> 单账户、单主 Venue（Binance）、Native OMS 下，系统能 **fail-closed** 地管理真实小资金：真相可信、风控强制、保护路径可用、运维可发现故障、升档不可绕过。

| 硬要求 | 说明 |
|---|---|
| Execution Truth | Fill 确认 + Position Sync + Reconciliation 可证明 |
| Risk Plane | Equity / Daily Loss / Drawdown / Limits / Kill / Emergency Flatten 强制 |
| Live Safety Gate | 升档与 Live 路径机器强制，失败即拒绝 |
| Ops Reliability | 监控 / 告警 / Health / Incident 最小闭环 |
| Research Honesty | 回测假设显式；不得用未声明回测作为加仓证据 |
| Capital Discipline | Small Capital 有书面限额与退出条件 |

## 1.4 Small Prop Desk Grade（365 天，仍非 Institution）

在 Personal Production Grade 之上增加：

- Multi Strategy Isolation（策略级限额 / 独立停机）
- Portfolio Risk（组合敞口 / 相关性粗控）
- Capital Allocation（策略间资金配额）
- 仍保持：**Single Account · Single Primary Venue · 非 Multi-Book Institution**

## 1.5 刻意不做（Non-Goals）

- Multi-Venue 智能路由
- Multi-Book / 多托管账户矩阵
- 机构级权限/合规/灾备双活
- 超低延迟撮合内核重写

---

# 2. SigForge 当前缺少什么

## 2.1 架构缺陷

| 缺陷 | 说明 |
|---|---|
| 平面未产品化 | Risk / Truth / Safety 以 flag 与组件散落，缺少“不可旁路平面”合同 |
| 编排过宽 | `application` 引力强，交易安全边界易被用例路径稀释 |
| 真相分裂 | 进程内 EventBus ≠ Venue/OMS 成交真相 |
| 概念多语义 | Risk / Portfolio / Backtest 同名多实现，增加误用风险 |
| EMS 弱一等 | 执行生命周期偏 OMS+Adapter；缺少清晰 EMS 职责边界（对 Personal 可轻量，但需定义） |

## 2.2 风控缺陷

| 缺陷 | 说明 |
|---|---|
| Equity 无单一权威服务 | 权益来源分散，日亏/回撤难强制 |
| Daily Loss / Drawdown 未闭环 | 触发后阻断与 flatten 策略不完整 |
| Kill Switch 未升为安全原语 | 能力存在，但与 Gate / 日亏 / 恢复合同未统一 |
| Emergency Flatten 未产品化 | 紧急减仓路径缺少验收级合同 |
| Portfolio / Exposure 控制偏弱 | Personal 阶段可简化，但限额语义需固化 |

## 2.3 实盘缺陷

| 缺陷 | 说明 |
|---|---|
| Live Safety Gate 非硬门槛 | 升档仍可能依赖人工纪律 |
| Position Sync / Fill Reconciliation 未作为一体真相平面 | 可分别“看起来有”，合起来仍可能假安全 |
| Stop / 保护性退出不完整 | 故障窗口裸奔敞口 |
| Startup Recovery 依赖运维熟练度 | 重启后默认安全态需机器保证 |

## 2.4 回测缺陷

| 缺陷 | 说明 |
|---|---|
| 多套回测语义 | 研究结论易被误读为 Live 可迁移 |
| 成本模型不完整 | Slippage / Funding / Partial Fill 未统一合同 |
| 稳健性工具不足 | Walk-forward / Monte Carlo / Robustness 未成研究准入标准 |
| Research↔Live 差距未强制披露 | 加仓决策缺少诚实门槛 |

## 2.5 运维缺陷

| 缺陷 | 说明 |
|---|---|
| 告警升级路径不完整 | 发现≠响应合同 |
| Watchdog / Circuit Breaker 未系统化 | 进程假活、行情中断、下单失败窗口 |
| Incident Management 偏日志 | 缺严重级别、所有权、关闭条件 |
| Health Score 与交易阻断弱耦合 | 观测存在，未必能停机 |

## 2.6 工程治理缺陷

| 缺陷 | 说明 |
|---|---|
| Phase 0 前 Roadmap 按 Issue 分期 | 易导致依赖倒置（Gate 早于 Truth/Kill） |
| P0 散修诱惑 | 每个 fix 看起来正确，整体仍不可交易 |
| 成熟度叙事不一致 | Audit 写 Candidate、口头 MVP — 需以本文件定义为准 |

---

# 3. Production Architecture Blueprint

## 3.1 目标交易主链（Personal Production Grade）

```text
Signal / TradeIntent
        │
        ▼
┌───────────────────┐
│  Live Safety Gate │  mode · keys · sync OK · kill armed · risk cfg · capital limits
└─────────┬─────────┘
          │ PASS only
          ▼
┌───────────────────┐
│   Risk Layer      │  pre-trade: limits · exposure · daily loss · drawdown · kill state
└─────────┬─────────┘
          │
          ▼
┌───────────────────┐
│  Sizing Layer     │  equity-based size · thin-capital clamp · max notional
└─────────┬─────────┘
          │
          ▼
┌───────────────────┐
│ Execution Layer   │  EMS-lite: route · idempotency · order commands
│ (OMS + EMS-lite)  │  OMS: order lifecycle authority (accepted ≠ filled)
└─────────┬─────────┘
          │
          ▼
       Venue (Binance)
          │
          ▼
┌───────────────────┐
│ Fill Confirmation │  fill ingest · dual-ID · immutable fill records
└─────────┬─────────┘
          │
          ▼
┌───────────────────┐
│  Reconciliation   │  orders/fills/positions vs venue
└─────────┬─────────┘
          │
          ▼
┌───────────────────┐
│ Position Projection│  OMS position = projection of fills (+ explicit adjustments)
└─────────┬─────────┘
          │
     ┌────┴────┬────────────────┐
     ▼         ▼                ▼
 Risk Mon.  Portfolio Mon.  Operational Mon.
 (equity,   (net exposure,  (health, watchdog,
  DD, PnL)   concentration)   alerts, incidents)
```

## 3.2 五大交易平面（必须一起设计的边界）

```text
┌──────────────────────────────────────────────────────────────┐
│                 CONTROL / LIVE SAFETY GATE                    │
│     promotion · mode · fail-closed admission                  │
└──────────────────────────────────────────────────────────────┘
┌──────────────┬──────────────┬──────────────┬─────────────────┐
│ TRUTH PLANE  │ SAFETY PLANE │  RISK PLANE  │   OPS PLANE     │
│ Fill Confirm │ Kill Switch  │ Equity Svc   │ Metrics/Alerts  │
│ Position Sync│ Emer.Flatten │ Daily Loss   │ Health Score    │
│ Reconcile    │ Block-Open   │ Drawdown     │ Watchdog        │
│ Startup Rec. │ Prot. Stops  │ Pos/Exposure │ Incident Mgmt   │
│ State Persist│              │ Portfolio*   │ Dashboard       │
└──────────────┴──────────────┴──────────────┴─────────────────┘
┌──────────────────────────────────────────────────────────────┐
│              RESEARCH TRUST PLANE (Honesty Layer)             │
│   trusted backtest contract · provenance · robustness gates   │
└──────────────────────────────────────────────────────────────┘

* Portfolio Risk：Personal 阶段做净敞口/集中度；Prop Desk 阶段做多策略配额
```

## 3.3 Trading Core 目标边界

| 模块 | Personal Grade 职责 | 非职责 |
|---|---|---|
| **OMS** | 订单生命周期权威；accepted≠filled；幂等；与 fill 绑定 | 不直接当 Venue 真相 |
| **EMS-lite** | 下单路由、重试策略、reduce-only/保护单发送 | 不做多 Venue 智能路由 |
| **Execution Pipeline** | Intent→Gate→Risk→Size→Order 的唯一执行脊柱 | 不让 Workflow/AI 旁路 |
| **Fill Engine** | 成交确认、补单、不可变 fill | 不静默改写历史 fill |
| **Order Lifecycle** | New→Ack→Partial→Filled/Cancelled/Rejected 可观测 | — |
| **Position Manager** | 由 fill projection 得出持仓；Sync 校验 | 不以钱包余额冒充合约仓位 |

## 3.4 Risk System 目标边界

Risk 必须是 **一个平面、分波交付**，而不是三个互不认识的 flag。

| 组件 | 合同 |
|---|---|
| Equity Service | 单一权益权威（定义数据源优先级与降级策略） |
| Daily Loss | 超限 → block-open + 可选 flatten 策略 |
| Drawdown Control | 峰值回撤超限 → 进入安全态 |
| Position / Exposure Limits | 名义/杠杆/单标的上限 |
| Kill Switch | 全局安全态；独立于策略；可审计 |
| Emergency Flatten | 受控减仓/平仓路径；失败必告警 |
| Portfolio Risk | D180：净敞口；D365：策略预算与隔离 |

## 3.5 Reliability 目标边界

| 组件 | 合同 |
|---|---|
| Position Sync | Promotion/Restart **Mandatory**；不一致 fail-closed |
| Fill Reconciliation | 与 Sync 同一 Truth Plane 设计 |
| Startup Recovery | 冷启动默认安全；未恢复前禁止开仓 |
| State Persistence | trading state / kill / recovery 可重启恢复 |
| Watchdog | 进程/循环/行情心跳 |
| Circuit Breaker | 连续失败后停止开仓 |
| Health Check | 与 Gate / block-open 可耦合 |

---

# 4. Phase Roadmap Review（对 Phase 0 Roadmap 的裁决）

## 4.1 原 Roadmap 的问题

| 原设计 | 问题 |
|---|---|
| Phase 1 = 仅 Live Safety Gate | Gate 依赖 Sync/Kill/Risk 可用性；过早单独做会变成 **清单剧场** |
| Kill Switch 放 Phase 3 | 太晚。Kill 是 Safety 原语，应早于/同于 Gate 强化 |
| Position Sync 与 Fill Reconciliation 分开叙事 | 必须 **同平面联合设计** |
| Risk 整体拖到 Phase 3 才“系统设计” | 应先出 Risk Plane Blueprint，再分波实现 |
| P0-3 Stop Loss 是否应进 Phase 1？ | **否**。Phase 1 应先建立 Truth；保护单依赖可下单与仓位真相 |
| Phase 5 Backtest 阻塞 Phase 6？ | **对 Personal Small Capital：部分解耦**。无 Truth+Risk+Ops 不得上真钱；无可信回测 **不得扩资**，但极小资金验证可在 Research Honesty 最低披露后进行 |

## 4.2 修订原则

1. **先真相，后门禁；先安全原语，后限额策略；先可停机，后可优化。**
2. **强依赖模块同一 Phase 设计、可分子交付。**
3. **180 天只服务 Personal Production Grade；365 天再演进 Prop Desk。**

详见修订版：[`Production_Hardening_Roadmap_v2.md`](./Production_Hardening_Roadmap_v2.md)

---

# 5. Module Dependency Analysis

## 5.1 强依赖团（不可单独“修完”）

```text
                    ┌─────────────┐
                    │Equity Service│
                    └──────┬──────┘
                           │
         ┌─────────────────┼─────────────────┐
         ▼                 ▼                 ▼
  Daily Loss / DD     Sizing Clamp     Portfolio Mon.
         │                 │
         └────────┬────────┘
                  ▼
            Kill Switch ◄──── Live Safety Gate
                  │
                  ▼
         Emergency Flatten
                  ▲
                  │
     Position Sync + Fill Reconcile + Startup Recovery
                  │
                  ▼
            OMS Position Projection
```

| 团 | 成员 | 为何不能单修 |
|---|---|---|
| **Truth Cluster** | Position Sync · Fill Reconciliation · Startup Recovery · State Persistence | 只 Sync 不 Reconciliation = 假一致；只补 fill 不同步 = 幽灵仓 |
| **Safety Cluster** | Kill Switch · Block-Open · Emergency Flatten · Live Safety Gate | Gate 检查“Kill 存在”但 Kill 不能进入安全态 = 假 Gate |
| **Risk Cluster** | Equity · Daily Loss · Drawdown · Limits | 无 Equity 权威则日亏数字不可信；无 Kill 则超限无法收敛 |
| **Protect Cluster** | Stop / reduce-only 保护 | 依赖 OMS 仓位真相 + EMS 下单能力 |

## 5.2 允许并行但不得削弱安全

- Ops Plane（监控告警）可与 Risk 实现波次并行
- Research Trust 可与 Small Capital 验证部分并行，但 **扩资** 必须等 Research Honesty

## 5.3 明确的错误拆单示例

| 错误做法 | 后果 |
|---|---|
| 只做 Live Safety Gate checklist | 清单全绿，真相仍漂 |
| 只做 Daily Loss 百分比配置 | 触发后无 Kill/Flatten，继续亏 |
| 只做 Position Sync 告警不 fail-closed | 知道错了还在开仓 |
| 先上 Small Capital 再补 Reconciliation | 用真钱给系统当测试 |

---

# 6. Production Trading Roadmap（30 / 90 / 180 / 365）

## 6.1 30 Days — Truth + Minimum Safety

- 完成 Truth Plane 设计与首波实现验收（Sync + Fill Reconcile + Startup Recovery fail-closed）
- Kill Switch 成为可审计安全态（不仅是 flag）
- Live Safety Gate v1：未 Truth-OK / Kill-armed 不得升档
- Testnet 连续证据；**不上真实资金**

## 6.2 90 Days — Risk Plane + Protection + Ops MVP

- Equity Service + Daily Loss + Drawdown + Limits 强制闭环
- Emergency Flatten 可演示 + 保护性退出路径
- Ops：关键告警、Health 与 block-open 耦合、Incident 合同
- Testnet Ready Checklist 全绿

## 6.3 180 Days — Personal Production Grade

- Research Trust 最低合同（假设披露 + 成本模型 + 禁止静默污染）
- Small Capital Live Validation（书面限额、观察窗、Go/No-Go）
- Production Ready Checklist（Personal）全绿
- **宣布：Production Grade Personal Quant Trading System**

## 6.4 365 Days — Small Prop Desk Evolution

- Multi Strategy Isolation（策略级限额 / 独立停机）
- Capital Allocation + Portfolio Risk（组合层）
- 更完整稳健性研究门禁（Walk-forward / Robustness 作为扩资条件）
- **仍不做** Multi-Venue / Multi-Book / Institution Grade

---

# 7. Production Readiness Checklist

## 7.1 Testnet Ready

- [ ] Native OMS 路径稳定；accepted≠filled 语义正确
- [ ] Position Sync Mandatory on restart；不一致 fail-closed
- [ ] Fill Reconciliation 可报告差异
- [ ] Kill Switch 可进入安全态并阻断开仓
- [ ] Live Safety Gate 拒绝“未就绪”升档
- [ ] 基础告警：同步失败 / 下单失败 / kill 触发
- [ ] Soak / Drill 记录可追溯

## 7.2 Small Capital Ready

- [ ] Testnet Ready 全绿
- [ ] Equity + Daily Loss + Drawdown 强制（可证明测试）
- [ ] Emergency Flatten 演练通过
- [ ] 保护性退出路径演练通过
- [ ] 书面：最大本金、日亏限额、退出条件、负责人
- [ ] Gate 证据包归档
- [ ] 回测/研究假设最低披露（不得用未披露回测作为加仓理由）

## 7.3 Production Ready（= Personal Production Grade）

- [ ] Small Capital Ready 全绿
- [ ] 观察窗内无未解释 Truth/Risk 事故
- [ ] Ops：Health / Alert / Incident 闭环可用
- [ ] State Persistence：进程重启后安全态可恢复
- [ ] AI/Workflow 无法旁路执行脊柱（抽检+测试）
- [ ] Change Log / Tracker 与行为一致

## 7.4 Production Grade Checklist（本项目 Personal 定义）

- [ ] Production Ready 全绿
- [ ] 连续运行达到预定窗口（建议 ≥30d small capital 或等价证据密度）
- [ ] 扩资仅通过书面 Gate，不得口头升级
- [ ] Research Trust：可信回测合同存在；扩资必须满足稳健性门槛
- [ ] 明确 Non-Goals 仍成立（无 Multi-Venue 幻觉）

### Prop Desk Ready（365 天附加，非正式 Institution）

- [ ] 策略隔离与策略级 Kill
- [ ] 组合风险与资金配额
- [ ] 策略上线/下线规程

---

# 8. Deliverables Index

| # | Deliverable | Location |
|---|---|---|
| 1 | Production Architecture Review Report | 本文 |
| 2 | Production Architecture Blueprint | §3 |
| 3 | Revised Production Hardening Roadmap | [`Production_Hardening_Roadmap_v2.md`](./Production_Hardening_Roadmap_v2.md) |
| 4 | Module Dependency Analysis | §5 |
| 5 | Production Trading Roadmap 30/90/180/365 | §6 |
| 6 | Production Readiness Checklist | §7 |
| 7 | Production Grade Definition | §1 |

---

## Document Control

| Version | Date | Note |
|---|---|---|
| 1.0 | 2026-07-25 | A(180d Personal) → B(365d Prop Desk)；否决 Institution；采用 Plane-based hardening |

**本阶段不修改交易代码，不进入 Phase 1 实现。**
