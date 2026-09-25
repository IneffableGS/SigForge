# CORE-CONVERGENCE-02 — C06 Semantic Human Gate

> **Type:** Governance decision record (TYPE C)
>
> **Decision ID:** `CORE-CONVERGENCE-2026-09-22-C06-SEMANTIC-HUMAN-GATE`
>
> **Change Ledger:** `CHG-2026-09-042`
>
> **Date (UTC):** 2026-09-22
>
> **Status:** MATERIALIZED — semantic gate approved; implementation not started
>
> **Baseline HEAD:** `e458222b53bb6f26913bd720153457ba437afb7e`
>
> **Language:** 简体中文

## 1. 目的与范围

本记录将 C06 的 Human Gate 语义固化为 repository governance fact：

```text
StrategyDecision -> TradeIntent
```

本 Gate 只授权 C06 的语义边界和后续实现入口，不实现 C06，不创建
TradeIntent、运行时 artifact、生产数据或任何订单。

明确范围：

```text
允许：Canonical StrategyDecision -> TradeIntent adapter 的后续实现
禁止：C07 bypass closure
禁止：C08 production E2E proof
禁止：Policy / Risk / HITL / OMS / ExecutionPipeline / Binance / Mainnet
禁止：修改 Frozen Zone
禁止：改变 REAL_TRADING_ELIGIBLE
```

## 2. C06-SG-01 — Canonical owner

C06 的唯一 canonical owner 是独立的：

```text
Canonical StrategyDecision-to-TradeIntent Adapter
```

`StrategyIntentResolver` 是 `LEGACY / NON-CANONICAL`，永不升级为 canonical
resolver 或 adapter。

## 3. C06-SG-02 — Canonical input

Adapter 的输入必须同时满足：

```text
persisted
canonical
reverse-resolvable
StrategyDecision
```

输入必须来自 `StrategyDecisionStore`，并通过
`FoundationProvenanceResolver` 完成反向 provenance 解析。缺少持久化记录、
canonical identity 或完整 provenance 时，必须 fail-closed。

## 4. C06-SG-03 — Adapter 非职责

Adapter 只负责把已存在且已验证的 StrategyDecision 转换为 TradeIntent。
它不得重新计算或重新裁决：

```text
Certification
Candidate qualification
Strategy selection
Risk
Policy
HITL
Execution
```

Adapter 不得创建或修改 `CertificationDecision`、`Authority` 或其他上游
治理事实。

## 5. C06-SG-04 — TradeIntent typed provenance

Canonical TradeIntent 必须携带 typed provenance，至少包括：

```text
strategy_decision_id
strategy_decision_fingerprint
authority_id
candidate_id
certification_decision_ref
certification_decision_fingerprint
strategy_identity
strategy_version
```

这些字段是对已验证上游事实的引用，不得由 adapter 重新推导出另一套业务
语义。

## 6. C06-SG-05 — 独立 identity

```text
TradeIntent.intent_id != StrategyDecision.strategy_decision_id
```

两者语义独立；不得用任一 identity 覆盖、别名化或替代另一 identity。

## 7. C06-SG-06 — Canonical source

正式 canonical source 语义为：

```text
IntentSource.STRATEGY_DECISION
```

不得借用或伪装为：

```text
SIGNAL / AI / HUMAN / LEGACY / ALPHA / PILOT / EXPERIMENT / RESEARCH_ADVISORY
```

Canonical producer 必须同时满足：

```text
source == STRATEGY_DECISION
AND verified StrategyDecision provenance exists
```

## 8. C06-SG-07 — Legacy producer isolation

以下 producer 保持独立、非 canonical：

```text
Legacy L4
Alpha
Pilot
Experiment
Research Advisory
```

本 Gate 不建立任何 legacy -> canonical 映射，不把现有 `strategy_id`、
`model_version` 或 legacy signal 解释为 StrategyDecision provenance。

## 9. C06-SG-08 — Existing bypass preservation

下列既有 bypass 在本 Gate 中保持为 legacy/non-canonical producer：

```text
BYPASS-001
BYPASS-002
BYPASS-003
```

本 Gate 不关闭 bypass，不把 bypass 结果提升为 canonical TradeIntent，
也不以 C06 名义修复 C07。

## 10. C06-SG-09 — Reverse provenance chain

Canonical TradeIntent 必须能够反向解析完整链路：

```text
TradeIntent
  -> StrategyDecision
  -> Production Strategy Authority
  -> CertificationDecision
  -> Candidate
  -> CandidateProvenanceBinding
  -> QualificationResult
  -> EvidenceIdentityV1
  -> Research
```

任一节点缺失、不可解析、重复解析或不一致，均不得生成 canonical
TradeIntent。

## 11. C06-SG-10 — Strategy identity/version source

`strategy_identity` 与 `strategy_version` 必须来自：

```text
CanonicalStrategyDefinition
  + exact-one StrategyDefinitionRegistry.resolve(...)
```

不得将以下字段直接当作 canonical strategy identity/version：

```text
strategy_identity != hypothesis_id
strategy_identity != model_version
strategy_identity != feature_version
strategy_version != strategy_id
```

除非 repository 已有明确且唯一的 canonical mapping，否则必须停止并报告
`FACT / GAP / IMPACT / REQUIRED HUMAN DECISION`，不得创造业务语义。

## 12. C06-SG-11 — 上游不可绕过

Adapter 不得绕过：

```text
StrategyDecisionStore
FoundationProvenanceResolver
CanonicalStrategyDefinition
StrategyDefinitionRegistry
```

不得从 legacy intent、实时信号、模型输出或未持久化对象直接构造
canonical TradeIntent。

## 13. C06-SG-12 — Fail-closed matrix

| 情况 | canonical 结果 |
|---|---|
| StrategyDecision 缺失或未持久化 | REJECT |
| identity/fingerprint 缺失或格式错误 | REJECT |
| source 不是 `STRATEGY_DECISION` | REJECT |
| provenance 缺失、篡改或 reverse-resolve 失败 | REJECT |
| Authority / Certification / Candidate 不匹配 | REJECT |
| Strategy identity/version 无法 exact-one 解析 | REJECT |
| registry 存在多重解析或 collision | REJECT |
| 任一上游 artifact inactive、revoked、expired 或状态不一致 | REJECT |
| legacy/bypass 试图提升为 canonical | REJECT |
| 相同 canonical payload 重放 | 仅允许按既有 immutable/idempotent 语义处理 |

任何缺失、篡改、歧义、inactive 或 mismatch 均不得降级为警告、猜测或
fallback。

## 14. C06-SG-13 — Identity 与 timestamp 边界

`TradeIntent.intent_id` 必须由 TradeIntent 自身的 canonical payload
确定；不得复用 `strategy_decision_id`。StrategyDecision 的历史时间字段
仍遵循 R2：

```text
decision_timestamp
created_at
recorded_at
observed_at
```

不得进入 StrategyDecision canonical fingerprint。C06 不得借 TradeIntent
创建时间改变或重写 StrategyDecision identity。

## 15. C06-SG-14 — Producer 与 authority separation

Adapter 不拥有 Certification、Authority 或生产授权决策。TradeIntent
存在不代表允许交易；C06 不改变 `REAL_TRADING_ELIGIBLE`，不授予生产订单、
HITL、OMS 或 ExecutionPipeline 权限。

## 16. C06-SG-15 — Maximum closure point

C06 的最大闭合点固定为：

```text
StrategyDecision -> TradeIntent
```

闭合到 TradeIntent provenance 即停止。不得在本阶段继续闭合：

```text
TradeIntent -> Policy
TradeIntent -> Risk
TradeIntent -> HITL
TradeIntent -> OMS
TradeIntent -> ExecutionPipeline
TradeIntent -> Binance / Mainnet
```

## 17. C06-SG-16 — Explicit authorization state

本记录 materialize C06 语义，结果为：

```text
C06 SEMANTIC HUMAN GATE = MATERIALIZED
C06 IMPLEMENTATION = NOT STARTED
C06 STATUS = READY FOR IMPLEMENTATION
```

后续实现仍须是独立任务，并继续遵守本记录、CORE-CONVERGENCE-2026-09-21、
CORE-CONVERGENCE-2026-09-21-R2 及 CHG-2026-09-041 的边界。若实施时发现
现有 Evidence substrate 无法表达 SG-01，或现有 Strategy substrate 无法
唯一解析 SG-02，必须 STOP，并仅报告：

```text
FACT
GAP
IMPACT
REQUIRED HUMAN DECISION
```

不得自行补造字段、映射或业务语义。

## 18. Governance preservation

本记录和 Change Ledger 均为 append-only governance history。不得改写或
删除 `CHG-2026-09-039`、`CHG-2026-09-040`、`CHG-2026-09-041` 或其
对应决策文档。未来若需改变 C06 语义，必须通过新的 Human Gate 记录
supersede 本记录。

