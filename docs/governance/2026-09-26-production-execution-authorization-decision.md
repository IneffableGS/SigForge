# D7 — Production Execution Authorization — Human Governance Decision

> **Type:** Governance decision (Production Execution Authorization semantics; governance-only)
> **Date (UTC):** 2026-09-26
> **Decision ID:** `HG-D7-PRODUCTION-EXECUTION-AUTHORIZATION-001`
> **decision_type:** D7 · **decision_status:** APPROVED
> **decision_timestamp_utc:** 2026-09-26T14:50:58Z · **effective_at_utc:** 2026-09-26T14:50:58Z
> **approved_by:** HUMAN_GOVERNANCE_DECISION
> **supersedes:** the D7 pending worksheet in `docs/audits/2026-09-26-d7-production-execution-authorization-governance.md` §10
> **Affected plane:** production governance semantics only（**不含任何实现**）
> **Precedence:** unchanged — Accepted ADR > `docs/architecture/constitution.md` > `docs/governance/2026-09-sigforge-development-constitution.md` > roadmap > this document.
> **Filename note:** this artifact uses the repository's existing governance-decision naming
> convention (`docs/governance/YYYY-MM-DD-<slug>-decision.md`), per the instruction to reuse the
> existing artifact format rather than invent a second one.
> **Provenance note:** the content below is the Human-provided D7 decision (28 items) issued in this
> round. `approved_by` records the Human-designated value `HUMAN_GOVERNANCE_DECISION`; no personal
> identity was inferred, and no historical decision_id / approved_at was invented.

---

## 1. Decision — definition

```text
Production Execution Authorization
=
由具备授权资格的人类明确授予的、
针对一个具体 Production StrategyDecision 的、
受限、一次性、可审计、可撤销、带明确 scope 与有效期的真实执行授权。

它不是：
  Certification · Production Strategy Authority · StrategyDecision · TradeIntent ·
  Runtime Readiness · REAL_TRADING_ELIGIBLE

它只回答：
  「这一个已经具备合法 production provenance 的执行决策，
    是否被人类明确允许以指定边界进入真实 execution。」
```

### 职责分离（不得合并）

```text
Certification                  = 候选策略是否满足认证条件
Production Strategy Authority  = 哪一个已认证 strategy version 获得 production strategy identity
StrategyDecision               = strategy 决定做什么
TradeIntent                    = canonical execution intent
Production Execution Authorization
                               = 人类是否允许这一个具体 execution decision 真实执行，以及允许的边界
Runtime Readiness              = 当前系统是否具备安全执行条件
REAL_TRADING_ELIGIBLE          = 上述条件综合后的 derived verdict
```

### 授权模型 = Model A

```text
Production Execution Authorization   1 : 1   StrategyDecision
StrategyDecision                     1 : 1   canonical TradeIntent
canonical TradeIntent                1 : 1   one execution attempt

完整关系：
CertificationDecision
  → ProductionStrategyAuthority
  → StrategyDecision
  → Human ProductionExecutionAuthorization
  → TradeIntent
  → C07
  → C08
  → REAL_TRADING_ELIGIBLE（derived）
  → ExecutionPipeline
  → Binance

REAL_TRADING_ELIGIBLE 仍然是 DERIVED，不是 Authorization 的别名。
```

---

## 2. 28 项正式决策（D7 Worksheet 全部闭合）

```text
1. Authorization type = REQUIRED · 单次执行授权
   语义：one authorization → exactly one StrategyDecision → at most one real execution attempt
   禁止：one authorization → unlimited decisions / unlimited orders /
        strategy-wide permanent execution permission

2. Approval authority = REQUIRED · governance-authorized human operator
   authorization 必须记录：approved_by · approved_at_utc · approval provenance
   禁止：AI 自动批准 · runtime 自动批准 · readiness 自动批准 · system startup 自动批准 ·
        network recovery 自动批准
   （身份模型的具体实现不在本轮范围）

3. Revocation authority = REQUIRED · 同等级或更高等级的 governance-authorized human operator
   撤销必须是：explicit human action + append-only state transition
   禁止：自动续权 · 自动重新授予 · runtime 自动恢复授权

4. Binding target = REQUIRED · StrategyDecision
   并通过 provenance 间接锁定：StrategyDecision → Authority → Certification → Candidate →
   EvidencePackage；Authorization 不直接取代这些 provenance
   exact-match 要求：authorization.strategy_decision_id · authorization.authority_id ·
   authorization.certification_decision_ref · authorization.candidate_id ·
   authorization.strategy_identity · authorization.strategy_version

5. Strategy scope = REQUIRED · exact-match：strategy_identity · strategy_version ·
   strategy_definition_fingerprint
   禁止：只绑定 strategy_id；禁止把 legacy strategy identifier 当作唯一安全边界

6. Symbol scope = REQUIRED · single-symbol exact-match
   即 authorization.symbol = exact TradeIntent symbol（例：SOLUSDT）
   不得解释为 USDT-M 全市场；不得用 allowlist 扩大本次 execution scope
   依据：Production Strategy Authority ≠ execution universe authorization

7. Venue scope = REQUIRED · 仅 BINANCE_FUTURES，且 exact-match
   禁止：BINANCE spot · other venue · other account · testnet

8. Account scope = REQUIRED · 必须绑定 canonical account scope artifact（例：FUT-ACCT-SCOPE-1）
   要求 authorization.account_scope_id = execution account scope binding（exact-match）
   禁止：authorization for account A → execution on account B

9. Capital scope = REQUIRED · 至少定义 maximum_notional · maximum_capital
   若现有 execution contract 已有明确 margin / leverage boundary，可引用现有 contract；
   否则不得自行新增第二套风险计算语义
   关系：authorization upper bound >= actual requested execution；
        actual execution <= authorization.maximum_notional；
        actual capital exposure <= authorization.maximum_capital

10. Risk scope = REQUIRED · 至少锁定 maximum_position · maximum_leverage ·
    maximum_loss / risk budget · protection requirement
    不得重新实现 Frozen Zone risk engine；Authorization 只声明允许的上界/约束
    实际 runtime risk = Authorization scope AND Frozen Zone risk controls（两者必须同时满足）
```

```text
11. Time scope = REQUIRED · valid_from · valid_until 均必须 UTC · explicit · non-null
    禁止：default forever · missing expiry · implicit expiry

12. Execution window = REQUIRED
    定义：authorization.valid_from <= execution_time < authorization.valid_until
    Measurement Window = measurement governance scope；
    Production Execution Authorization Window = one production execution authorization 的有效时间
    不得自动继承 measurement window

13. Attempt semantics = REQUIRED · 采用独立 attempt ledger
    Authorization 本体只表达 attempt_cap，**不直接记录 consumption**
    Attempt ledger 记录：RESERVED · SUBMITTING · SUBMITTED · ABORTED · COMPLETE，
    以及 consumed · authorization_id · strategy_decision_id · trade_intent_id ·
    execution attempt identity · timestamps
    保持与既有 measurement attempt ledger 相同的职责分离

14. Attempt cap = REQUIRED · production execution authorization 默认 attempt_cap = 1
    语义：one human authorization → one real execution attempt
    禁止通过 删除 ledger / 修改 consumed / 重置 counter / 重新提交同 authorization
    恢复 execution opportunity
    若未来需要 attempt_cap > 1，必须产生新的 governance decision

15. Expiry = REQUIRED · 采用派生状态
    Authorization 存储 valid_from / valid_until；状态由 verifier 派生：
    NOT_YET_EFFECTIVE · VALID · EXPIRED
    不得把 EXPIRED 作为人工重新写入的状态；不得自动续期

16. Revocation = REQUIRED · 允许 REVOKED，采用 append-only state transition
    即 原 authorization record → REVOKED superseding record；禁止原地修改历史授权
    Revoked authorization：不可重新激活 · 不可恢复 · 不可用于 execution
    如需重新执行：创建新的 StrategyDecision + 新的 Authorization

17. Suspension = NOT REQUIRED · 本版本不引入 SUSPENDED
    依据：当前授权平面不存在 SUSPENDED 先例；不得为“以后可能有用”提前加入第三种生命周期语义
    未来确需暂停能力时 = separate governance decision

18. Automatic renewal = NOT REQUIRED · 明确 NO AUTO RENEWAL
    授权过期后必须重新获得 Human Authorization

19. Automatic recovery = NOT REQUIRED · 与 D8 严格一致
    Authorization VALID AND Readiness VALID AND 其他所有 eligibility conditions VALID
    才能使 REAL_TRADING_ELIGIBLE = TRUE
    FALSE → TRUE 不得由 network recovery / BBO recovery / exchange recovery /
    runtime restart / credential recovery / readiness recovery 自动触发；
    必须经过 new / still-valid Human Authorization

20. Authorization → D8 = REQUIRED
    D8 核心语义固定为：
      REAL_TRADING_ELIGIBLE =
        AuthorizationValid AND RuntimeReadinessValid AND StrategyProvenanceValid AND
        TradeIntentValid AND AllCrossStateInvariantsValid AND RiskValid AND HITLValid AND VenueValid
    Authorization 只是其中一个合取项
    禁止：AuthorizationValid → automatically TRUE；REAL_TRADING_ELIGIBLE → write authorization
    方向必须是 Human Authorization → Authorization verifier → D8 derived verdict

21. Authorization → TradeIntent = REQUIRED
    TradeIntent 创建前必须存在有效 Production Execution Authorization；
    TradeIntent.authorization_id 必须进入 canonical contract，且为 exact authorization binding
    Authorization 必须：VALID · not expired · not revoked · exact strategy decision match ·
    exact symbol match · exact venue match · exact account match ·
    actual notional within limit · risk within limit
    若 Authorization 在 TradeIntent 创建后失效 ⇒ TradeIntent = INVALID_FOR_EXECUTION
    禁止：等待自动恢复 · 自动重新授权 · 自动继续执行

22. Authorization → C08 = REQUIRED
    C08 execution admission 前必须再次校验 Authorization
    依据：Authorization 可在 TradeIntent 创建之后 expire / revoke / supersede
    因此 Intent creation check ≠ Execution-time check；必须双重校验 T1（intent creation）
    与 T2（C08 execution admission）；任何一次失败 = FAIL CLOSED / NO ORDER

23. Measurement Authorization relation = REQUIRED · 完全隔离
    Measurement Authorization ≠ Production Execution Authorization
    禁止：measurement authorization → production authorization；
         measurement authorization → production authority；
         measurement authorization → REAL_TRADING_ELIGIBLE
    同一人类可在一次 governance process 中同时作出两个决定，但必须产生两个独立
    authorization artifacts，不能共享 authorization_id，也不能通过类型转换复用

24. Independent Human Gate = REQUIRED
    Production Execution Authorization 必须是独立 Human Gate；
    Certification approval ≠ Production Strategy Authority grant ≠ Production Execution Authorization
    即使三者由同一位有权人员批准，仍必须产生三个独立治理事件 / artifact

25. Canonical artifact = REQUIRED · 正式名称 ProductionExecutionAuthorization
    canonical identity：authorization_id · authorization_fingerprint
    identity 不得使用 timestamp-only / filename-only / sequence-only
    fingerprint 必须覆盖至少：authorization_id · strategy_decision_id · authority_id ·
    certification_decision_ref · candidate_id · strategy_identity · strategy_version ·
    strategy_definition_fingerprint · symbol · venue · account_scope · maximum_notional ·
    maximum_capital · risk_scope · valid_from · valid_until · attempt_cap ·
    approved_by · approved_at_utc
    历史 artifact immutable；supersede / revoke 通过新的 artifact 表达

26. Canonical store = REQUIRED · 建议 data/canonical/production_execution_authorization/
    采用 append-only + content-addressed / fingerprinted
    禁止：覆盖旧 authorization · 删除旧 authorization · 修改历史 authorization
    职责分离：authorization store = “允许什么”；attempt ledger = “已经消耗什么”

27. Producer = REQUIRED
    只有 governance-authorized human operator 通过 canonical operator entry 产生 Authorization
    producer 必须：validate StrategyDecision · validate Production Strategy Authority ·
    validate Certification · validate Candidate · validate requested scope ·
    validate account scope · validate risk scope · validate time scope ·
    generate fingerprint · persist append-only artifact
    写入 Authorization artifact 本身即 Human Authorization Event
    禁止由 AI agent / runtime readiness / C08 / TradeIntent / scheduler / network recovery 自动 producer

28. Verifier = REQUIRED · 必须 FAIL CLOSED
    至少检查：authorization exists · fingerprint valid · status valid · not revoked · not expired ·
    effective_from reached · strategy exact-match · strategy definition exact-match ·
    authority exact-match · certification exact-match · candidate exact-match ·
    decision exact-match · symbol exact-match · venue exact-match · account exact-match ·
    notional <= maximum_notional · capital <= maximum_capital ·
    risk <= authorization risk scope · execution inside window · attempt available ·
    TradeIntent binding exact-match
    同时禁止：fallback authorization · legacy authorization · heuristic matching ·
    default authorization · implicit authorization · measurement authorization substitution
```

---

## 3. Scope semantics（汇总）

```text
scope 维度（全部 REQUIRED，未列出的维度本版本不引入）：
  strategy_identity · strategy_version · strategy_definition_fingerprint   exact-match
  strategy_decision_id                                                     exact-match
  symbol                                                                   single-symbol exact-match
  venue                                                                    BINANCE_FUTURES exact-match
  account_scope_id                                                         exact-match（canonical account scope artifact）
  maximum_notional / maximum_capital                                       上界（actual <= authorization）
  maximum_position / maximum_leverage / maximum_loss / protection          上界与约束（不重实现 risk engine）
  valid_from / valid_until                                                 UTC · explicit · non-null
  attempt_cap                                                              默认 1（>1 需新的 governance decision）

原则：
  · 授权上界与执行事实的关系是单向的：actual execution <= authorization scope
  · 任一维度缺失或无法 exact-match ⇒ verifier FAIL CLOSED
  · production execution authorization 不扩展 execution universe：
    单 symbol 授权 ≠ 允许交易该 venue 的其他 symbol
```

---

## 4. Expiry semantics

```text
存储：valid_from · valid_until（UTC · explicit · non-null）
派生状态（由 verifier 计算，不落库为可写状态）：
  NOT_YET_EFFECTIVE    now <  valid_from
  VALID                valid_from <= now < valid_until
  EXPIRED              now >= valid_until
禁止：
  default forever · missing expiry · implicit expiry ·
  auto renewal · 把 EXPIRED 写成人工状态
```

---

## 5. Revocation semantics

```text
允许状态：REVOKED（由同等级或更高等级 governance-authorized human operator 显式执行）
表达方式：append-only state transition
  原 authorization record
        ↓
  REVOKED superseding record（新 artifact，不改旧 artifact）
禁止：原地修改历史授权 · 删除授权 · 修改 fingerprint
Revoked authorization：不可重新激活 · 不可恢复 · 不可用于 execution
重新执行路径：新的 StrategyDecision + 新的 Authorization（新的 authorization_id）
本版本不引入 SUSPENDED（见 §2 第 17 项）
```

---

## 6. Attempt semantics

```text
职责分离（与既有 measurement attempt ledger 一致）：
  authorization store = “允许什么”（只承载 attempt_cap 这一预算上限）
  attempt ledger      = “已经消耗什么”（consumption 与状态）

attempt ledger 状态：RESERVED · SUBMITTING · SUBMITTED · ABORTED · COMPLETE
attempt ledger 记录：consumed · authorization_id · strategy_decision_id ·
  trade_intent_id · execution attempt identity · timestamps
默认 attempt_cap = 1：one human authorization → one real execution attempt
禁止恢复已消耗的 execution opportunity（删除 ledger / 改 consumed / 重置 counter /
  复用同一 authorization 再次提交）
attempt_cap > 1 属未来独立 governance decision
```

---

## 7. D8 interface（本轮不实现 D8）

```text
未来 D8 必须满足（合取，缺一即 FALSE）：
  AuthorizationValid
  AND RuntimeReadinessValid
  AND CanonicalProductionProvenanceValid
  AND TradeIntentValid
  AND RiskValid
  AND HITLValid
  AND CrossStateInvariantValid
  AND VenueValid

其中 AuthorizationValid 只能来自 canonical ProductionExecutionAuthorization verifier。
禁止：
  · first_order_authorization 直接充当 ProductionExecutionAuthorization
  · ProductionExecutionAuthority 充当 Authorization store
必须保持：Authorization ≠ Admission ≠ Readiness ≠ Eligibility

方向性约束：
  Human Authorization → Authorization verifier → D8 derived verdict
  （而非 D8 → Authorization）
REAL_TRADING_ELIGIBLE 仍为 derived；本 decision 不使其为 TRUE。
```

---

## 8. TradeIntent interface

```text
未来实现要求（本轮不实现）：
  · TradeIntent 创建前必须存在有效 Production Execution Authorization
  · TradeIntent.authorization_id 必须进入 canonical contract
  · TradeIntent → exact authorization binding（绑定校验为 exact-match，不允许启发式匹配）
  · 校验项：VALID · not expired · not revoked · exact strategy decision match ·
    exact symbol match · exact venue match · exact account match ·
    actual notional within limit · risk within limit
  · Authorization 在 TradeIntent 创建后失效 ⇒ TradeIntent = INVALID_FOR_EXECUTION
  · 禁止：等待自动恢复 · 自动重新授权 · 自动继续执行
本轮：contracts/intent.py 未修改（TradeIntent 当前不含 authorization_id）
```

---

## 9. C08 interface

```text
未来实现要求（本轮不实现）：
  C07 = canonical TradeIntent / provenance validation + Authorization binding validation
  C08 = canonical execution admission + fresh Authorization verification +
        fresh runtime eligibility verification + HITL
  双重校验：T1（TradeIntent creation）与 T2（C08 execution admission）
  任一次失败 = FAIL CLOSED / NO ORDER
本轮：C07 与 C08 均未修改（Frozen Zone 与 execution semantics 保持 ZERO-DIFF）
```

---

## 10. Measurement Authorization separation

```text
Measurement Authorization ≠ Production Execution Authorization（完全隔离）
禁止路径：
  measurement authorization → production authorization
  measurement authorization → production authority
  measurement authorization → REAL_TRADING_ELIGIBLE
同一人类可在一次 governance process 中同时作出两个决定，但：
  · 必须产生两个独立 authorization artifacts
  · 不能共享 authorization_id
  · 不能通过类型转换复用
FACT 依据（仓库事实）：measurement 与 production 授权平面在代码层结构隔离，
  且 futures measurement 明示 real_trading_eligible = NOT_TOUCHED_BY_FUTURES_MEASUREMENT
历史：HG-1-SOLUSDT-1 属 measurement 平面，其 attempt_cap = 1 已耗尽，不可转换、不可重放
```

---

## 11. Prohibited shortcuts（本 decision 明令禁止）

```text
· AI / runtime / readiness / system startup / network recovery 自动批准或自动授予 Authorization
· 自动续期（auto renewal）与自动恢复（automatic recovery）
· Authorization 本体记录 attempt consumption（consumption 必须留在 attempt ledger）
· 删除 ledger / 修改 consumed / 重置 counter / 复用同一 authorization 恢复执行机会
· 原地修改或删除历史 authorization artifact
· fallback / legacy / heuristic / default / implicit authorization
· measurement authorization substitution（以 measurement 授权替代 production 授权）
· 以 first_order_authorization 充当 ProductionExecutionAuthorization
· 以 ProductionExecutionAuthority 充当 Authorization store
· one authorization → unlimited decisions / unlimited orders / strategy-wide permanent permission
· 把 EXPIRED 写成人工状态；把 REAL_TRADING_ELIGIBLE 当作可直写的 boolean
· 任何形式的 set_real_trading_eligible(True) / env / CLI / fixture / config / local JSON /
  debug flag / --force-live / --enable-real-trading / --skip-readiness / --ignore-authorization 绕过
```

---

## 12. Implementation boundary（本轮明确不实现）

```text
STATUS（本轮结束时的事实）：
  ProductionExecutionAuthorization implementation  = NOT IMPLEMENTED
  ProductionExecutionAuthorization runtime artifact = NOT CREATED
  StrategyDecision = NOT CREATED · TradeIntent = NOT CREATED
  Production Strategy Authority = EMPTY · REAL_TRADING_ELIGIBLE = FALSE
  C07 = unchanged · C08 = unchanged · Frozen Zone = ZERO-DIFF
  No Binance order · No real-money action · No commit · No push

本 decision 只闭合治理语义。以下全部是 FUTURE IMPLEMENTATION CONTRACT，本轮不得实现：
  Contract · Producer · Store · Verifier · Expiry · Revocation · Scope resolver ·
  D8 consumer · Audit evidence · Operator entry · Tests（详见 E-7 拆分表）
本轮未创建：
  src/**/production_execution_authorization.py
  data/canonical/production_execution_authorization/*
  config/production/execution_authorization*
本轮未创建任何真实 Authorization，未创建 StrategyDecision / TradeIntent /
  Production Strategy Authority，未修改 REAL_TRADING_ELIGIBLE，未修改 C07 / C08。
```

---

## 13. Invariants recorded as UNCHANGED

```text
Frozen Zone（layer5_execution · core/secrets · core/config/binance_env.py ·
  application/live_preflight.py · config/small_live · config/soak_demo）   ZERO-DIFF
C07 canonical gate semantics                                            unchanged
C08 canonical ingress semantics                                          unchanged
TradeIntent contract                                                     unchanged
CertificationDecision contract                                            unchanged
ProductionStrategyRegistry record / freshness rule                        unchanged
D4 Authority scope semantics                                             unchanged（本 decision 不修改 D4）
D8 semantic direction                                                    unchanged（仅固定接口，不实现）
REAL_TRADING_ELIGIBLE                                                    remains FALSE
measurement authorization semantics / measurement plane artifacts         unchanged
historical artifacts（r1/r2/r3 · Gate-1 · Attempt #1 · R8 samples ·
  EconomicSample · Certification / Authority / StrategyDefinition history） immutable
thresholds（22 bps / n>=50 / claim-plane 200 / 3 / 35d / 1d）              unchanged
```

---

## 14. Explicitly NOT approved by this decision

```text
· ProductionExecutionAuthorization 的任何实现或运行时 artifact
· 任何真实 Mainnet 执行、任何 Binance order、任何资金动作
· REAL_TRADING_ELIGIBLE = TRUE
· D8 的实现（仅固定接口边界）
· D9 / D10（EconomicSample strategy attribution / production EconomicSample producer）
· Candidate / CertificationDecision / Production Strategy Authority 的创建
· StrategyDecision / TradeIntent 的创建
· D16 最终 live eligibility 谓词的裁定
approved_by = HUMAN_GOVERNANCE_DECISION 仅批准**治理语义**，
不构成任何真实交易授权、执行授权或资金授权。
```

---

## 15. Rollback

```text
撤回本 decision = 删除本文件与其 Change Ledger row（若未来补录），
并把 docs/audits/2026-09-26-d7-production-execution-authorization-governance.md
的 §10 恢复为 PENDING worksheet、§14 恢复为 STOP 状态。
本 decision 未创建任何 runtime artifact / authorization / readiness 变更，
因此撤回不涉及任何代码、数据或历史 artifact 的改动；
Frozen Zone、C07/C08、REAL_TRADING_ELIGIBLE、measurement 平面均不受影响。
```
