# Research Qualification Governance Decision Pack

> **性质：** 只读治理决策分析；不是治理批准、实现授权或阈值决议。  
> **基线：** `master`，HEAD `1c2b07bc8df15120452469f19beca3a50f01e157`。  
> **工作区：** 存在既有 tracked / untracked WIP。本文只新增本文件；对 HEAD、用户 WIP、代码、contract、threshold、H03 和研究数据均未作改动。  
> **验证范围：** 源码、contract、治理文档、测试定义、tracked H03 工件静态核对；未运行测试。

本报告以 HEAD 中已采纳的治理记录为 canonical authority。工作区中自称已批准、但未进入 HEAD 的决议文本只标为 `WORKTREE-ONLY`，不据此认定治理已生效。`docs/system-knowledge/*` 的 freshness 标注为 HEAD `6068a87`；与本任务相关的较新事实已按当前 HEAD 代码与工件复核。

## 1. Executive Decision Summary

**当前边界：** `RESEARCH_OOS_EDGE` 是方向性 forward-return 测量证据；它不等于 IC evidence、ClaimVerdict 或 Qualification。当前已采纳的 B2 要求 Qualification 在判断 alpha claim 时引用权威 Claim Plane 结果；B3 与 D-1 将 IC claim 的统计量、样本和 cycle 语义与 Certification 分开。不得把 forward returns / bps 伪装成 `ic_series`，也不得令 AlphaEvidence 直接变成 Qualification。

**重要的 HEAD 代码现状：** 旧边界审计未覆盖当前已存在的 EVQ 实现。`produce_event_qualification` 会直接产生共用 `QualificationResult`，以 `claim_status=NOT_APPLICABLE` 运行，并可被 `form_candidate` 接受；兼容性测试用合成 returns / identity 实际覆盖了此路径。它是代码路径，不是已查明的治理授权。其引用的 `event-qualification-human-policy-decision-2026-09-29` 未在 HEAD 或当前 Change Ledger 找到对应决议；当前唯一相关的 Generic Event Qualification 文档是未批准 draft。且 EVQ 将 Long gate 记作 OOS、Short gate 记作 Replication、“诊断有记录”记作 Robustness PASS、“两个方向都评估”记作 Multiplicity PASS，这些不等价于已采纳 Qualification / Claim plane 中相应的语义。

**结论与建议：**

1. **立即有效的保守姿态是 Option A：** `RESEARCH_OOS_EDGE` 保持 Research Evidence；不得把当前 EVQ 路径当作已授权的 canonical alpha Qualification / Candidate 路径使用。
2. **若 SigForge 要以单标的方向收益证据判断 H03 一类方向策略的预测有效性，未来应授权 Directional Return Claim。** 不应为单一策略新造一套独立 Claim → Qualification → Candidate → Certification 治理。
3. **建议的目标架构是有边界的 Option C：** 一个统一、类型化的 Claim Plane；IC 与 Directional Return 是不同 Claim Type，各自保留不可互换的 evidence/statistical policy，共用受治理的 Claim 结果和现有 unit-level Qualification → Candidate → Certification 主链。当前并没有这样完整的通用框架；需要 Human Decision 明确扩展 B2/Claim Plane 的适用范围后才可设计或实现。
4. **H03 governance state = `CONFLICTED`，具体 freeze authority = `UNKNOWN`。** HEAD 中的 H03 registry 仍是旧的 long / trending MA-crossover 描述；tracked `h03-v1b` 工件使用 amended directional-event 语义，但缺少真实 Research Unit LOCK，并与 `h03-v1` 共用 ResearchRun ID；自称 operator-approved 的 freeze 只在工作区，未进 HEAD，且无具名 approver、Human Gate ID 或 Change Ledger 记录。不能代人类选择版本。

## 2. Current Canonical State

### HEAD 中已确立的边界

- **B2 / B3 已采纳。** B2：Qualification 不是 ClaimVerdict 的别名，但判断 alpha claim 时必须引用权威 Claim Plane 结果；不得自造第二套 claim sample / cycle 统计语义。B3：Claim 的 `>=200` IC observations / qualifying cycle × `>=3` cycles，与 Certification `>=50` 为独立、不互代的 plane 门槛。见 `docs/governance/2026-09-research-qualification-and-planes.md` §§2–6。
- **D-1 固定的是 IC observation 口径。** factor IC 每个有效 panel timestamp 一个点；signal IC 每个有效 daily bucket 一个点；`sample_n = len(ic_series)`。D-1 不把 return observation 定义成 IC。见 `docs/governance/KNOWN-AMBIGUITIES.md` 的 D-1 条目。
- **Research Unit 边界在 Admission 时冻结。** RU Admission Contract v1 要求 immutable `claim_boundary`，Tier 2 identity / LOCK 在后续阶段冻结；Qualification、Candidate、Certification 只能引用 post-LOCK identity。该 contract 没有把 `evidence_type` 与 `qualification_route` 定义成通用的 admission 字段。见 `docs/governance/2026-09-research-unit-admission-contract-v1.md` §§2、7–8、11。
- **M2 是 evidence handoff，不是绕过 Claim 的授权。** `ResearchEvidence` 投影自 canonical `ResearchResult`；其 Qualification helper 把 refs 交给现有 producer，但不验证 ClaimVerdict，也没有发现应用层生产调用者。见 M2 决议、`src/sigforge/application/research_evidence_qualification.py:72–89`。
- **Measurement-only 是一个已批准但不同的分支。** 仅适用于 admission 中 `claim_boundary` 为 measurement-only 的 RU；不证明 alpha、IC、OOS robustness / replication，不允许自动形成 Candidate。其 threshold 有独立决议，不能借用于 claim-bearing H03。见 `docs/governance/2026-09-26-measurement-only-qualification-decision.md` §§1–6 和 `docs/governance/2026-09-26-measurement-qualification-threshold-decision.md`。
- **Certification 有独立终审职责。** DEC-CERTAUTH 指定 `evaluate_certification → CertificationDecision` 为唯一 Certification Authority，并将 Qualification、Certification、Production Authority 分开。其 `n>=50` 的统计单位 / CI 方法等语义仍列为 OPEN。见 `docs/governance/2026-09-16-certification-authority-consolidation.md` §§3–11。

### HEAD 中已存在、但治理授权未证实的路径

`src/sigforge/application/event_qualification_policy.py` 自称是 2026-09-29 Human Policy Decision 的 frozen snapshot，列出每方向 `n>=50`、net edge > 0、95% CI、bootstrap 至少 2000、Long AND Short、`conservative_tca` 等。`event_qualification_producer.py` 直接将结果写进共用 `QualificationResult`，Claim fingerprint 为空、Claim status 为 `NOT_APPLICABLE`，再调用 verifier。verifier 允许 Qualified + `NOT_APPLICABLE`；候选兼容性测试证明该结果可通过 Candidate 绑定检查。

但：

- 在 HEAD 的 `docs/governance/`、`docs/audits/` 与 Change Ledger 中未找到该 Human Decision 或 HD-01..08 / HD-07b 的批准记录。**未找到记录不证明仓库外没有审批；当前仓库中的 authority 为 UNKNOWN。**
- 工作区 draft `docs/superpowers/analysis/2026-09-29-generic-event-qualification-contract-v0.md` 明确标为 `DESIGN DRAFT — NOT APPROVED`、Human policy values `UNSET`；其 §12 还声称 QualificationResult 没有 event-compatible `claim_status`。这与 HEAD contract 已包含 `NOT_APPLICABLE`、verifier 已接受它、EVQ producer 已使用它的实现状态不一致。此 draft 是工作区文件，不是批准记录。
- 共用 QualificationResult 模块文档称 Qualified 要求 Claim `CLAIMED`（`qualification_result.py:1–10`），但 schema 允许 `NOT_APPLICABLE`（:68），verifier 接受 `CLAIMED` 或 `NOT_APPLICABLE`（`qualification_result_verifier.py:59–66`）。不能以较宽松的实现验证器代替治理裁定。
- EVQ 将方向分数直接映射到现有四个 Qualification criterion 槽位（`event_qualification_verdict.py:21–33,112–135`），不是只填充了新颖的 return statistic；它已经改变这些槽位在该路径的语义。B2/B3 当前没有批准此映射。

**Human Gate 判定：** D-1 / B2 / B3 / M2 / DEC-CERTAUTH 当前不足以授权新的 Directional Return Claim 或 EVQ direct-Qualification 路径：前四项定义 / 约束现行 IC、Qualification 与 evidence handoff 关系，DEC-CERTAUTH 定义 Certification authority / criteria；均未审批新的 return-claim statistical semantics。若选择 B/C，必须有人类决议明确扩展 B2 / Claim Plane 的范围，或另立一个被授权的治理决策。采取哪种记录形式、是否需要新 Gate ID，应由授权 Human 决定；本分析不创建 Gate ID。若只继续符合 B2 的既有 IC route，则无需为方向性 type 新开 Gate。

因此，早前 VS-02D 中“没有已授权的 AlphaEvidence → Qualification 路径”的**治理结论仍成立**；若把它读成“当前代码不存在直接 Event Qualification 路径”则不准确。本报告同时记录这两个事实。

## 3. Research Evidence Taxonomy

“producer / validator / consumer”按当前实现链描述；“可 Qualification”区分已获治理授权与纯代码可达性。

| Evidence type | Statistical object / `n` 的含义 | Current producer | Validator / binding | Current consumer | Claim? | Qualification status |
|---|---|---|---|---|---|---|
| IC / `ValidationEvidence` | `ic_series`；D-1 的每个 IC observation；Claim 按 OOS cycle 检查样本数 | Validation / alpha-validation evidence producer；IC-series 由有效因子/标签测量形成 | `load_claim_evidence` 验 trace、measured provenance、universe、panel、factor 和样本合理性；`evaluate_claim` 校验 cycles/windows、IC stats 和 policy | `evaluate_claim → ClaimVerdict → QualificationResult` | **有**：现有 IC Claim | **有，且为 B2 的当前授权路线**；仍需合格 RU LOCK、真实 provenance 与适用 criteria |
| `RESEARCH_OOS_EDGE` / `AlphaEvidence` | 方向性 OOS forward returns；`sample_count` 是记录的 return observations，不证明独立样本；派生 `gross/net edge bps` 与 CI | `canonical_research_measurement.py` / measured edge 路径 | Evidence envelope / `EvidenceIdentityV1` 及 trace / run identity 验证；这些验证是 measurement provenance，不是 Claim 判定 | Research Evidence / 有些 EvidencePackage 形状的研究证据使用；另有 EVQ producer 接受 raw return arrays，但该 producer 当前不解析 canonical ResearchEvidence。Certification 的 bound trace 必须声明 `DIRECTIONAL_TRADE_EDGE`，故不能据 package 字段相似性认定 `RESEARCH_OOS_EDGE` trace 已兼容 | **没有已授权的 Directional Return Claim** | 证据本身：可保存 / 研究。EVQ 代码：可产出 shared QualificationResult，但依据未核实且与 B2 及 criterion semantics 有冲突；**当前不得视为已授权 Qualification** |
| Event Qualification output | EVQ 实现中是 Long/Short 各方向 `gross_mean - conservative_tca`、bootstrap CI 与 `n=len(returns)` | `produce_event_qualification`；消费调用方传入的 arrays / identity 字符串 | policy snapshot 精确比对、输入格式检查、shared QualificationResult verifier；当前未通过此处解析 ResearchRun / ResearchEvidence / RU LOCK / raw trace store 来重建这些 arrays 的来源 | shared QualificationResult store；测试覆盖其到 `form_candidate` | 不等于 IC Claim，也不是 `RESEARCH_OOS_EDGE` 自身 | **治理授权未证实**；Criterion 映射不能当成 Qualification contract 的批准 |
| ExecutionTruth | 真实执行事件 / fills；观测计数是执行事实，不是 IC 或研究事件数 | canonical execution / fill recording path | execution ledger、trace 与相关 lifecycle 验证；`hg01_evidence_boundary.py` 对 canonical sequence 的方向性 realized `net_bps` 生成 `DIRECTIONAL_TRADE_EDGE` validation record，是该执行测量路径，不是 `RESEARCH_OOS_EDGE` 转换 | EconomicSample / reconciliation / execution evaluation；Certification binding 要求一致的 measured trace 与 complete economic samples；不是 alpha Claim Plane | **无** | 不证明研究预测有效性；不能用来补出 IC Claim。Measurement-only 有独立、受限 Qualification |
| EconomicSample | 已实现经济样本及其 realized gross / fees / slippage / funding / net bps；每个 sample 的含义由 economic unit 定义 | Economic lifecycle 从 canonical execution / accounting facts 形成 | HG-13 run/sequence binding、样本 identity 与 complete-sample 校验；unknown cost 不等于零 | canonical economic binding / EvidencePackage Certification precondition；measurement-only route | **无** | 可用于已获授权的 measurement-only Qualification；不能倒推成 Research OOS Claim，也不自动形成 Candidate |

相关依据：`claim_evidence.py:36–39,89–232`、`claim_verdict.py:92–105,143–159,252–328`、`hg01_evidence_boundary.py:101–175`、`research_result_adapter.py`、`research_evidence.py`、`evidence_binding.py:327–444`、Measurement-only 决议。

**关键语义：** `RESEARCH_OOS_EDGE` 的数值可以支持未来某个预先定义的 validity proposition，但 evidence artifact 不会因名称含 Alpha、net edge 或 CI 而自动成为 Claim。Research Evidence 回答“测到了什么”；Claim 回答“该测量是否满足冻结 proposition”；Qualification 回答“一个 Research Unit 的 Claim / criteria / identity 是否整体够格”。三者不可折叠。

## 4. Claim Plane Analysis

### 现有 IC Claim 的实际范围

- `ClaimSubmission.claim_type` 目前只允许 `per_regime`、`all`、`cross_regime`、`falsified`（`claim_evidence.py:36–67`）；这是现有 Claim submission 的受限选择，不是已有的跨统计类型 `ClaimType` framework。
- Claim 输入是 `ValidationEvidence.ic_series`。`evaluate_claim` 从每个符合条件的 cycle 取得 IC series，计算 `ic_mean`、`ic_ir`、hit rate、stability、CI 并应用 `ClaimPolicy`（`claim_verdict.py:252–298`）。Verdict status 限于 `CLAIMED / NOT_CLAIMED / INSUFFICIENT / FALSIFIED`（:52–58）。
- 当前 `load_claim_evidence` 要求至少 10 个 panel symbols、210 timestamps、4h panel、factor_id 及其 panel membership（`claim_evidence.py:172–220`）。这反映当前实现是 factor-panel 主导且有明确 cross-sectional 输入门槛；不是任意方向收益向量都可传入的通用 evaluator。
- 但不应把“IC 天生都必须 cross-sectional”说得比依据更强：D-1 另定义 signal IC 为每个有效 daily bucket 一个 observation。准确说法是：factor IC 的 measurement unit 是跨 panel timestamp；现有 Claim loader 仍强制 panel / factor 结构，signal IC 的 D-1 口径尚不等于现有 loader 可接受单标的 return evidence。单标的 Directional Return Evidence 不是 IC；若要把它声称成新的 IC modality，必须有单独定义及授权，不可借名称绕过当前校验。

### 有没有隐藏的通用 Claim framework？

核对了 `docs/`、`src/sigforge/contracts/`、`src/sigforge/application/` 与相关 tests 中的 `claim_type`、`measurement_type`、`evidence_type`、`metric`、`criterion`、`research_result`、`qualification_dimension`、`claim_boundary`。发现的可复用部分是：

- `ClaimSubmission.claim_type` 的有限枚举，但所有选项走当前 IC Claim 管道；
- shared `ClaimVerdict` 四态结果；
- shared QualificationResult 的四个 criterion slots；
- 若干 Evidence / identity / policy fingerprint 模式。

**未发现**已有的跨统计 modality 通用 `ClaimEvidence` + `ClaimEvaluator` + typed `ClaimVerdict` contract。现有名称相似的 ClaimEvidenceSet 仍由 IC Claim loader 产生，不能视为通用框架。通用 Claim framework 是未来 Architecture Decision，不是“打开开关即可扩展”的现成抽象。

## 5. Option A / B / C Comparison

| Dimension | Option A — Evidence only; existing IC Claim required | Option B — one Directional Return Claim | Option C — bounded typed Claim framework |
|---|---|---|---|
| 对现有治理侵入 | 最低；保持 B2 / IC route 原样 | 中等；须新增 return proposition，并明确其与 B2 的关系 | 初期较高；正式把 Claim Plane 定义为多种统计 contract 的共同治理面 |
| 新 Claim semantics | 无新增；但只解决已有 IC 适用的研究问题 | 新增方向收益的 statistical validity proposition | 新增共用类型框架，同时为每种 modality 保留独立规则 |
| Human Gate | 若只走已有 IC 路径，无新增 Gate；H03 edge 仍不能直接资格化 | **必须**有人类决策授权新 type、统计语义与 B2 适用范围 | **必须**有人类决策批准 framework / B2 扩展及首个 type；不能由架构分析替代 |
| Identity | 不新建；沿用现有 Hypothesis / RU / run / evidence identities | 不应新开 per-claim 或 per-strategy namespace；须明确 type / policy 如何绑定现有 identity | 同一原则；共享 population identity 与 type-specific evaluation policy 绑定，不建立 N 套 ID |
| Qualification 复用 | 复用既有 IC `ClaimVerdict → QualificationResult` | 应复用 unit-level QualificationResult；需要决定如何记录新的 Claim 结果与四项 criteria | 同一 shared QualificationResult / Candidate / Certification 链；不可把统一结果误读为统一统计语义 |
| IC 完整性 | 最大程度保留 | 可保留，但必须防止 return 规则进入/稀释 IC ClaimPolicy | 类型隔离的规则下保留 IC；共用流程边界，不共用公式或阈值 |
| 方向策略支持 | 不支持当前单标的 directional returns；除非真实产生满足现有 IC contract 的另一种 evidence | 直接支持一种冻结的 directional-return proposition | 支持；但只批准实际需要的 type，不预建 Forecast / Volatility 等空壳 |
| 多 evidence type 扩展 | 扩展性有限；每种证据若要 Qualification 都得等价回到 IC | 易出现每增加一种 type 再加一套 producer / Gate / criteria 解释 | 用 modality-level type + type-specific evaluator / policy 管理；仍须逐 type 批准 |
| 实现复杂度 | 当前最低；H03 研究效用受限 | 新增一条统计与验证路径，改动范围比通用框架窄 | 当前最高；但避免未来多套并行入口。仅在复用至少两个真实 modality 时才值得做 |
| 治理复杂度 | 低；保留当前 B2 | 单一新增 policy 决策多，但具体边界清晰 | 先要批准框架边界，再批准各 type 的数值语义；不得把 framework approval 当各 type threshold approval |
| 与 Certification 的关系 | 原路线不变 | return Claim 先进入 Qualification；Certification 继续做独立更强的包 / 阈值 / binding 检查 | 一套 Certification 只在其资格引用、证据 package 和经济绑定确实适用于该 type 时复用 |
| 与 22 bps 的关系 | 现行 Certification 22bps 仍只属其 plane | 不得把 `ci_low>0` 或 return claim threshold 当成 22bps；也不得降低/抄用 22bps | 同左；每 type 的 Claim 门与 Certification `ci_low>=22bps` 保持独立 |
| 与 ExecutionTruth 的关系 | 完全分开；研究 Claim 不要求伪造 fills | Return Claim 是研究统计有效性，不等于实际执行成功 | 各 Claim type 都不能冒充 ExecutionTruth |
| 与 EconomicSample 的关系 | Evidence / Claim 不由 EconomicSample 自动构成 | cost-adjusted research return 可作 Claim object，但不是 realized EconomicSample | economic / execution evidence 仍为独立 type / plane，不能作为 alpha Claim 默认输入 |
| 长期扩展性 | 若多个研究目标皆能通过 IC，足够简单；单标的 return 目标则受限 | 对第一个方向类型有效，第二第三种 modality 会产生扩展压力 | 当确有多个 modality 时避免治理复制；过早泛化会先付出框架成本 |
| 当前兼容性 | B2/B3 已授权；当前 H03 证据仍不兼容 IC | 存在 EVQ code prototype，但政策 authority、criterion mapping、provenance binding 未证实 | 当前缺少已批准的跨 modality framework；worktree draft 不是批准，也与实现状态不完全相符 |

### Trade-offs / decision criterion

- 若优先级是“当前不改动已批准治理”，A 是唯一无需新语义的路线；代价是 H03 当前的单标的 return evidence 无法据此 Qualification。
- 若优先级是“让 H03 类方向假设能被检验”，B 是最窄的新 statistical proposition；代价是没有统一扩展约束，后续 type 可能复制治理与消费者规则。
- 若同时要求保持 IC 完整、允许方向策略、避免每个研究风格形成独立 promotion chain，C 符合这些明确 criteria；代价是先要一项显式 architecture / governance decision。可用“只实现 IC 与首个 directional type”的窄范围，不需要泛化所有未来类型。

## 6. Certification Boundary Analysis

### 当前 Certification 真正在检查什么

`EvidencePackage` 将 `net_ci_low_bps`、`sample_count`、`net_edge_bps` 与 QualificationResult reference 等封装进 certification input（`contracts/evidence_package.py:131–216`）。`evaluate_certification` 当前检查：

- 可验证、绑定到 expected RU / hypothesis / evaluation contract 的 QualificationResult reference；缺失 / 不可验证时 qualification-backed criteria 不会 PASS；
- 由 package 机械重算的 evidence / provenance integrity；
- `net_ci_low_bps >= 22`、`sample_count >= 50`、`net_edge_bps > 0`；
- 验证过的 evidence type 为 `DIRECTIONAL_TRADE_EDGE`；
- canonical economic binding precondition；绑定失败则不进入 criteria 评估。见 `research_certification.py:33–42,58–131,287–` 与 `evidence_binding.py:327–444`。

**这不是“IC Claim 的再算一次”，也不代表 22bps 是交易成本。** B2/B3 将 IC `200 × 3 cycles` 与 Certification `50` 明确分开。Certification 的 50 是 package `sample_count`；DEC-CERTAUTH 仍将其统计单位、overlap / purge / autocorrelation、CI method 等列为 OPEN，不能推断它等于独立 trades 或 EconomicSamples。

**22bps 是下限收益证据门槛，不是成本。** `production_contract.py:3–10` 定义 `PRODUCTION_MIN_EDGE_BPS=22.0`、`PRODUCTION_CONSERVATIVE_TCA_BPS=17.0` 两个不同常量；Certification 使用前者作为 `ci_low` 下限。17bps 是 research conservative TCA 假设 / cost basis，不等于 realized execution cost。工作区-only 的 STOP-7 / HG-C1-1 文本进一步自称决议过 cost ownership/carrier，但没有因此成为 HEAD 决议。

**三类成本 / 经济量不得互换：**

| 值 / 对象 | 当前层级与证据 | 不可推导为 |
|---|---|---|
| 17bps | Research 的 conservative cost model / assumption；`RESEARCH_OOS_EDGE` 的某些历史测量用其计算 `net_edge_bps` | realized fees / slippage / funding |
| 22bps | Certification 对 package `net_ci_low_bps` 的 threshold | 交易成本，或 Directional Claim 必须采用的 Claim threshold |
| realized cost / EconomicSample | 真实执行 / accounting measurement 中逐样本 observed economics；缺项是 UNKNOWN / unavailable，不应填零 | research 的 17bps assumption，也不是 Research OOS sample 的自动重算 |

`DIRECTIONAL_TRADE_EDGE` 是 Certification 的验证 evidence-type identity；它不等于 `RESEARCH_OOS_EDGE`。前者在 Economic Edge declaration 中对应 `REAL_EXCHANGE_FILL` / `NET_ECONOMIC_RETURN` / round-trip measurement (`bootstrap_measurement_dataset.py:51–62`)；后者是研究 OOS return statistic。只因两个名字都含 directional / edge，不能合并其身份或 provenance。

### 重复与边界

- Directional Return Claim 若使用 `net edge > 0` + `CI lower > 0`，它是在 Qualification 前证明研究预测命题；Certification 再以 `CI lower >=22bps`、n>=50 等规则作独立的 Certification decision。两层可以有不同门槛，但必须明确对象、n 与 cost provenance；不能让 Certification 的 numeric check替代 Claim。
- 若研究中的 Claim、Qualification 与 Certification 都独立重算同一组 net edge，却没有分清政策 owner，就会出现三层职责重复。Claim 应持有类型化统计有效性 proposition；Qualification 应汇总 Claim + unit criteria + lock；Certification 应依 DEC-CERTAUTH 验证 Qualification / package / threshold / binding；Authority 仍在下一层。
- 当前 EVQ 只测试到 Candidate compatibility，未发现它对 H03 真数据的端到端 Certification 测试。即便 `NOT_APPLICABLE` Qualification reference 结构上可被 verifier 接受，也不代表其符合 B2。H03 `h03-v1b` 的 ResearchRun sequence 目前 `samples=[]`；这份 run 不能满足 canonical economic binding 所需 complete economic samples。

## 7. Research Unit / Admission Boundary

RUAC v1 已把 `claim_boundary`、data universe、failure condition、OOS contract reference、owner / approver / human decision 等列入 Admission immutable boundary；post-LOCK identity 才可被 Qualification / Candidate / Certification 引用。Claim-bearing 与 measurement-only 已有不同边界；measurement-only 不能作为 claim-bearing unit 的事后重标。

若新增 Directional Return Claim，至少需由 Human 决定 admission 是否应提前声明并冻结：

- claim-bearing vs measurement-only；
- evidence modality / statistical proposition；
- qualification route 或被引用的 evaluation contract；
- 单方向还是双方向作为一个 RU、一个 Claim，或两者的独立 identities；
- 同一 RU 中方向、regime、horizon、symbol / market scope 如何成为 population identity，变更后是否新 RU / 新 population。

这些是 Research governance boundary，不应留给实现代码从 artifact 名称或数据内容中猜测。当前 RUAC 已有 `claim_boundary` 和 `oos_contract_ref`，但是否将 `evidence_type` / `qualification_route` 增列为 Admission identity / required field，是新增 governance/schema decision；本报告不添加字段。

## 8. H03 Governance Resolution

**状态：`CONFLICTED`。** 这里的“冲突”是 repository 中并存的 definition / evidence / authority claims 相互不一致；并不表示本报告已替人类选择有效版本。**Freeze 是否被授权的单独判定：`UNKNOWN`。**

| 核查项 | 当前发现 |
|---|---|
| Freeze 是什么 | `docs/governance/2026-09-29-h03-v1-contract-freeze.md`，工作区 untracked 的 research contract freeze；只文本，自称 `operator-authorized` / `FROZEN` |
| 它自称谁批准 | §13 称 `HUMAN APPROVED (operator decision)`；没有具名 approver、decision / Human Gate ID 或有效时间戳 |
| Human Gate | 未找到与该 freeze 绑定的 Human Gate / decision package ID；文档自述不能独立证明审批链 |
| Change Ledger | HEAD 与当前工作区均未找到 H03 / H03-v1 freeze 对应 ledger 行；当前 ledger 有用户本地修改，不予覆盖 |
| Commit / PR / decision record | 文档写 `FROZEN AT HEAD = 49c0181`；该提交存在但不包含 freeze 文件。当前 HEAD tree 也不包含它；未找到绑定它的 PR / adopted decision |
| HEAD 的 H03 definition | `hypothesis_registry.py:80–89` 仍将 H03 描述为 `Trend Following MA Crossover` / `ma_crossover` / long / trending，falsifiable range 为 IC 区间；不是冻结的双向 return contract |
| `req-h03-direct-v1` | `config/research/requirements.jsonl:1` 是 H03 数据 admission requirement（ccxt_ohlcv、provenance、replay、seal、ordering 等）；其 `research_unit_ref` 为 `H03-direct-no-unit`。它不冻结 H03 的 SMA / regime / return / Claim semantics，也不代表 RU LOCK |
| tracked `h03-v1` | `data/foundation_runs/h03-v1/run_manifest.json` 是 H03-v1 event / SOLUSDT Futures / 1h manifest；`measurement_status.json` 表示原定义下 8000 bars 没有 trending crossover，0 Long / Short points，Evidence 未建立 |
| tracked `h03-v1b` | `data/foundation_runs/h03-v1b/run_manifest.json` 使用 amended `H03-v1-amended-25bar`：SMA20/50 EVENT，Long/Short，entry 后一 bar，9-bar measurement horizon，PIT momentum lookback 25 / threshold 0.02 |
| identity / lock / lineage | `h03-v1` 与 `h03-v1b` manifests 复用同一 ResearchRun ID `204d74ee…`，但定义不同。v1b ResearchRun 指向 `H03-direct-no-unit`；对应 `no_unit_lock.json` 明文声明没有 Research Unit LOCK，所带 hash 不得解释成 LOCK |
| 真实 v1b measurement | tracked `alpha_long.json` 是 n=42、net=9.001bps、CI-low=-52.742；`alpha_short.json` 是 n=49、net=18.389bps、CI-low=-50.133。两边 n 均低于 EVQ 源码所列每方向 50，stored CI low 均低于 0；这不是一个已 QUALIFIED 结果 |
| Freeze 自述 vs 工件 | Freeze §10 称当前 v1 PROVENANCE absent；但 tracked v1b 中已有测量文件。其 “provenance absent” 只能谨慎限定到原始 v1 未产出 evidence 的事实，不能覆盖 v1b |
| 更高优先级治理 | Freeze 自列 Accepted ADR / constitution / development constitution / roadmap / prior audits 高于本文；这些优先级声明不补出其自身缺失的审批。HEAD 中没有发现更高优先级 H03-specific 已采纳合同 |

要求 Human 单独决定：ratify / reject / replace 此 freeze；指定 canonical H03 definition/version；确定旧 run / v1b 的历史或可用身份规则；并在任何新 H03 run 之前提供合法 RU Admission + 真正 LOCK。不能用 admission requirement、synthetic Candidate test、文件 hash 或本地 freeze 代替上述裁定。

## 9. Human Decision Register

“状态”列区分 HEAD 已有授权、工作区-only claim、和仍需 Human Decision。分类表示最晚何时必须决定；决策可以在一个有明确逐项答案的 decision package 中完成，但不能用打包隐藏未定语义。

| ID | 事项 / 当前证据 | 分类 | 必须由人决定 / 当前状态 |
|---|---|---|---|
| D1 — Research Evidence taxonomy | `AlphaEvidence`、`ResearchEvidence`、`ValidationEvidence`、EconomicSample 分属不同路径；没有通用 taxonomy | **NEEDED BEFORE QUALIFICATION** | 是否正式分 IC、Directional Return、Forecast、Execution、Economic 等 evidence type；当前不自动采用工作区 draft |
| D2 — Claim taxonomy | B2 是当前 IC Claim 权威；ClaimSubmission 的枚举不是跨 modality framework | **BLOCKING NOW** | 维持 A，还是允许 Directional Return Claim；后者必须有明确 proposition 与 B2 scope amendment / extension |
| D3 — Qualification model | shared QualificationResult 有四 criteria；EVQ 已用 N/A claim 绕过标准 IC producer | **BLOCKING NOW** | Qualification 是否始终为一个 unit-level aggregate；如何接受 typed ClaimVerdict；当前 EVQ / `NOT_APPLICABLE` 是否 authorized。推荐在裁定前不认定 EVQ 是 canonical 路线 |
| D4 — Certification boundary | DEC-CERTAUTH 已指定 Certification Authority 与独立阈值；N=50 统计语义仍 OPEN | **NEEDED BEFORE CERTIFICATION** | 新 Claim/Qualification type 是否能由当前 EvidencePackage + Certification route 使用，且满足 canonical economic binding；不得推断自动兼容 |
| D5 — Research Unit boundary | RUAC v1 已冻结 claim_boundary / oos ref；未定义通用 route field | **BLOCKING NOW（仅新 RU / H03 continuation）** | 新单位在 Admission 是否声明 Claim Type / evidence modality / qualification route；现有单位不得事后重标 |
| D6 — H03 canonical definition | registry、旧 v1、v1b、untracked freeze 定义 / authority 冲突 | **BLOCKING NOW（H03 only）** | H03 v1 是什么定义、哪份证据属于它、v1b 是否有效、哪些 identity 可继续；freeze authority 未证实 |
| D7 — Cost semantics | 17bps research conservative assumption；22bps Certification CI-low threshold；realized costs 是 execution / economic truth；EVQ另调用 `conservative_tca` | **NEEDED BEFORE QUALIFICATION（Directional）** | Return Claim 究竟判 gross/net、用哪项 governed cost carrier / assumption、funding 如何进来；不能将 17 / 22 / realized cost 互换 |
| D8 — Sample semantics | IC `n=len(ic_series)`；return n 是 observations；Cert package count >=50 的 statistical unit 仍 OPEN；EconomicSample count 是 realized sample count | **NEEDED BEFORE QUALIFICATION** | Directional Claim `n` 是何种 event/outcome，重叠 horizon / duplicate events / dependence 如何解释；不得共用一个泛化 n |
| D9 — OOS / cycle semantics | B2 Claim 使用真实 cycle identity 与 cycles；EVQ 只有输入 arrays / direction verdict，无 OOS cycle identity | **NEEDED BEFORE QUALIFICATION** | Directional Claim 需 single OOS window、多个独立 OOS cycles、walk-forward，还是其他既有契约；不能把单次结果映射成 OOS PASS |
| D10 — Robustness / Replication / Multiplicity | Qualification 有三 slots；EVQ 用 stability-recorded / opposite direction / both evaluated 做 PASS | **NEEDED BEFORE QUALIFICATION** | 每项在新 Claim modality 中的实际证据、owner、criterion；方向不自动等于 replication，记录诊断不自动等于 robustness，评估两方向不等于 multiple-testing correction |
| D11 — ResearchResult role | M2 的 ResearchEvidence 是 ResearchResult projection；AlphaEvidence 与 ValidationEvidence 另有 producer / consumers | **FUTURE ARCHITECTURE；Directional 路线在使用前需定证据链** | 四对象 canonical hierarchy、可投影字段、CI 与 sample provenance 的绑定；不能假设 projection 自动保留 Claim 所需字段 |
| D12 — Measurement-only boundary | `HG-MQ-OPTION-A` 与独立 threshold 已采纳；明文排除 claim-bearing RU | **已决定；若要改边界则需新 Human Gate** | 新 H03 / return-claim 不可 relabel 为 measurement-only；只有改变该政策时才重新开决策 |
| D13 — Candidate boundary | `form_candidate` 只接受 QUALIFIED shared QualificationResult + store + EvidenceIdentity / strategy binding；无显式 Qualification-plane discriminator | **NEEDED BEFORE CANDIDATE** | 哪些 qualification route 可形成 Candidate、Candidate provenance 是否须辨识 route；不能仅凭现有 consumer 接受来认定已授权 |
| D14 — Certification compatibility | Certification 要 verified QualificationResult ref / criteria / package / binding；没有发现 EVQ → Certification 人类裁定或实际 H03 验证 | **NEEDED BEFORE CERTIFICATION** | 多种 Claim route 是否可共用单一 CertificationDecision，哪些 type / economic evidence 能通过当前 gate；是否需要特定的资格兼容规则 |
| D15 — Authority boundary | DEC-CERTAUTH 与 system invariant 将 Certification / Production Authority 分开 | **现行默认已确定；未来若改则 before Authority** | 保持只有有效 CERTIFIED + 其余生产 gate 才可授权；本路线不需要新决定，只在请求改变该不变量时另行审批 |

## 10. Minimal Governance Decision Set

以下是**让方向性 Research → Qualification 有机会合法继续**的最小裁定集。它不批准 Candidate / Certification。若 Human 选择 A，第 2 项无需裁定，H03 也不能凭现有 directional return 进入 Qualification。

### DECISION 1 — 选择当前主张路径并裁定 EVQ 的 governance status

- **Question:** `RESEARCH_OOS_EDGE` 仅为 Research Evidence 并必须另有兼容 IC Claim（A），还是允许未来 Directional Return Claim（B/C）？
- **Why:** H03 是单标的方向收益统计，不属于现有 factor-panel IC 输入；当前代码却已有 Claim `NOT_APPLICABLE` 的 direct Qualification 路径。
- **Options:** A；B；C（有边界的 typed Claim Plane，仅 IC + 首个 directional type）。
- **Current evidence:** B2/B3 未授权 EVQ；source 引用的 event Human Decision 与 ledger record 未找到；worktree draft 标记未批准；EVQ 当前 criteria 映射与 Qualification 槽位语义冲突。
- **Recommended default:** 暂时按 A 控制当前运行资格；若研究目标确实是方向收益预测有效性，另行批准 C 的范围（且只批准需要的 directional type）。正式 decision 必须明确 EVQ 当前代码是否暂停作为 canonical path、保留为非权威 prototype 或获有条件认可；本报告不做代码控制。
- **Human decision required:** 是。可作为 B2/Claim Plane 的明文 amendment 或新治理 decision；是否开新 Gate ID 由授权 Human 决定，本报告不创建 ID。

### DECISION 2 — 只有选择 B/C 时，逐项冻结 Directional Claim contract semantics

- **Question:** claim proposition 具体统计什么，以什么证据 / cost / population / replication / multiplicity 规则判定？
- **Why:** 当前 EVQ 的实现值不能代替缺失的权威决议；其 n=50、bootstrap CI、Long AND Short 与 criterion mapping 均是代码事实，不等于已批准政策。
- **Options:** Human 为每项给明示值 / 引用已有 approved contract；不适用项须明确写 `NOT_APPLICABLE` 的理由和消费者语义，不能默认为 PASS。
- **Current evidence:** 以下 inventory；Certification 22bps / n50 与 Claim Plane 200×3 各自不能被抄用或重释。
- **Recommended default:** 不沿用 EVQ 的硬编码值，除非 Human 逐项确认；统计语义和值由相同 Human decision 明确批准。
- **Human decision required:** 是；确认后才可开展新 contract / implementation slice。

| Contract item | Must be decided (not designed here) | Current implementation / limitation |
|---|---|---|
| Statistical object | mean / median / net / gross / other proposition；是单方向分别 claim 还是组合 proposition | EVQ 当前是 mean gross returns 减 cost 得 net edge；不表示已选定 |
| Cost model | research assumption、claim rule、Certification threshold、Execution measurement 中谁拥有 cost；是否消费 governed carrier | EVQ 调 `conservative_tca`；17bps 与 EVQ 动态 conservative TCA 不可默认等同；22bps 是 CI-low gate，不是 cost |
| Sample definition | `n` 所计对象、去重、重叠 forward horizon 与 serial dependence 的解释 | EVQ `n=len(returns)`；没有通过该入口验证 sample independence；Cert n50 统计语义为 OPEN |
| CI / significance | estimator / confidence / threshold / multiple-sided decision semantics | EVQ source 用 two-sided 95% circular block bootstrap 且要求 lower > 0；没有找到批准记录 |
| OOS | 单 OOS、多个 cycles、walk-forward、cycle provenance / split | 当前 EVQ producer 不消费 Claim Plane cycle boundaries |
| Robustness | 参数、regime、cost、时间或其他稳定性 proposition | 当前 split-half diagnostic 是 diagnostic-only，却被映射为 `robustness=PASS` |
| Replication | 时间 / dataset / symbol / market 等独立 replication | 当前 EVQ 将 Short 映射到 `replication`；独立性未被证明 |
| Multiplicity | 已尝试策略/方向/参数的登记与校正、owner / gate | 当前 EVQ 将“两方向均已评估”映射到 PASS；不等于 multiplicity correction |
| Direction aggregation | LONG + SHORT 的 AND / OR / separate claim / separate RU，以及失败与不足状态 | 当前 policy 是 AND；H03 freeze 自述两方向独立，需 Human 对齐 |
| Evidence / identity binding | 数组从哪个 canonical Evidence / Run / RU 来、refs 与 fingerprints 如何验证 | 当前 EVQ producer 收 `evidence_fingerprint` 和 identity strings，不在该函数内解析原始 EvidenceStore / Run / lock |
| Policy identity | approved decision ref、版本 / fingerprint、阈值变更是否重评 | EVQ 把未找到的 decision ref 写入 evidence_refs；需人类裁定 authority |
| Result mapping | common ClaimVerdict status 与 Qualification 的哪些 criteria 可 PASS、FAIL、NOT_RUN / N/A | 当前 Qualification schema / module docstring / verifier 存在语义分歧；需先有裁定 |

### DECISION 3 — H03 canonical definition 与身份 / lineage 裁定

- **Question:** 该冻结文件是否被有权 Human 批准；当前有效的 H03 语义、版本边界与 artifact lineage 是什么？
- **Why:** 当前定义、evidence 和 claimed freeze 不一致；v1 与 v1b 重用 ResearchRun ID，且无合法 RU LOCK。
- **Options:** ratify 并补齐可审计 authority / ledger / lineage；reject 并将 v1b 保持为未采纳 research artifact；或由 Human 另行裁决 canonical replacement / historical treatment。
- **Current evidence:** §8 表格；`req-h03-direct-v1` 只证明 data admission requirement，不是 semantic freeze。
- **Recommended default:** 对任何新 H03 Qualification 维持 hold；先由 Human 明确 canonical version，再 Admission / LOCK；不追认工作区文件、不 retroactively rebind。
- **Human decision required:** 是，限 H03；若不再推进 H03，可延期但不得把当前 v1b 当作已 frozen / qualification-eligible。

Candidate 和 Certification 的决策（D13/D14）留到相应阶段，不作为本次 Research → Qualification 的先决批准；但未决期间不得用兼容测试偷渡 Promotion。

## 11. Recommended Governance Route

```text
当前有效控制
RESEARCH_OOS_EDGE / AlphaEvidence
        ↓
Research Evidence / provenance only
        ├── 已有真实、兼容 IC evidence → 现行 Claim Plane (B2 / D-1)
        │                                  ↓
        │                         ClaimVerdict → Qualification
        └── H03 directional returns → HOLD；不得映射为 IC / 直接 Qualification

Human 批准后若要支持方向性研究
Directional Return Evidence
        ↓  类型专属统计 proposition / evaluator / policy / evidence binding
统一 Claim Plane（IC type 与 Directional Return type 不互换）
        ↓  common, provenance-bound Claim result
既有 unit-level QualificationResult
        ↓  先经单独 Human 决定 Candidate route
现有 Candidate → CertificationDecision
        ↓  EvidencePackage + 当前 Certification gates + canonical economic binding
既有 CERTIFIED-only Production Authority
```

这是**治理建议，不是 implementation approval**。通用框架应在 Claim Type / measurement modality 层，而非 `H03Claim`、`BreakoutClaim`、`MeanReversionClaim` 各开一套：共用 Claim result identity、population / evidence / policy provenance、status 与审计机制；由每个已批准 type 拥有独立 statistical contract。不能共用 IC 公式或通过统一接口抹掉类型差异。只在有第二个真实 modality 需要共享治理时实现共享框架，不提前创建 Forecast / Volatility 等未使用 type。

新 Directional Return Claim 应是对现有研究证据的另一种 validity evaluation，不应重命名或就地改写 `RESEARCH_OOS_EDGE`，也不应把 Qualification 当 Claim。是否复用当前 `ClaimVerdict` contract 或只复用其通用字段 / store，是 Human / architecture decision；当前没有足够证据宣称可直接扩展而不改变 B2 / contract。

## 12. Explicit Non-Goals / Forbidden Shortcuts

本 slice 不允许、也未执行：

- `window_returns → ic_series`；
- `edge_bps → IC`，或伪造 `factor_id` / panel / universe / cycle；
- 用 `INSUFFICIENT` 冒充成功完成 Claim admission；
- 降低、复制或跨 plane 使用 17bps、22bps、200×3、n50；
- 改写 n 的语义，或将 return observations、IC observations、fills、EconomicSamples 合并成同一 `n`；
- 静默采纳 H03 freeze、把 no-unit-lock hash 当 Research Unit LOCK，或用同一 ResearchRun ID 重定义新合同；
- 新建 Claim / qualification / identity namespace 或 H03-specific schema；
- 未经 gate 创建 Human Gate；或把代码里的 `human_decision_ref` 当作审批凭证；
- 绕过 Claim，直接从 AlphaEvidence / ResearchEvidence 形成 claim-bearing Qualification；
- 把当前 EVQ 四 criteria proxy mapping 当作已批准治理；
- 用 ExecutionTruth 证明 Research Claim；用 EconomicSample 倒改历史 Research Evidence；
- 从 Qualification 自动获得 Candidate / Certification / Production Authority；
- 下单、改变真实资金状态、commit 或 push。

## 13. What Can Continue Without Governance

- 对已有获批 research route 进行只读审计、保全数据、验证 run / evidence / identity provenance；或在遵循已冻结 RU Admission / LOCK、现行 IC contract 与真实数据来源的前提下继续现有 IC research。
- 对已有 claim-bearing RU，继续按当前 B2 / D-1 Claim Plane 取得 IC evidence、真实 cycle provenance 与 verdict；不需为 D-return 问题修改 IC policy。
- 在已批准 measurement-only RU 范围内继续 measurement-only 采集 / Qualification，使用其独立阈值和限制；这不自动支持 alpha Claim、Candidate 或 Certification。
- 对已通过合法 Qualification / Candidate 路线的既有 package，按现有 Certification 决议继续验证其绑定与 criteria；不将结果外推到 EVQ 或 H03。
- 只读比较现有 H03 artifacts、复核 hashes / source lineage、整理需要 Human 回答的 decision package。
- EVQ 可作为源码 / contract 的审计对象；在治理决议前不能将“代码可运行 / Candidate test passed”叙述成“canonical route 已批准”。

## 14. What Is Blocked

- `RESEARCH_OOS_EDGE → existing IC Claim → QUALIFIED`：其统计对象不相容；不得转换或构造缺失的 IC 数据。
- `RESEARCH_OOS_EDGE → EVQ shared QualificationResult → Candidate` 作为已授权 canonical alpha route：Human Decision / B2 relation 未查明；EVQ criteria 的含义冲突；producer 的当前 input binding 也不足以仅凭代码证明 raw arrays 对应于真实 H03 Research Evidence。
- H03 v1b 的 Qualification / Candidate / Certification：H03 freeze authority 与 canonical contract 冲突未决；no-unit-lock 声明、同 ID 不同语义 lineage、Long n=42 / Short n=49、stored CI lows 为负，均不支持“当前证据已通过 EVQ”。
- 把测得的 Research edge 或 Event Qualification 直接当 `DIRECTIONAL_TRADE_EDGE` / 已实现 execution economics / economic binding。
- 任何新的 Directional Return Claim / 新 type Qualification / Candidate / Certification path 的 implementation，直到相应 Human Decision 有可核实的权威记录。

这不阻止不相关的 production execution mainline；Research gates 的状态不能被外推为生产执行前置条件（system knowledge doc 41）。本报告讨论的是 Research → Qualification → Candidate → Certification authority，不扩张至 OMS / Binance。

## 15. Final Recommendation

### Q1 — `RESEARCH_OOS_EDGE` 的位置

**继续作为 Research Evidence；不能直接进入 Qualification。** 对只需现有 cross-sectional / signal IC validity 的研究，按 A 走真实兼容 IC Claim。对 H03 这类单标的方向 return proposition，SigForge 的目标若是证明“方向收益统计具有冻结的预测有效性”，则未来确实需要独立的 Directional Return Claim；这是一项新的、尚待批准的 Claim 语义，不是 Evidence artifact 的隐含属性。

### Q2 — Directional Return Claim 如何与现有 planes 共存

采用 C 的受限目标：一个类型化 Claim governance / result framework，IC 与 Directional Return 各持其 statistical contract，身份、policy、evidence provenance 可审计但不可互换；一个 Research Unit-level QualificationResult 汇总被授权的 Claim 与 OOS / robustness / replication / multiplicity 等 criteria；Candidate 只消费经过核验的 Qualified result；Certification 仍是 Qualification 之后的独立终审，并执行自身 package、`22bps / n>=50 / net>0`、evidence type 和 canonical economic binding；只有现有 CERTIFIED + production gates 才能进入 Production Authority。当前 EVQ 的 N/A status 与 criterion slot 语义必须先有 Human ruling，不能借测试兼容性作为批准。

### Q3 — Claim Type 以外还要 Human 决定什么

最早阻塞的事项是：EVQ 代码的 authority / `NOT_APPLICABLE` / criterion mapping；Directional type 的 statistic、cost、sample、CI、OOS cycles、robustness、replication、multiplicity、direction aggregation 与 population binding；以及 H03 的 canonical contract、freeze authority、RU Admission / LOCK / run identity lineage。Candidate 可接收的 Qualification 类型须在形成 Candidate 前裁定；与 Certification 的兼容性须在提交 Certification 前裁定。Measurement-only、B2/B3 的 IC/Certification plane separation、Certification authority 的既有原则继续有效，不应被本次新建路线顺手重写。

**Decision posture:** 对当前 H03 directional evidence 保持 `RESEARCH QUALIFICATION = BLOCKED PENDING HUMAN GOVERNANCE`；对其他满足已批准 IC route 的 Research Unit 不作封锁；本报告不批准 Option B/C，不授权修改代码或阈值。下一步等待 Human 对 §10 的三个最小决策包作出选择。
