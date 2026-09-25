# SigForge Research → Mainnet 主线事实审计

日期：2026-09-23  
范围：Research → ResearchResult → ResearchEvidence → QualificationResult →
Candidate → EvidencePackage → CertificationDecision → Production Strategy
Authority → StrategyDecision → TradeIntent → C07 → C08 → OMS → Binance。

本记录只记录本轮只读核验与既有 application-layer wiring 的运行事实；没有
生成、批准或修改任何生产 artifact、Authority、`REAL_TRADING_ELIGIBLE` 或
Frozen Zone 文件。

## 1. 当前仓库事实

```text
HEAD = e458222b53bb6f26913bd720153457ba437afb7e
Branch = master
HEAD...origin/master = 3 0
REAL_TRADING_ELIGIBLE = FALSE
Frozen Zone diff = 0
config/production/strategy_registry.json records = []
```

工作区有大量既有 modified/untracked 文件；本轮默认语言为中文简体。

# SIGFORGE — RESEARCH → AUTHORITY → REAL-LIVE CONVERGENCE

你现在继续在 `D:\SigForge` 工作。

目标不是继续做架构重构，也不是继续扩大审计范围。

**唯一目标：沿 SigForge 主线，尽快把当前 `canonical ResearchResult = MISSING` 这个真正阻塞点解决到 Human Gate 可决策状态，并把能够自动完成的后续工作一次性完成；只有涉及真实治理授权、Certification approval、Production Authority grant、REAL_TRADING_ELIGIBLE promotion 或 Binance/Mainnet 资金动作时才 STOP。**

默认语言必须为【简体中文】。

---

# 0. 必须遵守的主线

始终围绕：

```text
Research
→ ResearchResult
→ ResearchEvidence
→ QualificationResult
→ Candidate
→ EvidencePackage
→ CertificationDecision
→ Production Strategy Authority
→ StrategyDecision
→ TradeIntent
→ C07
→ C08
→ ExecutionPipeline
→ Policy / Risk / HITL
→ OMS
→ Binance
→ Execution Truth
→ EconomicSample
→ Evaluation / Evolution
```

最终目标仍然是：

```text
真实研究驱动
→ 合法 Candidate
→ CERTIFIED
→ Production Strategy Authority
→ StrategyDecision
→ canonical TradeIntent
→ C07/C08
→ 受控真实 Mainnet round-trip
→ Execution Truth
→ EconomicSample
```

**不要把目标降级成 pilot-only execution。**

---

# 1. 先读取治理与当前状态

必须先读取并确认当前 HEAD、branch、origin divergence、workspace dirty/untracked、Frozen Zone、REAL_TRADING_ELIGIBLE，以及：

* constitution
* roadmap
* anti-drift
* research-audit
* KNOWN-AMBIGUITIES
* FORBIDDEN-SHORTCUTS
* C06/C07/C07-R/C08 当前治理材料
* M2 Closure Governance Record
* M2 Closure Readiness Evidence
* 当前 `2026-09-23-real-mainline-fact-audit.md`
* 当前 `2026-09-23-real-live-convergence-status.md`

同时确认：

```text
M2 = CLOSED
C06 = CLOSED / IMPLEMENTED
C07-R = CLOSED / VERIFIED
C08 = AUTHORIZED / IMPLEMENTED
REAL_TRADING_ELIGIBLE = FALSE
Frozen Zone = unchanged
```

所有 shell 命令必须使用 `rtk` 前缀。

**不得：**

```text
reset
restore
clean
stash
删除未知文件
覆盖既有 dirty/untracked 内容
push
commit
```

除非后续明确获得授权。

---

# 2. 不要再做泛化审计：只定位 Research canonical materialization

当前事实已经确认：

```text
canonical ResearchResult = MISSING
canonical ResearchEvidence = MISSING
QualificationResult = MISSING
Candidate = MISSING
Certification = MISSING
Authority = EMPTY
StrategyDecision = MISSING
```

因此现在只针对：

```text
Research → canonical ResearchResult
```

做一次**聚焦事实核验**。

检查所有现有研究产物，包括但不限于：

```text
data/
data/rg05*
data/rg06*
research outputs
research reports
ResearchRun artifacts
validation artifacts
dataset identity
measurement artifacts
trace/provenance artifacts
```

目标是回答：

### A. 是否已经存在一条“无猜测即可 canonicalize”的真实研究 provenance？

必须能够同时证明：

```text
ResearchRun / research provenance
+
dataset identity
+
validation trace
+
producer provenance
+
research result measurements
+
stable result identity
```

如果存在：

> 找出最完整的一条。

记录：

```text
source artifact
research run
dataset
validation trace
producer
measurements
candidate strategy/hypothesis
time window
existing fingerprints
```

并判断它是否能够**严格、无损**形成 canonical `ResearchResult`。

---

# 3. 严格禁止 legacy identity guessing

以下任何情况都不得自动迁移：

```text
filename → ResearchResult ID
timestamp → ResearchResult ID
run + trace heuristic → ResearchResult ID
hypothesis → ResearchResult ID
window → ResearchResult ID
旧报告名称 → ResearchResult ID
旧 AlphaEvidence → ResearchResult
```

也不得：

```text
猜测 producer
猜测 dataset identity
猜测 validation trace
猜测 measurements
猜测 fingerprint
猜测 candidate identity
猜测 certification identity
```

原则：

```text
CANONICAL PROVENANCE PRESENT
    → 可以继续

CANONICAL PROVENANCE INCOMPLETE
    → STOP AT HUMAN INPUT

AMBIGUOUS
    → FAIL CLOSED
```

---

# 4. 如果存在完整真实 provenance

如果发现已有真实研究结果满足 canonical contract：

先做一次最小验证：

```text
ResearchResult schema
identity
fingerprint
provenance
dataset
validation
measurements
store semantics
reverse lookup
```

然后检查它是否可以安全进入：

```text
ResearchResult
→ ResearchEvidence
→ QualificationResult
```

### 可以自动完成的部分

在不创建 Candidate / Certification / Authority 的前提下，可以直接完成：

```text
canonical ResearchResult materialization
ResearchEvidence materialization
QualificationResult production / validation
```

但必须保持：

```text
ResearchEvidence candidate-free
Candidate identity unchanged
EvidencePackage unchanged
Certification unchanged
Authority unchanged
```

---

# 5. Qualification → Candidate

如果 canonical ResearchResult + ResearchEvidence 已经满足现有 qualification contract：

继续沿既有生产入口：

```text
ResearchEvidence
→ existing qualification producer
→ persisted QualificationResult
→ existing form_candidate()
→ CandidateRegistry
```

禁止重新实现 qualification 规则。

禁止：

```text
ResearchEvidence → Candidate
```

直接 shortcut。

Candidate 必须满足现有：

```text
QUALIFIED
persisted
verifiable
canonical identity
```

---

# 6. Candidate → EvidencePackage → Certification

如果 Candidate 已经合法形成：

继续检查现有 canonical certification mainline：

```text
Candidate
→ EvidencePackage
→ CertificationDecision
```

要求：

```text
candidate_id exact-one
evidence_fingerprint exact match
candidate identity exact match
required certification evidence complete
```

不要修改：

```text
EvidencePackage schema
EvidencePackage fingerprint target
C06/C07/C08 semantics
M2 semantics
```

---

# 7. Certification Human Gate

如果系统已经能够形成：

```text
CertificationDecision
```

则停止在真正需要人类决定的位置。

**不得自动批准 Certification。**

需要明确输出：

```text
CERTIFICATION CANDIDATE READY

candidate_id = ...
candidate_fingerprint = ...
evidence_package = ...
certification_decision = ...
required human decision = APPROVE / REJECT
```

如果当前证据不足：

```text
CERTIFICATION = NOT READY
```

并明确缺哪一个 artifact，不要泛化审计。

---

# 8. Production Strategy Authority

只有在存在：

```text
CERTIFIED canonical CertificationDecision
```

之后，才能继续检查：

```text
CanonicalStrategyDefinition
→ ProductionStrategyAuthority
```

如果 artifact 已经存在且仅缺 runtime registration：

可以准备 registration。

但是：

**不得自行授予 ACTIVE Production Strategy Authority。**

必须 STOP：

```text
HUMAN GATE REQUIRED

CertificationDecision = ...
CanonicalStrategyDefinition = ...
requested Authority:
    status = ACTIVE
    granted_by = HUMAN
    valid_from = ...
    valid_until = ...
    exact-one binding = ...
```

当前：

```text
config/production/strategy_registry.json = []
```

不得因为“尽快实盘”而自动填充。

---

# 9. Authority → StrategyDecision

只有 ACTIVE Authority 合法存在以后，继续检查：

```text
Production Strategy Authority
→ StrategyDecisionStore
→ persisted StrategyDecision
```

要求：

```text
strategy_decision_id
strategy definition identity
authority identity
candidate/certification provenance
decision provenance
timestamp
```

不得合成：

```text
fake StrategyDecision
synthetic decision ID
implicit authority
legacy resolver fallback
```

如果缺 authority：

```text
STOP
```

---

# 10. StrategyDecision → Mainnet

当且仅当出现真实：

```text
ACTIVE Production Strategy Authority
+
persisted StrategyDecision
```

才继续验证：

```text
StrategyDecision
→ C06
→ canonical TradeIntent
→ C07
→ C08
→ ExecutionPipeline
→ Policy
→ Risk
→ HITL
→ OMS
```

然后检查现有 Mainnet preflight。

**不要修改 Frozen Zone。**

**不要自动开启 live_confirmation。**

**不要自动发送 Binance 订单。**

---

# 11. Mainnet Human Gate

最终如果所有 canonical artifacts 都已经具备：

```text
ResearchResult
ResearchEvidence
QualificationResult
Candidate
EvidencePackage
CERTIFIED CertificationDecision
ACTIVE Production Strategy Authority
StrategyDecision
TradeIntent
C07
C08
```

则把系统推进到：

```text
READY FOR REAL MAINNET HUMAN GATE
```

明确列出：

```text
symbol
side
order type
quantity
capital limit
risk limit
stop / protection
HITL requirement
expected round-trip scope
rollback / flatten procedure
```

但：

**没有明确的人类真实资金授权，不得提交订单。**

---

# 12. 重点：不要再因为 full pytest INCONCLUSIVE 而停滞

当前已有大量定向验证：

```text
83 passed
96 passed
19 governance passed
compileall PASS
git diff --check PASS
Frozen Zone 0
```

如果本轮只是继续 canonical artifact materialization / qualification / candidate preparation：

不需要为了“全量 pytest 变绿”去修改无关代码。

继续保持：

```text
FULL SUITE = INCONCLUSIVE
```

除非自然完成。

不要为了 full suite：

```text
修改无关模块
放宽测试
删除测试
改变语义
```

---

# 13. Verification 要求

每完成一个真实主线阶段，只运行与该阶段直接相关的验证。

例如：

```text
ResearchResult
→ 对应 ResearchResult tests

ResearchEvidence
→ M2 tests

Qualification
→ Qualification tests

Candidate
→ Candidate tests

Certification
→ Certification tests

Authority
→ Authority tests

StrategyDecision
→ C05/C06 tests

TradeIntent
→ C06/C07 tests
```

不要重复整个历史测试矩阵，除非发生跨边界修改。

---

# 14. 对抗式审计只在关键节点触发

不要再进行大量重复 adversarial audit。

只在以下节点触发一次：

### Gate A

```text
ResearchResult → ResearchEvidence
```

确认没有 legacy identity guessing。

### Gate B

```text
Qualification → Candidate
```

确认没有 shortcut。

### Gate C

```text
Certification → Authority
```

确认没有 synthetic authority。

### Gate D

```text
Authority → StrategyDecision → TradeIntent
```

确认 canonical production provenance。

### Gate E

```text
TradeIntent → Mainnet
```

确认没有绕过 C07/C08/Frozen Zone/HITL。

除此之外，以正常验证为主。

---

# 15. 最重要的执行原则

你现在不是在“继续设计 SigForge”。

你是在**把已经完成的架构真正串成可运行主线**。

因此：

```text
能验证 → 直接验证
能实现 → 直接实现
能生成 canonical artifact → 严格按既有 contract 生成
能进入下一阶段 → 不要停在当前阶段
需要 Human Gate → 明确 STOP
涉及真实资金 → 必须 Human Gate
```

不要重新设计已经 CLOSED 的：

```text
M2
C06
C07-R
C08
```

不要修改：

```text
EvidencePackage
Candidate identity
Certification semantics
Execution Frozen Zone
REAL_TRADING_ELIGIBLE semantics
```

不要新增：

```text
legacy adapter
heuristic mapping
synthetic candidate
synthetic certification
synthetic authority
第二执行链
```

---

# 16. 最终输出必须非常明确

本轮结束时只允许出现以下三种状态之一：

## STATE A — 可以继续自动推进

例如：

```text
CANONICAL RESEARCH FOUND
ResearchResult = MATERIALIZED
ResearchEvidence = MATERIALIZED
Qualification = QUALIFIED
Candidate = CREATED
Certification = READY
```

然后继续执行后续主线。

---

## STATE B — 到达真正 Human Gate

例如：

```text
STOP — HUMAN GATE

Candidate = ...
EvidencePackage = ...
CertificationDecision = ...

Human decision required:
CERTIFICATION APPROVAL
```

或者：

```text
STOP — HUMAN GATE

CertificationDecision = CERTIFIED
CanonicalStrategyDefinition = ...
Requested Authority = ACTIVE

Human decision required:
PRODUCTION STRATEGY AUTHORITY GRANT
```

---

## STATE C — Research provenance 本身不足

例如：

```text
BLOCKED AT RESEARCH PROVENANCE

No existing artifact can be losslessly promoted to canonical
ResearchResult.

Missing:
- ...
- ...
- ...

Required human input:
- specify one real research run/result
  OR
- provide the missing canonical provenance artifacts
```

**不要为了让主线继续而猜测。**

---

# 17. Evidence Report

本轮完成后创建/更新：

```text
docs/audits/2026-09-23-research-to-authority-convergence.md
```

内容只记录：

```text
baseline
research artifact inventory
selected research provenance
canonicalization result
ResearchResult status
ResearchEvidence status
Qualification status
Candidate status
EvidencePackage status
Certification status
Authority status
StrategyDecision status
TradeIntent status
C07/C08 status
Mainnet status
Human Gate
remaining blockers
verification evidence
```

不要制造新的 governance closure row，除非本轮确实跨越了一个已经定义的治理 Human Gate 且获得明确授权。

---

# 18. STOP 条件

立即 STOP：

```text
需要人类选择研究结果
需要人类批准 CertificationDecision
需要人类授予 ACTIVE Production Strategy Authority
需要修改 Frozen Zone
需要修改 REAL_TRADING_ELIGIBLE
需要开启 live_confirmation
需要发送 Binance/Mainnet 订单
需要真实资金动作
```

STOP 时不要继续“顺手完成”。

---

# 最终目标

不要把本轮目标理解成：

```text
“再做一次审计”
```

而是：

```text
把当前真实存在的研究资产，
在不猜测、不 shortcut、不改变治理语义的前提下，

尽可能一路推进到：

ResearchResult
→ ResearchEvidence
→ Qualification
→ Candidate
→ Certification READY
→ Authority READY
→ StrategyDecision READY
→ TradeIntent READY
→ Mainnet Human Gate

```

**能自动完成的全部完成。**

**只有真正需要人类决定的地方 STOP。**

**不要偏离主线。**
没有执行
`reset`、`restore`、`clean`、`stash`、删除未知文件或 `push`。

## 2. Canonical artifact inventory

Production assembly 使用的 canonical root 为 `data/canonical/`。该目录及其
下列生产存储当前均无可消费记录：

| Artifact | 事实 | 判定 |
|---|---|---|
| ResearchResult | `data/` 下扫描到 85,365 个 JSON 候选，但符合 `ResearchResultStore` canonical envelope 的文件 = 0 | MISSING |
| ResearchEvidence | 同一目录扫描到 85,365 个 JSON 候选，但符合 `ResearchEvidenceStore` envelope 的文件 = 0 | MISSING |
| QualificationResult | `QualificationResultStore` 未发现 `qualification_result.json` | MISSING |
| Candidate | `data/canonical/candidates.jsonl` 不存在 | MISSING |
| EvidencePackage | 未发现 candidate-bound canonical package | MISSING |
| CertificationDecision | production `DecisionStore` canonical matches = 0 | MISSING |
| CanonicalStrategyDefinition | `config/production/strategy_definitions.jsonl` 不存在 | MISSING |
| Production Strategy Authority | registry records = `[]` | EMPTY / INACTIVE |
| StrategyDecision | `data/canonical/strategy_decisions.jsonl` 不存在 | MISSING |
| TradeIntent | 没有由 canonical StrategyDecision 产生的持久 artifact | NOT REACHED |

仓库唯一名为 `certification_decision.json` 的文件
`docs/audits/2026-08-27-h-xsec-official-evidence/certification_decision.json`
是旧版 H-XSEC 报告，不符合 canonical `CertificationDecision` schema；模型校验
报告 9 个必填字段缺失。其内容明确为：

```text
final_state = NOT_CERTIFIED
execution_blocked = true
certified_candidate = false
real_trading_eligible = false
```

`data/rg05*`、`data/rg06*` 等研究结果是历史研究报告格式，不能在没有明确
`ResearchRun`、dataset identity、validation trace 与 producer provenance 的
情况下猜测迁移为 canonical `ResearchResult`。

## 3. 已实际运行验证的边界

```text
83 passed
```

覆盖 C06/C07/C07-R/C08、foundation、qualification、certification、decision
store 与 live-convergence wiring 回归矩阵。

demo testnet builder（`with_execution=False`）实际构造结果：

```text
mode = testnet
environment = demo
production_canonical_gate = ProductionCanonicalTradeIntentGate
strategy_decision_adapter = StrategyDecisionToTradeIntentAdapter
pipeline = None
```

空 canonical assembly 对不存在的 decision id 实际返回：

```text
CanonicalTradeIntentError: STRATEGY_DECISION_NOT_FOUND
```

这证明 production canonical seam 是 fail-closed 的；不证明存在可执行的生产
StrategyDecision。

small-live 只读 preflight：

```text
passed = False
唯一失败项 = live_confirmation (confirm_live=False)
其余 profile/backend/safety/risk/capital/isolation/credential checks = PASS
```

没有执行余额探测、订单提交或 Binance Mainnet round-trip。

## 4. Contract/static verification 与未到达部分

已验证（contract/runtime wiring）：

```text
StrategyDecision → canonical TradeIntent → C07 gate → C08 ingress
C08 → Policy → Risk → HITL → PolicyVerdict → OrderCommand → OMS
```

尚未由真实 canonical artifact 运行到：

```text
OMS accepted command
→ Binance
→ Execution Truth
→ EconomicSample
→ Evaluation / Evolution
```

因此不能把 contract 测试或 testnet builder 构造结果描述为 Mainnet round-trip。

## 5. 唯一真正阻塞

当前不是代码/wiring 缺口，而是 canonical production identity 尚未存在：

```text
真实且可反向解析的 ResearchResult
→ ResearchEvidence
→ QUALIFIED QualificationResult
→ Candidate + EvidencePackage
→ CERTIFIED canonical CertificationDecision
→ ACTIVE Production Strategy Authority
→ persisted StrategyDecision
```

旧版 H-XSEC artifact 是 `NOT_CERTIFIED` 且 schema-invalid，不能被复用或猜测
映射。空 registry 也不能自动填充。

## 6. Next Human Gate

只保留以下最小的人类决定/授权项：

1. 指定并批准一条有完整 canonical research provenance 的真实研究结果作为
   Candidate formation 输入；不得把旧版 H-XSEC 报告或历史 legacy identity
   猜测迁移为 canonical artifact。
2. 在 Candidate、EvidencePackage 和 canonical CertificationDecision 完整且可
   反向解析后，明确批准该 CertificationDecision。
3. 明确授予对应 `CanonicalStrategyDefinition` 的 ACTIVE Production Strategy
   Authority（含有效期、`granted_by` 与 exact-one 绑定）。
4. 如需真实资金动作，再单独明确 `REAL_TRADING_ELIGIBLE` promotion 与
   Mainnet round-trip 的资金/规模授权。

在第 1–3 项完成前，不存在可合法生成的 production StrategyDecision；在第 4
项明确授权前，保持：

```text
STOP — HUMAN AUTHORIZATION REQUIRED FOR REAL MAINNET ACTION
```
