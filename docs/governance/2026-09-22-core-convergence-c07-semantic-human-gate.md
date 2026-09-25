# CORE-CONVERGENCE-03 — C07 Semantic Human Gate

> **Type:** Governance decision record (TYPE C)
>
> **Decision ID:** `CORE-CONVERGENCE-2026-09-22-C07-SEMANTIC-HUMAN-GATE`
>
> **Change Ledger:** `CHG-2026-09-044`
>
> **Date (UTC):** 2026-09-22
>
> **Status:** MATERIALIZED — semantic decisions required; implementation not started
>
> **Baseline HEAD:** `e458222b53bb6f26913bd720153457ba437afb7e`
>
> **Language:** 简体中文

## 1. 目的与范围

本记录材料化 CORE-CONVERGENCE-03 的 C07 bypass-closure 语义决策点。

本记录只材料化：

```text
FACT
DECISION
NON-DECISION
IMPLEMENTATION AUTHORIZATION
```

本记录不关闭 bypass，不迁移 producer，不修改 publisher，也不修改
TradeIntent、TradeService、StrategyIntentResolver 或执行层。

C07 审计边界固定为：

```text
producer -> TradeIntent -> publication / execution seam boundary
```

## 2. FACT

当前 repository 中存在：

```text
C06 canonical StrategyDecision -> TradeIntent adapter
Legacy L4 producer
AnalyzeService unified publication seam
Hourly legacy adapter
TradeService -> StrategyIntentResolver legacy path
Pilot producer
Experiment producer
Alpha producer
Research Advisory producer
Production Simulation producer
Bootstrap Measurement producer
Backtest / Replay producers
```

统一 publication seam：

```text
AnalyzeService._publish_trade_intent
-> ensure_trade_intent_published
-> EventType.TRADE_INTENT
-> ExecutionIntentHandler
-> ExecutionPipeline.propose
```

当前统一 publisher 执行 structural provenance validation，但没有在本
记录之前强制：

```text
intent_source == IntentSource.STRATEGY_DECISION
typed canonical StrategyDecision provenance
StrategyDecisionStore reverse resolution
FoundationProvenanceResolver resolution
StrategyDefinitionRegistry exact-one resolution
```

当前审计确认：

```text
BYPASS-001 direct legacy publication exists
BYPASS-002 unified publication seam accepts non-C06 intent
BYPASS-003 hourly legacy adapter exists
BYPASS-004 StrategyIntentResolver remains a production TradeIntent path
BYPASS-005 has no repository-citable governance definition
```

Downstream 的：

```text
Policy
Risk
HITL
OMS
ExecutionPipeline
```

即使可以阻止某些订单，也不等价于 C07 canonical provenance closure。

## 3. C07-SG-01 — Unified publication seam

Human Decision Required：

```text
统一 TRADE_INTENT publication seam 是否必须 C06-only？
```

本记录不替人选择以下任一结论：

```text
C06-only
保留多 producer，但保持 source isolation
仅 production execution C06-only，paper/offline 保留
其他明确范围
```

在新的 Human Decision materialize 之前，当前 publisher 行为不得被解释为
C07 已闭合。

## 4. C07-SG-02 — Canonical TradeIntent rule

如果未来 Human Gate 明确要求 canonical production execution seam 为
C06-only，则候选语义应为：

```text
Canonical execution-bound TradeIntent
=
IntentSource.STRATEGY_DECISION
+
verified StrategyDecision provenance
+
successful reverse provenance
```

本记录只材料化该待决语义，不宣布它已经生效。

## 5. BYPASS-001

路径：

```text
DecisionOrchestrator
-> TradeIntentBuilder
-> TRADE_INTENT
-> ExecutionIntentHandler
-> ExecutionPipeline
```

### FACT

Direct `TRADE_INTENT` publication 仍存在，且不要求 C06 canonical
StrategyDecision provenance。

### IMPACT

该路径在适当 wiring 条件下可以绕过 C06 provenance boundary。

### HUMAN DECISION REQUIRED

必须明确选择：

```text
A. CLOSE
B. RETAIN AS LEGACY / NON-CANONICAL
C. RESTRICT TO PAPER / OFFLINE
D. OTHER EXPLICIT SCOPE
```

当前不选择 A/B/C/D。

## 6. BYPASS-002

路径：

```text
AnalyzeService
-> _publish_trade_intent
-> ensure_trade_intent_published
-> TRADE_INTENT
```

### FACT

统一 publisher 当前可以发布 structural-valid 但非 C06 canonical 的
TradeIntent。

### HUMAN DECISION REQUIRED

必须单独决定：

```text
是否将 unified publisher 改成 canonical C06-only gate？
```

该决策与 BYPASS-001 分离；本记录不合并两者，也不实施修改。

## 7. BYPASS-003

路径：

```text
run_hourly_cycle
-> legacy strategy_decision_to_intent
-> TradeIntent
```

### FACT

repository 内未发现明确 production caller；外部 reachability
仍为 UNKNOWN。不能据此认定 dead code。

### HUMAN DECISION REQUIRED

必须明确：

```text
A. migrate to C06
B. deprecate
C. retain as non-production research path
D. other explicit scope
```

当前不选择 A/B/C/D。

## 8. BYPASS-004

路径：

```text
TradeService
-> StrategyIntentResolver
-> legacy identity
-> TradeIntent
-> unified publication
```

### FACT

当前仍可能使用：

```text
candidate.strategy_id
evidence.model_version
```

作为 legacy strategy lookup / adapter 输入。

### NON-DECISION

本记录不将以下任何字段升级为 canonical mapping：

```text
strategy_id -> strategy_identity
model_version -> strategy_version
candidate.strategy_id -> strategy_identity
```

HG-CC01-A Strict Legacy Isolation 继续有效。

### HUMAN DECISION REQUIRED

必须明确：

```text
StrategyIntentResolver 是否允许继续作为 production TradeIntent producer？
```

如果未来决定禁止，后续 C07 implementation 才可研究：

```text
production reachability isolation
resolver migration
resolver removal
```

本记录不实施任何上述动作。

## 9. Alternate Producers

以下 producer 分别保持非 canonical；本记录不自动关闭它们：

| Producer | Source | Purpose | Reachability | C06 canonical | Human decision |
|---|---|---|---|---:|---|
| Pilot | `HUMAN` | 受控 pilot | mainnet-capable；consent/HITL | 否 | 是否关闭、限制 production、或保留 |
| Experiment | `EXPERIMENTAL` | Experiment 0 | mainnet-capable；preflight/HITL | 否 | 是否关闭、限制 production、或保留 |
| Alpha | `AI` | Alpha decision bridge | paper/test pipeline；生产 caller 需进一步确认 | 否 | 是否允许 paper/production |
| Research Advisory | `RESEARCH_ADVISORY` | advisory proposal | paper pipeline | 否 | 是否仅 paper/offline |
| Production Simulation | `HUMAN` | simulation | simulation-only | 否 | 是否继续独立保留 |
| Bootstrap Measurement | `HUMAN` | measurement/bootstrap | 未发现直接 execution caller | 否 | 是否研究专用 |
| Backtest / Replay | legacy/test sources | backtest | offline-only | 否 | 是否继续 offline |

### HUMAN DECISION REQUIRED

必须逐项明确：

```text
C07 是否关闭这些 alternate producers？
C07 是否只限制 production execution？
是否允许 paper/offline？
是否需要独立 source contract？
```

当前不把它们粗暴合并为一个 bypass，也不替人做关闭决定。

## 10. BYPASS-005

### FACT

未发现 repository-citable 的 BYPASS-005 canonical governance definition。

### GAP

不存在明确的：

```text
canonical ownership
scope
producer membership
closure rule
```

### IMPACT

无法安全地自行关闭、保留或分类 BYPASS-005。

### REQUIRED HUMAN DECISION

必须明确：

```text
BYPASS-005 是否是正式 governance category？
哪些 producer 属于该 category？
其 owner、scope、reachability 与 closure rule 是什么？
```

本记录不定义 BYPASS-005 语义。

## 11. C07 maximum closure point

C07 审计的最大边界固定为：

```text
producer
-> TradeIntent
-> publication / execution seam boundary
```

本记录不得延伸到：

```text
Policy
Risk
HITL
OMS
ExecutionPipeline implementation
Binance
Mainnet
C08 production E2E
```

## 12. Implementation Authorization

本记录只授权：

```text
C07 semantic decision materialization
后续 Human Gate 继续决定 scope
```

本记录不授权：

```text
C07 implementation
bypass closure implementation
producer migration
publisher modification
TradeService modification
StrategyIntentResolver removal
TradeIntent contract modification
ExecutionPipeline modification
Policy / Risk / HITL / OMS modification
Binance / Mainnet activity
```

## 13. Final State

```text
C06 IMPLEMENTATION = CLOSED / VERIFIED
C07 SEMANTIC HUMAN GATE = MATERIALIZED
C07 IMPLEMENTATION = NOT STARTED
C08 = NOT AUTHORIZED
```

未来若需改变本记录中的任何语义，必须通过新的 append-only Human
Gate supersede 本记录；不得重写或删除历史记录。
