# H03 Decision Review Deep Analysis

> Type: Decision Support, NOT a Decision.
> Baseline: master @ 050e7bf5ec7f3597f35bdd6217ed73b470dd117e
> Package: H03 Identity Human Decision Package v0.2-GATE-READY
> Scope: HD-9 / HD-1 / HD-2 Phase-0 only.
> Status: SUPPORT-ONLY. No selected_option. No human_decision.
> No recommendation. No ranking. No winner.
> No DEC. No ADR. No ResearchUnit. No admission.json. No lock.json.
> No CHANGE-LEDGER write. Frozen Zone ZERO-DIFF.
> This file is analysis only. It creates no lineage, grants no authorization.

Legend:
[FACT] = verifiable at baseline head via file, code, or git state.
[ASSESSMENT] = structural reading of facts, not a decision.
[UNKNOWN] = not verified in this pass, must not be assumed.

Naming (normative for this file):
- registry-H03 = hypothesis_registry.py:81 family entry, asset-independent.
- BTCSpot-H03-direct-no-unit runs = VS-02 artifacts carrying
  research_unit_ref=H03-direct-no-unit on BTCUSDT Spot.
- SOLFreeze-H03-v1 = docs/governance/2026-09-29-h03-v1-contract-freeze.md
  (untracked, no lineage).
- h03-v1 / h03-v1b = data/foundation_runs/h03-v1 and h03-v1b runs.
- Bare H03 MUST NOT appear in any signature context in this file.

---
---

# PART 1 - SigForge 当前真实架构与目标架构差距

## 1.1 Rescan inputs

[FACT] Rescanned: constitution.md s1-s5 App.A/B; system-knowledge/00
(mainline + three-plane split + Research-gate-not-Production-gate);
VS-02U-session-handoff.md s1-s7 baseline 050e7bf; RUAC v1 s1-s16;
Schema v1 s2-s8; futures_research_identity.py draft model;
contracts/research_unit.py; contracts/evidence_identity.py;
contracts/candidate.py; contracts/strategy_definition.py;
candidate_formation.py; research_certification.py;
qualification_result_producer.py :32 and :217.

## 1.2 Q1: 当前实际采用的 Identity Boundary 是什么

[FACT] Family 层：registry-H03 为资产无关想法。hypothesis_registry.py:33-53
定义 AlphaHypothesis 字段，:81 H03 = Trend Following MA Crossover，
symbol 默认为空。Registry 是家族想法层：可证伪条件与多重性会计锚点，
不承载市场实现。RUAC s2.1 亦明确 research_unit_id 才是证据链根，
family 不是全系统通用 ID。

[FACT] Unit 层：契约完整，运行时缺席。RUAC s12 NOT NEEDED class/registry/DB/CLI。
磁盘无 lawful LOCKed unit。执行层用 H03-direct-no-unit 占位直连 runs：
h03_event_claim.py:60-61, canonical_research_entry.py:64.

[FACT] Lock 检查：bool 非空即 locked (:217)。no_unit_lock.json 明文声明
非 LOCK，其 sha 仍存入 vs02c-h03-foundation qualification.json
research_unit_lock_sha256。当前 NOT_QUALIFIED 仅因 all_pass 失败，
非 lock 真伪拦截。

[FACT] Strategy 层：CanonicalStrategyDefinition 身份为 lineage/version/
decision_definition/parameters/feature_dependency 指纹，仅
source_hypothesis_ref 弱引用家族；symbol/horizon 取自 parameters.get() 可空；
venue/window 不在身份内。

[FACT] Candidate/Certification/Authority 层：formation 语义严格
(QUALIFIED + round-trip + binding checks)，certification 阈值冻结且多重
fail-closed，但真实 Candidate 为零，真实 CERTIFIED 为零，
strategy_registry.json records=[]，REAL_TRADING_ELIGIBLE 派生 FALSE，
真实订单 ZERO。

[ASSESSMENT] 实际 boundary = 纸面分层完整，enforcement 断裂：
family 无 scope 约束，unit 无注册表，lock 无真伪校验，strategy 无 unit 绑定，
下游严格但输入恒空，执行脊柱门前 fail-closed。

## 1.3 Q2: 设计目标中的 Identity Boundary 应该是什么

[ASSESSMENT] 按 RUAC s2/s6/s8 + Schema I6-I8 + formation/certification/
authority 语义，目标 boundary 为：

HypothesisFamily(想法, 资产无关, registry+lifecycle, R1-R5 比较键)
 -> ResearchUnit(family x scope x logic, Tier1 scope immutable +
    Tier2 triple immutable, admission.json + lock.json,
    identity_sha256/lock_sha256 唯一可引用)
   -> ResearchRun(content-addressed, 绑定 lock + dataset + hypothesis mapping)
    -> EvidenceIdentityV1(绑定 run + lock + dataset + hypothesis)
     -> Claim/Qualification(绑定 evidence + lock + criterion artifacts +
        verification records; QUALIFIED = CLAIMED + 4 PASS + locked)
      -> StrategyDefinition(可执行逻辑版本, 被 Candidate 引用)
       -> Candidate(QUALIFIED qual + evidence + definition 装配,
          candidate_id == fingerprint)
        -> EvidencePackage + Economic Binding(零 fills -> NOT_AVAILABLE)
         -> CertificationDecision(认证 candidate_id, 阈值 + binding PASS)
          -> Authority.grant(CERTIFIED candidate + definition 版本 +
             window/venue + human) -> StrategyDecision -> TradeIntent ->
             D7/C06/C07/C08 -> OMS -> Truth

[FACT] 铁律均有出处：下游只引 post-LOCK (RUAC s8/Schema I7)；
RU 永不 promotion (RUAC s13)；宪法 TradeIntent->Policy->OMS 脊柱；
阈值冻结；执行脊柱研究字面量隔离。

## 1.4 Q3: 符合 / 债务 / 未完成 enforcement

符合目标设计 [FACT]：RUAC Tier1/Tier2、immutable、Gate A/B、R1-R5、PDA；
Schema S1-S6 自排除 hash、I1-I8；FuturesIdentityDraft family+scope 分离、
scope_fingerprint 独立、draft.materialized 恒 False；ResearchUnit/
EvidenceIdentityV1/Candidate 分键并存；form_candidate 四重绑定、
candidate_id 自洽、certification 多重 fail-closed、authority 空注册表诚实为空；
执行脊柱 fail-closed、Frozen ZERO-DIFF。

历史债务 [FACT] (需人类处置)：H03-direct-no-unit 默认两处 + 裸 H03 共用三义；
no_unit_lock sha 入正式 qualification 字段；h03-v1/h03-v1b 共用
research_run_id 204d74ee (content-addressed 碰撞表象)；SOLFreeze untracked；
AMB-002 OPEN；AMB-004/005 已登记历史绑定漏洞。

未完成 enforcement [ASSESSMENT]：无 unit 注册表/碰撞检查；locked=bool 未升级；
strategy scope 无权威源声明；evaluation_contract_ref content-hash 新路径未定；
Candidate direction/regime_scope 归属未定；Controlled 管线/optimizer 去留未定。

[UNKNOWN] grant() 签名原文；optimizer 默认值磁盘现状；全仓 210 零命中重验；
h03 碰撞根因 builder 审计；H-BBO-CD 外散落 admission 穷举；全套 pytest。
以上均记 UNKNOWN，不作 PASS 断言。
---
---

# PART 2 - HD-1 Architecture Simulation

Scope note: 只输出每方案 architecture compatibility / migration cost /
governance risk。不推荐、不排序、不决胜。
## Option A: Full Identity Including Asset

### A1 Registry impact
[FACT] registry-H03 asset-independent. Option A changes hypothesis_id to market-bound.
[ASSESSMENT] architecture compatibility: low. Registry现状是asset-independent family，与A异构。
### A2 ResearchUnit impact
[ASSESSMENT] compatibility: low-medium. Tier1 already has market-venue-symbols, but Tier2 family field changes meaning.
[ASSESSMENT] migration cost: admission-LOCK template semantic revision.
[ASSESSMENT] governance risk: R4 parameter-reuse vs market-fork entanglement.
### A3 Evidence lineage impact
[ASSESSMENT] compatibility: medium. run-id content-addressed inputs include unit-scope, market-bound family isolates runs per market.
[ASSESSMENT] migration cost: existing BTCSpot runs need rename-or-quarantine notes; HD-7 collision handling overlaps.
[ASSESSMENT] governance risk: cross-market predecessor edges disappear; all historical H03 refs need per-item notes.
### A4 Candidate-Certification impact
[FACT] formation requires definition.source_hypothesis_ref == qual.hypothesis_ref; certification binds candidate_id + run + hypothesis.
[ASSESSMENT] compatibility: high. Market-bound hypothesis_id auto-isolates candidate-cert per market, no formation logic change.
[ASSESSMENT] migration cost: reference renames only.
[ASSESSMENT] governance risk: no lawful carrier for future cross-market comparison without a new family.
### A5 Multi-market expansion
[ASSESSMENT] BTC-Spot, SOL-Futures, ETH-Futures, future markets each get one family. R1-R5 only within same market.
[ASSESSMENT] migration cost: repeated family management per market.
[ASSESSMENT] governance risk: namespace inflation; prefix convention HD-3 C2 becomes mandatory.
### A6 Migration cost summary
- docs: registry definition + RUAC family semantics + H03 notes.
- artifacts: BTCSpot runs rename-or-quarantine; freeze text re-evaluation with HD-2.
- contracts: family field semantic revision needs DEC, not authorized here.
- code enforcement: fake defaults removal still needed; bool-lock check still needed; plus new market-bound check needs DEC.
## Option B: Family x Scope
### B1 Registry impact
[FACT] registry-H03 stays asset-independent family, no definition change.
[ASSESSMENT] compatibility: high. migration cost: zero except HD-5 confirms formal family entry.
[ASSESSMENT] governance risk: bare H03 stays lawful, HD-3 naming rules must constrain occurrence sites.
### B2 ResearchUnit impact
[FACT] Tier1 data_universe + Tier2 triple already family-x-scope; futures draft is direct precedent.
[ASSESSMENT] compatibility: high, zero contract change.
[ASSESSMENT] migration cost: new units need new admission-LOCK-new-run; old runs per HD-4.
[ASSESSMENT] governance risk: Tier1 write error unrecoverable per RUAC s6; admission drafting discipline is the only guard.
### B3 Evidence lineage impact
[ASSESSMENT] compatibility: high. run-evidence already split keys, supports family-x-scope natively.
[ASSESSMENT] migration cost: old fake-lock runs cannot re-anchor, cite-or-rerun per HD-4.
[ASSESSMENT] governance risk: predecessor graph clean but HD-4 must define citation-input-promotion split.
### B4 Candidate-Certification impact
[ASSESSMENT] compatibility: high. No formation-cert logic change; scope carried by unit-scope plus authority grant.
[ASSESSMENT] migration cost: definition symbol-horizon fail-closed plus scope-authority statement needs separate DEC after implementation authorization.
[ASSESSMENT] governance risk: params free text misread as scope creates shadow identity until enforcement lands.
### B5 Multi-market expansion
[ASSESSMENT] one family many units across markets. R1-R5 on triple, market via Tier1.
[ASSESSMENT] migration cost: per market only new unit triple plus new run.
[ASSESSMENT] governance risk: Tier1 template market typo unrecoverable; HD-3 compound naming needed.
### B6 Migration cost summary
- docs: naming spec HD-3 plus old-artifact disposition HD-4.
- artifacts: new unit triples plus new runs; old runs frozen-or-cited per HD-4.
- contracts: zero change.
- code enforcement: remove fake defaults plus lock-authenticity check, both need separate implementation authorization.
## Option C: Other C1-C4 (definitions required before voting)
- C1 scaffold-only: scaffold definition, expiry, reference-break rule, citability.
- C2 market-prefixed: prefix in-identity-and-hash or not, old bare refs lawful or not, prefix authority.
- C3 versioned family: version-vs-scope orthogonality, increment condition, version in R1-R5 key or not.
- C4 migration map: carrier, signer, lineage membership, old-key retention and retrieval.
[ASSESSMENT] compatibility: unevaluable until defined. migration cost: falls to A-side or B-side plus map-maintenance or namespace-governance cost. governance risk: voting without definitions is invalid.
---
# PART 3 - HD-2 Lineage Scenario Analysis
[FACT] SOLFreeze-H03-v1 on disk, git ls-files empty (untracked), no Human Gate record, no admission-LOCK lineage. h03-v1-h03-v1b runs exist but HD-7 deferred.
## Scenario A: Adopt lineage
1. Audit interpretation [ASSESSMENT]: certain = text becomes lawful SOL origin; successors may list parent-predecessor. Future DEC must fix version and scope.
2. Predecessor graph [ASSESSMENT]: certain = one new ancestor genesis node with no parent. Future DEC must define relation to registry-H03.
3. ResearchRun identity [ASSESSMENT]: certain = none automatic; existing runs need rebind-or-rerun, rebind is new identity, needs future DEC.
4. HD-6 impact [ASSESSMENT]: certain = SOL charter gets history, lower charter cost; futures data-funding-risk cost still unevaluated UNKNOWN.
5. Historical handling [FACT]: certain = text must become tracked and frozen; edit is new version. Future DEC fixes landing path and hash.
Needs future DEC: adoption DEC plus ledger row plus HD-6 charter separation.
## Scenario B: Discard lineage
1. Audit interpretation [ASSESSMENT]: certain = text stays reading material forever; future why-two-H03 answer is discarded-draft.
2. Predecessor graph [ASSESSMENT]: certain = SOL line genesis is new admission if chartered, no edge to text.
3. ResearchRun identity [ASSESSMENT]: certain = none; h03-v1-h03-v1b per HD-7 independent of text.
4. HD-6 impact [ASSESSMENT]: certain = SOL charter starts from zero, full cost.
5. Historical handling [FACT]: certain = text kept or archived but never cited; deletion itself needs DEC, default keep.
Needs future DEC: discard-statement DEC if formal plus HD-6 separation.
## Scenario C: Reference-only
1. Audit interpretation [ASSESSMENT]: certain = readable not citable; R-d bars parent-predecessor-lock entry. Future DEC restates constraint.
2. Predecessor graph [ASSESSMENT]: certain = no edge; citation only in audit prose, never machine fields.
3. ResearchRun identity [ASSESSMENT]: certain = none.
4. HD-6 impact [ASSESSMENT]: certain = SOL charter still from zero but discussion cost lower.
5. Historical handling [FACT]: certain = text stays untracked or archived as tracked-reference per future DEC, never ancestor.
Needs future DEC: reference carrier plus constraint restatement.
---
# PART 4 - HD-9 Governance Timing Simulation
Sequences only. No merit ranking.
## Sequence A: HD-9 then HD-1 then HD-2 then D-R4
- failure mode [ASSESSMENT]: waiting-type failure; staffing wait; replication R2-1 scope re-estimate if window expires.
- rollback cost [ASSESSMENT]: zero rollback, nothing written. Expiry re-estimate is docs cost.
- audit complexity [ASSESSMENT]: linear narrative, fewest ledger rows.
- lineage pollution risk [ASSESSMENT]: zero, nothing created means nothing polluted.
## Sequence B: parallel D-R4 draft
- failure mode [ASSESSMENT]: race-type failure; draft Tier1 conflicts with HD-1-HD-2 ruling, draft id scrapped.
- rollback cost [ASSESSMENT]: draft discarded plus per-item clarification if sha leaked; RUAC s7 REJECTED-id analogy applies.
- audit complexity [ASSESSMENT]: dual narrative, ledger needs scrap rows, more noise.
- lineage pollution risk [ASSESSMENT]: medium; contained on paper unless draft sha leaks into shadow引用.
## Sequence C: D-R4 first then ratify
- failure mode [ASSESSMENT]: ratification-type failure; failed ratification voids signature ab initio, Tier1 error unpatchable, scrap-and-rebuild per RUAC s6.
- rollback cost [ASSESSMENT]: full rebuild new-id plus new-prereg plus new-Gate plus new-multiplicity; draft-produced runs re-evaluated per HD-4.
- audit complexity [ASSESSMENT]: reverse narrative, ledger must explain void-signature plus rebuild.
- lineage pollution risk [ASSESSMENT]: high; landed artifact is lineage candidate even if ratification fails, needs explicit quarantine statement.
---
# PART 5 - Decision Dependency Graph
HD-9 controls D-R4 start and HD-1-HD-2 voting order.
HD-1 blocks HD-3 naming, HD-4 disposition, HD-5 registry status.
HD-1 plus HD-2 block HD-6 SOL line. HD-2 alone blocks HD-6.
HD-3 feeds D-R4 unit-id writing. HD-4 feeds D-R4 old-artifact citation. HD-5 feeds D-R4 family entry.
HD-6 new-unit track independent after ruling, BTC track not blocked.
HD-7 DEFERRED until builder audit, then follow-up HD.
HD-8 independent anytime.
D-R4 admission precedes LOCK. LOCK needs Discovery-Hypothesis-R1-R5 then lock.json.
LOCK precedes new runs, evidence, qual, candidate, cert.
Must-first [ASSESSMENT]: HD-9, HD-1, HD-2 in Phase-0. HD-1 and HD-2 no order between them.
Independent [ASSESSMENT]: HD-8 anytime. HD-6 SOL track parallel after ruling.
Deferred-only [ASSESSMENT]: HD-7, LOCK, replication measurement after window plus separate authorization.
D-R4 to LOCK per RUAC s2.3 [FACT]: admission Tier1, Discovery, Hypothesis, Classify R1-R5, LOCK Tier2 plus classification FINAL. Skipping violates Decision A timing.
---
# PART 6 - Remaining Unknowns
1. Future multi-market inevitable or not. [UNKNOWN] undeclared.
2. BTCSpot history runs needed as evidence input or not. [UNKNOWN] business value undecided.
3. SOL line business value data-funding-risk-capacity. [UNKNOWN] unevaluated.
4. Lineage audit objective. [UNKNOWN] undeclared.
5. Signer and ledger-writer responsibility. [UNKNOWN] undecided.
6. Namespace governance strictness HD-3. [UNKNOWN] undecided.
7. h03-v1-h03-v1b collision root cause. [UNKNOWN] HD-7 deferred.
8. Replication window expiry R2-1 re-estimate owner. [UNKNOWN] unassigned.
9. WIP overturn surface on HEAD. [UNKNOWN] WIP unaudited.
End of analysis. No selected_option. No human_decision. No recommendation. No ranking. No winner.
Next action belongs to human chair per HD-9.
