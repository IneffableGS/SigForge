# SIGFORGE — Project Master Context / Handoff / Navigation

> **用途**：项目级导航、状态快照与新会话交接。  
> **本文件不是** README、实现规格或治理授权；它不批准 Human Decision、Contract、Threshold、Identity、Certification 或 Execution。  
> **重建基线**：`master` @ `1c2b07bc8df15120452469f19beca3a50f01e157`（短 SHA `1c2b07b`），2026-09-30。  
> **状态**：只针对上述 HEAD 核验；新会话必须重新检查 HEAD、branch、working tree 和相关 canonical sources。

## MASTER CONTEXT INTEGRITY

| Field | Verified value |
|---|---|
| Last verified HEAD | `1c2b07bc8df15120452469f19beca3a50f01e157` |
| Last verified branch | `master` |
| Last verified date | `2026-09-30` |
| Verification status | `HUMAN-DECISION-REQUIRED` |

The recorded snapshot and navigation claims are scoped to that committed HEAD. The current project frontier still depends on Human-owned decisions about Directional Claim semantics, H03 identity/LOCK and any continuation of the expired R8 campaign. This status does **not** mean the Master Context itself is known to be factually wrong; it means Codex must not cross those decision boundaries.

### Source-of-truth hierarchy

```text
Human Governance / Adopted Decisions
        ↓
Constitution / ADR / Canonical Contracts
        ↓
Committed Repository HEAD
        ↓
MASTER CONTEXT
        ↓
Current Task / Vertical Slice Instruction
```

Master Context is SigForge’s highest-level work navigation, handover, reconciliation and drift-control reference. It is **not** a semantic authority above governance, ADRs, contracts or committed HEAD. If it conflicts with any higher layer, set the status to `CONFLICTED`; use `STALE` only for verified navigation-only drift that does not affect semantics or authority. Stop relying on a conflicting statement, and do not edit higher-authority sources to make them match this document.

`Verification status` must be exactly one of:

| Status | Meaning | Required response |
|---|---|---|
| `ALIGNED` | Master Context agrees with current HEAD, relevant Governance, Contracts and Worktree on facts that affect the current work direction. | Continue only within the authorized frontier. |
| `STALE` | Only ordinary navigation facts are out of date (for example HEAD hash, test count, completed document or file location); no governance, architecture or authorization boundary is affected. | Verify the new fact, update this document, then continue. |
| `CONFLICTED` | A material contradiction exists with Governance, an ADR, a canonical Contract or HEAD architecture. | Stop; report the exact conflicting sources. Do not choose a winner locally. |
| `HUMAN-DECISION-REQUIRED` | Progress depends on a Human-owned semantic or authority choice, including a new governance meaning, Human Gate, identity, threshold, Claim, Qualification, Certification, Research Unit or Production Authority semantics. | Stop at the boundary and request the Human decision. |

## CURRENT PROJECT FRONTIER

| Frontier field | Current verified reading |
|---|---|
| Current Phase | Research Admission contract closed; the **Directional Return Claim is IMPLEMENTED and real-data verified**. A1 = B materialized (`HG-A1-DIRECTIONAL-CLAIM-2026-09-30`, `CHG-2026-09-070`); the A2 Contract is **APPROVED** (`P4-A`/`P5-A`/`Q7-B`/`M1-A`). After the capability gap was resolved by explicit Human authorisation, the additive claim-plane extension was implemented and a REAL Binance-historical run produced real `ClaimVerdict`s (LONG `NOT_CLAIMED`, SHORT `FALSIFIED`) consumed by the existing Qualification producer (`NOT_QUALIFIED`; `oos` PASS, `robustness`/`replication`/`multiplicity` NOT_RUN). **`R1`/`R2` remain `DEFERRED`**, so `QUALIFIED` is unreachable by design. The separate R8 measurement-only campaign ended `NOT_QUALIFIED`; its bounded authorization expired. |
| Current Proven Boundary | HEAD contains the scoped Research Admission/Run binding and IC Claim / Qualification contracts. The committed R8 report proves a real measurement-plane result only. See §§8, 12–14. |
| Current Unproven Boundary | A canonical Research Evidence producer/store slice in this master baseline; valid H03 Research Unit Admission/LOCK; **positive** claim/qualification promotion (the real directional claims are `NOT_CLAIMED`/`FALSIFIED`, so the R2/R1 deferred criteria still gate `QUALIFIED`); promotion through Candidate/Certification/Authority; real production order/fill; canonical Evaluation/Evolution feedback to a future ResearchIntent. |
| Current Authorized Frontier | Implementation of the approved A2 Contract (Directional Claim producer/adapter + focused tests + one real historical run) **restricted to `src/sigforge/application/` plus tests and `docs/system-reconstruction/13-a2-directional-claim/`**; re-definition of the two deferred criteria (`R1`, `R2`); H03 canonical identity; bounded read-only audit. No execution-spine, Certification, D7, OMS or production action is authorised, and the path boundary may not be widened without a new Human decision. |
| Current Primary Blocker | No blocker for the directional claim path itself (see Update 6). Open items: `R1` robustness and `R2` replication remain `DEFERRED`, which keeps those criteria at `NOT_RUN` and `QUALIFIED` unreachable by design; H03 canonical contract/identity/LOCK lineage remains unresolved; R8 continuation remains blocked by its expired authorization and required D14/P5/D16 disposition. Two pre-existing, unrelated test failures remain in the production/execution plane (recorded in the A2 implementation report, verified identical at HEAD). |
| Next Authorized Action | `HUMAN DECISION` — see the explicit record in **NEXT AUTHORIZED ACTION**. |
| Forbidden Next Actions | Do not implement Directional Claim/EVQ semantics or H03 promotion; do not resume R8 or place another measurement order under its expired approval; do not infer production authority; do not change Frozen Zone paths. |

This frontier is a verified snapshot, not a standing grant. A new session must reconcile it against the current HEAD and applicable adopted decisions before acting.

## 1. Document Purpose and Authority

这份文档让不熟悉 SigForge 的接手者能快速找到项目目的、系统边界、已证明事实、未决事项和下一步授权入口。它是项目级工作导航、交接、校准与 drift-control 的最高层级依据，但不是 README、开发日志、Architecture ADR、Governance Decision、Contract 或 Human Decision 的 source of truth，也不是治理或架构的更高语义权威。

冲突时按本节层级处理：Human Governance / Adopted Decisions → Constitution / ADR / Canonical Contracts → committed Repository HEAD → Master Context → Current Task / Vertical Slice Instruction。完整标题、代码注释、工作树文件、旧报告或本文件本身，都不能替代 Human Decision。若本文件与上层来源存在实质冲突，状态必须是 `CONFLICTED` 并停止相关决策；仅普通导航信息过期而不影响语义或授权时才标为 `STALE`。不得为了匹配 Master Context 而更改上层事实。

## 2. Evidence Labels and Baseline

所有重要结论按以下等级理解：

| 标签 | 含义与使用规则 |
|---|---|
| `FACT / HEAD` | 当前记录的 committed HEAD 中有代码、合约、测试或 adopted governance 直接支持。它只证明对应范围。 |
| `FACT / VERIFIED` | 有一次明确的测试、实跑、审计或报告证据；必须同时给出来源，并说明它是否属于本基线。 |
| `ADOPTED / GOVERNANCE` | 已正式批准且可在 HEAD 中定位的 Human/Governance Decision；必须给出决议来源和适用范围。既有表格中的 `ADOPTED GOVERNANCE` 与此同义。 |
| `WORKTREE-ONLY / DRAFT` | 本地 dirty/untracked 内容或未合并分支内容；不是本基线的 adopted governance。 |
| `IGNORED-LOCAL` | `data/`、run roots、实验输出等本地或被 Git 忽略的产物（既有 `IGNORED / RUNTIME ARTIFACT` 属于此类）。只有明确验证报告可支持一次运行事实；artifact 本身不是 adopted fact 或治理事实。 |
| `INFERENCE / PROPOSAL` | 从已列事实推导或提出的建议；不得写成 adopted decision。 |
| `UNKNOWN` | 当前指定证据范围无法证明。 |
| `CONFLICTED` | HEAD、adopted governance 或来源之间存在不一致，必须保持 HOLD。 |
| `HUMAN-DECISION-REQUIRED` | 下一步依赖 Human-owned 语义、门槛、identity 或 authority 选择；Codex 不得自行补默认值。 |
| `MASTER-CONTEXT-STALE` | Master Context 的普通导航事实与最新已验证事实不一致，但尚未发现上层语义冲突。 |
| `GOVERNANCE-CONFLICT` / `CONTRACT-CONFLICT` | Reconciliation 中发现 Master Context、HEAD 与相应 adopted Governance / canonical Contract 存在实质冲突；按 `CONFLICTED` 处理并 STOP。 |

### 2.1 Original snapshot at initial Master Context creation

| 项目 | 快照 |
|---|---|
| Branch / HEAD | `master` / `1c2b07bc8df15120452469f19beca3a50f01e157` |
| Working tree | 已有 dirty WIP：12 个 tracked 文件修改，且有大量 untracked 文件/目录 |
| Tracked diff | 开始时约 407 insertions / 24 deletions；这是既有 WIP，不属于本文件 |
| User WIP | 全部按用户所有处理；不得 reset、clean、checkout 覆盖、删除、stash 或擅自归因 |
| Ignored data | `data/` 被 `.gitignore` 忽略；不作为 HEAD truth，也未在本任务中清点/修改 |
| Frozen Zone | 按 `config/governance.yaml` 核对为零 diff，见 §10 |
| 新文档路径 | 在最初创建 Master Context 的任务开始时不存在；当时只新增了本 Master Context |

旧 `docs/system-knowledge/` 页头标注的 `VERIFIED_AT_HEAD = 6068a87` 早于本快照。它们用于导航；涉及本文件结论时，以 `1c2b07b` 的代码、治理、测试和 Git history 复核结果为准。

### 2.2 Protocol-upgrade task-start snapshot

This is the separate baseline for the current Master Context Protocol upgrade; it must not be confused with §2.1:

| Item | Verified at task start |
|---|---|
| Branch / HEAD | `master` / `1c2b07bc8df15120452469f19beca3a50f01e157` |
| Working tree | Existing user-owned WIP: 12 modified tracked files and numerous untracked paths; no staged changes |
| Tracked diff | 407 insertions / 24 deletions in the 12 pre-existing tracked modifications |
| Master Context path | Already existed as an untracked file; this task is authorized to edit only that file |
| Frozen Zone | No staged, tracked or untracked differences were reported under the configured paths |
| Scope boundary | This upgrade may edit only the Master Context; it must not modify source, tests, Governance, Contracts, ADRs or CHANGE-LEDGER. Existing unrelated source/test/governance/contract WIP is excluded and must not be reattributed. |

The current task may change this Master Context file only. Compare the final status with this snapshot; any other path change is outside scope and must be investigated rather than accepted.

## TASK START PROTOCOL

Before any new Codex/Claude Code instruction, model/session, Vertical Slice or Sprint begins project work, it must follow this order:

```text
READ MASTER CONTEXT
        ↓
VERIFY HEAD
        ↓
VERIFY WORKTREE
        ↓
VERIFY TASK-RELEVANT GOVERNANCE / CONTRACT
        ↓
RECONCILE
        ↓
CLASSIFY
        ↓
ONLY THEN IMPLEMENT / AUDIT / STOP
```

1. Read this entire Master Context first. Do not start from an old chat summary, a task prompt, or a remembered status.
2. Verify `HEAD`, branch, tracked/staged changes, untracked files and relevant ignored-local artifacts. Treat existing WIP as user-owned; never clean, overwrite, stage, commit or reattribute it without explicit task authority.
3. Follow the repository `AGENTS.md` requirements, including reading `docs/system-knowledge/README.md` and the affected layer knowledge page; use those pages for navigation, then verify task-relevant facts against current HEAD.
4. Read the current adopted decision, canonical contract and relevant Vertical Slice report. Distinguish committed sources from worktree-only, ignored-local and separate-branch material.
5. Complete the Reconciliation Protocol below and record the current Integrity status before choosing `IMPLEMENT`, `AUDIT ONLY` or `STOP`.

This is a project operating protocol, not a claim that the repository technically blocks sessions that fail to follow it. Do not weaken higher-priority safety or governance instructions to satisfy the ordering.

## TASK RECONCILIATION PROTOCOL

At task start, verify all applicable items:

1. Project Purpose.
2. Canonical Mainline.
3. Current Phase.
4. Current Frontier.
5. Primary Blocker.
6. Pending Human Decisions.
7. Frozen Zone.
8. Current tracked, staged, untracked and relevant ignored-local WIP.
9. Completed Vertical Slices and the exact evidence scope of each.
10. Known incomplete work.
11. Task-relevant adopted Governance.
12. Task-relevant canonical Contracts.

Classify each material difference or premise as one of:

```text
FACT / HEAD
MASTER-CONTEXT-STALE
WORKTREE-ONLY
IGNORED-LOCAL
GOVERNANCE-CONFLICT
CONTRACT-CONFLICT
HUMAN-DECISION-REQUIRED
```

Do not guess, silently correct a higher-level source, let WIP override HEAD, let ignored artifacts override adopted facts, or infer Human approval from a decision ID appearing in code. If a conflict or missing Human decision affects the requested work, report the evidence and stop at that boundary.

## IMPLEMENT / AUDIT / STOP DECISION

| Reconciliation result | Required disposition |
|---|---|
| `ALIGNED` + explicit implementation authorization and frozen contract | `IMPLEMENT` only the smallest authorized scope; then test and verify. |
| `ALIGNED` + read-only authorized frontier | `AUDIT ONLY`; do not expand into implementation. |
| `STALE` navigation fact only, with no semantic boundary affected | Verify and update Master Context; then continue under the still-valid task authority. |
| `GOVERNANCE-CONFLICT` or `CONTRACT-CONFLICT` | `STOP`; report both sources and do not locally select one. |
| `HUMAN-DECISION-REQUIRED` | `STOP`; request the applicable Human decision. |

## MASTER CONTEXT UPDATE POLICY

After verifying against current sources, Codex may update this document's navigation facts:

```text
HEAD / branch
verified WIP status
Frozen Zone status
completed tests and Vertical Slices
known implementation gaps
verified file / symbol locations
current blocker
artifact locations
```

Codex must not use a Master Context edit to decide or change:

```text
Human Decision or Governance semantics
Claim / Qualification / Certification semantics
Human Gate or threshold
identity namespace or Research Unit semantics
Replay authority or Production authority
REAL_TRADING_ELIGIBLE
```

If a verified navigation-only fact changed, update its evidence label, source and verification date together. If an update would resolve a semantic conflict, require a new authority or imply approval, stop and use the Human-owned change protocol instead.

## HUMAN-OWNED CHANGE PROTOCOL

If work discovers a better architecture, Claim/Qualification rule, identity, Research Unit or governance boundary, record it only as a proposal and follow:

```text
DISCOVERY
   ↓
PROPOSAL
   ↓
HUMAN DECISION
   ↓
GOVERNANCE / ADR / CONTRACT UPDATE
   ↓
MASTER CONTEXT UPDATE
```

Master Context records decisions after their authority exists; it does not create, amend or ratify those decisions.

## 3. Project Mission and Original Intent

### 3.1 为什么存在

- **FACT / HEAD** — SigForge 的产品身份是 AI-native Crypto Quant / Alpha OS，而不是某个外部交易框架的 Plus 版；外部执行器是可替换适配器。来源：`docs/adr/0001-product-identity.md`（Accepted）、`docs/architecture/constitution.md`。
- **FACT / HEAD** — AI、Research 和 Agent 不得拥有直接下单权。AI 可生成研究材料、信号输入和经校验的 `TradeIntent`；不能调用 Broker/Exchange、发布 OrderCommand、改写 OMS truth 或绕过 Policy。来源：`docs/adr/0002-ai-no-execution.md`（Accepted）、`docs/adr/0003-trade-intent-boundary.md`（Accepted）。
- **INFERENCE** — SigForge 的核心不是“更快发单”，而是建立一个 AI-native、research-first、evidence-first、governance-first 的 Crypto Alpha OS，使 Research、Evidence、Claim、Qualification、Candidate、Certification、Production Authority、StrategyDecision、TradeIntent、ExecutionTruth、EconomicSample、Evaluation/Evolution 之间形成可验证、可追溯、不可互相冒充的主线。该表达是从上述 ADR 与当前 Research / Production 合约边界得出的项目级推论，不是新增 Human Decision；当前 HEAD 尚未证明完整闭环。

### 3.2 为什么需要分层

| 能力 | 存在理由 | 不代表什么 |
|---|---|---|
| Research | 提出可证伪问题，在固定数据、身份、程序和窗口下测量。 | 不是收益保证或下单授权。 |
| Evidence | 把实际测量、数据/run/procedure 来源和身份绑定起来，支持审计与复现。 | 不是 Claim、Certification 或 execution fact。 |
| Claim | 规定“某种研究主张”采用哪种统计对象、样本、周期和裁决规则。当前 adopted Claim Plane 是 IC-oriented。 | 不是任意 research measurement 的通用包装。 |
| Qualification | 判断一个 Research Unit 的证据是否满足其被冻结的评估约定；在 alpha claim 路径必须引用权威 Claim 结果。 | 不是 Claim 的别名，也不是 Certification。 |
| Candidate | 把已够格的研究对象与策略定义装配为可供后续审查的候选。 | 不是生产许可。 |
| Certification | 对规定的候选证据包进行独立机械/阈值裁决。 | 不是 Authority 或真实表现保证。 |
| Production Strategy Authority | 由人类授予有身份和有效期的生产权限。 | 不是策略信号或订单。 |
| `StrategyDecision` / `TradeIntent` | 分别表达受授权策略的一次决定与可提交的执行合同。 | 前者不是 Intent；Intent 也不是 Order。 |
| ExecutionTruth / EconomicSample | 只从真实执行/成交链记录实际结果与可用的 realized economics。 | 不能由 Research cost、回测收益或 synthetic fill 代替。 |
| Evaluation / Evolution | 目标是在真实结果之后评估并提出受控演进。 | 当前尚未形成完整 canonical Research→Evaluation→Evolution→Research 闭环。 |

### 3.3 End-state vision

**FACT / HEAD** 的硬边界是 AI 不直达下单、TradeIntent 不是 Order、Policy/OMS/Execution 负责执行边界。  
**INFERENCE / target picture** 是让 Research → Evidence → typed Claim/Qualification → Candidate → Certification → Human-granted Authority → StrategyDecision → TradeIntent → guarded execution → ExecutionTruth/EconomicSample → Evaluation/Evolution 可以被逐段验证。完整闭环目前没有被本 HEAD 证明；不能把目标图误读成“已经端到端实现”。

## 4. Canonical System Spine

本图把存在的边与尚未成立的边分开。方括号内的状态仅对应当前 HEAD：

```text
Market Data
  → DatasetIdentity → ReplayManifest
  → ResearchRequirement / ResearchDataAdmission
  → ResearchRun
  → Measurement
      ├─ AlphaEvidence + EvidenceIdentityV1       [measurement path in HEAD; dedicated canonical store slice is partial]
      └─ ResearchResult → ResearchEvidence         [separate M2 projection/handoff; explicit result anchor required]
  → ClaimVerdict [adopted IC Claim route]
  → QualificationResult
  → Candidate → EvidencePackage
  → CanonicalEconomicBinding verification          [Certification entry precondition]
  → CertificationDecision
  → ProductionStrategyAuthority (explicit human grant)
  → StrategyDefinition → StrategyDecision
  → D7 authorization → TradeIntent
  → Policy / Risk / HITL → C06 → C07 → C08
  → OMS → Binance/Venue → actual fills / ExecutionTruth
  → EconomicSample
  → Evaluation / Evolution
  → future ResearchIntent                           [canonical feedback edge missing]
```

**Important non-edge:** `AlphaEvidence(RESEARCH_OOS_EDGE)` does not become the current IC Claim input by renaming `window_returns` to `ic_series`. HEAD does not prove a canonical bridge from the run-root AlphaEvidence path to the ledger-backed `ValidationEvidence` consumed by `evaluate_claim`.

`ResearchEvidence` is a different artifact: immutable, candidate-free projection of a canonical `ResearchResult`. Its explicit ResearchResult reference and provenance handoff do not themselves create ClaimVerdict, criterion PASS, Candidate or Certification.

## 5. Plane / Stage Responsibilities and Current Status

| Stage | Purpose / owner / main contract | Input → output; binding | Does NOT own | Current HEAD status / next boundary |
|---|---|---|---|---|
| Data | L1 data source, manifest, identity and truth contracts. | Provider bytes/metadata → `DatasetIdentity`; byte/logical identity is checked. | Research validity, claim status, order truth. | Identity/replay code exists; a committed test/source contract is not proof of an arbitrary live dataset. |
| Research Requirement | Registry/config requirement governing allowed provider, shape, replay and data constraints. | `ResearchIntent` resolves explicit `requirement_id`; requirement is not a Research Unit LOCK. | Hypothesis semantic approval or Qualification threshold. | H03 `req-h03-direct-v1` exists at HEAD and is a data-admission requirement. |
| Research Data Admission | L1 eligibility/admission over the declared requirement and dataset. | Requirement + verified dataset facts → `ResearchDataAdmission` verdict/ref. | Human RU Admission/LOCK; a data `ELIGIBLE` verdict does not create either. | Canonical entry/admission/run binding implemented in HEAD by `1c2b07b`; contract tests exist. Not freshly run in this task. |
| Research Unit Admission / LOCK | Governance identity and frozen research-procedure boundary, per RU Admission Contract v1 and artifact schema. | Human-approved Tier 1 boundary → later Tier 2 hypothesis identity at LOCK. | Runtime data eligibility or automatic H03 semantic selection. | Contract adopted; H03-specific valid RU Admission/LOCK is not established by the current HEAD evidence. |
| ResearchRun | Container for a declared research attempt and bound sequence/data/unit/procedure references. | `ResearchRun` content identity plus run/sequence binding → measurement inputs. | Evidence truth or a unit LOCK that does not exist. | Contract, builder/store and admission binding are in HEAD; implementation tests are scoped, not a live run proof. |
| Measurement | Computes a named statistic against a run-owned, verified dataset and fixed procedure. | Verified run/replay → measurement record and returns/statistics. | Claim semantics, realized cost, Certification. | HEAD has `canonical_research_measurement` and Slice C measurement path; its dedicated evidence producer/store is not in this target HEAD. |
| AlphaEvidence / ResearchEvidence | Two non-interchangeable Research evidence contracts. | AlphaEvidence is measured OOS-edge envelope with EvidenceIdentityV1; ResearchEvidence projects an explicit ResearchResult. | Claim status, Candidate identity, execution truth. | Measurement precursor exists; canonical evidence vertical slice is partial at this HEAD. See §13. |
| Claim | Owns the proposition and statistic used for an alpha validity verdict. | Current canonical route: measured `ValidationEvidence` / IC series + panel/factor/universe/cycle provenance → `ClaimVerdict`. | Directional return claim unless separately approved; Qualification/Candidate. | IC Claim is adopted and implemented; current type/loader are not a generic return-Claim API. `RESEARCH_OOS_EDGE` compatibility is not authorized. |
| Event Qualification (EVQ) | Event-directional statistics and `QualificationResult` producer code. | Current producer accepts caller-provided identity strings and Long/Short return arrays; it writes `claim_status=NOT_APPLICABLE`. | Canonical evidence provenance unless it resolves/verifies that source; Human policy authority. | Code exists at HEAD, but the referenced event policy decision is not established in adopted HEAD governance/ledger. Treat as `CONFLICTED / NOT PROMOTABLE`, not a canonical Claim route. |
| Claim-bearing Qualification | Higher-level unit judgment over the authoritative Claim result and frozen criteria. | Verified `ClaimVerdict` + locked unit + verified criterion artifacts → `QualificationResult`. | Re-running Claim statistics, Certification, automatic promotion. | B2/B3 adopted; producer/store/verifier exist. VS-02C demonstrates the honest `INSUFFICIENT` branch. |
| Measurement-only Qualification | Separate qualification scope for a unit whose immutable admission boundary is measurement-only. | Explicitly bound measurement evidence → `MeasurementQualificationResult`; criterion applicability remains typed. | Alpha/IC Claim semantics or automatic Candidate. | `HG-MQ-OPTION-A-2026-09-26` is adopted for its narrow scope; it explicitly does not authorize Qualification → Candidate. |
| Candidate | Forms a strategy candidate from eligible persisted research qualification and EvidenceIdentity binding. | Claim-plane `QUALIFIED` result + matching research identity/unit/definition → `Candidate`. | Certification decision or active production grant. | Producer/contract exist; no evidence here that a real candidate was formed by the audited Research slices. Measurement-only candidate path is not authorized. |
| EvidencePackage | Sealed, candidate-bound package consumed by Certification. | Candidate, Research and qualifying references/metrics → package fingerprint. | General-purpose ResearchEvidence or a new economic plane. | Contract/producer exist; runtime binding and Certification entry still require their own verified inputs. |
| Certification | Mechanical final assessment of its specified candidate/package and required evidence. | Candidate-bound package + required evidence/binding checks → `CertificationDecision`. | Production authority, arbitrary directional-claim approval, order. | `22 bps`, `n ≥ 50`, `net > 0` are Certification criteria/config, separate from Claim `200 × 3`; no current slice proves a real H03 candidate was certified. |
| Production Strategy Authority | Human-granted active authority over a certified candidate and strategy definition for a time window. | Certified decision + matching candidate/definition + explicit grant actor/window → registry record. | Strategy logic, StrategyDecision, direct trade. | Grant/resolve code exists; no HEAD evidence in this handoff establishes an active grant for H03. |
| StrategyDefinition | Versioned strategy identity/semantics used by downstream production. | Candidate strategy identity/version must exactly match definition. | Research evidence identity or Authority. | Contract exists; worktree-only H03 drafts do not supersede HEAD definition. |
| StrategyDecision | A single strategy decision bound to active authority and canonical provenance. | Content + active authority/candidate/certification/definition → persisted canonical decision after validation. | TradeIntent, Policy approval, order submission. | Producer exists in HEAD. Tests are temporary/offline fixture chains; no real foundation-fed run is proven. The uncommitted `_from_evidence` entry point is not HEAD. |
| D7 / ProductionExecutionAuthorization | Human-approved authorization bound to a particular StrategyDecision and execution conditions. | Decision/authority/provenance/venue/attempt limits → authorization record and verifier result. | Strategy semantics or Research gate. | Contract/producer/verifier exist; no live execution proof here. |
| TradeIntent / C06 | Translate an authorized StrategyDecision through the sole canonical adapter to an executable intent contract. | Exact decision/provenance/authorization → `TradeIntent`, fail closed on missing/mismatch. | Order, venue result, policy approval bypass. | Code and offline tests exist; VS-01B tests stop at the intent boundary. |
| C07 / C08 / Policy / Risk / HITL | Validate governance, authorization, readiness, risk and approval before ingress to OMS. | Intent/authorization/attempt/policy context → allow/refusal and controlled submission. | Creating research or execution truth. | The default live composition is source-wired from `build_live_app` through `ProductionProvenanceAssembly` to `ExecutionIntentHandler` / C07-C08 and human confirmation; committed acceptance evidence remains mock/fixture-level, not proof of a real venue order or fill. |
| OMS / Binance | OMS is the controlled order boundary; Binance is an external venue adapter. | Approved submission → venue order/fill events with venue identifiers and idempotency controls. | Alpha judgement or fake fill truth. | Implementation exists; VS-01C tests use a fake pipeline/result. No committed VS-01D live/demo order evidence in target HEAD. |
| ExecutionTruth | Records what the execution lifecycle/venue actually reports. | Actual order/fill/reconciliation facts and existing execution provenance. | Research estimates or planned TradeIntent. | Runtime ownership exists; this audit found no real order/fill generated by the Research slices. |
| EconomicSample | Canonical realized per-lifecycle economic observation from execution evidence. | Actual lifecycle/fills and available fee/slippage/funding facts → sample identity/economics. | Research modeled cost or OOS return. | Contract/lifecycle code exists; availability gaps remain (including fee/funding/slippage sources under HG-11). No sample was produced in the Research Evidence slice; a distinct measurement-plane R8 campaign did produce real samples (§12.2), not a production EconomicSample. |
| Evaluation / Evolution | Evaluate actual outcomes; propose controlled changes and, eventually, future ResearchIntent. | `EvolutionService` is source-wired to generic `OUTCOME` events carrying `TradeOutcome`; a separate read-only `ResearchEvaluationIdentity` / run-comparison utility also exists. | Neither route proves a canonical EconomicSample/ResearchResult → post-execution Evaluation → ResearchIntent loop; the read-only utility has no production caller. |

## 6. Research → Production Boundary

```text
Research measurement
  ≠ Evidence identity / provenance
  ≠ ClaimVerdict
  ≠ QualificationResult
  ≠ Candidate
  ≠ EvidencePackage
  ≠ CertificationDecision
  ≠ Production Strategy Authority
  ≠ StrategyDecision
  ≠ TradeIntent
  ≠ OMS Order
  ≠ ExecutionTruth
```

1. Research output is evidence only when the producer, measurement contract, inputs, run, dataset and identity bindings are verified. An `ELIGIBLE` data admission is not a research claim or a RU LOCK.
2. Alpha Qualification must use the Claim semantics adopted for that claim type. At this baseline that means the current IC Claim route; `RESEARCH_OOS_EDGE` is a measured directional-return type and is not IC evidence.
3. Qualification requires the locked Research Unit and its required upstream/criterion evidence. `INSUFFICIENT`, `NOT_RUN`, `NOT_APPLICABLE`, and `BLOCKED` are not PASS.
4. Candidate formation is a separate stage. Measurement-only Option A cannot silently use the claim-bearing Candidate path.
5. Certification assesses a candidate-bound package and its own independent requirements; Certification thresholds do not replace Claim/Qualification thresholds.
6. A certified decision is necessary but not sufficient for production. An explicit human-granted Production Strategy Authority must exist and match candidate/definition/decision.
7. Authority still does not create an order. A canonical `StrategyDecision` is separately persisted; D7 authorization, C06/C07/C08, Policy/Risk/HITL, OMS and a ready venue remain downstream controls.
8. ExecutionTruth exists only from actual execution/fill/reconciliation evidence. Research statistics and modeled cost cannot be promoted to realized cost.
9. Evaluation belongs after real outcomes. It must not feed execution truth backward into Research or rewrite the evidence that originally justified a claim. A safe, fully canonical feedback loop is not established at this HEAD.

### Separate live-measurement lane (not the production execution spine)

**FACT / VERIFIED** — A separately governed, declaration-bound measurement runner has made real Binance Futures measurement orders. Its flow is not the production path:

```text
Human-approved bounded declaration
  → scripts/bm_edge_futures_declaration_execute.py (--execute + exact confirmation)
  → direct signed Binance measurement client (outside Layer5 / OMS)
  → real fills + arrival-BBO / fee / funding / flat evidence
  → measurement-plane EconomicSample
  → Measurement Qualification
```

The committed R8 report (§12.2) records this lane as `NOT_QUALIFIED` and its one-attempt authorization window has expired. This is real measurement evidence, **not** a production order, production EconomicSample, Candidate, Certification, Authority, StrategyDecision, TradeIntent or `REAL_TRADING_ELIGIBLE` grant. It must not be presented as proof of VS-01D or production readiness.

## 7. Identity Map

Identity is owned by each contract layer. Reuse existing identities and explicit bindings; **do not create a parallel namespace to make joins convenient**.

| Identity / object | Owner and what it identifies | Does not identify / binding warning |
|---|---|---|
| `DatasetIdentity` | L1 dataset bytes/logical dataset content and declared metadata. | Not a run, Research Unit, replay, Claim or execution outcome. |
| `ReplayManifest` | Replay inputs and local replay provenance, including bound dataset reference. | Not a new dataset identity and not a ResearchRun by itself. |
| `ResearchRequirement` | A named admission contract (for H03, `req-h03-direct-v1`). | Not approval of H03 semantics and not a LOCK. |
| `ResearchDataAdmission` | Eligibility/admission result for a requirement and actual data/provider facts. | Not Human RU Admission or Tier-2 identity. |
| Research Unit admission / `identity_sha256` / `lock_sha256` | Governance artifact schema: Tier-1 admission boundary then Tier-2 frozen hypothesis identity at LOCK. | A run-level document hash or “no-unit-lock” marker is not a LOCK. |
| `ResearchRun` / run fingerprint | Declared run and binding to its unit/lock, data, hypothesis mapping, economic unit and sequence as defined by the contract. | Does not authorize Claim or establish measurement independence. |
| `ResearchResult` / `research_result_id` | Canonical content of a measured research result. | Not interchangeable with an AlphaEvidence id or a ClaimVerdict. |
| `ResearchEvidence` / `research_evidence_id` | Immutable ResearchResult projection with explicit result, run, unit, hypothesis, dataset and validation provenance. | Candidate-free; not execution truth or a Candidate. |
| `AlphaEvidence` + `EvidenceIdentityV1` | Existing measurement envelope and the research/run/sequence/dataset/hypothesis/evidence binding used by the measurement route. | Not `ValidationEvidence`, not an IC Claim, not `DIRECTIONAL_TRADE_EDGE`, and not a new identity namespace. |
| `ValidationEvidence` / trace | Ledger-backed measured validation row and its IC/factor or signal evidence/provenance. | A shared ledger does not make unrelated measurements Claim-compatible. |
| `ClaimSubmission` / `ClaimVerdict` | Claim request parameters and resulting audit verdict/fingerprint in the current Claim owner. | A verdict is not Qualification or Candidate. `ClaimSubmission` is not the identity of a research run. |
| `QualificationResult` | Content-addressed unit qualification, including Claim result, unit/lock, criteria and evidence references. | Not Certification; the current contract has no approved Directional Claim modality discriminator. |
| `MeasurementQualificationResult` | Separate measurement-only qualification contract/result. | Not an instance of the claim-bearing `QualificationResult`; it cannot form a Candidate under adopted Option A. |
| `Candidate` / `candidate_id` | Fingerprint of the canonical strategy candidate payload, including unit/lock/hypothesis/strategy dimensions. | Not a Certification, authority grant or generic “anything qualified” token. |
| `EvidencePackage` / `package_id` / `evidence_fingerprint` | Sealed package content presented to Certification. | Not dataset fingerprint, validation trace, ResearchEvidence id or economic-binding fingerprint. |
| `CanonicalEconomicBinding` / `binding_fingerprint` | Recomputed join/compatibility proof over existing package, trace, run, sequence, sample, dataset and mapping identities. | Does not mint a new Research/Economic identity and is a Certification entry precondition, not an extra criterion. |
| `CertificationDecision` / decision id + fingerprint | Final certification content and integrity result for one candidate/run/hypothesis/evidence package. | Not Authority or permission to trade. |
| Production Strategy Authority record | Active grant tying certified decision, candidate, strategy identity/version, window and grant actor. | Legacy `strategy_id` is not silently aliased to canonical strategy identity. |
| `StrategyDecision` / `strategy_decision_id` | Canonical decision content bound to authority/candidate/certification/definition and validated provenance. | Not a TradeIntent or venue order. |
| D7 `ProductionExecutionAuthorization` / `authorization_id` | A human-approved execution authorization tied to the permitted production decision and constraints. | Not a general authorization to change research or strategy semantics. |
| `TradeIntent` / `intent_id` | Canonical decision-to-execution handoff contract. | Not an Order, fill or realized result. |
| OMS order / venue order / fill references | Existing execution owners’ identities and idempotency keys for submission and actual venue lifecycle. | Never infer fill/execution truth from an intent or fake result. |
| `EconomicSample` / `economic_sample_id` | One canonical realized economic lifecycle under the frozen economic interpretation. | Not research returns, a TCA estimate or `17.0 bps` modeled cost. |
| `ResearchEvaluationIdentity` / `evaluation_id` | Deterministic, content-addressed read-side identity over one run's research-evaluation inputs; `compare_runs` returns a read-only comparison. | Not a persisted post-execution EvaluationRecord or a production feedback path. Reuse this contract; do not mint a parallel identity. |
| Legacy `EvaluationRecord` / `evr-…` id | Existing layer-7 outcome/evolution record identity; Evolution version lineage is separate. | Distinct from `ResearchEvaluationIdentity`; neither proves the canonical execution/economic-outcome → ResearchIntent loop. |

## 8. Provenance Map

| Edge | Status at target HEAD | Owner / binding rule |
|---|---|---|
| Market data → `DatasetIdentity` | Implemented contract/build/verification path. | L1 dataset identity builder/verifier; byte identity must match. |
| Dataset → `ReplayManifest` | Implemented. | L1 replay contract; replay reads the bound local artifact, not a silent live refetch. |
| Requirement + data facts → `ResearchDataAdmission` → `ResearchRun` | Implemented and admission binding closed at `1c2b07b`. | Canonical entry, L1 admission and ResearchRun builder/store; data admission remains distinct from RU Admission/LOCK. |
| `ResearchRun` → measurement → AlphaEvidence / `EvidenceIdentityV1` | Measurement path exists in HEAD; dedicated canonical evidence slice is partial. | `canonical_research_measurement.py`; its tests primarily use static fixtures. |
| `ResearchRun` → ResearchResult → ResearchEvidence | Separate M2 projection and provenance handoff. | `verify_research_evidence_for_qualification` resolves the stored artifact and checks its result anchor plus any supplied expected bindings; `build_qualification_from_research_evidence` only attaches ResearchEvidence/ResearchResult refs and delegates criteria to `build_qualification_result` (it creates no criterion PASS). |
| AlphaEvidence `RESEARCH_OOS_EDGE` → current Claim | **Not supported / no canonical bridge established.** | Current Claim loader reads measured `ValidationEvidence` / IC observations, panel and cycle provenance. Never map returns to IC fields. |
| `ValidationEvidence` → IC ClaimVerdict | Implemented Claim owner. | `load_claim_evidence` and `evaluate_claim`; real universe/panel/trace/cycle requirements apply. |
| ClaimVerdict + locked unit + criterion artifacts → QualificationResult | Implemented; VS-02C proves an honest insufficiency path. | `build_qualification_result`, verifier and store; B2 requires Claim reference for alpha claims. |
| Measurement-only evidence → MeasurementQualificationResult | Narrow adopted route, separate contract. | Immutable admission `claim_boundary` controls applicability; no implied Candidate bridge. |
| QualificationResult → Candidate → EvidencePackage → Certification | Contracts/producers exist; real positive end-to-end promotion is not proven in the audited slices. | Candidate producer requires valid Qualified input; package and certification have separate content/provenance checks. |
| Candidate/package/run/sequence/ledger/mapping → CanonicalEconomicBinding → Certification | Binding/verifier spec and implementation exist. | Existing identities only; binding verification is an entry precondition. Worktree-only P0-5.1 closure text is not used as HEAD authority. |
| CertificationDecision → Authority | Grant/resolve seam exists; no H03 grant is evidenced here. | Explicit human `granted_by`, exact candidate/decision/strategy identity and effective window. |
| Authority → StrategyDecision → D7 → TradeIntent | Source contracts and producers exist; committed tests use temporary/offline foundations. | StrategyDecision persistence and C06 validation precede intent; D7 is a separate execution authorization. |
| TradeIntent → Policy/Risk/HITL → C06/C07/C08 → OMS/Venue | Default live source path is wired; test evidence in the current baseline is mocked/fixture-level. | No bypass; Frozen Zone protections apply. No real order is proven by those tests. |
| Actual fill → ExecutionTruth → EconomicSample | Production contracts/owners exist; no real production fill is proven by these slices. Separately, R8 records real measurement-plane fills and samples (§12.2). | Keep production execution truth distinct from the direct measurement runner; availability remains field/source-dependent under HG-11. |
| EconomicSample / execution outcomes → Evaluation/Evolution → new ResearchIntent | Partial legacy outcome/evolution machinery; canonical feedback edge missing/unwired. A separate ResearchEvaluationIdentity/read-only run-comparison utility exists in HEAD but has no production caller identified. | The utility does not persist a post-execution evaluation or establish the feedback edge; controlled changes remain separately gated. |

## 9. Governance Decision Map

`ADOPTED` means present in the current committed governance baseline and applicable only within the stated scope. A source file or code reference outside HEAD is not adoption.

| Decision / subject | Status at `1c2b07b` | What it freezes / does not authorize | Canonical source |
|---|---|---|---|
| ADR-0001 — product identity | `ADOPTED GOVERNANCE` | AI-native Crypto Quant/Alpha OS; external executor is adapter. Does not mean an end-to-end system is complete. | `docs/adr/0001-product-identity.md` |
| ADR-0002 — AI permission boundary | `ADOPTED GOVERNANCE` | AI cannot directly execute, call venue APIs or bypass Policy. | `docs/adr/0002-ai-no-execution.md` |
| ADR-0003 — TradeIntent boundary | `ADOPTED GOVERNANCE` | TradeIntent is the decision/execution boundary, not an Order. | `docs/adr/0003-trade-intent-boundary.md`; architecture spine docs |
| Development governance skeleton + Research Unit Admission Contract v1 | `ADOPTED GOVERNANCE` | Constitution, roadmap, anti-drift, audit protocol, ambiguity/shortcut registers, ledger and RU admission basis. | `docs/governance/CHANGE-LEDGER.md` entry `CHG-2026-09-001`; linked source docs |
| B1 / B2 / B3 | `ADOPTED GOVERNANCE` | RU artifact/identity timing; Qualification references authoritative Claim for alpha claims; Claim and Certification sample thresholds are separate. Does not create a Directional Return Claim. | `CHANGE-LEDGER.md` `CHG-2026-09-004`; `2026-09-research-unit-artifact-schema-v1.md`; `2026-09-research-qualification-and-planes.md` |
| D-1 canonical IC sample semantics | `ADOPTED GOVERNANCE` | Factor IC point = valid panel timestamp; signal IC point = valid daily bucket; `sample_n = len(ic_series)`; Claim 200/cycle × 3 is not a calendar-day or Certification rule. | `docs/governance/KNOWN-AMBIGUITIES.md`, “Canonical IC Point Semantics”; B2/B3 document |
| HG-04 evidence-type gate / IC vs economic plane | `ADOPTED GOVERNANCE` | Certification requires verified evidence type; does not authorize converting IC or `RESEARCH_OOS_EDGE` into `DIRECTIONAL_TRADE_EDGE`. | `CHANGE-LEDGER.md` `CHG-2026-09-029`; DEC-CERTAUTH and Certification sources |
| HG-M2 evidence boundary / closure | `ADOPTED GOVERNANCE` | ResearchEvidence remains candidate-free and uses explicit result/provenance binding; does not change EvidencePackage or create a Candidate route. | `2026-09-22-m2-evidence-boundary-decision.md`; `2026-09-23-m2-evidence-boundary-closure-human-gate.md`; ledger closure row |
| HG-MQ-OPTION-A | `ADOPTED GOVERNANCE`, narrow scope | Separate qualification applicability for immutable measurement-only admission boundaries; no alpha/IC claim and no Candidate authorization. | `2026-09-26-measurement-only-qualification-decision.md` |
| HG-MQ-THRESHOLD / HG-MQ-AGGREGATE | `ADOPTED GOVERNANCE`, measurement-only plane | Separate 50 sample / ≥0 bps threshold and cumulative `SUM(net_pnl)/SUM(entry_notional)` aggregation. Not Certification or Claim thresholds; does not authorize Candidate/Production. | `2026-09-26-measurement-qualification-threshold-decision.md`; `…-aggregate-decision.md` |
| HG-MOM-1-IC-FALSIFIABILITY | `ADOPTED` pre-admission design record; admission remains separate | Falsifiable IC range/direction/timestamp design; evidence/factor compatibility remains blocked in the decision record. It is not a Research Unit Admission/LOCK. | `2026-09-27-mom-1-ic-falsifiability-design-decision.md` and JSON |
| Certification thresholds | `ADOPTED CONFIG / CONTRACT` | `22.0 bps`, `certification_min_samples=50`; separate Certification plane. Do not reuse for Claim or measurement-only Qualification. | `config/governance.yaml`; Certification governance and producers |
| H03 `v1` freeze text | `WORKTREE-ONLY / DRAFT`; adoption `UNKNOWN` | Does not supersede HEAD H03 registry/requirement. No matching adopted HEAD decision/ledger proof; the claimed freeze commit does not contain the freeze file. | Local untracked `docs/governance/2026-09-29-h03-v1-contract-freeze.md`; do not use as authority |
| HG-D-1, STOP-7, HG-C1-1 | `WORKTREE-ONLY / DRAFT` for this baseline | Local decision texts and related code/ledger edits are not in committed HEAD; do not state them as adopted here. | Local untracked `docs/governance/2026-09-28-…`; local modifications to decision/ledger/code |
| HG-P0-5 / P0-5.1 closure additions | `WORKTREE-ONLY / CONFLICTED` | The specification/ledger have local modifications; their closure statements cannot be used as target-HEAD approval. | Dirty `2026-09-19-dec-certauth-section-10-evidence-package-canonical-binding-spec.md` and dirty `CHANGE-LEDGER.md` |
| Directional Return Claim governance analysis | `WORKTREE-ONLY / ANALYSIS, not decision` | A useful audit/proposal, but it approves no Claim type, thresholds, EVQ policy, Candidate compatibility or implementation. | Local `docs/system-reconstruction/18-directional-return-claim-governance/DIRECTIONAL-RETURN-CLAIM-GOVERNANCE-ANALYSIS.md` |
| Event Qualification policy authority | `CONFLICTED / UNKNOWN` | Producer code references a dated Human policy ref, but the adopted decision is not established in the target HEAD governance/ledger. Code alone is not Human approval. | HEAD `event_qualification_policy.py`, `event_qualification_producer.py`; no matching adopted decision in HEAD ledger |

## 10. Frozen Zone and WIP Protection

### 10.1 Frozen Zone at target HEAD

Canonical list: `config/governance.yaml` → `frozen_paths`.

| Frozen path | Protects |
|---|---|
| `src/sigforge/layer5_execution` | Production execution/OMS and venue-facing execution behavior. |
| `src/sigforge/core/config/binance_env.py` | Binance environment selection and execution-mode configuration. |
| `src/sigforge/core/secrets` | Credentials and secret boundary. |
| `src/sigforge/application/live_preflight.py` | Live readiness/preflight controls. |
| `config/small_live` | Small-live profile and safety configuration. |
| `config/soak_demo` | Soak/demo execution profile and safety configuration. |

The governance file records narrow, historical exception IDs (`C1-FZ-001` through `C1-FZ-003`, `T1-WC-001`). An exception authorizes only its exact paths/scope; it is not blanket permission for future edits.

**Snapshot result:** `FACT / VERIFIED` — no staged, tracked, or untracked differences were reported under the Frozen Zone paths during baseline verification. This task did not modify any of them.

**Zero-diff check for future work** (include every path above):

```text
rtk git status --short -- <frozen paths>
rtk git diff --exit-code HEAD -- <frozen paths>
rtk git diff --cached --exit-code -- <frozen paths>
```

Any Frozen Zone change without a specific applicable Human Gate → `STOP`; do not try to make governance checks green by modifying frozen code/config.

### 10.2 Existing WIP

`CURRENT WIP = USER OWNED`. At baseline, 12 tracked source/governance files were modified and numerous files were untracked. In particular, local reconstruction reports, H03 material, proposed governance documents, added tests and source files must not be cleaned or treated as canonical merely because they are untracked.

Do not reset, clean, checkout over, delete, stash, rebase, commit or push under this handoff. If a later task overlaps this WIP, stop and report the exact conflict before changing it. The ignored `data/` tree is also not to be deleted or rewritten.

## 11. Canonical / Legacy / Experimental Map

| Path / family | Classification at this baseline | Allowed use | Forbidden inference/use |
|---|---|---|---|
| `canonical_research_entry.py`, L1 dataset/replay/admission, `hg13_research_run_builder.py`, `research_run_store.py` | Canonical Research entry/admission/run owners in HEAD. | Build and verify explicit admitted runs under frozen requirement contracts. | Do not interpret data admission as RU Admission/LOCK, Claim approval or production readiness. |
| `canonical_research_measurement.py` / AlphaEvidence precursor | Canonical measurement implementation for the committed research measurement slice. | Measure from verified run-owned bars and emit the existing measurement identity. | Do not treat presence as proof the later evidence store/Claim/Qualification chain is fully integrated. |
| `claim_evidence.py`, `claim_verdict.py`, `qualification_result_producer.py` | Canonical IC Claim / claim-bearing Qualification owners. | Existing measured IC/factor/signal evidence route under adopted Claim semantics. | No mapping from `RESEARCH_OOS_EDGE` returns to IC; no synthetic panel/factor/cycle. |
| `event_qualification_*` | Implemented event-statistics code; governance authority/contract compatibility unresolved. | Read/audit only until the policy reference, evidence binding and semantics are adopted. | Do not promote to canonical Claim/Qualification input based on code presence. |
| `measurement_qualification_*` | Separate measurement-only qualification path under adopted Option A. | Use only for eligible immutable measurement-only Research Units and its adopted threshold contract. | No alpha claim, Candidate, Certification or Production inference. |
| `candidate_formation.py`, Candidate registry | Canonical Candidate owner for its accepted qualification input. | Form from qualifying persisted evidence under its contract. | No direct ClaimVerdict→Candidate, no measurement-only shortcut. |
| EvidencePackage, Certification, `CanonicalEconomicBinding` | Canonical package/certification owners and verification seam. | Recompute existing identities/provenance; apply Certification’s own contract. | Do not change package fingerprint or use binding as a threshold/criterion without approved decision. |
| Production Strategy Authority → StrategyDecision → D7 → C06/C07/C08 → OMS | Canonical production boundary owners in code. | Follow the exact gated route only with independently valid upstream artifacts and human authorization. | No direct Research→Order, no tests-only fake result as proof of venue execution. |
| `analyze`, `trade`, `workflow`, `paper`, `shadow`, `freqtrade`, legacy adapters/fallbacks | Legacy or non-canonical routes; some components remain useful as historical context or adapters. | Read-only comparison or explicitly scoped legacy operation. | Their existence does not make them canonical fallback or canonical producer. |
| H03 v1/v1b ignored run material; dirty H03 freeze/tests | Runtime artifact / worktree draft / unresolved. | Preserve and inspect only within an authorized audit. | Do not select either version, reinterpret a hash as LOCK, or reuse a shared run ID across changed semantics. |
| `docs/system-knowledge/*` | Navigation knowledge, mostly verified at older HEAD. | Start orientation; then verify task-relevant claims against current HEAD. | Never use stale status labels as proof of current implementation or governance. |
| `docs/system-reconstruction/14-*`, `15-*` on `codex/research-evidence`; local `16–18` reports | Branch-only or worktree-only analysis. | Helpful audit leads with explicit labels. | Not target-HEAD contracts, adopted decisions, or merge authorization. |

## 12. Vertical Slice Status Map

`PASS` means only that the stated slice acceptance was met. It does not mean SigForge is complete. The evidence below is HEAD-scoped; historical run reports are called out separately.

| Slice | Status at `master@1c2b07b` | Commits / canonical artifacts | What is actually established | Explicitly not established |
|---|---|---|---|---|
| VS-01A | `IMPLEMENTED / CONTRACT-TESTED`; no real-input proof | `50d1aad`; `production_strategy_decision.py`; `test_production_strategy_decision.py` | Canonical decision binding/validation logic exists; temporary offline tests exercise it. | Real Research evidence feeding a production foundation or a real strategy decision. Tests are fixtures, not live proof. |
| VS-01B | `WIRED / OFFLINE-TESTED` | `5dc0913`, `0332c95`; D7/C06/intent adapters and tests | Authorization-to-TradeIntent seam can be exercised offline. | Real venue execution or permission to bypass Policy/Risk/HITL. Tests end at TradeIntent. |
| VS-01C | `WIRED / MOCKED-ROUNDTRIP` | `880ab87`, `e7126fd`; execution handler/outcome wiring and tests | Ingress/outcome bookkeeping paths are exercised with fake pipeline/order results. | Real OMS/Binance order, fill or execution truth. |
| VS-01D | `NOT PROVEN`; safe boundary is `STOP-BEFORE-ORDER` | No committed demo/live verification artifact in target HEAD. | No positive proof at this baseline. | Stale system-knowledge text about a demo ping and untracked `test_vs01d_demo_boundary.py` do not prove it. |
| VS-02A | `UNKNOWN AS NAMED SLICE` | No standalone VS-02A report/test/commit found at target HEAD. | No independent status can be assigned. | Do not relabel another slice as VS-02A by inference. |
| VS-02B | `IMPLEMENTED; HISTORICAL REAL-RUN REPORTED` | `83b2a7b`, `6e0168a`, `bae25ef`; `research_foundation_run.py`; `test_vs02b_real_research_foundation.py` | Research entry/admission/measurement code exists; the historical report records a real run with 944 OOS points and a negative net edge. | Raw run root is not tracked in HEAD; tests mostly use static/synthetic bars except live-fetch cases; run was not rerun here. |
| VS-02C | `PASS WITHIN REPORTED SCOPE: HONEST INSUFFICIENT PATH` | `e32c0ec`, `d56316f`, `b8edb20`; `claim_plane_adapter.py`; `test_vs02c_claim_plane.py`; `12-vs02c/VS-02C-claim-plane-qualification.md` | Adapter invokes the existing IC Claim path; an `INSUFFICIENT` Claim can drive `INSUFFICIENT` Qualification without manufacturing PASS. | It does not prove a positive Claim/Qualification or a fully tracked real-data run. Checked-in tests use a static source; the reported run root is absent from HEAD. |
| Research Admission | `PASS AT CONTRACT/IMPLEMENTATION SCOPE` | `1c2b07b`; `canonical_research_entry.py`, `hg13_research_run_builder.py`, `research_run_store.py`, `research_run.py`; `test_research_admission_contract.py` | Explicit requirement/admission/run binding, reload and fail-closed contract cases exist. | This task did not rerun tests. A data `ELIGIBLE` admission still is not a Human RU LOCK or claim authorization. |
| Research Evidence | `PARTIAL IN TARGET HEAD` | Precursor in `bae25ef`: `canonical_research_measurement.py`, AlphaEvidence/EvidenceIdentity measurement test. | Run-bound measurement code exists; committed tests prove fixture/static behavior. | Dedicated `canonical_research_evidence.py`, `alpha_evidence_store.py`, vertical-slice test/report are **not** in this target HEAD. |

### Vertical Slice Evidence and Authorization Registry

`Authorization Status` records only what the cited slice evidence authorizes. Code, tests, a `PASS`, or a historical report do not grant permission outside their stated scope.

| Slice | Status | Evidence Level | Canonical Boundary | Known Missing Evidence | Authorization Status |
|---|---|---|---|---|---|
| VS-01A | Implemented / contract-tested | `FACT / HEAD` — offline tests | StrategyDecision contract and validation | Real Research evidence feeding a production foundation; real strategy decision | Offline scope only; no live execution authorization is inferred. |
| VS-01B | Wired / offline-tested | `FACT / HEAD` — offline tests | D7 / C06 authorization-to-TradeIntent | Real venue order; downstream execution proof | Offline scope only; no real-venue authorization is evidenced by this slice. |
| VS-01C | Wired / mocked roundtrip | `FACT / HEAD` — mocked tests | Execution handler / OMS seam | Real OMS/Binance order, fill or ExecutionTruth | Mocked scope only; no real-venue authorization is evidenced by this slice. |
| VS-01D | Not proven; `STOP-BEFORE-ORDER` | `UNKNOWN` for a real demo/live order | Stop before order submission | Committed, authorized runtime evidence | `NOT CURRENTLY AUTHORIZED` by the evidence in this baseline. |
| VS-02A | Unknown as a named slice | `UNKNOWN` | No independently established boundary | Standalone report, test or commit | Unknown; do not infer authorization from another slice. |
| VS-02B | Implemented; historical real run reported | `FACT / HEAD` implementation + `FACT / VERIFIED` historical report | Research admission / run / measurement | Tracked run root and current rerun; the historical result is not a current permission | Historical run only; no new run or order authorization is implied. |
| VS-02C | PASS only for honest insufficiency path | `FACT / HEAD` tests/report, scoped to the reported path | Existing IC Claim → Qualification insufficiency branch | Positive Claim/Qualification and fully tracked real-data run | No downstream promotion or new implementation authorization follows from this scoped PASS. |
| Research Admission | PASS at contract/implementation scope | `FACT / HEAD` contracts/tests | Requirement + data admission + ResearchRun binding | Human Research Unit Admission/LOCK and Claim authorization | Contract/implementation boundary only; `ELIGIBLE` is not a Human LOCK or production grant. |
| Research Evidence | Partial in target HEAD | `FACT / HEAD` precursor; separate branch `FACT / VERIFIED` | Run-bound measurement precursor; separate-branch producer/store is not adopted here | Canonical producer/store/report in this target HEAD | Separate-branch evidence grants no merge, integration or downstream-promotion authorization. |

### 12.1 Separate-branch Research Evidence verification

`FACT / VERIFIED — separate branch, not target HEAD:` branch `codex/research-evidence` contains `d2c849e` (canonical evidence producer/store), `505b440` (verification report) and `2461a07` (Claim contract resolution). Its report records a Binance Spot BTC/USDT 1h, 1,000-bar run; ResearchRun `9d00265b…`; DatasetIdentity `aa16d5b5…`; Admission `ELIGIBLE`; EvidenceIdentityV1 `123b1a57…`; `sample_n=468`; net edge `-15.945 bps`; CI `[-26.075, -5.814] bps`; append-only save/reload and remeasurement verified; 90 focused/regression tests passed on that branch.

That report is useful evidence of work performed on that branch, but `d2c849e` and its descendants are not ancestors of `master@1c2b07b`; the report, code and test are not adopted into this baseline. Its `data/` run artifact is ignored/untracked. Do not say the Research Evidence vertical slice is complete in the current master checkout.

### 12.2 Separate R8 real-measurement campaign (not production execution)

**FACT / VERIFIED / HEAD** — `docs/audits/2026-09-26-r8-attempt8-execution-report.md` is committed at `d3e027c` and records a one-time, Human-approved measurement-plane campaign. Attempt #8 placed real entry and exit orders through `scripts/bm_edge_futures_declaration_execute.py`, captured Binance venue fills, fresh arrival-BBO, measured fees, funding provenance and verified-flat state, then recorded one `COMPLETE` measurement `EconomicSample`.

The report aggregates **9 complete samples** across attempts #1–#8 and reports Measurement Qualification `NOT_QUALIFIED` (**9 / 50**, aggregate net edge **−10.645309 bps**). For attempt #8 it explicitly records no Candidate, EvidencePackage, Certification, Production Strategy Authority, StrategyDecision, ProductionExecutionAuthorization, production TradeIntent, production EconomicSample or production Binance order; `REAL_TRADING_ELIGIBLE` remained `FALSE`.

The report records `D1 = B` (no MeasurementResult-to-Candidate shortcut), `D14 = FAIL_CLOSED`, and `D15 = APPROVE` for attempt #8 only. The R8 authorization window ended **2026-09-27 09:00 UTC**. These report-specific decisions are not standing permission to resume the campaign or run attempt #9. Any continuation needs the applicable new Human decision/authorization. This report proves a real measurement-lane result only; it does not prove VS-01D or production execution.

## 13. Current Verified State and Claim / Qualification Status

| Item | Current reading |
|---|---|
| H03 in committed registry | **FACT / HEAD** — `Trend Following MA Crossover`, `ma_crossover`, expected direction `long`, regime `trending` in the HEAD blob of `hypothesis_registry.py`. |
| H03 research requirement | **FACT / HEAD** — `req-h03-direct-v1` references `H03-direct-no-unit`; it governs provider/data/replay admission, not H03's complete strategy/Claim contract or RU LOCK. |
| `RESEARCH_OOS_EDGE` | **FACT / HEAD** — Research measurement evidence type produced by the H03 measurement code. It identifies OOS directional-return statistics, not IC observations. |
| IC Claim | **ADOPTED GOVERNANCE / HEAD** — Current Claim owner consumes measured `ValidationEvidence`/IC evidence with panel/factor/universe/cycle provenance and its own policy. Claim statuses are not Certification statuses. |
| Event Qualification | **FACT / HEAD + CONFLICTED authority** — Event-return qualification code exists; it does not independently resolve canonical ResearchEvidence/ResearchRun/LOCK, and its human policy ref is not established as adopted in target HEAD. |
| ResearchEvidence | **FACT / HEAD** — M2 contract/store and explicit-result handoff are distinct from AlphaEvidence. The separate canonical AlphaEvidence store slice is branch-only as described in §12.1. |
| R8 measurement-only live campaign | **FACT / VERIFIED / HEAD report** — Real Binance measurement orders and samples are documented; 9 samples remain `NOT_QUALIFIED` (9/50, −10.645309 bps). The measurement authorization expired 2026-09-27; it produced no production order or promotion artifacts (§12.2). |
| Measurement-only Qualification | **ADOPTED GOVERNANCE** — Applies only when immutable admission `claim_boundary` is measurement-only; it does not qualify alpha/IC validity or authorize Candidate. Its own thresholds are not 22 bps / Claim 200×3. |
| Candidate / Certification | **INCOMPLETE for this Research path** — Producers/contracts exist, but this handoff has no current real H03 Candidate, EvidencePackage or CertificationDecision evidence. |
| Production | **NOT PROVEN by these research slices** — No active H03 Authority or real production OMS/Binance order/fill is established here. R8 measurement orders are a separate lane, not production evidence. Do not infer `REAL_TRADING_ELIGIBLE` from Research/Qualification state. |
| Evaluation / Evolution | **PARTIAL / UNWIRED to canonical Research** — `EvolutionService` consumes generic `OUTCOME`/`TradeOutcome`; no link from `EconomicSample`, `ResearchResult`, Measurement Qualification or `ResearchEvaluationIdentity` comparison into that loop was found. The canonical post-execution evaluation/evolution and return-to-ResearchIntent path remain unestablished. |

### 13.1 H03 hold

- `FACT / HEAD`: the committed H03 registry has a Long/trending definition; `req-h03-direct-v1` is an admission requirement and points to `H03-direct-no-unit`.
- `IGNORED / RUNTIME ARTIFACT`: local `data/foundation_runs/h03-v1` and `h03-v1b` artifacts report different measurement semantics while reusing the same ResearchRun ID; the associated `no_unit_lock.json` says there is no Research Unit LOCK. These are not committed artifacts.
- `WORKTREE-ONLY / DRAFT`: `docs/governance/2026-09-29-h03-v1-contract-freeze.md` is untracked and lacks matching adopted HEAD Change Ledger provenance.
- **Conclusion: `H03 = HOLD / CONFLICTED`**. Do not choose v1 or v1b, reinterpret the carried document hash as LOCK, or promote the run. A Human must identify the canonical H03 semantics and the valid RU admission/LOCK/amendment path.

### 13.2 Directional Claim hold

`RESEARCH_OOS_EDGE ≠ IC Claim`. The two objects have different input statistics, sample definitions, provenance and OOS boundaries. The current Claim loader does not consume `window_returns` as `ic_series`. `RESEARCH_OOS_EDGE ≠ DIRECTIONAL_TRADE_EDGE`; the latter is a distinct economic evidence type with its own certification boundary.

The local `DIRECTIONAL-RETURN-CLAIM-GOVERNANCE-ANALYSIS.md` and separate-branch `RESEARCH-CLAIM-CONTRACT-RESOLUTION.md` are read-only analyses, not adopted decisions. They identify unresolved choices including Claim modality, proposition/statistic, `n` and dependence, OOS/cycle semantics, cost, Long/Short aggregation, robustness, replication, multiplicity, Qualification/Candidate compatibility and H03 lineage. Until adopted governance answers the applicable choices, **do not implement a mapping or enter Qualification for this directional object**.

**Update 2 (2026-09-30) — A1 MATERIALIZED, A2 boundary APPROVED.** The Human
decision `A1 = B` is now recorded in governance as
`HG-A1-DIRECTIONAL-CLAIM-2026-09-30`
(`docs/governance/2026-09-30-directional-return-claim-a1-decision.md`) with the
append-only Change Ledger row `CHG-2026-09-070`, and the A2 approval record is
`docs/system-reconstruction/13-a2-directional-claim/A2-DIRECTIONAL-CLAIM-APPROVAL.md`.
Only five items are approved: `A1 = B`; Directional Claim type existence; the
integration boundary (existing Claim Plane → existing Qualification producer, no
second plane/lifecycle); identity reuse (no new identity namespace, no
`DirectionalClaimId`); and plane separation. **Every statistical and criterion
item remains `HUMAN DECISION REQUIRED`** (H1 proposition/criterion, H2 sample unit
and meaning of `n`, H3 OOS boundary, H4 dependence/overlap, H5 LONG/SHORT
aggregation, H6 Qualification `claim_type`/`claim_plane` discriminator, plus
minimum `n`, CI role, robustness, replication, multiplicity and falsification).
`IMPLEMENTATION READY = NO`; no source, test, contract, threshold or Frozen Zone
change was made. `A2-DIRECTIONAL-CLAIM-CONTRACT.md` remains a `PROPOSED` contract
body and is **not** adopted.

**Update 3 (2026-09-30) — A2 PIN RESOLUTION + FINAL SEMANTIC RE-CHECK
(navigation; nothing here is adopted semantics).** Two read-only audits were
completed on this same `06692c9` baseline:

1. `docs/system-reconstruction/13-a2-directional-claim/A2-P1-P7-PIN-RESOLUTION-AUDIT.md`
   — canonical-owner resolution of P1–P7.
2. `docs/system-reconstruction/13-a2-directional-claim/A2-DIRECTIONAL-CLAIM-Q1-Q8-CALIBRATION.md`
   and the A2 contract draft — prior analyses.

**CONFIRMED canonical reuse (no new semantics, no Human decision):**

| Pin | Confirmed value | Source |
|---|---|---|
| P1 block size | `max(1, int(sqrt(n)))` | `alpha/claim_stats.circular_block_bootstrap_means`; `docs/implementation/EP1_Phase11_Implementation_Plan.md` (I4/HG-3) |
| P2 bootstrap R | `ClaimPolicy.bootstrap_r = 5000` | `alpha/claim_policy.py` |
| P2 seed | per-window `derive_window_seed`, base seed = claim submission seed | `alpha/claim_stats.py`; `ClaimSubmission.seed` |
| P3 percentile | single-sided: `lower = q(1 − ci_level)` = `q(0.05)` at 95%, `upper = q(ci_level)` | `alpha/claim_stats._bootstrap_ci`; plan §I4 "单侧 95% CI" |
| P6 claim type | `DIRECTIONAL_RETURN` additive value (materialization of A1) | `alpha/claim_evidence.VALID_CLAIM_TYPES` |
| P7 direction | explicit `±1` at the claim level (trace fingerprint is a one-way hash and cannot be reverse-read) | `canonical_research_measurement.build_directional_evidence` |
| Evaluation boundary carrier | extend the existing per-run `evaluation_contract.json` (its sha256 is already `QualificationResult.evaluation_contract_ref`) | `research_foundation_run._evaluation_contract_ref` |

**`HUMAN DECISION REQUIRED` (no canonical owner; choosing would create new
semantics) — these are NOT approved:**

```text
P4  falsification noise band in bps   — only `ci_upper < 0` is unit-agnostic and reusable
P5  multiplicity p-value construction — no canonical bootstrap p-value exists; the existing
                                        one_sided_p_value is an i.i.d. normal approximation
Q7  minimum n for a directional claim — n>=10 is a code default with a recorded governance
                                        documentation gap; n>=50 is Certification; n>=200 x 3 is IC
M1  multiplicity family boundary      — LONG+SHORT family membership is undefined and
                                        ResearchAttempt/DeclaredSearchSpace have no direction axis
```

**`DEFERRED` (a criterion definition is missing; this is NOT a resolution):**

```text
R1  robustness   — no canonical directional robustness producer or criterion definition
R2  replication  — no contract for an "independent segment"; same-dataset thirds are
                   not independent replication and must not be called so
```

The canonical directional Claim decision sheet is
`docs/system-reconstruction/13-a2-directional-claim/A2-FINAL-HUMAN-DECISION-SHEET.md`
(`READY`, unsigned). It records the pending/deferred items and states explicitly
that Codex must not choose them.

**Correction recorded (fact-level):** earlier drafts described `n >= 10` as a
"measurement validity floor". Governance explicitly lists `min_samples=10` as an
**open documentation gap** (`docs/governance/2026-09-16-certification-authority-consolidation.md`
§12 item 16), so `n >= 10` must be recorded as a **code default without adopted
governance basis**, not as an adopted floor. Also confirmed: the canonical
percentile rule is `q(0.05)`/`q(0.95)` at 95% (single-sided), **not**
`q(0.025)`/`q(0.975)`.

The A2 Contract remains **NOT APPROVED**; `IMPLEMENTATION READY = NO`. No source,
test, contract, threshold, identity or Frozen Zone change was made.

**Update 4 (2026-09-30) — A2 CONTRACT MATERIALIZED (navigation; still NOT
approved).** The Human supplied the four outstanding values and they are now
recorded in the decision sheet and materialized into the contract:

```text
P4 = P4-A   no bps noise band; Directional falsification = `ci_upper < 0`
P5 = P5-A   accept existing `one_sided_p_value` (i.i.d. normal approximation)
Q7 = Q7-B   no separate directional minimum-n threshold
M1 = M1-A   LONG + SHORT share one multiplicity family (m >= 2 when both tested)
R1 = DEFERRED    R2 = DEFERRED
```

Materialized contract: `docs/system-reconstruction/13-a2-directional-claim/A2-DIRECTIONAL-CLAIM-CONTRACT.md`
(`MATERIALIZED — NOT APPROVED`). It records, as canonical reuse: claim type
`DIRECTIONAL_RETURN` with explicit `direction = ±1`; block bootstrap with
`block = max(1, int(sqrt(n)))`, `R = 5000`, submission-derived per-window seed;
single-sided percentile `lower = q(1 − ci_level)` = `q(0.05)` and
`upper = q(ci_level)` = `q(0.95)` at 95%; criterion
`edge_bps > 0 AND ci_low_bps > 0`; falsification `ci_upper < 0` with no band;
multiplicity Holm (RG-06, closed) with the existing p-value device and one
family per declared attempt/hypothesis; no directional minimum `n`.

Read-only contract validation passed with no new identity, no new Human Gate, no
threshold mutation, no Certification/D7/execution-spine change and no
historical rewrite. The earlier evaluation-contract draft is superseded and
marked as such. **`A2 Contract = MATERIALIZED / NOT APPROVED`;
`IMPLEMENTATION READY = NO`** — the only remaining step to unblock
implementation is the Human's Contract approval (plus `R1`/`R2` definitions).

**Update 5 (2026-09-30) — A2 CONTRACT APPROVED; implementation BLOCKED on a
capability gap (navigation).** The Human approved the materialized
`A2-DIRECTIONAL-CLAIM-CONTRACT.md`, so `A2 Contract Approval = APPROVED` and
`Implementation Ready = YES` (**authorised**, not implemented). `R1`/`R2` stay
`DEFERRED` and are explicitly outside the approval scope.

Execution of the approved contract then stopped at a **capability gap**, with no
code, test or contract change made:

```text
THE CONTRACT REQUIRES            WHERE THAT SEMANTIC LIVES            IN THE AUTHORISED PATH?
claim_type = DIRECTIONAL_RETURN  VALID_CLAIM_TYPES + ClaimSubmission   NO
                                 .__post_init__  (layer7_evolution/
                                 alpha/claim_evidence.py:36,63)
direction / run / evidence /     ClaimSubmission fields (same file)    NO
sequence binding
directional claim evaluation     evaluate_claim (layer7_evolution/     NO
                                 alpha/claim_verdict.py:92,113,120) —
                                 the existing loader/evaluator is
                                 IC-only (universe + panel + factor)
```

The authorising task permits modifications only under
`src/sigforge/application/` (plus tests and the A2 docs directory) and requires a
STOP for any other path. Both also forbid faking the claim type, renaming
`window_returns` to `ic_series`, and adding a second competing Claim producer, so
no workaround was taken. Recorded in
`docs/system-reconstruction/13-a2-directional-claim/A2-DIRECTIONAL-CLAIM-IMPLEMENTATION.md`.

**Requested authorisation (not granted here):** extend the claim-plane contract
additively — add `DIRECTIONAL_RETURN` to `VALID_CLAIM_TYPES` and the
`direction` / run / evidence / sequence binding to `ClaimSubmission`, and add a
directional branch to `evaluate_claim` that reuses `circular_block_bootstrap_means`
and the existing verdict/lifecycle — or explicitly name an alternative
enumerator file set. Nothing was changed pending that decision.

**Update 6 (2026-09-30) — DIRECTIONAL CLAIM IMPLEMENTED AND REAL-DATA VERIFIED.**
The Human authorised exactly the two additive claim-plane edits requested in
Update 5, and the path is now implemented:

```text
claim_evidence.py        VALID_CLAIM_TYPES += DIRECTIONAL_RETURN; ClaimSubmission
                         += direction/run_id/evidence_id/sequence (fail-closed);
                         new directional evidence loader (exact-binding)
claim_verdict.py         evaluate_claim dispatch -> _evaluate_directional_claim
                         (IC path untouched)
application/directional_claim.py   new producer/adapter (measurement, ledger
                         append, submission, evaluation, family multiplicity,
                         qualification wiring, per-run evaluation contract)
tests/test_a2_directional_claim.py 28 focused tests
```

REAL evidence (`data/foundation_runs/vs02b-h03`, BTC/USDT 1h, 1000 real klines,
dataset bytes re-verified; no fixture, no synthetic data, no orders):

```text
LONG  (+1) n=497  edge -3.9335 bps  ci[-25.9431, +19.5735]  -> ClaimVerdict NOT_CLAIMED
SHORT (-1) n=447  edge -27.5737 bps ci[-37.6918, -17.5624]  -> ClaimVerdict FALSIFIED
both -> Qualification NOT_QUALIFIED (oos PASS; robustness/replication/multiplicity NOT_RUN)
family: LONG+SHORT one family, tests_conducted=2, enumerated_attempt_count=1, Holm DECLARED
```

The LONG net edge reproduces the canonical run's `net_edge_bps = -3.933` from an
independent code path. `R1`/`R2` remain `DEFERRED`; `QUALIFIED` stays unreachable;
no identity, threshold, ledger-schema, Certification, D7 or execution change was
made and the Frozen Zone is ZERO-DIFF. Report:
`docs/system-reconstruction/13-a2-directional-claim/A2-DIRECTIONAL-CLAIM-IMPLEMENTATION.md`.

**Update 1 (2026-09-30, navigation only — superseded by Update 2).** The Human decided `A1 = B`: SigForge
formally supports a Directional Return Claim as a Claim type independent of the
IC Claim, with `RESEARCH_OOS_EDGE` keeping Research Evidence semantics (no
conversion to IC / ExecutionTruth / EconomicSample), entering the existing Claim
Plane and consumed by the existing Qualification producer. Source: the Human A2
command of 2026-09-30. (At the time of Update 1 this decision was not yet
materialized; see Update 2.)

The A2 contract freeze draft is at
`docs/system-reconstruction/13-a2-directional-claim/A2-DIRECTIONAL-CLAIM-CONTRACT.md`
(`WORKTREE-ONLY / PROPOSED`). It freezes no semantics: proposition, statistic,
sample unit, dependence/overlap, OOS boundary, direction aggregation, cost,
minimum `n`, CI role, robustness, replication, multiplicity, lifecycle mapping and
the Qualification type/plane discriminator all remain `HUMAN DECISION REQUIRED`.
Two contract gaps are recorded there and are not fixed here: `QualificationResult`
has no claim-type/plane discriminator, and the `NOT_APPLICABLE` verifier tolerance
drifts from the producer/docstring rule. Implementation of any directional claim
semantics remains **forbidden** until A2 is approved and a contract-backed task is
authorized.

## 14. Current Project Phase and Open Work

### Current Project Phase

**Research Admission contract closed → Research Evidence / Claim / Qualification boundary resolution (HOLD), with a separate R8 measurement-only campaign ending NOT_QUALIFIED and its authorization expired.**

Why:

1. `master@1c2b07b` closes canonical Research admission/run binding.
2. Measurement can produce the AlphaEvidence precursor, but the dedicated canonical Research Evidence slice is only on another branch.
3. The separate R8 measurement lane recorded 9 complete samples but ended `NOT_QUALIFIED`; its one-time authorization window has expired (§12.2).
4. The current IC Claim and B2/B3 Qualification relationship are adopted; no adopted decision maps `RESEARCH_OOS_EDGE` to that IC Claim or grants a separate directional Claim route.
5. H03’s local v1/v1b identity and freeze conflict is not resolved by target HEAD.
6. A committed Qualification producer's existence does not authorize an unresolved evidence contract.

### Open work map

| Blocker / follow-up | Class | Why it remains | Who can resolve | Codex autonomy |
|---|---|---|---|---|
| Whether Directional Return is a Claim modality and what proposition/statistical contract it owns | Human Decision / Contract | `RESEARCH_OOS_EDGE` is not the current IC Claim input; the EVQ API/policy does not prove type-compatible canonical provenance. | Human governance owner | **No implementation** until the decision is adopted. |
| Canonical H03 contract/version and RU Admission/LOCK lineage | Human Decision / Governance | HEAD registry, local freeze draft and ignored run artifacts do not establish one adopted version/LOCK. | Human governance owner | **No selection or rebinding** by Codex. |
| EVQ policy reference and criterion semantics | Governance / Contract | Code exists but the referenced Human policy is not established in HEAD; raw arrays/caller identity do not prove run/evidence binding, cycles or independent sample semantics. | Human governance owner | Audit/report only until adopted. |
| Dedicated Research Evidence producer/store on current branch | Engineering | The implementation/report are on `codex/research-evidence`, not target master; source integration and exact contract fit need an authorized task. | Engineering after entry criteria | Do not silently cherry-pick/port/merge during a governance hold. |
| Real-data readiness for the current IC panel route | Data / Testing | VS-02C's honest result is `INSUFFICIENT`; historical report identifies symbol/timestamp/factor/panel gaps. | Research data owner, under ADR-0513 | Do not pad/synthesize or lower Claim thresholds. |
| Measurement-only Qualification → Candidate boundary | Human Decision / Governance | Adopted Option A explicitly stops before Candidate. | Human governance owner | No Candidate contract/adapter without decision. |
| Continue or end the R8 measurement-only campaign | Human Decision / Governance / Operational | The committed campaign result is `NOT_QUALIFIED` (9/50; −10.645309 bps), and its bounded authorization expired 2026-09-27. D15 was not standing permission to resume. | Human governance owner | Do not run attempt #9 or reuse expired authorization; any continuation needs a new applicable Human decision/authorization and resolved D14/P5/D16 conditions. |
| Real production/venue acceptance | Operational / Testing | VS-01A–C are fixture/mock-level; VS-01D is not proven in target HEAD. R8's direct measurement orders are not production orders. | Production owner + applicable Human Gates | Not the current Research next slice; no orders as a verification shortcut. |
| Evaluation/Evolution canonical loop | Engineering / Architecture | A read-only ResearchEvaluationIdentity/run-comparison utility exists but is not wired to production; canonical post-execution result consumption and return to ResearchIntent are missing/unwired. | Future phase owner | Future follow-up, not a reason to expand the present slice. |

### Pending Human Decisions

Do not invent IDs or approvals. At minimum, the Human must resolve:

1. Whether a directional-return alpha Claim is desired, and if yes its proposition, statistic/interval, admissible sample unit and dependence/overlap treatment, OOS boundary, direction aggregation, cost owner/basis, robustness, replication and multiplicity.
2. Whether current H03 remains the committed registry hypothesis, is superseded by a valid new Research Unit, or has another explicitly approved amendment/LOCK path.
3. Whether EVQ is intended to be canonical, and how it must bind a canonical Evidence/Run/Unit/LOCK before any Qualification result can be treated as authoritative.
4. Separately, whether a measurement-only Qualified unit may ever form a Candidate; Option A does not answer yes.
5. Whether to stop the R8 measurement campaign or pursue a newly authorized continuation; the prior attempt window expired and the reported aggregate remains `NOT_QUALIFIED`.
6. The applicable D14/P5 continuity disposition and D16 final live predicate before any further real measurement execution.

These are governance choices, not routine implementation details.

## 15. Next Slice: Gate, Entry Criteria, Selection Rule

```text
CURRENT GATE
  Directional evidence / H03 semantics are not authorized for promotion
        ↓
REQUIRED HUMAN DECISION
  Resolve Claim modality/statistical boundary and H03 canonical contract/identity;
  adopt any changed policy in the canonical governance + ledger
        ↓
ENTRY CRITERIA
  Frozen contract, valid Research Unit Admission/LOCK and explicit evidence binding;
  no unresolved change to identity, threshold, Human Gate or Frozen Zone
        ↓
NEXT SLICE
  Only the smallest contract-backed implementation slice that the decision explicitly authorizes
```

**Selection rule:**

- If Human does **not** authorize a directional Claim: leave the measurement as Research evidence and do not route it through Claim/Qualification as alpha validity.
- If Human authorizes one: first document the type/proposition/sample/OOS/cost/aggregation/qualification compatibility; then propose a minimal implementation/test slice. Do not infer the approval from EVQ source or an analysis report.
- If H03 remains unresolved: no H03 Qualification/Candidate/Certification work; the safe next action is a bounded read-only audit or explicit Human Decision, not implementation.
- If measurement-only work is selected: R8's old approval is expired; do not continue the old attempt ledger by default. First obtain the applicable new Human decision/authorization and satisfy D14/P5/D16 conditions.
- Existing IC Claim work can proceed only under the existing IC contract and only with its valid panel/provenance requirements.

The current next action and its evidence/forbidden boundary are recorded in **NEXT AUTHORIZED ACTION** below.

## MAINLINE DRIFT CHECK

Before acting on any task, answer whether it has an explicit, contract-compatible relationship to the project mainline:

```text
Research
→ Evidence
→ Claim
→ Qualification
→ Candidate
→ EvidencePackage
→ Certification
→ Authority
→ StrategyDecision
→ D7
→ TradeIntent
→ Policy / Risk / HITL
→ C06 / C07 / C08
→ OMS
→ Binance
→ ExecutionTruth
→ EconomicSample
→ Evaluation / Evolution
→ future ResearchIntent
```

- If the task has no clear mainline relationship, classify it as `AUDIT ONLY` until its purpose and owner are established; do not implement by assumption.
- If it creates a bypass, second competing architecture, legacy fallback, duplicate identity, or new Human Gate, `STOP` and report it.
- The current Master Context Protocol task is a cross-cutting navigation/drift-control change. It does not implement or change semantics for any business-plane stage in the mainline.

## NEXT AUTHORIZED ACTION

Allowed action labels are `HUMAN DECISION`, `READ-ONLY AUDIT`, `MINIMAL IMPLEMENTATION`, `VERIFICATION`, or `DELIVERY`. Record only an action supported by current adopted governance, HEAD and applicable Human decisions.

| Field | Current record |
|---|---|
| Next Authorized Action | `HUMAN DECISION` |
| Why authorized | The unresolved choices are owned by the Human; identifying/requesting those decisions is the only action that can resolve the current gate without inventing semantics or authority. |
| Source / evidence | Current Claim/Qualification boundaries and open decisions (§§9, 13.2, 14); H03 HOLD (§13.1); R8 `NOT_QUALIFIED` result and expired authorization (§12.2); Human-decision gate and entry criteria (§15). |
| What remains forbidden | Directional Claim/EVQ implementation or mapping; choosing/rebinding H03 or asserting a LOCK; creating a Candidate from measurement-only Qualification; continuing R8 or placing attempt #9 under the expired authorization; inferring production authority or changing Frozen Zone paths. |

This is a snapshot, not a permanent grant. After a Human decision is adopted, reconcile the new decision against HEAD and update this record only after verification.

## 16. New Session Handoff Protocol

Follow **TASK START PROTOCOL** first; then use this legacy handoff checklist as the compact navigation version:
1. Re-run `rtk git status --short`, `rtk git branch --show-current`, `rtk git rev-parse HEAD`, `rtk git log -10 --oneline`, tracked diff summary and Frozen Zone checks.
2. Treat all newly observed modifications/untracked files as user WIP until their owner and scope are explicit.
3. Read `docs/system-knowledge/README.md` and the affected layer page; check its `Last verified HEAD`. Revalidate only task-relevant facts against current HEAD.
4. Read the task's canonical adopted Governance Decision, Contract and relevant slice report; distinguish HEAD sources from worktree-only and separate-branch material.
5. Identify whether each premise is `FACT / HEAD`, `FACT / VERIFIED`, `INFERENCE`, `HUMAN DECISION`, `WORKTREE-ONLY`, `UNKNOWN` or `CONFLICTED`.
6. Trace producer → contract → validator/store → consumer before implementation. CodeGraph helps with symbol/caller navigation; it is not runtime or governance evidence.
7. If a required Human Decision or semantic contract is absent, report and stop. Do not make a default policy choice. Before any direct real-measurement attempt, revalidate its declaration, Human authorization, attempt state and current time window; an expired approval is not reusable.
8. If a contract is frozen and an implementation gap is explicit and authorized, follow: `READ → PLAN → IMPLEMENT → TEST → VERIFY → inspect final diff`. Never cross a Frozen Zone boundary without its explicit gate.
9. Do not repeat already scoped slice audits unless the current HEAD or task materially changed.

## 17. Anti-Drift Traps (20)

1. Research Evidence is not ExecutionTruth.
2. Research/model cost is not realized execution cost.
3. Claim is not Qualification.
4. Qualification is not Certification.
5. Certification is not Production Strategy Authority.
6. Authority is not StrategyDecision.
7. StrategyDecision is not TradeIntent.
8. TradeIntent is not an OMS Order.
9. An Order or acknowledgement is not a fill or ExecutionTruth.
10. Never bypass D7, C06, C07, C08, Policy, Risk or HITL.
11. Never bypass a required Human Gate or let AI grant itself authority.
12. Never create a new identity namespace merely to simplify a join.
13. Never create a new Human Gate or governance decision in code/docs without approval.
14. Never lower Claim, Qualification, Certification or safety thresholds to make a test/data run pass.
15. Never use synthetic, injected or fixture evidence as real Qualification/Certification evidence.
16. Never promote legacy `analyze`/`trade`/paper/shadow/Freqtrade output into a canonical fallback.
17. Never treat dirty working tree or untracked governance as adopted.
18. Never treat ignored `data/` output as current canonical evidence without its explicit verification chain.
19. Never infer Human approval from a decision ID string referenced in code.
20. Never interpret one Vertical Slice PASS as “SigForge is complete”; never implement downstream slices before their entry gate.
21. Never treat a real measurement-plane order as a production order or reuse an expired bounded measurement authorization.

## 18. System Invariants

```text
Research truth             ≠ Execution truth
Modeled cost               ≠ Realized cost
Evidence                   ≠ Claim
Claim                      ≠ Qualification
Qualification              ≠ Certification
Certification              ≠ Production Authority
Authority                  ≠ StrategyDecision
StrategyDecision           ≠ TradeIntent
TradeIntent                ≠ Order
Order                      ≠ ExecutionTruth
```

```text
No synthetic evidence promoted as real
No identity mutation or parallel identity namespace without Human approval
No governance / Human Gate bypass
No threshold lowering
No legacy fallback into canonical producers
No Frozen Zone changes without the exact applicable authorization
No production execution from Research evidence alone
Measurement-only real orders ≠ production execution; expired authorization cannot be reused
No WIP cleanup or overwrite
```

## 19. Source-of-Truth Index

Read the source matching the question; confirm that it is tracked and current before relying on it.

| Topic | Primary source / owner | Status at this handoff |
|---|---|---|
| Product identity / AI authority / TradeIntent | `docs/adr/0001-product-identity.md`; `0002-ai-no-execution.md`; `0003-trade-intent-boundary.md`; `docs/architecture/constitution.md` | Accepted ADR / architecture authority |
| Development process and precedence | `docs/governance/2026-09-sigforge-development-constitution.md`; `…-roadmap.md`; `…-anti-drift-protocol.md`; `…-research-audit-protocol.md` | Adopted governance; check source status at current HEAD |
| Governance history | `docs/governance/CHANGE-LEDGER.md` | Append-only; read the committed HEAD version, not dirty additions |
| Known ambiguities / forbidden shortcuts | `docs/governance/KNOWN-AMBIGUITIES.md`; `FORBIDDEN-SHORTCUTS.md` | Adopted registers; open items stay open until closed by authority |
| Research Unit Admission / LOCK | `docs/governance/2026-09-research-unit-admission-contract-v1.md`; `2026-09-research-unit-artifact-schema-v1.md`; HEAD `docs/research/RESEARCH-RUN-BINDING-CONTRACT.md` | Admission contract adopted; H03 RU/LOCK unresolved |
| B2/B3 Claim ↔ Qualification ↔ Certification | `docs/governance/2026-09-research-qualification-and-planes.md` | Adopted; Claim 200 IC/cycle × 3 and Certification 50 remain distinct |
| Dataset / replay / ResearchRun | `dataset_identity.py`; `l1_replay_manifest.py`; `l1_eligibility.py`; `hg13_research_run_builder.py`; `research_run.py`; `research_run_store.py` | HEAD code/contract |
| Measurement / AlphaEvidence | `canonical_research_measurement.py`; `evidence_envelope.py`; `evidence_identity.py`; `evidence_validation.py` | HEAD measurement precursor; dedicated store slice is not in target HEAD |
| M2 ResearchEvidence | `research_result.py`; `research_evidence.py`; `research_evidence_store.py`; `research_evidence_qualification.py`; `docs/governance/2026-09-22-m2-evidence-boundary-decision.md` | Candidate-free ResearchResult projection/handoff; not AlphaEvidence-to-Claim |
| Dedicated canonical Research Evidence slice | `codex/research-evidence` commits `d2c849e`, `505b440`; report under `docs/system-reconstruction/14-research-evidence/` on that branch | Separate-branch evidence; not adopted into target HEAD |
| R8 measurement-only real execution | `scripts/bm_edge_futures_declaration_execute.py`; `src/sigforge/application/futures_declaration_measurement.py`; `docs/audits/2026-09-26-r8-attempt8-execution-report.md` (commit `d3e027c`) | `FACT / VERIFIED / HEAD`; real measurement-only orders/samples, `NOT_QUALIFIED`, bounded authorization expired; not production execution authority |
| IC Claim | `claim_evidence.py`; `claim_policy.py`; `claim_verdict.py`; `cycle_boundary.py`; `docs/adr/0513-real-factor-panel-measurement-acceptance.md`; `docs/adr/0514-alpha-validity-claim-gate.md` | Current Claim owner and accepted semantics |
| Qualification | `qualification_result.py`; `qualification_result_producer.py`; verifier/store; adopted B2/B3 source | Claim-bearing path. EVQ policy authority remains unresolved. |
| Measurement-only Qualification | `measurement_qualification_result.py`; producer/store/verifier; `docs/governance/2026-09-26-measurement-only-qualification-decision.md` and its threshold/aggregate decisions | Adopted narrow separate plane; no Candidate permission |
| Candidate / package / Certification | `candidate.py`; `candidate_formation.py`; `evidence_package.py`; `evidence_package_producer.py`; `research_certification.py`; `certification_decision.py` | HEAD contracts/owners; verify runtime state independently |
| Economic binding | `evidence_binding.py`; `cost_semantics.py`; DEC-CERTAUTH §10 specification | Existing identity/lineage/compatibility contract; do not assume dirty P0-5 closure is HEAD |
| Authority / StrategyDecision | `production_strategy_authority.py`; `production_strategy_decision.py`; `strategy_engine/contract.py` | HEAD code; offline tests do not prove live production input |
| D7 / C06 / C07 / C08 / OMS / venue | `production_execution_authorization_*`; `strategy_decision_to_intent.py`; C07/C08 owners; execution handler; OMS/Binance adapter | HEAD implementation and boundary; real venue proof is missing for the slices above |
| ExecutionTruth / EconomicSample | `post_trade_closure.py`; `economic_sample.py`; `economic_lifecycle.py`; fill/reconciliation owners | Execution-plane truth only; current sample-field availability remains separately gated |
| Evaluation / Evolution | `src/sigforge/layer7_evolution/service.py`; `src/sigforge/application/research_evaluation_identity.py`; `tests/test_research_evaluation_identity.py`; `docs/system-knowledge/EVALUATION-EVOLUTION-PLANE.md` | HEAD wires `EvolutionService` to generic `OUTCOME`; the research comparison utility is read-only and has no production caller. The older audit page is a map only; no canonical post-execution feedback loop is proven. |
| Frozen Zone | `config/governance.yaml` → `frozen_paths` and narrow exceptions | Current canonical list; verify ZERO-DIFF per §10 |
| H03 draft / Directional Return analysis | local `docs/governance/2026-09-29-h03-v1-contract-freeze.md`; local `docs/system-reconstruction/18-…/DIRECTIONAL-RETURN-CLAIM-GOVERNANCE-ANALYSIS.md` | Worktree-only draft/analysis; not decision authority |
| Current old knowledge map | `docs/system-knowledge/README.md` and `00`–`41` pages | Navigation only until reverified; headers cite older HEAD `6068a87` |

## 20. Final Navigation Summary

| Question | Answer at this baseline |
|---|---|
| 1. Why does SigForge exist? | To be an AI-native Crypto Quant/Alpha OS with governed, reproducible Research and controlled execution—not an LLM trading button or execution-engine wrapper. |
| 2. What capability is it building toward? | A traceable research-to-controlled-execution system with post-execution evaluation; the full loop is not complete. |
| 3. What is the main system spine? | The §4 spine, with explicit partial/missing edges; no direct Research→Order edge. |
| 4. Why separate Research and Production? | Statistics and modeled costs are not realized fills or execution truth; each plane owns different identities, gates and authorities. |
| 5. What is proven? | Scoped HEAD contracts/tests for Research Admission, measurement, IC Claim/Qualification insufficiency, and offline/mocked production seams; a separate branch reports a real ResearchEvidence run; committed R8 evidence records real measurement-plane orders and samples. |
| 6. What is not proven? | Canonical ResearchEvidence slice in master, directional Claim compatibility, real Candidate/Certification/Authority for H03, any production OMS/venue order, or a canonical post-execution Evaluation/Evolution feedback loop. |
| 7. What phase is current? | Research Admission closed; Research Evidence / Claim / Qualification boundary is on HOLD, while the separate R8 measurement-only campaign ended NOT_QUALIFIED and its authorization expired. |
| 8. Primary blocker? | No adopted contract authorizes `RESEARCH_OOS_EDGE` as IC or a new directional Claim, plus unresolved H03 identity/LOCK; the R8 measurement-only result is `NOT_QUALIFIED` and its authorization expired. |
| 9. What needs Human Decision? | Directional Claim proposition/semantics, H03 contract/lineage, EVQ authority, measurement-only Candidate boundary if pursued, and whether to stop or newly authorize further measurement after resolving D14/P5/D16. |
| 10. What can Codex do autonomously? | Read-only source tracing and scoped implementation only after governing contract and authorization are already explicit. |
| 11. What is frozen? | The six paths in §10; baseline was zero-diff. |
| 12. Canonical vs legacy? | §11; legacy output is not a canonical fallback. |
| 13. Which identities matter? | §7; reuse contracts and never mint convenient aliases. |
| 14. Where is Research→Production boundary? | §6; Certification, authority, decision, intent, execution truth are separate stages. |
| 15. Where should a new model start? | Recheck snapshot, read the current adopted decision/contract, resolve Human gates, then select only the authorized next slice. |

## 21. Master Context Self-Review

| Check | Result |
|---|---|
| A — Did this promote WIP to canonical? | No. Worktree/branch-only material is labeled and not used as authority. |
| B — Did this promote ignored runtime data to governance? | No. `data/` is explicitly runtime-only unless supported by a cited verification report. |
| C — Did this turn a recommendation into a decision? | No. Directional Claim analysis is labeled non-authoritative; next action is Human Decision. |
| D — Did this treat old reports as current truth? | No. Slice reports and older knowledge headers are scoped by baseline and evidence limits. |
| E — Is the user’s project mainline represented? | Yes. Research, Governance, Production, execution truth and the incomplete Evaluation/Evolution loop are mapped. |
| F — Did a slice PASS become system PASS? | No. Each row states what the slice did and did not prove. |
| G — Did the document connect Research directly to Production? | No. Every boundary remains explicit. |
| H — Is Frozen Zone documented? | Yes; exact configured paths, purpose, exceptions and zero-diff check are in §10. |
| I — Are identity and provenance mapped? | Yes; §7–8 distinguish contracts and edge status. |
| J — Are current Human Decision blockers named? | Yes; §9 and §14 identify them without inventing IDs. |
| K — Can a new model determine where to start? | Yes; §15–16 identify current gate, entry criteria, next authorized action and handoff protocol. |
| L — Is snapshot integrity explicit? | Yes; `MASTER CONTEXT INTEGRITY` records HEAD, branch, date, status and source hierarchy. |
| M — Is the current frontier explicit? | Yes; `CURRENT PROJECT FRONTIER` separates proven/unproven boundaries, blocker, authorized action and forbidden actions. |
| N — Must new tasks reconcile before acting? | Yes; `TASK START PROTOCOL` and `TASK RECONCILIATION PROTOCOL` require snapshot, source and WIP checks before classification. |
| O — Are IMPLEMENT / AUDIT / STOP gates explicit? | Yes; the decision matrix blocks implementation under stale/conflicted or Human-owned boundaries. |
| P — Can navigation edits create approval? | No; update policy and Human-owned change protocol expressly prohibit that. |
| Q — Are slice evidence and authorization distinguished? | Yes; the registry separates status, evidence level, boundary, missing evidence and authorization. |
| R — Is mainline drift checked before implementation? | Yes; unrelated work defaults to audit, while bypasses/new identities/new gates require STOP. |
| S — Is the next authorized action evidenced? | Yes; the current Human Decision, rationale, sources and forbidden next actions are recorded explicitly. |

**Completion boundary:** this document is a snapshot/navigation map, not proof that any unstaged code, report, runtime artifact, or separate branch has been adopted. Revalidate it whenever HEAD, governance, contracts or the Frozen Zone changes.
