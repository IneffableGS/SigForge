# CORE-CONVERGENCE-04 — C08 Execution Governance Human Gate

> **Type:** Production boundary Human Gate (TYPE F)
>
> **Decision ID:** `CORE-CONVERGENCE-2026-09-22-C08-EXECUTION-GOVERNANCE-HUMAN-GATE`
>
> **Change Ledger:** `CHG-2026-09-046`
>
> **Date (UTC):** 2026-09-22
>
> **Status:** MATERIALIZED — C08 approved for implementation
>
> **Baseline HEAD:** `e458222b53bb6f26913bd720153457ba437afb7e`

## 1. 目的与范围

本记录材料化 C08 从 C07 canonical `TradeIntent` 到正常 production
execution authority 的边界。

```text
Research
→ Evidence
→ Qualification
→ Candidate
→ Certification
→ Production Strategy Authority
→ StrategyDecision
→ TradeIntent
→ Policy
→ Risk
→ HITL
→ OrderCommand
→ OMS
→ Binance
→ Execution Truth
→ EconomicSample
→ Evaluation / Evolution
```

C08 只覆盖：

```text
TradeIntent
→ C07 canonical provenance
→ C08 canonical production ingress
→ ExecutionPipeline
→ Policy
→ Risk Pre
→ HITL
→ Risk Post
→ PolicyVerdict
→ OrderCommand
→ OMS accepted command
```

不覆盖 Exchange Submission、Execution Truth、EconomicSample、
Evaluation / Evolution 或 Mainnet round-trip。

## 2. 已确认基线

```text
C06 = CLOSED / VERIFIED
C07 = IMPLEMENTED / VERIFIED
C07-R = CLOSED / VERIFIED
C08 = AUTHORIZED FOR IMPLEMENTATION
```

C07-R canonical assembly 保持不变：

```text
EvidenceIdentityStore
→ FoundationProvenanceResolver
→ TradeIntentProvenanceResolver
→ ProductionCanonicalTradeIntentGate
```

本 Gate 不重写 C06、C07 或 C07-R。

## 3. Canonical Production Execution Ingress

正常 Production Strategy Execution 必须经过唯一应用层 ingress：

```text
Canonical TradeIntent
→ ProductionExecutionAuthority
→ ExecutionPipeline
```

Production ingress 必须要求：

```text
IntentSource.STRATEGY_DECISION
C07 canonical provenance validation
intent_id integrity
```

缺失、错误、篡改或不可反向解析时必须 fail-closed。

## 4. Maximum Closure

```text
C08 Maximum Closure = OMS Accepted Command
```

严格区分：

```text
OMS accepted command
≠ exchange submission
≠ execution truth
```

## 5. Authority Ownership

```text
ExecutionPipeline = 唯一正常 Production Execution Orchestrator
Policy = authoritative hard gate
Risk = authoritative hard gate
Production OPEN / ADD / REVERSE = mandatory HITL
ExecutionPipeline = 唯一正常 Production OrderCommand creator
OMS = 唯一正常 Production Order Authority
```

正常路径：

```text
ExecutionPipeline
→ Policy / Risk / HITL
→ OrderCommand
→ OMS.execute_command
→ Exchange Adapter
```

ExecutionPipeline 不拥有 Strategy、Policy、Risk、HITL 或 OMS authority。
OMS 不拥有 Strategy、Policy、Risk 或 HITL authority。Binance 仍是
execution substrate，普通 Production Strategy path 必须经过 OMS。

`force`、`override`、`auto_confirm`、fallback 不得绕过正常 production
Policy/Risk/HITL。`TradeService.trade(auto_confirm=True)` 不构成独立
Production Execution Authority。

不得凭空新增 OrderCommand provenance 字段；实现必须复用当前
`intent_id`、`policy_verdict_ref`、`correlation_id` 等既有 contract。

## 6. 独立 Authority 分类

以下保持独立，不强行塞入正常 Strategy Execution Spine：

```text
Emergency / Protection:
  OMS.execute_reduce_only_close
  EmergencyFlatten
  Protection
  NativeFallbackController

Pilot:
  HUMAN、独立 consent/HITL、非 StrategyDecision canonical producer

Experiment:
  EXPERIMENTAL、独立 preflight/consent/HITL、非 Production Strategy Authority

Research / Simulation:
  Research Advisory = paper-only
  Backtest / Replay = offline / paper-only
  ProductionSimulation = independent simulation
  BootstrapMeasurement = measurement scope
```

这些路径不得被自动升级、删除或迁移为 canonical production producer。

## 7. Bypass Matrix

| Bypass | Path | Authority class | C08 treatment |
|---|---|---|---|
| 001 | `DecisionOrchestrator → TradeIntentBuilder → bus.publish` | legacy / paper-replay | production ingress 拒绝；paper/offline 保留 |
| 002 | `ExecutionIntentHandler → TradeIntent.model_validate → pipeline.propose` | ingress | 必须先执行 C07 gate |
| 003 | `PilotRuntime.propose → pipeline.propose` | Pilot | 独立 HUMAN seam |
| 004 | `ExperimentLiveDriver.propose → pipeline.propose` | Experiment | 独立 EXPERIMENTAL seam |
| 005 | `TradeService → StrategyIntentResolver → TradeIntent` | legacy | 不得创建未经 C06 provenance 的 canonical intent |
| 006 | `research_advisory → pipeline` | paper | paper-only |
| 007 | `ProductionSimulation → pipeline` | simulation | 独立 simulation |
| 008 | `BootstrapMeasurement → pipeline` | measurement | 保持 measurement scope |
| 009 | `Backtest / Replay → pipeline` | offline | offline/paper-only |
| 010 | `OMS.execute_reduce_only_close` / `scripts/ops/* → Binance` | emergency / operational / drill | allowlist 与审计边界 |
| 011 | `NativeFallbackController → OMS.execute_intent` | close-only fallback | 仅 emergency/protection scope |

任何路径不得因“当前能调用 Pipeline”而获得 Production Strategy Authority。

## 8. Mode Boundary

```text
paper       = non-production
dry_run     = non-production，除非另有明确 Human Gate
testnet     = execution-chain verification environment
live        = production-capable，但仍需全部 C08 gates
Mainnet     = 本轮 NOT AUTHORIZED
```

```text
testnet ≠ paper
testnet ≠ live
live ≠ Mainnet readiness
```

## 9. Mainnet 与 REAL_TRADING_ELIGIBLE

本 Gate 不授权创建新的 Mainnet strategy、发送 Mainnet order、复现 Mainnet
round-trip 或修改 readiness。

历史 Mainnet round-trip 仅是历史 execution evidence。

```text
REAL_TRADING_ELIGIBLE = UNCHANGED
```

C08 implementation PASS 不自动产生 trading readiness。

## 10. Frozen Zone 与实现边界

本实现应在应用层建立 ingress authority，并复用既有 Layer 5 contract；
不得修改 Frozen Zone：

```text
src/sigforge/layer5_execution/
src/sigforge/core/config/binance_env.py
src/sigforge/core/secrets/
src/sigforge/application/live_preflight.py
config/small_live/
config/soak_demo/
```

如果无法在该边界内实现唯一、可审计、fail-closed 的 ingress，必须停止并
提交新的 Human Decision，不得迁移或重写 C07。

## 11. 明确不决策

```text
不改变 C06/C07/C07-R 语义
不删除 Pilot / Experiment / Research / Simulation
不创建 legacy-to-canonical mapping
不新增 synthetic authority
不修改 Binance adapter
不修改 Frozen Zone
不改变 REAL_TRADING_ELIGIBLE
不发送任何订单
不执行 Mainnet
```

## 12. Implementation Authorization

```text
C08 HUMAN GATE = APPROVED
C08 IMPLEMENTATION = AUTHORIZED
```

授权范围仅限应用层 ProductionExecutionAuthority、canonical production
routing、Policy/Risk/HITL boundary enforcement、OrderCommand/OMS acceptance
traceability 与分类回归测试。

不得扩展到 Execution Truth、EconomicSample、Evaluation/Evolution、Mainnet、
new certification 或 new strategy。

## 13. Final State

```text
C06 = CLOSED / VERIFIED
C07 = IMPLEMENTED / VERIFIED
C07-R = CLOSED / VERIFIED
C08 HUMAN GATE = MATERIALIZED
C08 IMPLEMENTATION = AUTHORIZED FOR IMPLEMENTATION
C08 MAXIMUM CLOSURE = OMS ACCEPTED COMMAND
REAL_TRADING_ELIGIBLE = UNCHANGED
```
