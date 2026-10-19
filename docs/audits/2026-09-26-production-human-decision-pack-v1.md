# SigForge — Production Human Decision Pack v1

> **Type:** Human Governance Decision Pack（供人类逐项回答 APPROVE / REJECT / OPTION A·B·C / MORE EVIDENCE）
> **Date (UTC):** 2026-09-26 · **HEAD:** `1ea5e22cb5bcd813b79db26f0e76b7d6f82b2a07` · branch `master`
> **Inputs（均已存在，未修改）:**
> `docs/audits/2026-09-26-strategy-driven-production-human-gate.md`（最高层审查）·
> `docs/audits/2026-09-26-strategy-driven-live-trading-human-gate.md` ·
> `docs/audits/2026-09-26-final-engineering-convergence.md` ·
> `docs/governance/2026-09-26-measurement-to-candidate-boundary-decision-package.md`
> **Labels:** FACT / UNKNOWN / GOVERNANCE GAP / OPTION / CONSEQUENCE（anti-drift protocol）
> **本轮性质:** READ-ONLY · ZERO-WRITE（唯一写入 = 本文件）
> **本轮不做:** 不修改代码 / schema / configuration / Frozen Zone / governance state；
> 不创建 Candidate / Certification / Authority / StrategyDecision / TradeIntent /
> Production Execution Authorization；不改 REAL_TRADING_ELIGIBLE；不创建 r4；
> 不执行 R8 #8；不做 fresh preview；不下任何订单；无真实资金动作；不 commit；不 push。

---

## 1. 本文件如何使用（给人类读者的说明）

```text
本文件不是设计文档，也不是 implementation plan，更不是 architecture redesign。
它把当前**只能由人类定义**的 16 项生产治理语义整理成可逐项表决的决策包。

每一项 Decision 严格分四层：
  FACT                        仓库中已核实的事实（含 file / symbol 证据）
  UNKNOWN / GOVERNANCE GAP    当前没有既成答案的部分（不得由 agent 代答）
  AVAILABLE DECISION OPTIONS  可供人类选择的语义选项（不含推荐、不含优劣暗示）
  DOWNSTREAM CONSEQUENCES     选每个选项会在哪些边界产生什么后果（不含建议）

本文件不含任何 APPROVE / REJECT / A·B·C 预填；
第 §6 节 Human Decision Worksheet 供人类直接填写。
凡本文件中出现的工程事实（例如 C07 / C08 / Frozen Zone 状态），第 §4 节单独列出，
它们是事实，不是待决事项。
```

---

## 2. 当前基线（本轮重新核验）

```text
FACT HEAD = 1ea5e22cb5bcd813b79db26f0e76b7d6f82b2a07 · master · origin/master ahead 34 / behind 0
FACT staged = 空 · untracked = 11 项（含 .codex/ 与历次审计/治理文档；本轮新增 1 项 = 本文件）·
     本轮 git 变更（tracked）= 0
FACT Frozen Zone（layer5_execution · core/secrets · core/config/binance_env.py ·
     application/live_preflight.py · config/small_live · config/soak_demo）= ZERO-DIFF
FACT git diff --check = clean
FACT REAL_TRADING_ELIGIBLE = FALSE（结构性；见 D8）
FACT Production Strategy Authority registry = config/production/strategy_registry.json
     = {"kind":"production_strategy_registry","version":1,"records":[]}
FACT R8 #8 = NOT EXECUTED（未 reserve / 未 submit / 无 order 端点调用）
FACT Attempt #1–#7 = COMPLETE；valid EconomicSample = 8 / 50；
     aggregate_net_bps = −10.623172；MeasurementQualificationResult = NOT_QUALIFIED
     （snapshot-8 = 582eea6febbaea71f221ef81bc122b46ac7e08c68b23c5c9d2c6b497bc78f34f）
FACT P5 = FAIL_CLOSED（missing 2026-08-31 … 2026-09-03；closed 2026-09-12；
     需新的、人类批准的 day-0）
FACT Production Readiness（P1–P20）：PASS 6 · 语义 PASS 但可达性受限 2 ·
     FAIL 9（P7 · P8 · P11 · P12 · P14 · P15 · P16 · P17 · P18）· HUMAN GATE 2 ·
     PASS 含 UNKNOWN 子项 1
FACT 已登记阻断：TYPE 1 治理 14 项（GB-1…GB-14）· TYPE 2 工程 E-1…E-14 ·
     TYPE 3 证据 E-B1…E-B5（详见 predecessor §20/§21/§22）
FACT 引用符号存在性核验（本轮，全部仍在）：
     form_candidate · EvidencePackage · CertificationDecision · ProductionStrategyAuthority ·
     ProductionStrategyRecord · CanonicalStrategyDefinition · StrategyDecision ·
     ProductionCanonicalTradeIntentGate · build_production_provenance_assembly ·
     ExecutionIntentHandler · ProductionExecutionAuthority · current_readiness_verdict ·
     EconomicSample · EvaluationLedger · EvolutionService · execution_fills ·
     build_sample_from_fills · consume_lifecycle · record_post_trade_closure ·
     produce_canonical_strategy_decision · evaluate_evidence_package
```

---

## 3. Decision 总览（本文件不预填任何选择）

```text
D1  MeasurementResult 是否可以成为 Candidate admission evidence？
D2  Certification 是技术判定，还是 Human Governance Approval？
D3  谁可以授予 Production Strategy Authority？
D4  Authority scope 到底是什么？
D5  StrategyDecision 是什么？谁产生？是否需要批准？
D6  是否正式认定 C07/C08 为唯一 Production Execution Ingress？
D7  Production Execution Authorization 是否必须独立于 Authority？
D8  REAL_TRADING_ELIGIBLE 应当是什么？
D9  EconomicSample 如何确定属于哪个 Production Strategy？
D10 Production Execution Truth → EconomicSample 由谁负责生产？
D11 EconomicSample 谁消费？Evaluation 的 canonical contract 是什么？
D12 Evaluation 如何进入 Evolution？
D13 Evolution Proposal 是否必须经过新的 Certification + Authority？
D14 P5 continuity 是否重新开启 day-0？
D15 是否允许继续 R8 #8？
D16 什么条件必须同时成立，才允许 REAL Mainnet？

全部 16 项当前状态 = PENDING（无任何既成 Human Decision artifact）
FACT 核验（`rtk git ls-files docs` + 名称检索）：
     · 不存在任何名为 *production-decision* / *human-decision-pack* / *approval-artifact*
       的既成决策文件；
     · 已存在的相关决策类文档仅覆盖**其他平面**，与 D1–D16 无关：
       docs/audits/2026-09-15-h-bbo-cd-discovery-start-decision-package/report.md（discovery start）·
       docs/governance/2026-09-23-futures-measurement-gate1-decision-package.md（measurement Gate-1）·
       docs/governance/2026-09-26-measurement-only-qualification-decision.md（measurement-only 适用性）·
       docs/governance/2026-09-26-measurement-qualification-threshold-decision.md（MQ 阈值）·
       docs/governance/2026-09-26-measurement-qualification-aggregate-decision.md（MQ aggregate）·
       docs/governance/2026-09-26-r8-canonical-measurement-decision.md（canonical slippage）·
       docs/governance/2026-09-20-notification-human-gate-decision.md（notification plane）
     · 因此 D1–D16 在仓库中**没有**既成 Human Decision，符合「PENDING」结论
```

---

## 4. 不属于 Human Decision 的内容（FACT / ENGINEERING）

```text
以下为已核实事实，不需要人类决策；列出以免与待决事项混淆：
  FACT  C07  = canonical production admission（production_canonical_gate.py）
  FACT  C07-R = provenance resolver assembly（production_provenance_assembly.py）
  FACT  C08  = canonical execution ingress（execution_handler.py，分类 canonical_ingress）
  FACT  second execution chain = 0（c08_execution_classification 显式分类其余 seam；
        Frozen Zone = ZERO-DIFF）
  FACT  synthetic fill = 0（pipeline._record_fill 在 fill_price 缺失时不落盘）
  FACT  paper→live masquerade = 0（EconomicSample.provenance 区分 PAPER_SIMULATION /
        REAL_EXCHANGE_FILL；economic_producer_gate 拒绝非 REAL_EXCHANGE_FILL 的 COMPLETE 样本）
  FACT  measurement→production shortcut = 0（measurement authorization 与 production
        authority 结构隔离；futures measurement 明示 real_trading_eligible NOT_TOUCHED）
  FACT  certification→live shortcut = 0（CertificationDecision 无 real_trading_eligible 字段）
  FACT  authority→execution shortcut = 0（Authority 不产生 intent；live 仍被 readiness
        不变量 I4 阻断）
  FACT  identity 由内容寻址生成（candidate_id / decision_id / authority_id /
        strategy_decision_id / intent_id / economic_sample_id 均为 canonical payload 指纹）
  FACT  P5 在代码层未被 certification / authority / REAL_TRADING_ELIGIBLE 引用
        （仅 governance_state check 读取）
  FACT  R8 属 measurement plane，与 strategy-driven production 链无代码耦合
  FACT  Evolution 不存在自动生产激活路径（planner 永不映射 Activate；
        evolution_production_activate flag 无消费者）
```

---

## 5. Decisions

### D1 — MeasurementResult 是否可以成为 Candidate admission evidence？

```text
FACT
  · MeasurementQualificationResult 与 claim-plane QualificationResult 是两种不同 contract
    （各自独立模块：contracts/measurement_qualification_result.py 与 contracts/qualification_result.py）
  · form_candidate（application/candidate_formation.py:20）只接受 canonical claim-plane
    QualificationResult，且要求 qualification_status == "QUALIFIED"
    + 存储态逐字节一致 + verifier 通过 + strategy_definition.source_hypothesis_ref 匹配
    + evidence identity exact-one 绑定
  · R8 当前：valid samples 8 / 50 · aggregate_net_bps −10.623172 · NOT_QUALIFIED
  · 既有治理文字：CHG-057 §5「Candidate = NOT FORMED for measurement-only units」；
    FORBIDDEN-SHORTCUTS #5「Mainnet round trip replaces alpha qualification」被列为禁止
  · 既有决策包：docs/governance/2026-09-26-measurement-to-candidate-boundary-decision-package.md
    已列出 Q1–Q6 与 PATH α（独立 MeasurementCandidate）/ β（加法扩展 Candidate）/ γ（维持现状）

UNKNOWN / GOVERNANCE GAP
  · measurement-only qualification 是否具备 Candidate 语义，未定义
  · 若具备：Candidate 的 canonical admission evidence 由哪些分量构成，未定义
  · 若不具备：measurement 结论的最终去处（仅停留在 qualification 层？）未定义
  · 与 FORBIDDEN-SHORTCUTS #5 的一致性解释未定义（是否构成 shortcut 取决于本决策）

AVAILABLE DECISION OPTIONS（不推荐任何一项）
  Option A  MeasurementQualificationResult 永远不能成为 Candidate admission evidence
  Option B  满足额外条件后可以成为 Candidate admission evidence（额外条件由人类定义）
  Option C  Measurement 仅作 supporting evidence，Candidate admission 仍必须经过
            claim-plane Qualification
  Option D  其他，由 Human 定义

DOWNSTREAM CONSEQUENCES（逐项，不含建议）
  contract impact
    A：无新 contract；claim/measurement 两平面永久分离
    B：需定义 measurement→candidate 的 admission contract（新增或扩展 Candidate 准入）
    C：需定义 supporting evidence 的引用方式（引用而非准入）
  identity impact
    A：Candidate identity 不变
    B：Candidate 需承载 qualification_plane 或 measurement qualification 引用
      （是否进入 canonical_payload ⇒ 是否改变身份，由本决策的后续设计决定）
    C：Candidate identity 不变；measurement 反映为附注引用
  qualification impact
    A：measurement qualification 只服务于 measurement 结论
    B：measurement qualification 成为准入分量之一
    C：measurement qualification 不进入准入判定
  candidate formation impact
    A：form_candidate 不变（仍只接受 claim-plane QUALIFIED）
    B：form_candidate 需要新的准入分支（本阶段不实现）
    C：form_candidate 不变
  certification impact
    A：Certification 只接受 claim-plane 谱系
    B：需另行定义 measurement 谱系候选能否进入 Certification（D2 的输入）
    C：Certification 输入增加 supporting reference 的解析要求
  historical artifact impact
    全部选项：R8 历史 EconomicSample / QualificationResult / snapshot 不得修改；
    当前 R8 无论如何判定都不合格（8/50 · −10.62 bps），历史事实保持不变
```

### D2 — Certification 是技术判定，还是 Human Governance Approval？

```text
FACT
  · CertificationDecision（contracts/certification_decision.py:13）字段：
    candidate_id · research_run_id · hypothesis_id ·
    decision ∈ {CERTIFIED, NOT_CERTIFIED, INVALID} · decision_reason · criteria_results ·
    evidence_fingerprint · certification_rules_version · decision_id · decision_fingerprint ·
    decision_timestamp_utc · certification_input_fingerprint
  · 该 contract 不含 approver_identity / approved_at / scope / approval lifecycle
  · evaluate_evidence_package（application/research_certification.py:225）为确定性判定；
    其注释明确「从 ledger 的 alpha_validation 行解析 evidence_type，never producer self-attestation」
  · operator 入口仅一个：`python -m sigforge.cli.admin certification-decide --package <file>
    --out <file>`（cli/admin.py:100-111 · 1370）→ DecisionStore.write(decision, out)
  · 该命令不记录审批身份；阈值 22 bps / n ≥ 50 由 config/governance.yaml 固定，
    改动需 Human Gate + Change Ledger

UNKNOWN / GOVERNANCE GAP
  · CERTIFIED 是否等于「人类批准」未定义
  · 是否需要独立 approval artifact（approver_identity / approved_at / candidate_id /
    evidence_fingerprint / decision_id / scope）未定义
  · Certification 工件的 canonical 存放根未由代码固定（CLI --out 无默认；trade 路径用
    DecisionStore.default() = cwd 递归；canonical 图用 data/canonical/certification_decisions）

AVAILABLE DECISION OPTIONS（不推荐任何一项）
  Option A  CertificationDecision 本身就是最终治理批准（运行命令即批准）
  Option B  CertificationDecision = technical determination；另有 CertificationApproval artifact
  Option C  technical decision + explicit approval 两层并存（二者都必须存在）
  Option D  其他，由 Human 定义

DOWNSTREAM CONSEQUENCES（不含建议）
  contract impact
    A：无新 contract；certification-decide 命令的语义成为治理行为（但无身份记录）
    B：新增 approval artifact contract（字段由人类定义）
    C：保留 CertificationDecision 并新增 approval artifact；两者关系需定义
  identity impact
    A：decision_id 即唯一身份；审批者不可追溯
    B/C：approval 需自身 identity（内容寻址或显式 id），并与 decision_id / evidence_fingerprint 绑定
  qualification impact
    全部选项：不影响 claim/measurement qualification 语义
  candidate formation impact
    全部选项：不影响 Candidate formation
  certification impact
    A：CertificationDecision 是唯一权威记录
    B/C：Certification 的权威拆分为「判定」与「批准」两部分，需定义谁可写入 approval
  historical artifact impact
    全部选项：已有认证工件不得改写；若引入 approval 层，历史 decision 的 approval 状态
    需由人类定义（UNKNOWN，不得回填）
  ⚠ 平面不可混淆（FACT）：
    CERTIFIED ≠ human approved（当前无审批记录）
    CERTIFIED ≠ Production Authority（Authority 需独立 grant + 窗口 + granted_by）
    CERTIFIED ≠ REAL_TRADING_ELIGIBLE（后者结构性 FALSE，见 D8）
```

### D3 — 谁可以授予 Production Strategy Authority？

```text
FACT
  · 授予入口：application/production_strategy_authority.py::ProductionStrategyAuthority.grant
    （要求 granted_by 非空字符串；decision == CERTIFIED；candidate_id / hypothesis_id 匹配；
     strategy_identity / strategy_version 匹配；decision_id 与 fingerprint 篡改检测）
  · 持久化：application/production_strategy_registry.py（append-only）
    record 自带 authority_id（内容指纹）· status ∈ {ACTIVE, SUPERSEDED, REVOKED} ·
    effective_from / expires_at（均必须显式、UTC、非倒置）· granted_by
  · 当前 registry = {"records":[]}（未授予任何 ACTIVE）
  · 唯一 src 调用者 = application/foundation_assembly.py::assemble_foundation（offline 组装器），
    而该函数仅被 tests/ 调用 ⇒ **无 operator 入口**（E-3）
  · 既有治理文字：constitution §F 把「Production boundary（production code）」列为 TYPE F
    需要 Human Gate；roadmap PHASE G 把 production enablement 列为独立 Human Gate；
    roadmap PHASE H 要求 Strategy Handoff 有 approval

UNKNOWN / GOVERNANCE GAP
  · 谁有权执行 grant（operator / strategy owner / governance role / 多方可否决）未定义
  · granted_by 的取值域与身份来源（人名？角色？系统身份？）未定义
  · granted_at 在 contract 中不存在（仅有 created_at_utc / updated_at_utc = 写入时刻）⇒
    「人类批准时刻」是否必须独立记录未定义
  · 多方审批（若有）如何表达、如何防止单方授予，未定义

AVAILABLE DECISION OPTIONS（不推荐任何一项）
  Option A  operator（单一操作者即可授予）
  Option B  strategy owner（策略属主授予）
  Option C  governance role（特定治理角色授予）
  Option D  multi-party approval（N 方会签）
  Option E  其他，由 Human 定义

DOWNSTREAM CONSEQUENCES（不含建议）
  A：授予门槛最低；需定义「operator 身份」如何被记录与核验（E-3 的实现前置）
  B：需定义 strategy owner 的判定方式与其与 Candidate/Authority 的关系
  C：需定义 governance role 的枚举、授予条件与轮换
  D：需定义会签人数、集合、次序、失败处理；实现面显著扩大
  全部选项共同后果：
    · 均需新增 operator 入口（E-3），否则无法执行
    · 均不影响 D4 的 scope 语义（scope 独立于「谁授予」）
    · 均不改变「CERTIFIED 是 grant 的前置」（代码强制）
```

### D4 — Authority scope 到底是什么？

```text
FACT
  · 现有 ProductionStrategyRecord 已含：strategy_identity · strategy_version ·
    candidate_id · certification_decision_ref / fingerprint · evidence_fingerprint ·
    effective_from · expires_at · granted_by · status · authority_id
  · 现有 record **不含**：decision_scope / symbol_scope / direction_scope /
    capital_scope / maximum_notional / risk_scope / maximum_loss / execution_scope /
    account scope / venue scope / HITL requirement / protection / flatten / rollback /
    attempt_cap（E-4）
  · 现状中的替代载体：strategy_definition.parameters（含 symbol 等）· Candidate.symbol ·
    ExecutionPipeline 的 risk limits（Frozen）· risk budget sizing
  · 既有治理文字：roadmap PHASE G「Enabling production because the pilot looked good」
    被列为禁止；constitution §D 要求任何 missing / unknown / ambiguous 一律 BLOCK

UNKNOWN / GOVERNANCE GAP
  · Authority 究竟授权到什么范围，未定义；因此无法判定一次执行是否「在授权内」
  · 单 symbol 授权与全 USDT-M 授权目前无法被区分（record 无 symbol 维度）
  · scope 与 strategy_definition.parameters / Candidate.symbol / 执行层 risk limits 的
    权威关系未定义（谁是最终判据）
  · scope 是否必须 fail-closed（缺失即拒）未定义（按 §26 判为 NOT READY，但需人类确认）

AVAILABLE DECISION OPTIONS（维度清单，逐维由人类选择是否纳入与取值方式）
  strategy scope          （单个 strategy_identity+version / 更大范围）
  candidate scope         （绑定单一 candidate_id / 更大范围）
  symbol scope            （单一 symbol / allowlist / 全部 USDT-M）★
  direction scope         （仅 long / 仅 short / 两者）
  capital scope           （可用资金上限口径）
  maximum notional        （单笔或累计名义上限）
  risk scope              （risk budget / leverage / position limits 的引用方式）
  maximum loss            （最大允许损失）
  execution mode          （是否限定 execution 类型 / order type）
  time window             （生效窗口）
  attempt cap             （次数上限）
  account scope           （FUT-ACCT-SCOPE-1 等账户范围）
  venue scope             （venue / market type）
  HITL requirement        （是否强制逐笔人工确认）
  protection              （stop / take profit 的强制要求）
  flatten                 （平仓程序）
  rollback                （回滚程序）
  expiry                  （是否独立于有效窗口）
  ★ 关键区分（FACT 层面已可断言）：
    「这个策略可以交易 SOLUSDT」与「这个策略可以交易所有 USDT-M Futures」
    在现有 record 中**无法表达差异**（两者都只表现为 strategy_identity + version）

DOWNSTREAM CONSEQUENCES（不含建议）
  若人类要求 scope：
    · contract impact：ProductionStrategyRecord 需扩展（E-4）；扩展方式（新字段 /
      独立 scope 对象 / 引用外部 scope artifact）需另定
    · identity impact：authority_id 的内容指纹 payload 会变化 ⇒
      **既有 authority_id 的生成规则将改变**（当前 registry 为空，无历史 record 受影响；
       但该变化本身属身份语义变更，需要 Human Gate 记录）
    · consumer impact：C07-R / foundation resolver / strategy_decision adapter 需要读取并校验 scope
    · fail-closed 要求：scope 缺失时是否拒绝（按 constitution §D 为是，但需人类确认）
  若人类不要求 scope（维持现 contract）：
    · Authority 的授权范围将只能通过 strategy_definition / Candidate / 执行层 limits 间接推断，
      不存在单一权威判据 ⇒ 与 constitution §D 的 fail-closed 原则存在张力，需人类明确接受或拒绝
  所有选项：historical artifact impact = 0（当前无已授予 record；历史 measurement 授权不受影响）
```

### D5 — StrategyDecision 是什么？谁产生？是否需要批准？

```text
FACT
  · contract：application/strategy_engine/contract.py::StrategyDecision（:146）
    生产 producer 要求（production_strategy_decision.py::produce_canonical_strategy_decision）：
      authority_id · candidate_id · certification_decision_ref + fingerprint ·
      strategy_identity · strategy_version · expiry · confidence · position_size ·
      risk_budget_pct · stop_distance_pct · take_profit_pct 全部非空
  · C06 adapter 只接受 action ∈ {OPEN_LONG, OPEN_SHORT}，direction 必须与 action 一致，
    expiry 必须晚于 now；且必须能反向解析到完整 foundation 图
  · strategy_decision_id = canonical payload 指纹；StrategyDecisionStore append-only
  · 生产 producer 仅测试可达（tests/test_production_strategy_decision.py）（E-5）
  · `sf trade --strategy-decision-id`（cli/trade.py:379）要求已存在的 decision id，
    但 CLI/API 无任何创建命令（E-6）
  · 既有治理文字：roadmap PHASE I 禁止「external script producing LONG/SHORT」
    与「executor deciding direction」

UNKNOWN / GOVERNANCE GAP
  · StrategyDecision 的治理性质未定义：策略意图？治理批准？execution authorization？
    仅 execution instruction？
  · 谁产生（strategy engine？operator？governance role？）未定义
  · 是否需要人工批准、是否需要绑定 market context、是否一次性、是否允许重复，未定义
  · expiry 的语义（策略有效窗 vs 决策有效窗）未定义
  · 与 StrategyDefinition 参数的关系（decision 可否偏离 definition 参数）未定义

AVAILABLE DECISION OPTIONS（不推荐任何一项）
  Option A  StrategyDecision = 研究结论（不构成执行意图）
  Option B  StrategyDecision = 生产执行决策（本身即执行意图）
  Option C  StrategyDecision = 研究结论到生产执行之间的 canonical decision（中间物）
  Option D  其他，由 Human 定义
  （另有独立子问题：是否需要人工批准 / 是否需要 Authority / 是否一次性）

DOWNSTREAM CONSEQUENCES（不含建议）
  A：C06 adapter 目前的语义（action ∈ 开多/开空 + expiry + position_size）将被重新解释为
     「研究结论」⇒ 与 intent_source=STRATEGY_DECISION 的执行含义存在张力，需一并定义
  B：现 contract 基本匹配；仍需定义产生主体、批准要求与重复/一次性语义
  C：需要定义中间物的身份与批准点，并说明 C06 消费的是哪一层
  D：由人类定义，本文件不预设
  全部选项共同后果：
    · 均需解决 E-5 / E-6（producer 无 operator 入口 / 无创建命令），否则该层不可用
    · 均不改变「StrategyDecision ≠ Authority」这一既有代码事实
      （StrategyDecision 必须引用 authority_id 且 authority 必须 ACTIVE）
```

### D6 — 是否正式认定 C07/C08 为唯一 Production Execution Ingress？

```text
FACT
  · C07 = application/production_canonical_gate.py::ProductionCanonicalTradeIntentGate.validate
    （拒绝：非 TradeIntent / source != STRATEGY_DECISION / provenance 非 canonical /
     intent_id 被篡改 / resolver 缺失 / 反向解析失败）
  · C07-R = application/production_provenance_assembly.py::build_production_provenance_assembly
  · C08 = application/execution_handler.py::ExecutionIntentHandler
    （c08_execution_classification 记为 canonical_ingress）
  · C07 的强制范围 = mode ∈ {live, testnet}（factory._publish_trade_intent）
  · Frozen Zone = ZERO-DIFF；second execution chain = 0（既有分类证据）
  · 特殊点：trade_service 在 c08_execution_classification 中被记为 legacy_noncanonical，
    但 `sf trade --strategy-decision-id` 当前**实际调用**它
    （trade_service.TradeService._trade_from_canonical_production_decision → 调用
     resolve_canonical_production_intent 与 _publish_trade_intent → 最终进入 handler）

UNKNOWN / GOVERNANCE GAP
  · 「唯一生产入口」的正式认定未作出（当前只是分类事实，不是治理裁定）
  · legacy_noncanonical 的 trade_service 作为 operator 可达路径如何处置，未定义
  · architecture classification 与 actual operator reachability 的差异如何治理，未定义

AVAILABLE DECISION OPTIONS（不推荐任何一项）
  Option A  正式认定 C07/C08 为唯一生产入口
  Option B  保留 legacy_noncanonical 作为过渡（并定义过渡条件与退出条件）
  Option C  彻底移除 legacy caller
  Option D  其他，由 Human 定义

DOWNSTREAM CONSEQUENCES（不含建议）
  A：需要一个明确的「唯一入口」治理声明；此后任何非 C07/C08 路径都必须被视为违规
  B：需定义过渡期起止、过渡期内哪些 seam 允许被调用、以及如何防止过渡变成常态
  C：需评估移除 trade_service 对 CLI/既有调用面的影响（本阶段不实现；属 E-6 的解决方向之一）
  全部选项共同后果：不影响 C07/C08 的既有代码语义；只影响「是否被正式认定为唯一入口」
```

### D7 — Production Execution Authorization 是否必须独立于 Production Strategy Authority？

```text
FACT
  · 当前 production 侧**不存在** execution authorization artifact
    （E-7；repository-wide 检索 authorization / maximum_notional / capital limit /
     risk limit / attempt_cap / flatten procedure / rollback procedure 的命中全部在
     measurement 平面）
  · measurement 侧存在完整同类 contract：
    contracts/bootstrap_measurement.py（maximum_notional / maximum_capital / attempt_cap …）·
    application/futures_declaration_measurement.py（window / symbol_allowlist / direction /
      concurrency / valid_sample_target / BBO policy / supersedes）
  · measurement authorization 与 production authority 已结构隔离（无 import 关系；
    futures measurement 明示 real_trading_eligible = NOT_TOUCHED）
  · 既有治理文字：constitution §F 把「Trading authorization」列为 TYPE H（需 explicit Human Gate）；
    roadmap PHASE F 要求「explicit trading authorization」与「Human authorization recorded」

UNKNOWN / GOVERNANCE GAP
  · Production Execution Authorization 是否存在（是否必须独立 artifact），未定义
  · 其字段集未定义（下列仅为候选）
  · 其与 Authority / StrategyDecision / R8 measurement authorization 的关系未定义
  · 其有效期、次数上限、失败处理、撤销方式未定义
  · 谁批准、需要何种 artifact 证据，未定义

AVAILABLE DECISION OPTIONS（不推荐任何一项）
  Model A  Production Strategy Authority 本身包含 execution authorization scope
           （不新增独立 artifact）
  Model B  Production Strategy Authority + 独立 Production Execution Authorization
           （新增 artifact）
  Model C  其他，由 Human 定义

候选字段（§11 明确：仅为 decision schema 候选，本阶段不得写入任何 contract）
  authorization_id · strategy_authority_id · strategy_decision_scope · symbol · side ·
  order_type · notional · maximum_capital · risk_limit · maximum_loss · execution_window ·
  attempt_cap · HITL requirement · stop / protection · flatten procedure ·
  rollback procedure · account scope · venue scope · approved_by · approved_at · expires_at

DOWNSTREAM CONSEQUENCES（不含建议）
  选择 Model A（并入 Authority）
    受影响边界：D4（scope 必须承载执行参数）· D8（REAL_TRADING_ELIGIBLE 可只依赖 Authority）
    需要：扩展 Authority record（E-4 范畴），扩展其 scope 语义与校验点
    风险面（FACT 层面）：Authority 同时表达「有资格执行该策略」与「本次允许真实资金」，
      两者失效条件不同（策略失效 vs 资金/风险/窗口失效）
  选择 Model B（独立 artifact）
    受影响边界：需新增 contract + producer + store + consumer + 撤销路径
      （producer 归属见 D10；consumer 至少为 C08 / readiness / 审计）
    需要：定义字段集、有效期、撤销、与 Authority / StrategyDecision 的绑定方式
    风险面（FACT 层面）：artifact 数量增加 ⇒ 需要额外的 canonical root 与一致性校验
  选择 Model C：由 Human 定义，本文件不预设
  全部选项：
    · 均不得借用 measurement authorization（结构隔离为既有事实）
    · 均不改变 Frozen Zone
    · 均需解决「谁批准 + 如何证明」（D2/D3 同源问题）
```

### D8 — REAL_TRADING_ELIGIBLE 应当是什么？

```text
FACT
  · 当前值 = FALSE；实现方式：application/readiness/small_live_readiness.py:72
    current_readiness_verdict() → evaluate_small_live_readiness(SmallLiveReadinessState())
    （33 项 capability 全部默认 False ⇒ eligible 恒为 False）
  · 无 producer / setter / registry / CLI / env 可提供真实 readiness state（E-8）
  · 强制点：application/cross_state_invariant.py::snapshot_from_app
    → readiness_ready = current_readiness_verdict().eligible
    → 不变量 I4「LIVE ⇒ readiness ready」⇒ live intent 发布被 I6 fail-closed 拒绝
  · 平面分离（既有事实）：Certification ≠ REAL_TRADING_ELIGIBLE；
    Authority ≠ REAL_TRADING_ELIGIBLE；Measurement authorization ≠ REAL_TRADING_ELIGIBLE
  · governance_state 检查：real_trading_eligible = true 而无 certified candidate 会报 finding

UNKNOWN / GOVERNANCE GAP
  · 它应当在语义上是什么（治理状态 / 派生能力 / 显式批准 / 运行时 readiness / 复合谓词）未定义
  · 谁可以使其为 true、依据什么、是否需 expiry、是否可自动恢复 FALSE，未定义
  · 哪些条件必须同时满足（Certification / Authority / Execution Authorization / P5 /
    Economic closure / 其他）未定义

AVAILABLE DECISION OPTIONS（不推荐任何一项；可组合，组合方式由人类定义）
  Model A  Governance state（由治理决定置位）
  Model B  Derived capability（由既有能力状态推导）
  Model C  Explicit approval（由显式批准 artifact 置位）
  Model D  Runtime readiness（由运行时 readiness 证据置位）
  Model E  Composite predicate（上述多者的合取 / 组合）
  Model F  其他，由 Human 定义

DOWNSTREAM CONSEQUENCES（逐问，不含建议）
  谁可以使它为 true？
    A：治理角色（需定义角色与记录方式）
    B：无人类直接置位；由代码从能力状态推导（需定义推导输入与 fail-closed 规则）
    C：approval artifact 的写入者（需定义 artifact contract 与批准人）
    D：运行时证据（需定义证据来源与新鲜度）
    E：以上若干条件的组合（需定义组合逻辑）
  依据什么？
    全部模型都需要明确「证据集」；当前 33 项 capability 是现成的候选清单，
    但没有任何一项有 producer（FACT）
  是否有 expiry / 是否自动恢复 FALSE？
    A/C：需显式定义
    B/D/E：通常需要新鲜度规则（是否自动失效由人类定义）
  哪些条件必须同时满足（候选清单，由人类裁定 REQUIRED / NOT REQUIRED / CONDITIONAL）：
    Certification · Authority · Execution Authorization（D7）· P5（D14）·
    Economic closure（D10/D11）· risk / HITL / account / venue / window · 其他
  全部选项共同后果：
    · 均不改变「当前无法被置为 true」这一事实
    · 均需新增代码（readiness state producer / 校验路径）才能具备开闸能力（E-8）
    · 均禁止通过 env var / CLI 参数 / fixture / local config 绕过（既有事实：
      无 setter；未来实现亦须保持该性质）
```

### D9 — EconomicSample 如何确定属于哪个 Production Strategy？

```text
FACT
  · EconomicSample identity（contracts/economic_sample.py::canonical_payload）=
    lifecycle_identity + research_unit_ref + lock_sha256 + dataset_identity_fingerprint +
    hypothesis_identity_fingerprint + economic_unit_version
    ⇒ **不含** candidate_id / authority_id / strategy_decision_id / strategy_identity
  · Execution Truth 有 trace_id（execution_fills.trace_id = intent.correlation_id）
  · InProcessEventBus.publish 会把事件写入 SQLiteEventStore（event_id 主键 / INSERT OR IGNORE），
    TRADE_INTENT payload 含完整 decision_provenance
  ⇒ 当前唯一可达路径：trace_id → TRADE_INTENT 事件 → decision_provenance → strategy 身份
    （外部关联，不进入 sample 身份；依赖 event store 的持久性）
  · 既有事实：economic_producer_gate 要求 COMPLETE 样本 provenance == REAL_EXCHANGE_FILL

UNKNOWN / GOVERNANCE GAP
  · sample 与 strategy 的归属关系应如何 canonical 表达，未定义
  · 若扩展样本身份：对历史样本的兼容性与迁移方案未定义
  · 若另建绑定契约：绑定契约的 owner / 写入时机 / 校验点未定义

AVAILABLE DECISION OPTIONS（不推荐任何一项）
  Path A  扩展 EconomicSample identity（加入 strategy provenance 分量）
  Path B  保持 EconomicSample identity 不变，另建 canonical StrategySampleBinding /
           StrategyOutcome（绑定 sample_id ↔ strategy 身份）
  Path C  其他 binding contract（由 Human 定义）

DOWNSTREAM CONSEQUENCES（逐项，不含建议）
  identity change
    A：economic_sample_id 的生成规则改变 ⇒ 任何用新规则生成的样本与新身份空间绑定
    B/C：sample 身份不变；新增绑定身份
  migration impact
    A：需明确历史样本（含 R8 8 条与所有 measurement 样本）是否重新物化、
      以何规则物化（FACT：历史 artifact 不得修改 ⇒ 只能新增或旁挂）
    B/C：历史样本无需改动；绑定以新增记录形式建立
  historical sample compatibility
    A：历史 sample 的 id 不满足新规则 ⇒ 需定义「历史 id 是否仍有效」的治理立场
    B/C：完全兼容（历史 id 与内容不变）
  reverse lookup
    A：sample → strategy 直接可读（同一 artifact 内）
    B/C：sample → binding → strategy（一次额外查找；需要 binding 的 canonical 唯一性保证）
  auditability
    A：审计单点、内容更强；但身份语义变更需 Human Gate 记录
    B/C：审计两段式；需要保证绑定不可缺失（缺失即 fail-closed）
  Evaluation impact
    A：Evaluation 可直接从 sample 读取 strategy 归属
    B/C：Evaluation 需解析 binding（D11 的输入之一）
  Evolution impact
    A/B/C：Evolution 都需要 strategy 归属来形成「策略级」反馈；
      归属表达方式不同会影响 Proposal 的粒度（strategy 级 vs 样本级）
  ⚠ 不因「A 看起来简单」而预设选择（§13 明确）
```

### D10 — Production Execution Truth → EconomicSample 由谁负责生产？

```text
FACT
  · measurement 平面已有生产链：
    application/economic_lifecycle.py::build_sample_from_fills（:214，纯函数）·
    application/lifecycle_consumption.py::consume_lifecycle（:837，成本权威化 +
    account scope + certification track）· application/bootstrap_evidence.py
    （measurement 证据发布）· scripts/bm_edge_futures_*.py（campaign 驱动）
  · production 平面：无 canonical driver（E-9）；
    layer5_execution/pipeline.py::_mirror_paper_fill_to_bridge 仅 backend == "paper" 生效
  · production 侧真实成交的落点是 Repository/OMS（execution_fills 含 HG12-C provenance：
    venue_trade_id / venue_filled_at / fee_source / arrival_bbo_observation_id /
    arrival_bbo_received_at / arrival_slippage_bps）
  · 既有治理文字：HG-11 领域记录了 RECONCILIATION_BOUNDARY（reconciliation 属
    TRADING_SAFETY 平面，不作为 EconomicSample 输入）

UNKNOWN / GOVERNANCE GAP（必须由人类定义）
  · 生产侧 EconomicSample 的 owner 未定义
  · 生成时机未定义（成交即生成？position flat 后？按日批量？其他）
  · 成本分量来源未定义：funding 由谁提供（venue income adapter？）·
    fee 由谁提供（fill store？venue？）· slippage 由谁提供（arrival-BBO 归因？）
  · position flatness 由谁证明（OMS truth？venue truth？对账任务？）
  · FAIL / EXCLUDE / BLOCK 的处理与再入流程未定义
  · 生成失败时是否阻断后续（fail-closed 程度）未定义

AVAILABLE DECISION OPTIONS（owner 候选，不推荐任何一项）
  Option A  Execution Truth closure（由执行真相对账后直接产生）
  Option B  Post-trade closure（扩展既有 application/post_trade_closure.py 的职责）
  Option C  Economic lifecycle service（新增 production 侧生命周期服务）
  Option D  Dedicated production economic closure（独立组件）
  Option E  其他，由 Human 定义

DOWNSTREAM CONSEQUENCES（不含建议）
  A：需要明确「对账完成」的判据与失败回退；与 truth/* 耦合最深
  B：复用既有 closure 入口（已接 canonical ingress 与 confirm 入口，且为 (trace, order) 幂等），
    但需扩展其职责（当前只写 RECONCILIATION + strategy_outcome）
  C：需要新组件边界与调用时机；可能引入新的生命周期概念
  D：边界最清晰，但新增 artifact / store / 调度面最多
  全部选项共同后果：
    · 均需真实执行授权（D7）真实成交才存在 ⇒ 与 D7 存在依赖
    · 均需 D9 的归属方案来决定样本是否携带 strategy 身份
    · 均不得使用 paper / synthetic / backtest 数据充作 production 样本（既有禁止事实）
```

### D11 — EconomicSample 谁消费？Evaluation 的 canonical contract 是什么？

```text
FACT
  · EvaluationLedger 存在：layer7_evolution/ledger.py（SQLite；by_kind(kind)）
    既有 kind：live_alpha · paper_alpha · ft_shadow_alpha · alpha_validation ·
    execution_gap · ops_gate_block · data_gate_block · provenance_block ·
    canonical_provenance_block · strategy_outcome
  · strategy_outcome 的 producer 存在：application/post_trade_closure.py::record_post_trade_closure
    （payload：trace_id / intent_id / candidate_id / strategy_id / order_id /
     exchange_order_id / fill_id / reconciliation_status / experiment_id /
     realized_pnl=None / evaluation_timestamp；按 (correlation_id, order_id) 幂等）
  · canonical consumer **不存在**（E-11）：repository-wide 检索 strategy_outcome 的读取者
    仅 application/first_strategy_round_trip.py 的 M5 校验器，而该校验器自身无 runtime 调用者
  · Evolution 输入 kind 为 live_alpha / paper_alpha 等；其唯一生产者
    layer5_execution/bridge/fill_ingest.py 只在 bridge 有 fills 时工作，
    而 bridge fills 在 native backend 下不被写入（E-9）

UNKNOWN / GOVERNANCE GAP（必须由人类定义）
  · Evaluation 的 canonical input（是 EconomicSample？是 fill？是两者？）未定义
  · Evaluation identity / provenance / aggregation / lifecycle 未定义
  · success / failure 判定、sample sufficiency（n 阈值来自哪个平面）、cost semantics、
    out-of-sample semantics 均未定义
  · 聚合粒度（按 strategy / version / authority / 时间窗 / regime）未定义
  · Evaluation 与 Certification 平面阈值（22 bps / n ≥ 50）的关系未定义
    （既有治理明确禁止跨平面重述）

AVAILABLE DECISION OPTIONS（不推荐任何一项）
  Option A  EconomicSample 为唯一 canonical Evaluation input
  Option B  以 EconomicSample 为输入，另建 EvaluationRecord contract 并写入 EvaluationLedger
  Option C  维持现有 ledger kind（strategy_outcome / live_alpha）并把消费者补齐
  Option D  其他，由 Human 定义

DOWNSTREAM CONSEQUENCES（不含建议）
  A：Evaluation 直接消费样本；需要样本本身携带 sufficient provenance（与 D9 耦合）
  B：新增 EvaluationRecord 契约（identity / provenance / aggregation / lifecycle）；
     ledger 作为存储层；需要定义 sample → record 的映射与去重
  C：不需新契约，但需要定义 kind 语义、消费者归属与「为何同一 trace 会有多种 kind」
  D：由 Human 定义
  全部选项共同后果：
    · 均需解决 E-11（无消费者）
    · 均不得把 measurement 平面的 EconomicSample 直接当作 claim/certification 证据
      （既有跨平面禁止事实）
    · 均不改变「Evaluation ≠ Evolution」（D12 单独决定）
```

### D12 — Evaluation 如何进入 Evolution？

```text
FACT
  · EvolutionService（layer7_evolution/service.py:30）订阅 EventType.OUTCOME，
    用 TradeEvaluator 评估 → 记忆 / 反思 → （flag 打开时）EvolutionPlanner.propose
  · planner 明确 `del optimizer_auto_apply`（注释：must never map to Activate）⇒ 只产出 Proposal
  · 学习/触发面读 EvaluationLedger 的 live_alpha / paper_alpha 等 kind
    （alpha/learning_driver.py · alpha/learning_triggers.py · alpha_feedback_loop.py ·
      bandit/* · online_adaptation.py）
  · evolution_production_activate flag 已定义但无消费者 ⇒ 无自动生产激活
  · 出厂 config：optimizer_dry_run: true（config/sigforge.yaml:185；small_live / soak_demo 同），
    且 EvolutionService 传入 evaluations[-5:] 而 optimizer_min_trades: 50
    ⇒ 自动写 config/sigforge_regime_weights.yaml 的路径在出厂配置下不可达

UNKNOWN / GOVERNANCE GAP（必须由人类定义）
  · Evaluation 进入 Evolution 的 canonical 通道未定义
    （事件驱动的 OUTCOME 订阅？ledger 轮询？显式调度？）
  · 触发条件与去重（同一 evaluation 是否可多次触发）未定义
  · 输入粒度（单样本 / 聚合窗口 / strategy 级）未定义
  · Proposal 的 canonical 持久化位置与身份未定义（EvolutionRegistry 为内存 registry）
  · 谁审阅 Proposal、审阅记录写在哪，未定义

AVAILABLE DECISION OPTIONS（不推荐任何一项）
  Option A  维持事件驱动（OUTCOME 事件 → EvolutionService）
  Option B  改为显式 Evaluation 记录驱动（EvaluationRecord → 反馈任务）
  Option C  两者并存但明确主次与去重规则
  Option D  其他，由 Human 定义

DOWNSTREAM CONSEQUENCES（不含建议）
  A：需解决 native live 不产生 OUTCOME 事件/相关 ledger 行的问题（E-9），
    否则该通道在 production 上无输入
  B：需 D11 先定义 EvaluationRecord；触发改为记录驱动，事件仅作辅助
  C：需定义主次与去重，否则同一结果可能被计算两次
  D：由 Human 定义
  全部选项共同后果：
    · 均不得把 Evaluation 直接接到生产激活（既有禁止事实：Evolution ≠ automatic activation）
    · 均不修改 evolution_production_activate 的既有语义
```

### D13 — Evolution Proposal 是否必须经过新的 Certification + Authority？

```text
FACT
  · roadmap PHASE H 要求 Strategy Handoff 有 approval，
    并禁止「editing the definition after handoff without a new registration」
  · 现有可用的 canonical 动作：`admin strategy-definition-register`（只写 definition catalog，
    注释明示 never writes Production Strategy Authority / never certifies / never makes ACTIVE）
  · 现有 CANONICAL 再认证路径：evaluate_evidence_package → CertificationDecision →
    ProductionStrategyAuthority.grant（均需 E-2 / E-3 / E-5 的入口才能实际执行）
  · 缺失的中段：Proposal → Human Review → 新版本 StrategyDefinition → Certification → Authority
    没有任何 canonical 流程串联（E-13）

UNKNOWN / GOVERNANCE GAP
  · Proposal 被批准后必须走哪些步（新版本登记？强制重新认证？是否可复用既有证据）未定义
  · 「新版本」的判定（definition fingerprint 变化？参数变化？证据变化？）未定义
  · 旧 Authority 的失效方式（SUPERSEDED / REVOKED / 自然到期）未定义
  · Proposal 的批准人、批准记录、否决记录未定义

AVAILABLE DECISION OPTIONS（不推荐任何一项）
  Option A  Proposal → 必须新 Certification + 新 Authority（强制完整再认证）
  Option B  Proposal → 新 Authority（复用既有 Certification，条件另定）
  Option C  Proposal → 仅登记新 StrategyDefinition（不改 Authority）
  Option D  其他，由 Human 定义

DOWNSTREAM CONSEQUENCES（不含建议）
  A：最严格的治理闭环；需要实现完整中段（E-13），并定义旧 Authority 的失效语义
  B：需定义「既有 Certification 仍适用」的判据（证据是否变化、evaluation contract 是否变化）
  C：需说明在 Authority 未更新的情况下新定义如何被使用（可能与 Authority 的
    strategy_identity/version 绑定冲突 —— 代码事实：C06 校验 definition 与 authority 的
    strategy_identity / strategy_version 必须一致）
  D：由 Human 定义
  全部选项共同后果：均不改变「Evolution 不能直接 Activate」的既有事实
```

### D14 — P5 continuity 是否重新开启 day-0？

```text
FACT
  · state file：docs/audits/2026-08-28-p5-continuity/p5_continuity_state.json
    status = P5_FAIL_CLOSED · day0_utc = 2026-08-28 ·
    anchor = 2026-08-28T14:43:25.630246+00:00 ·
    completion_target = 2026-09-04T14:43:25.630246+00:00 ·
    chain_days = 2026-08-28 … 2026-09-03 ·
    qualifying_days = 2026-08-28 / 08-29 / 08-30（3 / 7）·
    missing_days = 2026-08-31 / 2026-09-01 / 2026-09-02 / 2026-09-03 ·
    closed_at_utc = 2026-09-12T03:30:00+00:00 ·
    closure_record = docs/audits/2026-09-12-p5-continuity-closure/report.md
  · rules：no_backfill · no_auto_restart_on_failure · fail_closed_on_any_day_failure ·
    heartbeat_alone_is_not_p5_evidence · verifier_required_before_p5_pass ·
    round_trip_not_authorized · real_trading_not_authorized
  · note：a new chain requires a fresh human-approved day-0
  · 代码引用范围：仅 governance_state check 读取；application / contracts 中无 P5 引用
  · 当前 governance_state = PENDING（两条 pending：p5 chain FAIL_CLOSED +
    post-p5 readiness audit FAIL_CLOSED）

UNKNOWN / GOVERNANCE GAP
  · P5 是否应成为 Production 的前置条件（是否进入 D16 的 REQUIRED 集合）未定义
  · 是否允许 WAIVE（豁免），若允许其范围与后果未定义
  · 新 day-0 的治理形式（批准文件、锚点时刻、证据要求）未定义

AVAILABLE DECISION OPTIONS（不推荐任何一项）
  Option A  APPROVE new chain（开启新的、人类批准的 day-0；不得回填）
  Option B  REJECT（维持 FAIL_CLOSED；不重开）
  Option C  WAIVE（明确豁免；须写明范围、依据与后果）
  Option D  MORE EVIDENCE（先补充判断所需的证据，再决定）

DOWNSTREAM CONSEQUENCES（不含建议）
  A：需要新的批准记录与锚点；随后按既有每日规则积累；history 不得回填；
     governance_state 的 PENDING 语义需相应更新
  B：governance_state 维持 PENDING；若人类同时把 P5 列为 D16 的 REQUIRED，
     则 production 主线在该项上永久不满足
  C：需要显式豁免记录（谁、范围、依据、后果、有效期）；governance_state 检查语义需人类明确
     是否随之调整（不得自行修改检查）
  D：需明确缺少哪类证据（连续 7 天？运营证据？），并说明证据到位后如何复评
```

### D15 — 是否允许继续 R8 #8？

```text
FACT
  · Attempt #8 = NOT EXECUTED（未 reserve / 未 submit / 无 order 端点调用）
  · consumed(R8) = 7 / 55 · unit-wide 12 / 60 · valid EconomicSample = 8 / 50
  · aggregate_net_bps = −10.623172 · MeasurementQualificationResult = NOT_QUALIFIED
  · 阈值与口径已治理物化：HG-MQ-THRESHOLD-2026-09-26（50 / 0 bps，CHG-058）·
    HG-MQ-AGGREGATE-2026-09-26（CHG-059）· HG-R8-CANONICAL-MEASUREMENT-001（CHG-061）
  · 历史：HG-1-SOLUSDT-1 已耗尽（attempt_cap 1 / consumed 1，不可重放）；
    Attempt #1 = ABORTED / CONSUMED · POSITION = FLAT · EconomicSample = NOT PRODUCED
  · R8 属 measurement plane，与 strategy-driven production 链无代码耦合

UNKNOWN / GOVERNANCE GAP
  · 是否继续真实 measurement（新 attempt 或新 declaration）未定义
  · 若继续，是否沿用既有 R8 declaration（cap 55 / target 49）与窗口未定义
  · 若停止，measurement plane 的终态与后续用途未定义

AVAILABLE DECISION OPTIONS（不推荐任何一项）
  Option A  APPROVE（按既有 canonical runner 继续 R8，仅在授权窗口内）
  Option B  REJECT（保持 NOT EXECUTED）
  Option C  MORE EVIDENCE（先补充判断所需信息）
  Option D  其他，由 Human 定义

DOWNSTREAM CONSEQUENCES（不含解释为策略决策）
  A：仅影响 measurement 数据量与 measurement 结论；**不**改变：
     Candidate approval · Certification · Production Authority · REAL Mainnet authorization
     （四者与 measurement 授权结构隔离，为既有事实）
  B：measurement 数据不再增长；R8 保持 NOT_QUALIFIED 终态
  C：需明确缺失信息（例如窗口、资金上限、风险限制、方向复核）
  全部选项共同后果：历史 artifact（Attempt #1–#7 · EconomicSample · 阈值 · declaration）
    一律保持 immutable
```

### D16 — 什么条件必须同时成立，才允许 REAL Mainnet？

```text
FACT（本项是最终治理谓词；下列为当前可识别的候选条件，均不得由 agent 自行判定必需性）

候选条件清单（供人类逐项裁定 REQUIRED / NOT REQUIRED / CONDITIONAL / INDEPENDENT HUMAN GATE）：
  C01 Research provenance（ResearchRun / dataset identity / validation trace）
  C02 Qualification（claim plane 与/或 measurement plane 的关系见 D1）
  C03 Candidate（canonical identity + admission evidence）
  C04 EvidencePackage（canonical sealed package）
  C05 Certification（判定与批准语义见 D2）
  C06 StrategyDefinition（identity / version / fingerprint / parameters）
  C07a Production Strategy Authority（授予人与 scope 见 D3 / D4）
  C08a StrategyDecision（定义与产生主体见 D5）
  C09 TradeIntent（intent_source = STRATEGY_DECISION + provenance v2）
  C10 C07 canonical admission（既有事实 = PASS）
  C11 C08 canonical ingress（既有事实 = PASS）
  C12 Execution Authorization（是否独立见 D7）
  C13 REAL_TRADING_ELIGIBLE（语义见 D8）
  C14 Execution Truth（OMS / venue / reconciliation / flatness）
  C15 EconomicSample（production 侧生产者见 D10；归属见 D9）
  C16 Evaluation（consumer 与契约见 D11）
  C17 Evolution 反馈（通道与再认证见 D12 / D13）
  C18 Risk / HITL / OMS（Frozen 内部；本轮未重跑，见 E-B4）
  C19 Reconciliation（TRADING_SAFETY 平面；与 EconomicSample 输入的关系见 HG-11 既有记录）
  C20 P5 continuity（见 D14）

UNKNOWN / GOVERNANCE GAP
  · 每一项的 REQUIRED / NOT REQUIRED / CONDITIONAL 属性未定义
  · 哪些项需要**独立** Human Gate（而非随本谓词一并批准）未定义
  · 条件之间的合取 / 析取 / 加权关系未定义
  · 若某条件不满足时的行为（拒绝发布 / 降级为 paper / 排队等待）未定义

AVAILABLE DECISION OPTIONS（对人类的三类回答，不预设）
  Option 对每一项："REQUIRED" / "NOT REQUIRED" / "CONDITIONAL（条件由人类补充）" /
                    "需独立 Human Gate"
  Option 对整体谓词：合取（全部 REQUIRED 同时成立）/ 其他逻辑（由人类定义）

DOWNSTREAM CONSEQUENCES（不含建议）
  · 被标为 REQUIRED 的条件将成为 production 主线的阻塞项（缺一即不可 live）
  · 被标为 NOT REQUIRED 的条件不会阻塞 live，但相应风险归属需人类明确
  · 被标为 CONDITIONAL 的条件需同时给出触发条件
  · 被标为「独立 Human Gate」的条件必须在 live 前逐项单独批准（不能并入一次性批准）
  · 全部选项均不改变：REAL_TRADING_ELIGIBLE 当前 = FALSE · 无执行授权 →
    即使谓词被定义，能力实现仍需工程工作（E-7 / E-8 / E-9 等）
  · 明确禁止（本阶段）：任何形式的「至少这些条件即可实盘」的自动化结论
```

---

## 6. Decision Dependency Graph

```text
要求形式（任务给定）：
  D1 → D2 → D3/D4 → D5 → D6 → D7/D8 → D9/D10 → D11 → D12/D13 → D14/D15 → D16

按源码事实核验后的实际关系（不得强行建立依赖）：
```

| 关系 | 类型 | 判据（FACT） |
|---|---|---|
| D1 → D2 | SOFT DEPENDENCY | Certification 的 contract 语义不依赖 D1 的答案；但「存在 Candidate」是认证的实操前置（form_candidate 与 certification 输入均需 Candidate） |
| D2 → D3 | HARD DEPENDENCY | `ProductionStrategyAuthority.grant` 在代码上要求 `decision.decision == "CERTIFIED"` |
| D3 → D4 | SOFT DEPENDENCY | 「谁授予」与「授予什么范围」相互独立；同一授予人可授予任意 scope |
| D4 → D5 | HARD DEPENDENCY | `produce_canonical_strategy_decision` 要求 `authority.status == ACTIVE` 且 candidate_id 匹配；scope 若纳入则必须由 Authority 定义 |
| D5 → D6 | SOFT DEPENDENCY | C07/C08 的代码事实（gate/ingress）不因 D5 的定义改变；但 D5 决定该入口是否存在合法输入 |
| D6 → D7 | INDEPENDENT | Execution Authorization 可独立于「入口认定」定义（两者无代码耦合） |
| D7 → D8 | SOFT DEPENDENCY | 若 D7 选择 Model B（独立授权），则 D8 的谓词需引用该 artifact；若 Model A 则不需要（定义性依赖，非代码强制） |
| D8 → D9/D10 | SOFT DEPENDENCY | REAL_TRADING_ELIGIBLE 的语义决定 Economic closure 是否为其前置；反之 sample 生产不依赖 readiness 定义 |
| D9 → D11 | SOFT DEPENDENCY | Evaluation 契约可先行定义；但「strategy 归属如何表达」依赖 D9 |
| D10 → D11 | HARD DEPENDENCY | 无 production EconomicSample 生产者则 Evaluation 无输入（E-9 / E-11） |
| D11 → D12 | HARD DEPENDENCY | Evolution 反馈需要 Evaluation 输出作为输入（现有输入 kind 无 native live 生产者） |
| D12 → D13 | HARD DEPENDENCY | Proposal 的处置规则依赖反馈通道的语义与粒度 |
| D13 → D2/D3 | HARD DEPENDENCY（条件性） | 若 D13 选择「必须新 Certification + 新 Authority」，则再次触发 D2/D3；若选择复用，则为 SOFT |
| D14 ↔ D15 | INDEPENDENT | P5 与 R8 属不同平面（governance continuity vs measurement），代码上互不引用 |
| D14/D15 → D16 | SOFT DEPENDENCY | 两者是否进入最终 live 谓词完全由 D16 决定（D16 可判其为 NOT REQUIRED） |
| D16 ← D1…D15 | HARD DEPENDENCY | D16 是最终谓词，其内容由其他 15 项的裁定组合而成 |
| D15 ↔ 策略链 | INDEPENDENT | R8 为 measurement plane；`src/sigforge/application` 与 `contracts` 中无 measurement→authority 引用；C08 分类把 measurement 标为 measurement_scope |
| D14 ↔ 策略链 | INDEPENDENT（代码层） | P5 仅被 governance_state check 读取；certification / authority / readiness 均无 P5 引用 |

```text
结论（FACT 层）：任务给定的链式图在「D5 → D6」与「D7 → D8」两点上属于 SOFT，
  在「D14/D15」两点上属 INDEPENDENT；其余按上表为 HARD 或 SOFT。
本文件不据此推导任何实施顺序（顺序选择属人类决定）。
```

---

## 7. Engineering Impact Matrix

| Decision | Engineering Blockers | Contracts | Producers | Stores | Consumers | Frozen Zone | Historical Artifacts |
|---|---|---|---|---|---|---|---|
| D1 Measurement→Candidate | E-1（Candidate formation 无 operator 入口） | 可能新增/扩展 Candidate admission 语义（`contracts/candidate.py` · `candidate_formation.py`） | `form_candidate`（需入口） | `CandidateRegistry` · `CandidateLifecycleStore` | foundation resolver · C07-R | 无关 | r1/r2/r3 · R8 samples · MQ 工件：只读，不得修改 |
| D2 Certification 语义 | E-2（密封包无 runtime 生产者）· E-12（工件根不唯一） | 若选 B/C：新增 approval artifact contract | certification-decide CLI（已有）· 可能的 approval producer | `DecisionStore`（certification_decisions） | Authority grant · trade_service 认证引用校验 | 无关 | 既有 CertificationDecision 不可改写；历史 approval 状态不得回填 |
| D3 谁可授予 Authority | E-3（grant 无 operator 入口） | 可能扩展 granted_by 语义 / granted_at 字段 | `ProductionStrategyAuthority.grant`（需入口） | `config/production/strategy_registry.json`（当前空） | C07-R · strategy decision producer | 无关 | 无既有 record 可受影响 |
| D4 Authority scope | E-4（record 缺 scope 与 granted_at） | `ProductionStrategyRecord` 扩展（新字段 / scope 对象 / 外部引用） | 同 D3 | 同 D3 | C07-R · C06 adapter scope 校验 | 无关 | 无既有 record；authority_id 生成规则变化需 Human Gate 记录 |
| D5 StrategyDecision | E-5 · E-6（producer 仅测试可达 / 无创建命令） | `StrategyDecision`（`strategy_engine/contract.py`）语义重新确认或扩展 | `produce_canonical_strategy_decision`（需入口） | `StrategyDecisionStore`（data/canonical/strategy_decisions.jsonl） | C06 adapter · C07 gate | 无关 | 无既有 decision 可受影响 |
| D6 唯一生产入口 | E-6（trade_service legacy caller） | 无需 contract 变更 | 无 | 无 | C07 · C08 · trade_service | 无关（若选 C 移除 caller，须评估 Frozen 边界影响，本阶段不实现） | 无 |
| D7 Execution Authorization | E-7（artifact 不存在） | 若 Model B：新增 authorization contract（字段集由人类定义） | 新增 producer（D10 同源问题） | 新增 store（canonical root 需人类定） | C08 / readiness / 审计（D8 依赖） | 无关 | measurement authorization 不得被复用/改写 |
| D8 REAL_TRADING_ELIGIBLE | E-8（readiness 无 producer） | 可能新增 readiness state / 谓词 contract | 新增 producer（33 项能力证据绑定） | 可能新增 store | `cross_state_invariant`（I4/I6）· C08 路径 | 无关 | `data/*/readiness` 类历史文件只读 |
| D9 sample↔strategy 归属 | E-10（sample identity 无 strategy provenance） | Path A：改 `contracts/economic_sample.py`；Path B：新增 binding contract | 依路径：sample producer 或 binding producer | 依路径：sample store 或 binding store | Evaluation（D11）· 审计 | 无关 | **关键**：R8 8 条样本与全部历史样本不得修改（A 需定义历史 id 立场） |
| D10 sample 生产者 | E-9（production 无 driver） | 复用既有 `economic_lifecycle` / `lifecycle_consumption` 语义 | 依 owner 选项（A/B/C/D） | 依 owner 选项 | D11 | 无关 | measurement 侧样本与其生产记录不得改写 |
| D11 Evaluation 契约 | E-11（无 consumer） | 可能新增 `EvaluationRecord` contract 或扩展 ledger kind 语义 | 新增/扩展 evaluation producer | `EvaluationLedger`（sigforge_evaluation.db） | Evolution（D12） | 无关 | 既有 ledger 行不得修改 |
| D12 Evaluation→Evolution 通道 | E-9（native live 无输入）· E-13（闭环缺失） | 可能新增反馈 contract | `EvolutionService` / 反馈任务 | `EvolutionRegistry`（内存）· ledger | Human Review（待定义） | 无关 | 既有 evaluation 行只读 |
| D13 Proposal 再认证 | E-13 | 复用 Certification / Authority contract | 需串联流程（新版本登记 → 认证 → 授权） | `strategy_definitions.jsonl` · registry | Authority / C07-R | 无关 | 既有 definition catalog 只追加，不改旧条目 |
| D14 P5 重开 | 无（治理项） | 无 | 无（既有 daily check 机制） | `p5_continuity_state.json`（新 chain 需新文件/新锚点，不得改历史） | governance_state check | 无关 | **禁止**回填/修改历史 continuity |
| D15 R8 #8 | 无（治理项） | 无（declaration 已物化） | scripts/bm_edge_futures_* | attempt ledger · evidence.jsonl | measurement 结论 | 无关 | Attempt #1–#7 · EconomicSample · 阈值工件 immutable |
| D16 最终 live 谓词 | 汇总 E-7 / E-8 / E-9 / E-11 / E-13 等 | 取决于被标为 REQUIRED 的条件 | 取决于条件 | 取决于条件 | C08 · readiness · 审计 | 无关 | 全部历史 artifact 只读 |

```text
一旦确定即可直接解除的工程阻断（映射，仅陈述事实关系，不含优先级建议）：
  D1  → 可解除/收敛 E-1（若要求 claim-plane 路径，仍需 operator 入口）
  D2  → 可解除/收敛 E-2 · E-12
  D3  → 可解除/收敛 E-3
  D4  → 可解除/收敛 E-4
  D5  → 可解除/收敛 E-5 · E-6
  D6  → 可解除/收敛 E-6（若选择移除 legacy caller）
  D7  → 可解除/收敛 E-7
  D8  → 可解除/收敛 E-8
  D9  → 可解除/收敛 E-10
  D10 → 可解除/收敛 E-9
  D11 → 可解除/收敛 E-11
  D12/D13 → 可解除/收敛 E-13
  D14/D15 → 不解除任何 E-*（治理项）
  E-14（event store 治理）· E-B2 · E-B3 未被任何单一 Decision 覆盖：
      它们需要额外的证据/治理决定（不在 D1–D16 内），本文件只登记
```

---

## 8. Human Decision Worksheet（可直接复制填写）

```text
D1 = PENDING
Human Decision:
Notes:

D2 = PENDING
Human Decision:
Notes:

D3 = PENDING
Human Decision:
Notes:

D4 = PENDING
Human Decision:
Notes:

D5 = PENDING
Human Decision:
Notes:

D6 = PENDING
Human Decision:
Notes:

D7 = PENDING
Human Decision:
Notes:

D8 = PENDING
Human Decision:
Notes:

D9 = PENDING
Human Decision:
Notes:

D10 = PENDING
Human Decision:
Notes:

D11 = PENDING
Human Decision:
Notes:

D12 = PENDING
Human Decision:
Notes:

D13 = PENDING
Human Decision:
Notes:

D14 = PENDING
Human Decision:
Notes:

D15 = PENDING
Human Decision:
Notes:

D16 = PENDING
Human Decision:
Notes:

额外登记（不属 D1–D16，但需人类裁定是否处理）：
E-14 / E-B2  event store 是否为 canonical 审计源？是否需备份 / 保留 / 恢复治理？
E-B3        是否需要 producer attestation（以证明 artifact 非手写）？
E-B4        Frozen Zone（Policy / Risk / HITL / OMS）逐段运行态验证是否要求？
E-B5        production 侧 BBO / funding 归因证据是否要求？
```

---

## 9. Verification（本轮只读核验结果）

```text
FACT git status：本轮 git 变更 = 0；唯一新增 = 本文件（untracked）
FACT git diff --check = clean
FACT Frozen Zone = ZERO-DIFF（layer5_execution · core/secrets · core/config/binance_env.py ·
     application/live_preflight.py · config/small_live · config/soak_demo）
FACT REAL_TRADING_ELIGIBLE = FALSE（未修改）
FACT Production Strategy Authority = EMPTY（config/production/strategy_registry.json 仍为
     {"kind":"production_strategy_registry","version":1,"records":[]}）
FACT R8 #8 = NOT EXECUTED（未 reserve / 未 submit / 无 order 端点调用）
FACT 引用符号存在性核验（本轮实际检索）：form_candidate · EvidencePackage ·
     CertificationDecision · ProductionStrategyAuthority · ProductionStrategyRecord ·
     CanonicalStrategyDefinition · StrategyDecision · ProductionCanonicalTradeIntentGate ·
     build_production_provenance_assembly · ExecutionIntentHandler ·
     ProductionExecutionAuthority · current_readiness_verdict · EconomicSample ·
     EvaluationLedger · EvolutionService · execution_fills · build_sample_from_fills ·
     consume_lifecycle · record_post_trade_closure · produce_canonical_strategy_decision ·
     evaluate_evidence_package —— 全部存在
FACT 未运行 full pytest（本轮为 READ-ONLY；未修改代码，无需回归）
FACT 未发现与既有审计结论冲突的新事实（若发现冲突，按任务要求应 STOP 并报告
     CONFLICT WITH PREVIOUS AUDIT；本轮无此类冲突）
```

---

## 10. STOP 状态

```text
STATE = HUMAN DECISION REQUIRED

No implementation authorized.

No production artifacts created.

No Candidate created.
No Certification created.
No Authority granted.
No StrategyDecision created.
No Production Execution Authorization created.
REAL_TRADING_ELIGIBLE remains FALSE.
R8 #8 remains NOT EXECUTED.
No fresh preview.
No order.
No real-money action.
No commit.
No push.
```

```text
当前阶段定位：
  ENGINEERING = STOP
  GOVERNANCE  = HUMAN DECISION REQUIRED
  REAL_TRADING_ELIGIBLE = FALSE
等待 Human Decision（D1–D16）。
```
