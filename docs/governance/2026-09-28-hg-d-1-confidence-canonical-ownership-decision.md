# HG-D-1 — StrategyDecision Confidence Canonical Ownership

> **Type:** Governance decision（`StrategyDecision.confidence` canonical semantic ownership + fallback policy）
> **Date (UTC):** 2026-09-28
> **Decision ID:** `HG-D-1`
> **Status:** **APPROVED / CLOSED**
> **Human Decision:** `Q1 = B` · `Q2 = F1` · `Q3 = YES`
> **Precedence:** unchanged — Accepted ADR > `docs/architecture/constitution.md` >
> `docs/governance/2026-09-sigforge-development-constitution.md` >
> `docs/governance/2026-09-sigforge-development-roadmap.md` > this document.
> **Provenance note:** 本文件是 Human Decision 的治理材料化（materialization），
> 内容取自 Human 提供的 HG-D-1 决议文本。`approved_by` 记录为
> `HUMAN_GOVERNANCE_DECISION`；决议文本未给出个人身份，**未推断任何身份**，
> 也未发明 `decision_timestamp_utc`。
> **Schema note:** 本 artifact 沿用仓库既有 governance-decision 命名与格式约定
> （`docs/governance/YYYY-MM-DD-<slug>-decision.md`），未发明第二套格式。

---

## 1. Decision Context

### 1.1 为什么需要本 Gate（FACT）

```text
1) StrategyDecision.confidence 存在且是 identity-bearing
   · 字段：src/sigforge/application/strategy_engine/contract.py:157
   · identity 规则：contract.py:220-245 的排除集（:222-236）不含 confidence
     ⇒ 它进入 strategy_decision_id

2) C06 把它列为 canonical 必填
   · strategy_decision_to_intent.py:154-169 的 required 元组含 "confidence"（:162）
   · :168 统一判定；失败即 CanonicalTradeIntentError("STRATEGY_DECISION_PROVENANCE_INCOMPLETE")
   · C06 只消费、不定义来源：:486 confidence=float(decision.confidence)

3) 当前 canonical 主线不存在任何 confidence 字段
   · 被逐一核验、均无该字段的 canonical 合同：
     contracts/candidate.py
     contracts/certification_decision.py
     contracts/qualification_result.py
     contracts/evidence_identity.py
     contracts/evidence_package.py
     contracts/research_evidence.py
     contracts/economic_sample.py
     contracts/strategy_definition.py

4) 唯一进入生产路径的 evidence 载体不含该字段
   · trade_service.py:626-635  EvidenceMeta(confidence=getattr(raw, "confidence", None))
   · raw 的声明类型 = AlphaEvidence（trade_service.py:454；provider: production_evidence.py:28-33）
   · AlphaEvidence 契约无 confidence（layer7_evolution/alpha/evidence_envelope.py:11-32；
     构造点 evidence_validation.py:128-151 亦未设置）
   ⇒ 该 getattr 恒为 None

5) 结论
   canonical 路径上 StrategyDecision.confidence 恒为 None
     ⇒ C06 required 校验失败
     ⇒ canonical StrategyDecision 不可生产（fail-closed）
   ⇒ 必须由 Human 裁决其 canonical semantic ownership
```

### 1.2 同名语义分裂（FACT，仅陈述，不建立任何绑定）

```text
contracts/alpha_decision.py:80            AlphaDecision.confidence
contracts/prediction.py:19,32             Prediction.confidence
layer2_forecast/engine.py:163,178,213     forecast confidence
contracts/research.py:17                  ResearchResult.confidence
layer3_research/engine.py:130,154         research confidence
contracts/signal.py:18                    Signal.confidence
contracts/research_signal_proposal.py:19  ResearchSignalProposal.confidence
layer7_evolution/alpha/strategy_candidate.py:44  StrategyCandidate.confidence（legacy 载体）
strategy_engine/contract.py:157           StrategyDecision.confidence
contracts/intent.py:63                    TradeIntent.confidence（required，无默认值）
```

---

## 2. Q1 Human Decision — Canonical Semantic Owner

```text
Q1 = B — Strategy Decision semantic
```

`StrategyDecision.confidence` 的 canonical semantic owner 定义为：

> **Strategy Decision semantic：表示该 StrategyDecision 对当前策略决策本身的 canonical confidence。**

该字段：

* 属于 StrategyDecision / Decision Plane；
* 是 StrategyDecision identity-bearing 字段；
* 不是 Prediction confidence；
* 不是 Research confidence；
* 不是 Evidence confidence；
* 不是 Qualification confidence；
* 不是 Certification confidence；
* 不因字段同名而与上述 confidence 自动建立 semantic binding。

任何跨层 confidence 映射、继承或转换，均**不得**因本 Gate 自动成立。

本 Gate 只裁决 semantic ownership：**不预设任何数值产生方式**。

---

## 3. Q2 Human Decision — Fallback Policy

```text
Q2 = F1 — 禁止任何 canonical fallback；缺失即 fail-closed
```

Canonical 路径不得使用隐式固定值或默认值补齐 `StrategyDecision.confidence`。

特别地：

* legacy `intent_adapter.py` 中的 `0.5` 不构成 canonical fallback；
* pilot 路径中的 `0.5` 不构成 canonical fallback；
* Research plugin 中的固定 confidence 不构成 canonical fallback；
* 不得将"缺失"转换为任意固定 confidence；
* 不得通过 `or 0.5`、`default=0.5`、clamp 或其他隐式方式绕过缺失。

如果 canonical producer 无法提供合法的 StrategyDecision confidence：

```text
StrategyDecision confidence missing
        ↓
canonical provenance incomplete
        ↓
fail-closed
        ↓
C06 MUST NOT produce canonical TradeIntent
```

---

## 4. Q3 Scope Confirmation

```text
Q3 = YES — 本 Gate 只裁决 semantic ownership 与 fallback policy
```

本 Gate **不裁决**（全部保持 OPEN）：

```text
confidence numerical producer
confidence calculation formula
confidence aggregation
confidence validation
confidence calibration
confidence threshold
confidence → certification rule
confidence → risk sizing rule
confidence → position sizing rule
confidence → execution policy
```

---

## 5. Canonical Semantic Boundary

Canonical semantic chain 必须保持以下分离：

```text
Prediction.confidence
        ≠
Research.confidence
        ≠
Evidence confidence
        ≠
Qualification confidence
        ≠
StrategyDecision.confidence
        ≠
TradeIntent.confidence
```

除非未来存在**经过明确 Human Gate 批准的 semantic binding**，否则不得进行隐式字段复用。

`StrategyDecision.confidence` 的 canonical semantic owner 为
**StrategyDecision / Decision Plane**。因此后续若要使 canonical StrategyDecision 可生产，
必须另行定义：

```text
1 canonical producer
2 producer 的确定性输入
3 numerical production semantics
4 validation semantics
5 identity / provenance semantics
```

本 Gate **不预先授权**上述实现。

---

## 6. Fail-Closed Policy

在 canonical producer 尚未定义或无法产生合法 confidence 的期间：

```text
StrategyDecision = NOT PRODUCIBLE
```

或等价地：

```text
C06 = FAIL-CLOSED
```

不得通过 fallback、legacy adapter、pilot value、runtime clamp 或其他旁路
制造一个表面完整的 canonical StrategyDecision。

**实现层事实（记录，不在本 Gate 裁决）**：`StrategyDecisionStore.write`
（`application/strategy_decision_store.py:42-51`）只校验
`strategy_decision_id` / fingerprint / `authority_id` + `strategy_identity` +
`strategy_version` 非空，**不检查 confidence**；而 canonical producer 是"先写后验"
（`application/production_strategy_decision.py:105` 写入，`:116-124` 回读校验）。
该窗口记为 H1-3（见 §9），本 Gate 不裁决"必须先验证再持久化"。

---

## 7. Legacy Fallback Boundary

仓库现存 legacy fallback（**非 canonical**）：

```text
application/strategy_engine/intent_adapter.py:72
    confidence=float(decision.confidence or Decimal("0.5"))
```

本 Gate 明确：

```text
legacy fallback      当前保留
本次 materialization  不删除
本次 materialization  不修改 legacy adapter
不将其升级为 canonical semantics
removal not authorized by HG-D-1
H1-2 = OPEN / legacy / not authorized
```

其它非 canonical 固定值（仅记录）：`pilot/intent.py:68`（`0.5`）、
`layer3_research/plugins/rule_based.py:46`（`0.55`）、
`layer3_research/plugins/llm.py:69`（`data.get("confidence", 0.5)`）、
`application/data_gate.py:285-286`（对 intent.confidence 的运行时截断）。

---

## 8. Numerical Production OPEN Boundary

以下全部保持 OPEN，必须由后续明确的治理决策另行裁决：

```text
confidence numerical producer
confidence calculation formula
confidence aggregation
confidence validation
confidence calibration
confidence threshold
confidence downstream usage（→ certification / risk sizing / position sizing / execution policy）
```

**既有实现事实（不删除、不修改、不重新解释、不提升为治理阈值）**：

```text
application/strategy_engine/engine.py:28        min_confidence: Decimal = Decimal("0.5")
application/strategy_engine/engine.py:83-84     confidence is None 或 < min_confidence
                                                ⇒ REJECT + INSUFFICIENT_CONFIDENCE
application/strategy_engine/engine.py:162       OPEN 决策写入 confidence=context.research.confidence
```

该 `min_confidence = 0.5` **不是**本 Gate 批准的 threshold，
**不构成** canonical confidence production rule，属 Q3 明确未裁决的范围。

---

## 9. Implementation Follow-up（H1-1 / H1-2 / H1-3）

```text
H1-1 = 本次 materialization 本身
       （本文件 + CHANGE-LEDGER `CHG-2026-09-067`）

H1-2 = legacy fallback remains
       non-canonical
       removal not authorized by HG-D-1
       （位置：application/strategy_engine/intent_adapter.py:72）

H1-3 = implementation follow-up / OPEN
       内容：StrategyDecisionStore.write 不检查 confidence（strategy_decision_store.py:42-51），
             而 producer 先写后验（production_strategy_decision.py:105,116-124），
             存在"decision 已持久化 → C06 回读失败"的窗口。
       本 Gate 不裁决"必须先验证再持久化"；
       本 Gate 不修改 StrategyDecisionStore / production_strategy_decision.py。
```

---

## 10. Relationship to Mainline

本 Gate 不改变 SigForge canonical mainline：

```text
Research → Evidence → Qualification → Candidate → Certification
  → Production Strategy Authority → StrategyDefinition / Strategy Version
  → StrategyDecision → Human ProductionExecutionAuthorization
  → TradeIntent → C07 / C08 → Execution → Binance
  → Execution Truth → EconomicSample → Evaluation / Evolution
```

本 Gate 仅关闭 `StrategyDecision.confidence` 的**语义归属问题**；
它不提前解决 StrategyDecision 的全部字段来源问题。

---

## 11. Explicit NOT AUTHORIZED List

```text
❌ 修改 C06（strategy_decision_to_intent.py）
❌ 移除 confidence required
❌ 修改 TradeIntent.confidence contract
❌ 修改 StrategyDecision contract
❌ 修改 StrategyEngine / intent_adapter
❌ 引入 0.5 或任何 canonical fallback
❌ 删除 legacy fallback
❌ 将 Prediction / Research / Evidence confidence 直接映射为 StrategyDecision confidence
❌ 定义 confidence numerical formula / aggregation / validation / calibration / threshold
❌ 定义 confidence 对 Certification / Risk / Execution 的影响
❌ 修改 Certification / Evidence / Qualification / Candidate / Authority / StrategyDefinition
❌ 修改 Production Assembly / StrategyDecision producer / StrategyDecisionStore
❌ 修改 C07 / C08 / Frozen Zone / REAL_TRADING_ELIGIBLE
❌ 开始 STOP-7 或创建 STOP-7 decision package
❌ Production Assembly
❌ Production StrategyDecision 实例生成
❌ 任何 implementation
```

---

## 12. Final Gate Status

```text
HG-D-1
  Q1 = B   — Strategy Decision semantic
  Q2 = F1  — No canonical fallback / fail-closed
  Q3 = YES — Semantic ownership only

STATUS = APPROVED / CLOSED
```

```text
Confidence numerical production = OPEN
H1-2 (legacy fallback)          = OPEN / legacy / not authorized
H1-3 (write-then-validate)      = OPEN / implementation follow-up
STOP-7                          = OPEN（未受本 Gate 影响）
Production Assembly             = NOT AUTHORIZED
Implementation                  = NOT AUTHORIZED
```

**Human Decision Boundary: CLOSED.**
**Implementation Boundary: NOT AUTHORIZED.**

---

## 13. Materialization Record

```text
本次 materialization（TYPE C / governance artifact）：
  · 新增本文件：docs/governance/2026-09-28-hg-d-1-confidence-canonical-ownership-decision.md
  · 新增 CHANGE-LEDGER 行：CHG-2026-09-067（append-only，未改写历史行）
  · 未修改任何 production source / test / config / registry / canonical data
  · 未修改 C06 / C07 / C08 / Frozen Zone / REAL_TRADING_ELIGIBLE
  · 未运行 pytest / build / migration / formatter
  · 未 commit / push
  · 基线核验：HEAD = 9d9eea34b6b4bd9e51a4aa37c0867b4ec5160942；Frozen Zone ZERO-DIFF
```
