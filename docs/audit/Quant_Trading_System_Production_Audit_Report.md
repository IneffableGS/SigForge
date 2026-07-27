# Quant Trading System Production Audit Report — SigForge

| Field | Value |
|---|---|
| **Document ID** | SIGFORGE-PROD-AUDIT-2026-07 |
| **Audit Type** | Red Team Production Audit / Production Readiness Review |
| **Baseline Tag** | `v0.1.0-audit-baseline` (`f41b7c1`) |
| **Code Freeze** | Native Soak window (see `docs/ops/`) |
| **Report Date** | 2026-07-24 |
| **Status** | BASELINED — historical audit artifact |
| **Related** | `SigForge_Architecture_Audit.md`, `docs/architecture/SigForge_Gap_Analysis.md`, Native Soak ops pack |
| **Supersession (Phase 0.8)** | Maturity ladder, Phase mapping, and Hardening authority → [`docs/architecture/Production_Architecture_Specification.md`](../architecture/Production_Architecture_Specification.md) (**FROZEN**). This audit’s findings remain valid; its Phase/Solution pointers and “Production Candidate” label are **not** the implementation schedule. |

> **Phase 0.8 maturity note:** Governance assessment = **MVP → Production Candidate transition**. The label “Production Candidate” below describes capability breadth at audit time, **not** authorization for real capital.

---

# 1. Executive Summary

## 当前系统等级

**Production Candidate**（能力面标签；治理口径见 PAS：MVP → Candidate 过渡带）

系统已具备：

- L0–L7 认知—决策—执行流水线与 Policy Shell
- Native 执行路径、OMS lifecycle、Recovery / Position Sync wiring
- RiskGuard / Kill Switch / Capital Thin Limits 等 **flag 化**能力
- Testnet Native Soak 运营包与 Code Freeze 纪律

尚未达到 **Production Grade**：实盘安全准入、成交确认闭环、风控强制闭环、回测可信度与运维恢复成熟度仍存在 P0 缺口。

## 是否建议投入真实交易

**NO**

允许：Paper / Shadow / Testnet Soak（受控、可回滚）。  
禁止：未完成 Phase 1–3 关键安全项前的 **Small Capital Live** 与任何未门禁的主网真实资金交易。

## 最大风险

### 资金风险

- 日亏损限额、回撤与 Kill Switch 未形成强制、可审计的生产闭环时，极端行情可造成不可控亏损。
- Capital Thin Limits 存在，但需与 Live Safety Gate、运营 Kill 流程统一强制。

### 架构风险

- 编排面过宽（`application` 引力）、同名概念多语义（Risk / Portfolio / Backtest）。
- 执行真相跨进程/交易所；进程内 EventBus 偏审计，不能替代 OMS/Venue 对账。
- AI / Workflow 旁路执行边界需持续硬化（Gap P0-06 类问题）。

### 交易风险

- Fill Confirmation 与 Position Sync 不一致时可导致重复下单、幽灵仓或错误加减仓。
- 止损 / 保护性平仓路径不完整时，持仓敞口在故障窗口内无硬保护。

### 系统风险

- 监控、告警、故障恢复仍偏运维手册驱动，自动化成熟度不足。
- 回测多语义并存，研究结论易被误解为实盘可迁移 Alpha。
- Soak / Testnet 通过 ≠ Live 生产就绪。

---

# 2. Overall Score

评分口径：10 分制；6 = 可用且方向正确；8 = 同域优秀；9–10 = 生产标杆完备。  
综合结论：**Production Candidate，不建议真实资金交易。**

| Category | Score |
|---|---|
| Architecture | 7.5 |
| Trading Engine | 6.5 |
| Strategy Framework | 6.0 |
| Data System | 7.0 |
| Backtest Reliability | 4.5 |
| Risk Control | 5.5 |
| Live Readiness | 4.0 |
| Security | 6.0 |
| Reliability | 6.0 |
| Production Readiness | 4.5 |

**加权解读（生产化视角）：** Architecture / Data 相对领先；Live Readiness、Backtest Reliability、Production Readiness 为主要阻塞项。

---

# 3. Critical Issues

按优先级：`P0 Critical` → `P1 High Risk` → `P2 Medium` → `P3 Low`。  
Hardening 追踪 ID 见 `docs/hardening/P0_Issue_Tracker.md`。

---

## P0-1 Daily Loss Risk

### Problem

日亏损 / 权益回撤控制未形成强制生产闭环：限额配置、连续计算、触发后禁止开仓与强制减仓路径不完整或可被旁路。

### Impact

单日或连续亏损可突破预定风险预算，小资金账户亦可快速耗尽。

### Risk

资金风险（主）、交易风险。

### Root Cause

风控能力以 flag / 组件形式存在，但缺少与 Live 准入、Kill Switch、对账状态绑定的强制策略与验收标准。

### Best Practice

Industry：Daily loss limit + max drawdown 在执行前硬拦截；触发后仅允许 reduce/close；变更需审计日志。

### Solution

Phase 3：Equity Tracking、Daily Loss、Drawdown Control，与 Kill Switch 联动；测试覆盖触发/解除/旁路拒绝。

### Priority

P0 Critical

---

## P0-2 Position Sync

### Problem

OMS 持仓与 Venue 持仓可能不一致；同步失败或未跑时，系统可能在错误状态下继续开仓。

### Impact

重复开仓、错误方向加仓、幽灵仓、Recovery 误判。

### Risk

交易风险、系统风险。

### Root Cause

执行真相跨 Venue/OMS；历史存在 position 数据源误读（如余额误当合约仓位）；同步为运维强制项但自动化与 fail-closed 覆盖仍需硬化。

### Best Practice

Promotion / Restart 强制 Position Sync；不一致时 fail-closed 阻断 OPEN/ADD/REVERSE；仅允许 CLOSE/REDUCE/RECOVERY。

### Solution

Phase 2：强化 Fill Confirmation、Position Sync、Reconciliation；同步失败不可静默继续交易。

### Priority

P0 Critical

---

## P0-3 Stop Loss Protection

### Problem

持仓缺少可靠、可验证的止损 / 保护性平仓路径；故障、断连或策略异常时敞口可能裸奔。

### Impact

单笔或组合亏损无上限；异常行情下无法自动收敛风险。

### Risk

资金风险、交易风险。

### Root Cause

执行与风控侧重入场门禁与意图管道；持仓生命周期保护（exchange-side / system-side stop）未达生产强制标准。

### Best Practice

关键保护单或系统级监控平仓；与 Kill Switch、Daily Loss 同属硬安全层，不可依赖 LLM/策略自觉。

### Solution

Phase 2：Stop / reduce-only 保护路径 + 失败告警 + 回测与 testnet 验证。

### Priority

P0 Critical

---

## P0-4 Kill Switch

### Problem

全局紧急停机能力存在（flag / 组件），但生产级「一键停开仓 + 可审计状态 + 恢复规程」未完全验收为强制运营能力。

### Impact

事故窗口内无法快速止血；恢复流程依赖人工经验。

### Risk

资金风险、系统风险。

### Root Cause

能力已接线，缺少统一运营合同：触发源、状态持久化、与 Position Sync / Daily Loss 的优先级、恢复 checklist。

### Best Practice

Kill Switch 独立于策略；触发后默认 flatten 或 block-open；所有触发写入审计；恢复需双人/显式确认。

### Solution

Phase 3：Kill Switch 与 Equity/Daily Loss/Drawdown 一体化；运维 Runbook + 自动化测试。

### Priority

P0 Critical

---

## P0-5 Backtest Reliability

### Problem

回测面多语义并存（研究回测 / paper / replay 概念混用），与实盘成本、成交、滑点、数据血统不对等，易高估 Alpha。

### Impact

错误上线决策；研究结论不可迁移到 Live。

### Risk

架构风险、交易风险。

### Root Cause

历史演进形成多套回测入口；缺少单一「可信回测合同」与防污染规则。

### Best Practice

Research/Live 合同统一；成本模型显式；数据 provenance；禁止把未声明假设的回测当作生产证据。

### Solution

Phase 5：Backtest & Research Upgrade — 可信回测系统、指标合同、与 Live 差异显式声明。

### Priority

P0 Critical（对「是否上真实资金」决策而言）

---

## P0-6 Live Safety Gate

### Problem

进入 Live / 升档路径缺少不可绕过的安全门禁：配置、密钥、Risk limits、Position Sync、Kill Switch、资本限额等预检未强制串联。

### Impact

误开 Live、配置漂移、在 blocked/recovery 状态下仍可能试图交易。

### Risk

系统风险、资金风险。

### Root Cause

门禁分散在 OpsGate / DataGate / Preflight / Runbook；缺少单一 Live Safety Gate 作为升档硬门槛。

### Best Practice

Promotion checklist 机器强制执行；任一硬项失败则拒绝升档；审计记录通过证据。

### Solution

Phase 1：Live Safety Foundation — 统一 Live Safety Gate，作为所有后续 hardening 的准入前提。

### Priority

P0 Critical

---

## P1-1 Fill Confirmation Completeness

### Problem

Adapter accept ≠ Fill；部分路径成交确认与幂等仍需生产级加固。

### Impact

订单状态漂移、重复提交、Ledger 与 Venue 不一致。

### Risk

交易风险。

### Root Cause

OMS dual-ID / fill ingest 已推进，但全模式覆盖与对账仍不足。

### Best Practice

唯一成交事实源；幂等键；超时与重试可观测。

### Solution

Phase 2 Execution Reliability。

### Priority

P1 High Risk

---

## P1-2 Observability & Alerting Gaps

### Problem

健康分、Dashboard、飞书日报等已建设，但告警覆盖、升级路径、夜间无人值守策略不完整。

### Impact

故障发现延迟；Soak 指标与事故响应依赖人工 checklist。

### Risk

系统风险。

### Root Cause

运维能力后置于功能交付；监控尚未成为交易路径的硬依赖。

### Best Practice

SLO + 分页告警 + runbook 联动；关键路径失败必须告警。

### Solution

Phase 4 Operational Reliability。

### Priority

P1 High Risk

---

## P1-3 AI / Workflow Execution Bypass Residual

### Problem

AI Agent / Tool / Workflow 旁路执行边界仍需持续加固，防止绕过 Policy Shell。

### Impact

未经风控的意图进入执行面。

### Risk

架构风险、交易风险。

### Root Cause

扩展面多（Tools、Workflow DAG、插件）；边界靠约定与部分强制，未完全产品化。

### Best Practice

唯一执行入口；AI 只产出 Intent；硬风控不可旁路。

### Solution

Hardening 全程保持；与 Phase 1 Gate 及 ADR 边界对齐。

### Priority

P1 High Risk

---

## P2-1 Application Orchestration Width

### Problem

`application` 同时承载组合根、多用例、运维辅助，编排面过宽。

### Impact

演进税高；误改风险上升。

### Risk

架构风险。

### Root Cause

产品快速迭代期的组合根膨胀。

### Best Practice

瘦身组合根；领域引擎边界清晰。

### Solution

中长期迁移（见 Architecture Migration Plan）；不阻塞 Phase 1–3 安全项。

### Priority

P2 Medium

---

## P2-2 Multi-Semantic Domain Terms

### Problem

Risk / Portfolio / Backtest / Report 等同名多实现。

### Impact

新贡献者误用；测试与文档成本高。

### Risk

架构风险。

### Root Cause

分层演进未统一 ubiquitous language。

### Best Practice

统一语言包 + 一等引擎边界。

### Solution

文档与 ADR 先行；随 Phase 3/5 收敛。

### Priority

P2 Medium

---

## P3-1 HTTP API Surface Breadth

### Problem

HTTP API 能力广、边界偏单体。

### Impact

暴露面与鉴权复杂度增加。

### Risk

安全（次要，当前以 CLI/本地运维为主）。

### Root Cause

产品探索期 API 聚合。

### Best Practice

最小暴露；Live 控制面强鉴权。

### Solution

随 Production Trading Validation 收紧。

### Priority

P3 Low

---

# 4. Architecture Review

## Current Architecture

SigForge 定位为 **Crypto Alpha OS + Policy Shell**：

```text
L0 Universe → L1 MarketData → L2 Forecast/Factor → L3/L3.5 Research
  → L4 Decision Council → Soft Gates (Alpha/Ops/Data)
  → L5 Execution (Risk / OMS / Approval / Bridge / Native)
  → L7 Evolution (Ledger / Reflection / Retrain)
```

- **控制面**：CLI / API / TUI / Workflow  
- **执行面**：Native +（历史）Freqtrade Bridge；Paper / Shadow / Testnet / Live 模式矩阵  
- **事件**：进程内 EventBus + Event Store（偏审计，非跨进程成交真相）  
- **约束哲学**：AI 无直接执行权；`TradeIntent` 为进入执行面的合同；硬风控在 L5  

详见根目录 `SigForge_Architecture_Audit.md`。

## Target Architecture

生产级目标形态：

1. **Live Safety Gate** 作为升档唯一硬入口  
2. **OMS 为订单/成交事实源**；Venue 对账强制；不一致 fail-closed  
3. **Risk Control System**：Equity / Daily Loss / Drawdown / Kill Switch 强制闭环  
4. **Execution Reliability**：Fill Confirmation、Position Sync、Reconciliation 可证明  
5. **Operational Reliability**：Monitoring / Alerting / Recovery 自动化  
6. **Trusted Backtest**：与 Live 合同对齐、假设显式、不可静默污染研究结论  
7. **受控 Small Capital Live**：仅在 Phase 1–5 验收后进入 Phase 6  

## Migration Plan

| Step | Phase | Focus |
|---|---|---|
| 0 | Phase 0 | Audit baseline、分支、追踪、规范（本文档集） |
| 1 | Phase 1 | Live Safety Foundation |
| 2 | Phase 2 | Execution Reliability（Fill / Sync / Stop） |
| 3 | Phase 3 | Risk Control System |
| 4 | Phase 4 | Operational Reliability |
| 5 | Phase 5 | Backtest & Research Upgrade |
| 6 | Phase 6 | Testnet → Small Capital Live Validation |

规则：所有改造仅在 `develop/production-hardening`；禁止直接改 `main`/`master` 上的交易核心而无审查。

---

# 5. Production Hardening Roadmap

## 30 Days

- 完成 Phase 0（本基线）与 Phase 1 Live Safety Gate  
- 启动 Phase 2：Position Sync / Fill Confirmation 硬化  
- P0 Issue Tracker 全量 OPEN→可验收项定义  
- 保持 Testnet Soak 纪律；**不上真实资金**

## 90 Days

- 完成 Phase 2–3：执行可靠 + 风控闭环（含 Kill Switch / Daily Loss）  
- Phase 4 监控告警最小可用  
- 全部 P0 达到可演示的 Acceptance Criteria  
- 仍默认禁止无门禁 Live

## 180 Days

- Phase 5 可信回测升级落地  
- Phase 6：Testnet 充分验证后 → **Small Capital Live**（显式批准）  
- Production Readiness 评分目标：Live Readiness ≥ 7，Production Readiness ≥ 7  
- 视结果决定是否扩大资金规模

详细阶段合同见：`docs/hardening/Production_Hardening_Roadmap.md`。

---

## Document Control

| Version | Date | Note |
|---|---|---|
| 1.0 | 2026-07-24 | Phase 0 baseline documentation from Production Audit + Architecture Audit + Soak readiness |
