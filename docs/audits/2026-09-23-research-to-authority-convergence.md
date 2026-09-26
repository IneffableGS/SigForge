# SigForge Research → Authority → Real-Live Convergence

日期：2026-09-23  
结论：`STATE C — BLOCKED AT RESEARCH PROVENANCE`

本轮只做 Research canonical materialization 的聚焦核验。未生成
`ResearchResult`、`ResearchEvidence`、`QualificationResult`、Candidate、
Certification、Production Authority 或 StrategyDecision；未修改 Frozen Zone、
`REAL_TRADING_ELIGIBLE` 或 Binance/Mainnet 状态。

## 1. Baseline

```text
HEAD = e458222b53bb6f26913bd720153457ba437afb7e
Branch = master
HEAD...origin/master = 3 0
M2 = CLOSED
C06 = CLOSED / IMPLEMENTED
C07-R = CLOSED / VERIFIED
C08 = AUTHORIZED / IMPLEMENTED
REAL_TRADING_ELIGIBLE = FALSE
Frozen Zone = 0 diff
config/production/strategy_registry.json records = []
```

工作区存在既有 modified/untracked 内容。本轮没有执行 `reset`、`restore`、
`clean`、`stash`、删除未知文件、`commit` 或 `push`。

## 2. Research artifact inventory

### 最完整的候选：BM-EDGE-ROUNDTRIP-1

发现的真实研究绑定位于：

```text
docs/research/BM-EDGE-ROUNDTRIP-1/
```

已存在并可相互核对的内容：

```text
research_unit_ref = BM-EDGE-ROUNDTRIP-1
research_unit_identity_sha256 = 8381501d...e64e3f
research_unit_lock_sha256 = 3718e08f...356ee2
research_run_id = 3f9266c3...7618372
run_fingerprint = 1c60a656...cd75c94
dataset_identity_fingerprint = 14031bc8...3febec7
measurement procedure = bm-economic-edge-roundtrip-v1
hypothesis mapping = BM-EDGE-RT-1 → BM-EDGE-ROUNDTRIP-V1
measurement scope = BTC/USDT, ETH/USDT
valid sample target = 50
```

但其自身明确写明：

```text
run_kind = RESEARCH_DECLARATION
sequence_status = NOT_PERSISTED_PENDING_REAL_SAMPLES
```

当前没有与该 `research_run_id` 对应的 canonical `ResearchRun` +
`CanonicalSequence`，没有 validation trace、sample-bearing sequence、returns
artifact 或 measured result payload。`data/bootstrap_measurement/` 仅有人工批准
的 authorization，没有 measurement/fill/sample 记录可供无损转换。

因此该资产是“研究绑定与测量准备就绪”，不是可消费的 `ResearchResult`。

### RG-05 v2

```text
docs/research/rg-05/research_unit_lock.json
data/rg05_v2_research/research_results.json
```

该资产具有 preregistration/dataset fingerprint 与 18-cell 结果，但正式报告明确：

```text
QUALIFICATION = NO CELL QUALIFIED (0 of 18)
CERTIFICATION = NOT RUN
EvidencePackage = absent
```

它没有 canonical `ResearchRun`/validation trace pair，且不能把旧结果包装成新的
canonical identity。

### H-XSEC、OI-only 及其他历史研究产物

这些产物包含历史 preregistration、dataset 或结果报告，但存在以下至少一项：

```text
未执行/样本不足
旧版报告 schema
无 canonical ResearchRun
无 canonical validation trace
无可验证 measured result identity
明确 NOT_QUALIFIED / NOT_CERTIFIED
```

仓库唯一命名为 `certification_decision.json` 的 H-XSEC 文件仍是旧报告格式，
`CertificationDecision` canonical 校验缺少 9 个必填字段，且内容为
`final_state = NOT_CERTIFIED`。

## 3. Canonicalization result

只读 store 扫描结果：

```text
ResearchResultStore(data):
  JSON candidates = 85,365
  canonical ResearchResult = 0

ResearchRunStore(data):
  JSON candidates = 85,365
  canonical ResearchRun/Sequence pairs = 0

ResearchEvidenceStore(data):
  JSON candidates = 85,365
  canonical ResearchEvidence = 0

QualificationResultStore:
  qualification_result.json files = 0
```

结论：

```text
CANONICAL PROVENANCE PRESENT = NO
LOSSLESS RESEARCHRESULT MATERIALIZATION = NO
LEGACY IDENTITY GUESSING = FORBIDDEN
```

不能使用以下任何替代关系：

```text
filename / timestamp / report name / run declaration
→ ResearchResult ID

trace / hypothesis / window / historical AlphaEvidence
→ canonical ResearchResult
```

## 4. Mainline status

```text
Research = historical assets present; canonical runtime result absent
ResearchResult = MISSING
ResearchEvidence = MISSING
Qualification = MISSING
Candidate = MISSING
EvidencePackage = MISSING
Certification = MISSING
Production Strategy Authority = EMPTY
StrategyDecision = MISSING
TradeIntent = NOT REACHED
C07 = WIRED / FAIL-CLOSED
C08 = WIRED / FAIL-CLOSED
ExecutionPipeline / Policy / Risk / HITL / OMS = contract present, not reached by canonical artifact
Binance = no order
Execution Truth = NOT REACHED
EconomicSample = NOT REACHED
Evaluation / Evolution = NOT REACHED
REAL_TRADING_ELIGIBLE = FALSE
```

由于不存在可消费的 `ResearchResult`，不能进入 ResearchEvidence 或
Qualification，更不能形成 Candidate、Certification 或 Authority。

## 5. Verification evidence

本轮仅执行与 Research provenance 直接相关的只读核验：

```text
ResearchResult/ResearchEvidence/ResearchRun store inventory = PASS (0 canonical matches)
BM-EDGE binding/lock/dataset/hypothesis cross-check = PASS
RG-05 result report qualification status = NOT QUALIFIED
H-XSEC certification artifact schema check = INVALID / NOT_CERTIFIED
```

既有边界验证保持有效：

```text
83 passed
96 passed
19 governance passed
compileall = PASS
git diff --check = PASS
Frozen Zone = 0 diff
Full pytest = INCONCLUSIVE
```

## 6. Required human input

```text
STOP — HUMAN INPUT REQUIRED AT RESEARCH PROVENANCE
```

必须由人类提供或明确选择以下之一：

1. 一条已经包含真实 `ResearchRun`、`CanonicalSequence`、validation trace、
   dataset identity、measurement payload、producer provenance 和稳定 identity
   的研究结果；或
2. 明确批准并启动 `BM-EDGE-ROUNDTRIP-1` 的真实测量阶段，补齐真实样本与
   sequence artifact。该动作涉及人工测量授权、HITL 和真实交易环境，不能由本轮
   自动启动。

在获得上述输入前，不得：

```text
生成 synthetic ResearchResult
生成 QualificationResult
形成 Candidate
批准 Certification
授予 Production Strategy Authority
生成 StrategyDecision
开启 live_confirmation
发送 Binance/Mainnet 订单
```

一旦提供完整 canonical provenance，下一步可以自动执行：

```text
ResearchResult → ResearchEvidence → existing Qualification producer
→ Qualification validation → existing form_candidate()
```

并在首次需要 Certification approval 或 Authority grant 时再次停止进入对应
Human Gate。


---

## 2026-09-25 update pointer

本记录保持原样（append-only）。后续事实：

- `docs/audits/2026-09-25-drc01-identity-provenance-trace.md`（三字段 canonical provenance 溯源：仓内不存在）
- `docs/audits/2026-09-25-drc01-declaration-verification.md`（2026-09-25 Human 新声明 EXECUTION_ECONOMIC_EDGE_FUTURES_ROUNDTRIP / EXECUTION_ECONOMIC_EDGE_FUTURES / v1 → mapping_fingerprint 1399e22d… ≠ 工件声明值 186f2cde… ⇒ CASE B MISMATCH，未注册）

---

# ADDENDUM 3 — 2026-09-26 · T4 REMEDIATION → RESEARCH → AUTHORITY → MAINNET DECISION FULL CONVERGENCE

> **Type:** Human-Gate stop record（本轮只读核验 + 定向验证；未创建任何 canonical artifact）
> **Date (UTC):** 2026-09-26 · **HEAD:** `3339c10bba856c574ba0b635d6b3ac327cbdf764`（本轮未变）
> **Language:** 简体中文 · 标记 FACT / BLOCKED / NOT REACHED
> **Terminal state:** `STATE B — STOP — HUMAN GATE`
> 上文三份记录（原记录 + ADDENDUM 1 + ADDENDUM 2）均保持原样，未被改写（append-only）。
> 前置：`docs/audits/2026-09-26-bm-edge-futures-original-dataset-recovery.md`（STATE B 恢复审计）、
> `docs/audits/2026-09-26-bm-edge-futures-t4-remediation-human-gate.md`（STATE D 决定包）

## 1. Real Git Baseline（本轮重新实测）

```text
FACT HEAD = 3339c10bba856c574ba0b635d6b3ac327cbdf764
     （"docs(research): record dataset-identity binding blocked on contract extension"）
FACT branch master · origin divergence = ahead 28 / behind 0 · staged 0 · unstaged 0
FACT untracked（既有，本轮未触碰）= .codex/ ·
     docs/audits/2026-09-25-hg1-fresh-preview-blocker.md ·
     docs/audits/2026-09-25-hg1-real-measurement.md ·
     docs/audits/2026-09-26-bm-edge-futures-original-dataset-recovery.md ·
     docs/audits/2026-09-26-bm-edge-futures-t4-remediation-human-gate.md ·
     docs/research/BM-EDGE-FUTURES-ROUNDTRIP-1/declarations/hg1-solusdt-roundtrip-7.json ·
     docs/research/rcs-15a/docs_corpus.json
FACT git diff --check = clean · Frozen Zone（src / tests / config / contracts 及全部 tracked 文件）= ZERO-DIFF
FACT REAL_TRADING_ELIGIBLE = FALSE（small-live readiness contract 33 项能力全为 False ⇒ 33 blockers）
FACT Production Strategy Authority = EMPTY（config/production/strategy_registry.json = {"records": []}）
FACT canonical root（data/canonical）不存在 · data/research_runs / research_results /
     research_evidence / qualification_results 均不存在 ⇒ 0 canonical ResearchRun / ResearchResult /
     ResearchEvidence / QualificationResult
FACT config/production/strategy_definitions.jsonl 不存在
FACT attempts.jsonl 17 行 · evidence.jsonl 3 行（本轮未追加）
FACT 本轮零写入既有 artifact：未改代码 / 未改任何既有工件 / 未 commit / 未 push /
     未 reset·restore·clean·stash / 未删除或覆盖任何文件
```

## 2. 历史事实（本轮明确保留，未改写）

```text
FACT original_t4_status = NOT_EXECUTED   ← 永久保留，未被本轮改变
FACT futures unit 无 dataset_identity.json、无 measurement_dataset_declaration.json
FACT dataset window = PENDING_GATE_2（Gate-1 / admission / lock 明文"deliberately NOT pre-committed"）
FACT 既有 Measurement（Attempt #5 / HG-1-SOLUSDT-5）= COMPLETE，本轮未重跑、未追加 sample：
     authorization_id = HG-1-SOLUSDT-5
     declaration_fingerprint = 84e4e57e97fb902a25be4e750a9e96180ef170189c99a5dad8c6fc4c84fbf045
     measurement window = 2026-09-26T05:50:00Z → 2026-09-27T05:50:00Z
     EconomicSample = 3613f721f54c614dfc4719e0e77cd2665f0f72c682b0d871e398438b5f526ed7
     CanonicalSequence = 15a5e87ba6488473f09dd78676c8b90a19d500e9e5e883e8f05db5d2b38fdf17
     research_run_id = b1936d1628b1b1511dab48e87728f258ba826592c65e6d11d1d9e29470f36677（runtime identity，
                       无 persisted canonical ResearchRun）
     net_bps = -10.828361 · final_state = FLAT
⇒ 该 Measurement 只能作为历史事实被引用，未因本轮 canonicalization 而重测/重抓/重生成。
```

## 3. Decision A / Decision B 是否已提供 —— 判定 NO（本轮 STOP 的唯一原因）

```text
FACT 检索 docs / config / data：`remediation_authority` · `T4 REMEDIATION` · `t4_remediation` ·
     `original_t4_status` 的全部命中只出现在
     docs/audits/2026-09-26-bm-edge-futures-t4-remediation-human-gate.md（上一轮生成的**空白待填**决定包），
     其中 Decision A 的 start_utc / end_utc 与 Decision B 的四个必填项**仍为空白**、无任何勾选或签名。
FACT 不存在任何新的 T4 remediation 授权工件：无 measurement_dataset_declaration.json、
     无 dataset_identity.json、无 t4_remediation_authorization 类文件。
FACT 本轮任务书 §5/§6 未携带任何 dataset window 值；对话输入中亦未出现 Decision B 的
     APPROVE / REJECT（此前给出的窗口均为 measurement authorization window，见 §4）。
⇒ 按 §5 / §6：STOP AT HUMAN GATE。Codex 不推断 Dataset Window，不自行选择，不制造空 DatasetIdentity。
```

## 4. 为什么不能用任何既有窗口代替 Dataset Window

```text
FACT r3–r7 declarations 的窗口 = HG-1/SOLUSDT **measurement authorization window**（每次 24h）
FACT t4_final_declaration.json 的补充窗口 = Sample #1 **measurement window**
     （2026-09-23T12:40:48Z→09-24T12:40:48Z，BM-AUTH-2，ETHUSDT）；其身份承载字段 canonical_scope
     仍为 PENDING_GATE_2，且该文件不是字节级 DatasetIdentity
FACT 上述窗口都属于"实测已发生的时间段"；倒灌为 Research Dataset Window 会让 dataset 定义由**结果**
     决定，直接违反 T4 因果不变量（docs/governance/2026-09-20-hg-bm-07-research-binding-decision.md §6）
FACT original design universe = BTCUSDT / ETHUSDT，而实际测量 = SOLUSDT：用实测反推会同时改写
     universe 与 window 两项设计事实
```

## 5. Canonical Chain 逐段状态（本轮）

```text
DatasetIdentity      = BLOCKED（缺 Human 决定的 Dataset Window ⇒ 无法产生 dataset source / dataset_window / rows）
ResearchRun          = BLOCKED（既有 producer 存在，但无合法 DatasetIdentity 可绑定）
ResearchResult       = BLOCKED（adapter 结构性冲突未裁定，见 §6）
ResearchEvidence     = NOT REACHED
QualificationResult  = NOT REACHED
Candidate            = NOT REACHED
EvidencePackage      = NOT REACHED
CertificationDecision= NOT REACHED
CanonicalStrategyDefinition = NOT CREATED
Production Strategy Authority = EMPTY（未自动写 ACTIVE）
StrategyDecision     = NOT REACHED · TradeIntent = NOT REACHED · C07 = NOT REACHED · C08 = NOT REACHED
Mainnet              = NOT REACHED（未发送任何真实订单 / 未移动资金 / 未开启 live confirmation）
```

## 6. 结构性 mismatch 复核（源码级，本轮重新确认）

```text
FACT src/sigforge/application/research_unit_resolver.py:89
     dataset_declared = document["dataset_fingerprint"]  → ResearchUnit.dataset_declaration_fingerprint
FACT docs/research/BM-EDGE-FUTURES-ROUNDTRIP-1/lock.json
     dataset_fingerprint = 22fb7115dc97107f250765030d7042275f817affdf91b2a8a9a7efc8033d3a42
     dataset_fingerprint_basis = "… (metadata only); the T4 final declaration with the real measurement
                                 window is produced after preflight / Gate 2 and is deliberately NOT
                                 pre-committed here (no fabrication)"
FACT src/sigforge/application/research_result_adapter.py:99
     if run.dataset_identity.dataset_identity_fingerprint != unit.dataset_declaration_fingerprint:
         raise DATASET_BINDING_MISMATCH
⇒ 该检查要求【字节级 DatasetIdentity 指纹】等于【metadata-only 的 lock.dataset_fingerprint】，
   而 dataset_manifest.lock_dataset_fingerprint_is_not_byte_identity() 明确把二者相等视为错误
   ⇒ 对任何合法输入都不可满足：contract 层冲突，非缺失输入值。本轮未修改 adapter，也未放宽任何检查。
FACT ADDENDUM 2 §5 已提出最小 additive extension P1（kind = research_dataset_identity_binding，
     含 research_unit_ref / lock_sha256 / hypothesis_mapping_fingerprint /
     measurement_dataset_declaration_fingerprint / research_dataset_identity_fingerprint /
     dataset_ref·manifest·window·rows / supersedes·applies_to / provenance），
     并列出须由 Human 择一的 P2（(α) 新链 binding 被 ResearchUnit 消费 / (β) adapter 检查针对 binding 字节级指纹）。
     本轮**未实现**该 extension（任务书 §12 要求的 canonical binding 正是该项；其落地仍取决于 Human P2 裁定
     与 Dataset Window）。禁止 implicit bridge：不用 filename / timestamp / run / hypothesis / window /
     measurement 做 fingerprint 映射或 legacy fallback。
```

## 7. 五个对抗式 Gate（本轮只查这五个）

```text
Gate A（ResearchResult → ResearchEvidence · no legacy identity guessing）：BLOCKED
       证据 = §6 源码级 mismatch + T4 DatasetIdentity 缺失（0 canonical ResearchResult）
Gate B（Qualification → Candidate · no shortcut）：NOT REACHED（上游阻断；未创建 synthetic Candidate）
Gate C（Certification → Authority · no synthetic authority）：NOT REACHED（registry 仍 {"records": []}）
Gate D（Authority → StrategyDecision → TradeIntent · canonical production provenance）：NOT REACHED
Gate E（TradeIntent → Mainnet · C07/C08/Frozen Zone/HITL preserved）：NOT REACHED ·
       Frozen Zone ZERO-DIFF · HITL/Policy/Risk/OMS 契约未被触碰
```

## 8. Verification evidence（本轮定向执行）

```text
PASS tests/test_bootstrap_measurement_materialization.py
     + tests/test_bootstrap_measurement_dataset.py
     + tests/test_bootstrap_measurement_contract.py            → 45 passed
PASS tests/test_hg13_research_run_store.py + tests/test_hg13_research_run_builder.py
     + tests/test_measured_edge_direction_binding.py           → 23 passed
FACT 即"T4/DatasetIdentity/ResearchRun 三条既定 producer 与 contract 在冻结状态下可复现、fail-closed 语义完好"。
FACT 定向适配器测试 tests/test_research_result_economic_adapter.py 现存 DATASET_BINDING_MISMATCH 断言
     （:166），与 §6 的 contract 冲突一致；本轮未改其语义。
FACT 已知无关失败（本轮未触碰、不修）：
     tests/test_c06_strategy_decision_to_trade_intent.py::test_c06_offline_foundation_chain_stops_at_trade_intent
       （FIXED_NOW=2026-09-22 的 authority 窗口过期 ⇒ AUTHORITY_NOT_ACTIVE）
     tests/test_futures_preflight.py::test_offline_preflight_is_fail_closed_everywhere
       （BBO store 累积导致 ETHUSDT=OBSERVED）
FULL pytest = NOT RUN（不需要，且不为让 full suite 变绿而改任何无关代码）
```

## 9. 唯一剩余的 Human Gate

```text
决策 1（Decision A）Dataset Window：给出 start_utc / end_utc（新 governance decision，非历史恢复），
        或明确裁定维持 PENDING_GATE_2（此时 DatasetIdentity / ResearchRun / ResearchResult 保持 BLOCKED）。
决策 2（Decision B）T4 Remediation Authorization：APPROVE / REJECT；
        若 APPROVE，须一并给出 t4_remediation_at_utc · remediation_authority · remediation_reason，
        且 original_t4_status = NOT EXECUTED 固定不变。
决策 3（P2，承接 ADDENDUM 2）该字节级 DatasetIdentity 如何被消费：(α) 新链 binding 被 ResearchUnit 消费
        或 (β) adapter 检查针对 binding 的字节级指纹。（决定 ResearchResult 是否可能通过）
后续仍有独立 Human Gate（本轮未触及，不得自动跨过）：
        Certification Approval · Production Strategy Authority Grant · Mainnet real-funds authorization。
```

## 10. Mainnet Decision Package

```text
NOT REACHED。
未产生 canonical TradeIntent ⇒ 无 symbol/side/quantity/capital/risk/stop/OMS/C07/C08 结果可报告；
未发送任何 Binance 订单；未开启 REAL_TRADING_ELIGIBLE；未移动资金。
```

## 11. Workspace Safety（本轮结束状态）

```text
HEAD = 3339c10bba856c574ba0b635d6b3ac327cbdf764（未变）
Frozen Zone diff = ZERO-DIFF · git diff --check = clean · staged = 0 · unstaged = 0
REAL_TRADING_ELIGIBLE = FALSE · Production Strategy Authority = EMPTY
本轮新增文件 = 仅本 addendum 段（对既有 tracked 审计文件 append-only，未覆盖既有内容）
NO COMMIT / NO PUSH（按 §32）
```

---

# ADDENDUM 4 — 2026-09-26 · T4 REMEDIATION EXECUTED（Decision A + B + P2 = α）

> **Type:** Human-authorized execution record（真实写入：工件 + 代码 + canonical store）
> **Date (UTC):** 2026-09-26 · **HEAD:** `3339c10bba856c574ba0b635d6b3ac327cbdf764`（未变）
> **Language:** 简体中文 · 标记 HISTORICAL FACT / HUMAN DECISION / NEW GOVERNANCE DECISION /
> REMEDIATION ARTIFACT / DERIVED ARTIFACT
> **Terminal state:** `STATE B — STOP — HUMAN GATE (Qualification NOT_QUALIFIED)`
> 上文全部保持原样（append-only）。前置：ADDENDUM 3（STATE B 停止点）、
> `docs/audits/2026-09-26-bm-edge-futures-t4-remediation-human-gate.md`（决定包）

## 1. 本轮人类决策（逐字记录，HUMAN DECISION）

```text
HUMAN DECISION A（Dataset Window，NEW GOVERNANCE DECISION）:
    start_utc = 2026-09-26T07:15:00Z
    end_utc   = 2026-09-27T07:15:00Z
    decided_by = Lyn · recorded_at_utc = 2026-09-26T07:20:00Z
    basis = newly defined by governance（NOT historical / original / T4 measurement window）
HUMAN DECISION B（T4 Remediation Authorization）: APPROVE (Lyn, 2026-09-26)
HUMAN DECISION P2（binding 消费方式）: α —— 新 canonical chain 在 resolver 层消费显式 binding，
    解析到 research_dataset_identity_fingerprint（byte-level）
```

## 2. 历史事实保护（HISTORICAL FACT，本轮零改写）

```text
HISTORICAL FACT original_t4_status = NOT_EXECUTED（永久保留，未改写为"历史上已执行"）
HISTORICAL FACT 本轮未修改任何既有工件：
    git diff --name-only 仅命中本轮新增/追加的文件（research_unit_resolver.py /
    research_dataset_identity_binding.py / test_futures_t4_remediation_binding.py /
    两个既有测试的判定式更新 / 本审计文件的 append-only addendum）
    ⇒ lock.json · identity.json · identity_binding.json · dataset_declaration.json ·
      t4_final_declaration.json · r1–r7 declarations · admission.json · authorization.json ·
      account_scope_* · bbo_policy.json 全部字节未变
HISTORICAL FACT 未重跑/重抓/重测任何真实 measurement（Attempt #5 = 1/1 已消耗，未追加 attempt、
    attempts.jsonl 仍 17 行、evidence.jsonl 仍 3 行）
HISTORICAL FACT 既有 EconomicSample(3613f721…) / CanonicalSequence(15a5e87b…) / runtime
    research_run_id(b1936d16…) 未被覆盖、未被改写；它们继续作为 measurement-time 工件存在
HISTORICAL FACT 未把 measurement window（r7 05:50Z→05:50Z）或 Sample #1 window
    （2026-09-23T12:40:48Z→09-24T12:40:48Z）当作 Dataset Window
```

## 3. 本轮新产生的工件（REMEDIATION ARTIFACT）

```text
P-1 REMEDIATION ARTIFACT docs/research/BM-EDGE-FUTURES-ROUNDTRIP-1/measurement_dataset_declaration.json
    由既有 producer 生成：dataset_declaration_payload() → dataset_declaration_bytes()
    declaration_fingerprint = fc69bca9911d6a87367121f0bbc70f0877c1b5d34a97c655e1e82e05a7e4e6e2
    verify_dataset_declaration(...) = PASS · 字节可重现（bytes 复算 = 文件字节）
    canonical_scope = window(Decision A) · symbol_allowlist ["SOLUSDT"] ·
      maximum_notional "50" · maximum_capital "50"
    dataset_provenance 内显式记录：dataset_window_decision（Decision A + decided_by + reason +
      basis "newly defined by governance"）· remediation.produced_by = REMEDIATION ·
      original_t4_status = NOT_EXECUTED · t4_remediation_at_utc · remediation_authority ·
      remediation_reason · gate1_dataset_declaration_fingerprint = 6387afe9…
    文件文本不含 research_run / economic_sample / net_bps / pnl / fill_id / order_id /
      sample_count / attempt_count（测试强制）

P-2 REMEDIATION ARTIFACT docs/research/BM-EDGE-FUTURES-ROUNDTRIP-1/dataset_identity.json
    kind = bootstrap_measurement_dataset_identity_record · dataset_ref =
      BM-EDGE-FUTURES-ROUNDTRIP-1-MEASUREMENT-DATASET · lock_sha256 = 186baa8b…
    dataset_sha256               = 0ca3a4bd6b19bb8d9b2bfaf7bd41f6990e6bd4937d3662ce8dd78365b1287dc3
    dataset_identity_fingerprint = 74fa5d3b8b50db325b96f91882ef868b5bf8445c005579e54ef252a66619ba4a
    verify_dataset_identity(...) = PASS · 与 Spot 先例（…/BM-EDGE-ROUNDTRIP-1/dataset_identity.json）同构
    该值 ≠ 22fb7115…（metadata-only lock 指纹）≠ 6387afe9…（measurement-plane Gate-1 声明身份）
      ≠ b2fbbe5a…（另一 unit 的字节身份）≠ d150967b…（frozen 合约常量）
    （lock_dataset_fingerprint_is_not_byte_identity(22fb7115…, identity) = (True, "")）

P-3 REMEDIATION ARTIFACT docs/research/BM-EDGE-FUTURES-ROUNDTRIP-1/research_dataset_identity_binding.json
    kind = research_dataset_identity_binding · version = research-dataset-identity-binding-v1
    binding_fingerprint = c39887fc69be41ce60ee9b2daf4a27d73adb1f85e3c5f0d0a081acd6a36ff5ec
    记录并可由字节复算：research_unit_ref · lock_sha256 · identity_sha256 ·
      hypothesis_mapping_fingerprint · measurement_dataset_declaration_fingerprint ·
      research_dataset_declaration_fingerprint · research_dataset_identity_fingerprint ·
      dataset_ref / dataset_files(path+sha256+bytes) / dataset_sha256 / dataset_window ·
      procedure / inclusion / exclusion / economic-measurement contract identities ·
      created_by / created_at_utc / provenance · supersedes / applies_to
    verify_binding(...) = PASS（要求：文件字节重算通过、测度声明与 Gate-1 声明身份一致、
      声明与 binding 的 unit/lock/identity/mapping/契约身份逐项相等）

代码（DERIVED ARTIFACT 的实现落点，全部在 Frozen Zone 之外）：
    src/sigforge/application/research_dataset_identity_binding.py（新，build/seal/load/verify）
    src/sigforge/application/research_unit_resolver.py（P2 = α：新增可选 dataset_identity_binding
      入参；无 binding 时旧链解析逐字节不变；binding 非法一律 fail-closed，绝不回落 legacy 指纹）
```

## 4. 取值来源（每一项都可追溯，不用推断）

```text
dataset window           ← HUMAN DECISION A（新治理窗口；与任何 measurement window 不同值）
symbol_allowlist SOLUSDT ← 人类已批准的 HG-1-SOLUSDT-5 T4 final declaration(r7) canonical_scope
maximum_notional/capital ← 同上（50/50），与 Gate-1 dataset_declaration.canonical_scope 上限一致
hypothesis_mapping_fingerprint 1399e22d… ← docs/registries/hypothesis_mappings.jsonl 的 ACTIVE 行
                                           + 真实 measurement 使用的同一 mapping（非 186f2cde 旧链值）
procedure / inclusion / exclusion / economic contract identities ← frozen 合约常量
记录在案的 CONFLICT（未顺手修复，未静默解决）：
    B-3 旧链映射 186f2cde（dataset_declaration.json）vs 新链 1399e22d（ACTIVE registry + 实测）
    B-4 设计 universe BTCUSDT/ETHUSDT（admission/Gate-1）vs 实际测量 universe SOLUSDT
        ⇒ 本次 remediation declaration 声明的是"该真实测量所依据的授权测量范围"，
          设计 universe 与实际测量 universe 的偏差作为 open item 保留，未被改写为一致
    B-5 dataset_declaration.json 存储的 6387afe9 不能由其自身内容复现
    B-6 valid_sample_target/attempt_cap 跨平面同名不同义
```

## 5. Canonical chain（本轮真实执行，DERIVED ARTIFACT）

```text
DatasetIdentity      = MATERIALIZED（byte-level 74fa5d3b…，verify PASS）
Dataset binding      = EXPLICIT + VERIFIED（binding c39887fc…，P2 = α 已落地）
ResearchRun          = READY/PERSISTED
    research_run_id = eeae916793fb1166b894621cefc8e0fd611fb821a016fdb5d60f267ced3a2e3f
    sequence_id     = 9d5fb908ae75ae1ca122ac8c2617c89f328d637468f74c337277dc339b4db314
    persisted       = data/research_runs/<run_id>.json（既有 HG-13 builder + store）
    mapping_fingerprint = 1399e22d…（builder 从 registry 重读校验）
    该 run/sequence 是对**已记录真实 fills** 的规范投影：新 sequence 与 measurement-time
      runtime sequence(15a5e87b…) 是两个不同身份，后者未被改动（因果顺序如实保留）
ResearchResult       = READY/PERSISTED
    research_result_id = a76eda07143521e0769061a1fb4fac8bde6a9a36466c77725bdca391c040d706
    edge_metrics = {entry_notional 49.4706, fee 0.04946855, slippage 0, funding 0,
                    gross_pnl -0.0041, net_pnl -0.05356855, net_bps -10.828361}
    ⇒ 与既有 EconomicSample 逐值一致（lossless projection；未重算口径、未聚合、未零填充）
    validation_trace_ids = 该次测量的 arrival-BBO observation ids（ENTRY/EXIT，实测记录）
    validation_contract_ref = bm-economic-edge-roundtrip-v1
ResearchEvidence     = READY/PERSISTED（candidate-free）
    research_evidence_id = 219c2a8e2b958c487ce27550b5b5cfd814e639d4582cb25db859ef6ecff6fc6e
QualificationResult  = NOT_QUALIFIED
    result_id = 738fe43405e07a3d6b1aaf901bd6910d6189ce07b3617ff822ed829a681a379a
    claim_status = NOT_CLAIMED · claim_verdict_fingerprint = ""（本 unit 无 canonical ClaimVerdict，
    且其 admission 明文 measurement-only、不继承 IC claim plane 语义 ⇒ 不用伪造指纹）
    criterion_results = oos/robustness/replication/multiplicity = NOT_RUN（无相应工件）
    artifact = docs/audits/2026-09-26-bm-edge-futures-t4-remediation-convergence/qualification_result.json
Candidate            = NOT FORMED（§17 STOP）
    form_candidate(...) 实测拒绝：QUALIFICATION_RESULT_NOT_QUALIFIED
EvidencePackage      = NOT REACHED · CertificationDecision = NOT REACHED（未自动批准）
Production Strategy Authority = EMPTY（config/production/strategy_registry.json = {"records": []}）
StrategyDecision / TradeIntent / C07 / C08 / Mainnet = NOT REACHED
REAL_TRADING_ELIGIBLE = FALSE（small-live readiness 33 blockers 全为 False）
```

## 6. 五个对抗式 Gate（§30）

```text
Gate A（ResearchResult → ResearchEvidence · no legacy identity guessing）：PASS
       证据 = 字节级身份由文件字节重算（test 断言）；无 binding 时旧链指纹不变（无静默桥接）；
              binding 篡改（身份/sha/契约身份/测度声明）一律 fail-closed
Gate B（Qualification → Candidate · no shortcut）：PASS（fail-closed 生效）
       证据 = NOT_QUALIFIED ⇒ form_candidate 抛 QUALIFICATION_RESULT_NOT_QUALIFIED；未创建 Candidate
Gate C（Certification → Authority · no synthetic authority）：NOT REACHED（registry 仍为空）
Gate D（Authority → StrategyDecision → TradeIntent）：NOT REACHED
Gate E（TradeIntent → Mainnet）：NOT REACHED · 未发送任何订单 · 未移动资金 · Frozen Zone 未变
```

## 7. Verification（本轮定向执行）

```text
PASS tests/test_futures_t4_remediation_binding.py（新增，14 项：声明/身份/binding/α/篡改/run-result-evidence）
PASS 176 passed（合并定向套件：futures gate1 + declaration runner + m2 research unit + resolver
     compatibility + bootstrap measurement（materialization/dataset/contract）+ economic adapter +
     hg13 run store/builder + m2 evidence provenance/qualification + qualification result + candidate lifecycle）
PASS tests/governance = 133 passed
FACT 两处既有测试判定式更新（意图不变、判定更精确，非弱化）：
     · tests/test_futures_gate1_artifacts.py：Gate-1 工件集合纳入本轮 3 个 Human 批准的 remediation 工件
       （仍对未知文件 fail-closed）
     · tests/test_bootstrap_measurement_materialization.py::test_t5_sequence_persistence_is_deferred_for_this_unit：
       由"全局 run store 不存在"改为"本 unit 的 run/sequence 未持久化"（其他 unit 可合法拥有自己的 canonical run）
FULL pytest = NOT RUN（未为了让 full suite 变绿而改动无关代码）
```

## 8. 剩余 Human Gate / 未解项（本轮结论）

```text
STATE B — STOP — HUMAN GATE
唯一剩余的人门：Qualification 判定本身。当前 canonical QualificationResult = NOT_QUALIFIED，
根因是该 unit 没有（也不声称有）Claim Plane 的 claim verdict，且 oos/robustness/replication/
multiplicity 四类工件不存在（均 NOT_RUN）。要跨过此门必须由人类裁定其中之一：
    (a) 为 measurement-only unit 定义（或豁免）Qualification 语义/claim verdict 来源；或
    (b) 提供四类 qualification 工件与真实 claim verdict（此前不得由 agent 生成）；或
    (c) 明确维持 NOT_QUALIFIED（则 Certification / Authority / StrategyDecision / Mainnet 永不进入）。
另有未解决的已记录 CONFLICT：B-3 · B-4 · B-5 · B-6（各自需要独立 Human 裁定，本轮未修复）。
Certification Approval / Production Strategy Authority Grant / Mainnet real-funds authorization
三个后续 Human Gate 本轮均未触及。
```

## 9. Workspace Safety（本轮结束状态）

```text
HEAD = 3339c10bba856c574ba0b635d6b3ac327cbdf764（未变）
Frozen Zone（layer5_execution / core/secrets / core/config/binance_env.py / application/live_preflight.py /
     config/small_live / config/soak_demo）= ZERO-DIFF
git diff --check = clean · REAL_TRADING_ELIGIBLE = FALSE · Production Strategy Authority = EMPTY
data/ 为 .gitignore 忽略目录（run/result/evidence 落在 data/research_runs|research_results|research_evidence）
本轮新增 tracked-visible 内容 = 1 个新模块 + 1 个新测试 + 3 个 unit 工件 + 1 个 qualification 工件；
既有 untracked（.codex/ 等 6 项）未触碰
NO COMMIT / NO PUSH（按 §32）
```

---

# ADDENDUM 5 — 2026-09-26 · QUALIFICATION SEMANTIC HUMAN GATE（只读审计 + 决策包）

> **Type:** READ-ONLY qualification semantic audit（本轮 CODE WRITE = NO · ARTIFACT WRITE = NO ·
> GOVERNANCE WRITE = NO；仅本 append-only 段）
> **Date (UTC):** 2026-09-26 · **HEAD:** `3339c10bba856c574ba0b635d6b3ac327cbdf764`（未变）
> **Language:** 简体中文 · 标记 FACT / CONTRACT / INFERENCE / HUMAN DECISION
> **Terminal state:** `STATE B — STOP — HUMAN DECISION REQUIRED（Qualification applicability）`
> 上文全部保持原样（append-only）。未创建 governance closure row；未改 M2 / C06 / C07-R / C08。

## 1. Baseline（本轮实测）

```text
FACT HEAD = 3339c10bba856c574ba0b635d6b3ac327cbdf764 · branch master · ahead 28 / behind 0
FACT 工作区 = ADDENDUM 4 结束时的同一状态（4 处既有 tracked 修改 + 既有 untracked 集合）
FACT 本轮零写入：未改代码 / 未改 artifact / 未改 governance / 未 commit / 未 push /
     未 reset·restore·clean·stash / 未删除或覆盖任何文件（仅追加本段）
FACT Frozen Zone = ZERO-DIFF · git diff --check = clean
FACT REAL_TRADING_ELIGIBLE = FALSE（33 blockers）· Production Strategy Authority = EMPTY {"records": []}
FACT 未发送任何 Binance 订单 / 无资金移动 / 未开启 live_confirmation
```

## 2. QualificationResult provenance（本轮逐字段复核）

```text
ARTIFACT docs/audits/2026-09-26-bm-edge-futures-t4-remediation-convergence/qualification_result.json
FACT result_id                    = 738fe43405e07a3d6b1aaf901bd6910d6189ce07b3617ff822ed829a681a379a
FACT qualification_status         = NOT_QUALIFIED
FACT claim_status                 = NOT_CLAIMED
FACT claim_verdict_fingerprint    = ""（空 = 无 claim verdict，未被伪造）
FACT criterion_results            = {oos: NOT_RUN, robustness: NOT_RUN, replication: NOT_RUN,
                                     multiplicity: NOT_RUN}
FACT criterion_artifacts          = {}（无任何 criterion 工件引用）
FACT evidence_refs                = {research_evidence_id 219c2a8e…, research_result_id a76eda07…}
FACT rules_version_ref            = qual-v1
FACT 上游仍完好：ResearchResult a76eda07… 的 edge_metrics 与既有 EconomicSample(3613f721…)
     的 7 项经济指标 **Decimal 逐值相等**（entry_notional 49.4706 · fee 0.04946855 · slippage 0 ·
     funding 0 · gross_pnl -0.0041 · net_pnl -0.05356855 · net_bps -10.828361）；
     History untouched：EconomicSample 3613f721… / CanonicalSequence 15a5e87b… / runtime run b1936d16… 未改
```

## 3. Qualification contract trace（源码级，逐条定位）

```text
CONTRACT src/sigforge/contracts/qualification_result.py
    :32  QUALIFICATION_STATUSES = ("NOT_RUN","QUALIFIED","NOT_QUALIFIED","INSUFFICIENT")
    :33  CRITERION_STATUSES     = ("PASS","FAIL","NOT_RUN")   ← 没有 NOT_APPLICABLE
    :34  QUALIFICATION_CRITERIA = ("oos","robustness","replication","multiplicity")
    :67-68  claim_verdict_fingerprint / claim_status（Literal 四值）是必填 provenance 字段

PRODUCER src/sigforge/application/qualification_result_producer.py
    :55-62  criterion_artifacts 缺该项 → criterion_results[name] = "NOT_RUN"
    :64-68  工件不可读（OSError）→ "NOT_RUN"
    :69-73  声明 sha256 与文件实际 sha256 不一致 → "FAIL"；一致 → "PASS"
    :79-86  multiplicity 可被 multiplicity_governance 覆盖（VERIFIED/NOT_REQUIRED→PASS；
            BLOCKED→FAIL；其余→NOT_RUN）
    :88-90  claim_status 不在四值内 → 返回 None（fail-closed）
    :91     all_pass = 四项全 PASS
    :93-98  QUALIFIED **仅当** claim == "CLAIMED" AND all_pass AND locked；
            否则 NOT_QUALIFIED（claim INSUFFICIENT 时才是 INSUFFICIENT）
    ⇒ 本 unit 的实际输入（claim_status="NOT_CLAIMED"、四项工件缺失）**必然**得到 NOT_QUALIFIED；
      这不是异常，而是该合同在缺 claim 证据时的确定性输出

VERIFIER src/sigforge/application/qualification_result_verifier.py
    verify_qualification_result(): 仅在 qualification_status == "QUALIFIED" 时强制
      UNIT_NOT_LOCKED / CLAIM_NOT_CLAIMED / CRITERION_NOT_PASS:<name>
      ⇒ NOT_QUALIFIED 工件本身不是"无效工件"；它是合法的 terminal 记录
    verify_qualification_result_reference(): 末尾 `if result.qualification_status != "QUALIFIED":
      reasons.append("QUALIFICATION_STATUS:NOT_QUALIFIED")` ⇒ 下游引用同样 fail-closed

DOWNSTREAM src/sigforge/application/candidate_formation.py
    :41-42  if qualification_result.qualification_status != "QUALIFIED":
              raise CandidateFormationError("QUALIFICATION_RESULT_NOT_QUALIFIED")
    ⇒ 本轮实测（ADDENDUM 4）即此错误；Candidate 不可能形成

SEAM src/sigforge/application/research_evidence_qualification.py
    verify_research_evidence_for_qualification(): 只校验 ResearchEvidence 的 provenance 绑定；
    build_qualification_from_research_evidence(): 明确"Delegate all qualification semantics to the
      existing producer" ⇒ ResearchEvidence 自身**不携带**任何 claim / criterion 语义

CLAIM PLANE（唯一权威 claim 路径，未改）
    src/sigforge/layer7_evolution/alpha/claim_verdict.py:92  evaluate_claim(submission, ledger, ...)
      → resolve_cycle_boundaries → partition_by_boundaries → ClaimVerdict
    src/sigforge/layer7_evolution/alpha/claim_policy.py:18  sample_n_min = 200
    src/sigforge/layer7_evolution/alpha/claim_policy.py:24  min_oos_cycles = 3
    ⇒ 产出 ClaimVerdict 需要 ClaimSubmission + EvaluationLedger 的每日 IC 证据

FACT 本 unit 的 claim-plane 输入不存在：data/claim_submissions/ 目录不存在、
     sigforge_evaluation.db 不存在、全仓无该 unit 的 ClaimVerdict / OOS / robustness /
     replication / multiplicity 工件（检索 docs·data·config 只命中本链 ResearchRun/Result/Evidence
     + registry + audits）
FACT 因此 claim_status 只能如实记为 NOT_CLAIMED，claim_verdict_fingerprint 只能为空；
     用任何占位指纹都会构成伪造 provenance（本轮已拒绝该做法）
```

## 4. Measurement Plane 与 Claim Plane（Q1–Q4）

```text
FACT Q1 当前 Qualification contract **默认所有 Research Unit 都必须有 Claim Plane**：
    · 契约把 claim_status / claim_verdict_fingerprint 设为必填 provenance（qualification_result.py:67-68）；
    · producer 的 QUALIFIED 判定硬性要求 claim == "CLAIMED"（producer:93）；
    · 治理文件 docs/governance/2026-09-research-qualification-and-planes.md（ADOPTED，B2/B3）§3.1 原文：
      "Research Qualification **must reference** the authoritative Claim Plane result..."；
    · docs/governance/2026-09-research-audit-protocol.md（ADOPTED）要求**每一个 Research Unit**
      依次通过 Identity→Preregistration→Dataset→Evidence Role→Leakage→Multiplicity→OOS→Claim→
      Authority→Candidate→Certification；其中 §8 Claim Audit 的 BLOCK 条件是"verdict 不是由既有
      claim plane 产生"；
    · docs/governance/FORBIDDEN-SHORTCUTS.md #5 原文："Mainnet round trip replaces alpha
      qualification — a fill is not a validated edge ... qualification comes from the claim plane only"。
    ⇒ 契约层没有"某类 unit 免于 claim"的开关。

FACT Q2 已有正式语义：
    · `claim_boundary` 是 RUAC v1（2026-09-research-unit-admission-contract-v1.md）Tier-1
      REQUIRED / immutable 字段；
    · 本 unit 的 admission.claim_boundary 明文（FACT，直接读取 artifact 原文）：
      "measurement-only: this unit produces measured Economic Edge evidence and never restates or
       inherits IC Claim Plane semantics"；
    · lock.economic_edge_semantics + evaluation_contract：measurement_source = measured、
      evidence_domain = REAL_EXCHANGE_FILL、evidence_type = DIRECTIONAL_TRADE_EDGE；
      dataset_refs[0].evidence_role = DIRECTIONAL_TRADE_EDGE（非 ALPHA_EVIDENCE）。

FACT Q3 但该语义**没有进入 Qualification semantics**：
    · 全仓 `claim_boundary` 在 src/ 中出现 **0 次**；`evidence_role` 在 src/ 中出现 **0 次**
      ⇒ 两个治理声明字段都没有任何 producer / verifier / store 消费；
    · 全仓不存在 `measurement qualification` / `MeasurementQualification` /
      `QUALIFICATION_APPLICABILITY` / `qualification_applicability` 之类概念或契约；
    · criterion 状态集合也没有 NOT_APPLICABLE（qualification_result.py:33）。
    ⇒ measurement-only 目前只是 admission/documentation 层的**声明**，
      在 Qualification 契约里等同不存在，因此结果退化为 NOT_CLAIMED ⇒ NOT_QUALIFIED。

ANALYSIS Q4（本轮只分析，不实现）能否在不改既有 Claim Qualification 语义的前提下，
    增加一条独立、fail-closed 的 measurement qualification path？
    · 技术上前提存在：新增独立 artifact（例：MeasurementQualificationResult）+ 新 contract
      + 新 producer/store + verifier，可以做到不触碰既有 QualificationResult 的判定与阈值；
    · 但它**到不了 Candidate**：candidate_formation.py:41 只接受 qualification_status == "QUALIFIED"
      的 QualificationResult ⇒ 除非同时修改 Candidate 边界（属治理变更），独立路径只是终点不同的旁路；
    · 且它必须解决三类治理问题：(i) 谁有权宣布某 criterion NOT APPLICABLE（当前契约无此状态）；
      (ii) 与 B2 §3.1 / FORBIDDEN-SHORTCUTS #5 的冲突如何修订；(iii) measurement 证据能否作为
      资格证据的边界（#4/#5 明确：execution measurement / round trip ≠ alpha evidence）。
    ⇒ 结论：可行但**不是纯技术动作**，需要 Human Gate 授权新的治理语义。
```

## 5. BM-EDGE-FUTURES-ROUNDTRIP-1 semantic classification（FACT / INFERENCE 分离）

```text
FACT（明确声明，非推测）
    · admission.claim_boundary（RUAC Tier-1 REQUIRED/immutable）= "measurement-only ..."
    · admission.expected_evidence = REAL_EXCHANGE_FILL → ROUND_TRIP → NET ECONOMIC RETURN/BPS
      → DIRECTIONAL_TRADE_EDGE（measurement_source = measured）
    · admission.research_line = ECONOMIC_EDGE；research_line_extension = HG-BM-07A H2 = B
      （minimal Economic Edge semantics）；claim_boundary 原文含"never restates or inherits
      IC Claim Plane semantics"
    · admission.data_universe = binance / USDT-M_FUTURES / linear_perpetual / USDT / [BTCUSDT, ETHUSDT]
    · lock.classification = R2（NEW）；lock.economic_edge_semantics.evidence_type = DIRECTIONAL_TRADE_EDGE
    · 观测单位 = 一次真实 round-trip（EVENT_DRIVEN），非 IC 面板；实际测量 = 1 个 COMPLETE sample
    · 代码侧：claim_boundary / evidence_role 零消费；无 measurement qualification 契约（见 §4 Q3）

INFERENCE — NOT GOVERNANCE FACT（不构成决策）
    · 该 unit 的**声明语义**最接近"measurement-only economic measurement"，与 B2/audit-protocol/
      FORBIDDEN-SHORTCUTS #5 所描述的 claim-bearing 研究单元**不是同一形态**；
    · 由此，当前 NOT_QUALIFIED 是"既有 claim 契约在缺 claim 证据时的确定性输出"，
      而不是"研究数据不足导致偶然失败"；
    · 但"measurement-only 是否应当有自己的 qualification 语义"、"measurement 结论能否支撑
      Candidate/Certification"**在现有治理材料中没有任何授权依据**，必须由 Human 裁定。
```

## 6. B-3 / B-4 / B-5 / B-6 对 Qualification 的影响（仅分析，禁止顺手修复）

```text
B-3 mapping 指纹分叉（旧链 186f2cde… = lock 派生的 unit hypothesis 身份；
    ACTIVE registry + 真实测量 = 1399e22d…）
    影响：QualificationResult.hypothesis_ref = EXECUTION_ECONOMIC_EDGE_FUTURES_ROUNDTRIP 绑定的是
          ACTIVE registry 语义；而 audit-protocol §2 Preregistration Audit 要求"hypothesis ... frozen
          before evidence"。两个身份同时存在 ⇒ 若人类认定冻结身份应为 186f2cde，则本链的
          hypothesis 绑定需重新裁定。
    是否阻止 Qualification：是（在语义层面阻断"该结果属于哪条假设"的判定）；
    独立 governance decision：是。

B-4 universe 分叉（design = BTCUSDT/ETHUSDT；measurement = SOLUSDT）
    影响：audit-protocol §3 Dataset Audit 的 BLOCK 条件是"dataset not reproducible,
          **or window/symbols changed after LOCK**"；Evidence Role Audit 要求"每个 dataset 恰好一个
          声明角色且不得隐式升级"。当前 T4 remediation declaration 的 canonical_scope =
          SOLUSDT（来自 HG-1 授权范围），而 admission.data_universe = BTC/ETH。
    是否阻止 Qualification：是（Dataset Audit 层即可 BLOCK）；
    独立 governance decision：是。

B-5 measurement-plane 声明指纹 6387afe9… 不能由其自身内容复现
    影响：audit-protocol §3 要求"dataset identity ... frozen and reproducible"。
          Research 平面的字节身份（74fa5d3b…）可复现且 verify PASS；不可复现的是 measurement 平面的
          声明身份 —— 它是本链 binding 的 provenance 链接字段（未用作字节身份）。
    是否阻止 Qualification：间接（Dataset/Identity 可复现性论证不完整）；
    独立 governance decision：是。

B-6 valid_sample_target / attempt_cap 跨平面同名不同义（50/60 vs 1/1）
    影响：audit-protocol §6 Multiplicity Audit 要求"tests conducted 被记录并被声明的 primary
          commitment 覆盖"；本 unit 的 multiplicity criterion 当前为 NOT_RUN，且"measurement
          attempts 是否算 tests conducted"没有权威解释。
    是否阻止 Qualification：是（Multiplicity criterion 无法判定）；
    独立 governance decision：是。

FACT 本轮未修复其中任何一项（未改 mapping / universe / 历史 declaration / 未重生成任何 artifact）
```

## 7. 三个候选治理解释（本轮不选择）

```text
OPTION A — Measurement-only
    Preconditions（事实前提）：
      · 现有 admission.claim_boundary 明文 measurement-only（FACT）；
      · 但 B2/§3.1 与 FORBIDDEN-SHORTCUTS #5 明文要求 qualification 走 claim plane
        ⇒ 选择 A 必须显式修订/扩展这两份 ADOPTED 治理文件（Human Gate + Change Ledger）；
      · Qualification 契约需新增 applicability 语义（当前 CRITERION_STATUSES 无 NOT_APPLICABLE），
        且**不得**把 NOT_RUN 解释为 PASS。
    Consequences：
      · 需新增独立 contract/producer/store/verifier（本轮未实现）；
      · 若仍要到达 Candidate，还需修订 candidate_formation.py:41 的边界（治理变更）；
      · ResearchResult / ResearchEvidence / 历史 artifact 均不需改动。
    Required governance change：新的 measurement qualification 语义 + applicability 契约
      + Candidate 边界裁定（如需继续）。

OPTION B — Claim-bearing
    Preconditions（事实前提）：
      · 必须由 Human 认定该 unit 属 claim-bearing（即覆盖 admission.claim_boundary 现有明文）；
      · 必须补齐**真实** ClaimVerdict（claim plane：≥200 daily IC points / cycle、≥3 cycles，
        claim_policy.py:18/24）+ oos / robustness / replication / multiplicity 工件，
        然后重跑既有 producer。
    Required real artifacts：ClaimSubmission + EvaluationLedger 每日 IC 证据（当前 0）；
      四类 criterion 工件（当前 0）；oss_contract_ref 绑定。
    Consequences：按 D2 规划估计量级为 ~200 天/周期 × ≥3 周期（planning estimate，非阈值）；
      当前仅有 1 个 round-trip 样本；不得由 agent 生成任何研究证据。

OPTION C — Maintain NOT_QUALIFIED
    Preconditions：治理无法证明 measurement-only qualification 语义（§4 Q3），
      且不提供真实 Claim Plane 工件。
    Consequences：QualificationResult 保持 NOT_QUALIFIED（738fe434…）；
      Candidate NOT FORMED；Certification / Authority / StrategyDecision / TradeIntent /
      C07 / C08 / Mainnet 在现有治理下永久 NOT REACHED。这不是代码失败，而是治理语义下的 terminal state。

HUMAN DECISION REQUIRED：A / B / C 三选一（本轮不推荐、不默认、不自动选择）
```

## 8. Candidate / Certification / Authority / Mainnet 状态（本轮不变）

```text
FACT Candidate = NOT FORMED（form_candidate 以 QUALIFICATION_RESULT_NOT_QUALIFIED 拒绝，实测）
FACT Certification = NOT REACHED · Production Strategy Authority = EMPTY（未写 ACTIVE）
FACT StrategyDecision / TradeIntent / C07 / C08 = NOT REACHED
FACT Mainnet = NOT REACHED（无订单、无资金动作、未开启 live_confirmation）
FACT REAL_TRADING_ELIGIBLE = FALSE
```

## 9. Verification（本轮定向，只跑与 Qualification 直接相关者）

```text
PASS 32 passed：tests/test_qualification_result.py · tests/test_qualification_runtime_chain.py ·
     tests/test_m2_research_evidence_qualification.py · tests/test_candidate_lifecycle.py ·
     tests/test_measured_edge_direction_binding.py
FACT 源码级复核：qualification_result_producer.py:55-98 · qualification_result_verifier.py ·
     candidate_formation.py:41-42 · research_evidence_qualification.py ·
     claim_verdict.py:92 · claim_policy.py:18/24 · qualification_result.py:32-34/67-68
FACT 逐值复核：ResearchResult edge_metrics vs EconomicSample = Decimal 全等（7/7）
FULL pytest = NOT RUN（本轮无需）
FACT 本轮无代码/工件/治理改动 ⇒ Frozen Zone ZERO-DIFF · git diff --check clean
```

## 10. Workspace Safety

```text
HEAD = 3339c10bba856c574ba0b635d6b3ac327cbdf764（未变）
Frozen Zone = ZERO-DIFF · REAL_TRADING_ELIGIBLE = FALSE · Production Strategy Authority = EMPTY
无 Binance 订单 · 无资金移动 · 无 live_confirmation · NO COMMIT · NO PUSH
本轮唯一写入 = 本 append-only 段（未覆盖既有内容；未创建 governance closure row）
```

---

# ADDENDUM 6 — 2026-09-26 · MEASUREMENT-ONLY QUALIFICATION IMPLEMENTATION（OPTION A）

> **Type:** Human-authorized governance + implementation record（真实写入）
> **Date (UTC):** 2026-09-26 · **HEAD:** `3339c10bba856c574ba0b635d6b3ac327cbdf764`（未变）
> **Language:** 简体中文 · 标记 FACT / HUMAN DECISION / GOVERNANCE / CONTRACT / VERIFICATION
> **Terminal state:** `STATE B — STOP — HUMAN GATE`（Measurement Qualification Threshold）
> ADDENDUM 1–5 保持原样（本段 append-only）。

## 1. Human Decision（本轮输入，不再重复询问 A/B/C）

```text
HUMAN DECISION Qualification applicability = OPTION A — Measurement-only
HUMAN DECISION 目标链 = Research → ResearchEvidence → Measurement-only Qualification → Candidate
              （每一步必须是真实、canonical、可验证 provenance，不能 shortcut）
```

## 2. Governance changes（additive，无删除/无改写）

```text
GOVERNANCE 新增 docs/governance/2026-09-26-measurement-only-qualification-decision.md
     Decision ID = HG-MQ-OPTION-A-2026-09-26 · Status = ADOPTED
     Scope = BM-EDGE-FUTURES-ROUNDTRIP-1 + 未来 claim_boundary 以 measurement-only 开头的 unit
     Non-goals = 不改 Claim Plane · 不改 Alpha Qualification · 不把 execution measurement 当 alpha evidence ·
                 不放宽 Mainnet eligibility · 不自动授予 Candidate/Certification/Authority
GOVERNANCE docs/governance/CHANGE-LEDGER.md 追加一行 CHG-2026-09-057（append-only）
FACT 既有 ADOPTED 文件（B2/B3 planes、research-audit-protocol、RUAC v1、FORBIDDEN-SHORTCUTS）
     均未被编辑：本决定只**新增适用范围**，claim-bearing 单元的资格语义保持原样
FACT 未创建 governance closure row（M2/C06/C07-R/C08 未触碰）
```

## 3. MeasurementQualification contract（CONTRACT）

```text
ARTIFACT src/sigforge/contracts/measurement_qualification_result.py
     fingerprint_target = measurement_qualification_result_v1 · extra="forbid"（与 M2 证据边界同规约）
     identity = content-addressed（producer metadata 与时间不入身份）
     provenance 字段：research_unit_ref / identity_sha256 / lock_sha256 / hypothesis_ref /
       hypothesis_mapping_fingerprint / research_run_id / research_result_id / research_evidence_id /
       dataset_identity_fingerprint / research_dataset_identity_binding_fingerprint /
       measurement_contract_ref / measurement_source / evidence_role /
       measurement_observation_identity / sample_count / economic_measurement_summary /
       authorized_sample_target
     applicability 字段：applicability = MEASUREMENT_ONLY · applicability_authority ·
       criterion_applicability（APPLICABLE | NOT_APPLICABLE）· criterion_results
       （PASS | FAIL | NOT_RUN | NOT_APPLICABLE）· qualification_status
       （QUALIFIED | NOT_QUALIFIED | NOT_RUN | BLOCKED）· block_reasons · threshold_authority
     status 集合来源：沿用既有 Qualification 语义（NOT_RUN/QUALIFIED/NOT_QUALIFIED）
       + 既有 BLOCK 语义；NOT_APPLICABLE 明确属于 **criterion applicability**，不是 overall status
FAIL-CLOSED 规则（contract 层强制，逐条有测试）：
     · 四个 claim-plane criterion 必须 NOT_APPLICABLE，且结果必须 NOT_APPLICABLE（永不为 PASS）
     · 不适用 criterion 不得带任何结果；适用 criterion 不得标 NOT_APPLICABLE
     · 无 threshold_authority ⇒ sample_sufficiency / economic_edge_threshold 不得为 PASS
     · QUALIFIED 需要 threshold_authority 非空 + 至少一个适用 criterion + 全部适用项 PASS + 无 block_reasons
     · BLOCKED / NOT_RUN 必须给出 block_reasons；NOT_QUALIFIED 必须由真实 FAIL 支撑
     · 任何伪造字段（claim_verdict / claim_status / claim_verdict_fingerprint）一律拒绝
```

## 4. Applicability semantics（§1 的 8 问回答）

```text
1 证明什么：真实 exchange fill → round trip → measured economic return → directional trade edge
   evidence，且 evidence → result → run/sequence → dataset identity + explicit binding → locked unit
   全部逐项绑定；样本成本项（fee/slippage/funding）必须是已观测值
2 不证明什么：alpha / IC edge / OOS 稳健性 / 未来盈利能力 / production readiness
3 不适用 criterion：oos · robustness · replication · multiplicity（claim plane 所有）
4 NOT_APPLICABLE 的表示：criterion_applicability 的取值（与 NOT_RUN 区分，永不等于 PASS）
5 可作为 evidence 的：既有 canonical ResearchEvidence（candidate-free）+ 其绑定的
   ResearchResult / ResearchRun / CanonicalSequence / EconomicSample（真实 fill 投影）
6 为什么 ≠ IC Claim：claim plane 拥有 OOS cycle 身份、sample_n（≥200/cycle）、≥3 cycles 与
   ClaimVerdict；本 unit 无 IC 面板，且其不可变 claim_boundary 明文不继承 claim plane 语义；
   FORBIDDEN-SHORTCUTS #4/#5 保持有效（execution measurement 不是 alpha evidence）
7 Candidate 是否允许：**本决定不授权**（见 §6）
8 Certification 需要什么额外证据：本决定不改变 certification plane（见 §7）
```

## 5. Producer / Store / Verifier

```text
PRODUCER src/sigforge/application/measurement_qualification_producer.py
     入口 = ResearchEvidence → 既有 provenance 校验（research_evidence_qualification）
            → ResearchResult 精确绑定 → ResearchRun/CanonicalSequence 精确绑定
            → resolver（P2 = α）+ 显式 dataset-identity binding → admission claim_boundary
            （**不**从 ResearchResult 直通，不绕过 ResearchEvidence）
     适用性判定只来自 admission.claim_boundary；非 measurement-only 一律
       CLAIM_BEARING_UNIT_NOT_MEASUREMENT_ONLY（fail-closed）
     完整性判定复用冻结测量契约语义（COMPLETE + REAL_EXCHANGE_FILL + 成本项已观测）；
     多 COMPLETE 样本 ⇒ ECONOMIC_SUMMARY_AGGREGATION_UNDEFINED（沿用既有 adapter 的
       "无聚合规则" 判定，不发明聚合）
     threshold 未授权 ⇒ block_reasons = MEASUREMENT_QUALIFICATION_THRESHOLD_NOT_AUTHORIZED
STORE src/sigforge/application/measurement_qualification_store.py
     append-only（与 QualificationResultStore 同规约）：same-id 幂等、异内容 FileExistsError、
     foreign/invalid 文件拒绝；默认根 docs/audits（glob measurement_qualification_result.json）
VERIFIER src/sigforge/application/measurement_qualification_verifier.py
     intrinsic = 契约/指纹/篡改检测 + claim-plane criterion 必须 NOT_APPLICABLE +
       QUALIFIED 必须有授权 threshold
     extrinsic = 逐项回溯 evidence/result/run/sequence/dataset 绑定与 observation 身份
```

## 6. Real artifact（本轮真实产出）

```text
ARTIFACT docs/audits/2026-09-26-bm-edge-futures-t4-remediation-convergence/
         measurement_qualification_result.json
     measurement_qualification_result_id = 76bcf9842c36541200600ba6837693297b29d9cd357970a7a0604a210fc190a5
     applicability = MEASUREMENT_ONLY（authority = HG-MQ-OPTION-A-2026-09-26 记录文档）
     qualification_status = BLOCKED
     block_reasons = (MEASUREMENT_QUALIFICATION_THRESHOLD_NOT_AUTHORIZED,)
     threshold_authority = ""（无授权阈值 ⇒ 不得自行发明）
     provenance（逐值，全部来自既有 canonical 链）：
       research_unit_ref = BM-EDGE-FUTURES-ROUNDTRIP-1 · identity 7385dcc3… · lock 186baa8b…
       hypothesis_mapping 1399e22d… · dataset_identity 74fa5d3b… · binding c39887fc…
       research_run eeae9167… · research_result a76eda07… · research_evidence 219c2a8e…
       measurement_observation_identity = 9d5fb908…（canonical sequence）
       measurement_contract_ref = bm-economic-edge-roundtrip-v1 · measurement_source = measured
       evidence_role = DIRECTIONAL_TRADE_EDGE
     sample_count = 1 · authorized_sample_target = 50（admission budget 事实，非阈值）
     economic_measurement_summary = {entry_notional 49.4706 · fee 0.04946855 · slippage 0 ·
       funding 0 · gross_pnl -0.0041 · net_pnl -0.05356855 · net_bps -10.828361}
       ⇒ 与 EconomicSample 3613f721… / ResearchResult a76eda07… 逐值一致（Decimal 全等）
     criteria: provenance_binding PASS · measurement_completeness PASS ·
       sample_sufficiency NOT_RUN · economic_edge_threshold NOT_RUN ·
       oos/robustness/replication/multiplicity NOT_APPLICABLE
FACT 这**不是**把 NOT_QUALIFIED 变成 QUALIFIED：本轮没有发明阈值，1 个样本也未被判为合格
```

## 7. Candidate / Certification 边界（不得放宽）

```text
CANDIDATE FACT 现有 Candidate identity 无 qualification-plane 字段；form_candidate() 只接受
     claim-plane QualificationResult 且 qualification_status == QUALIFIED
CANDIDATE FACT MeasurementQualificationResult 无法通过 form_candidate（实测 fail-closed，未形成 Candidate）
DECISION 本决定**不授权** Measurement → Candidate；启用需要 (a) 新的 Human Gate，
     以及 (b) 明确标识 qualification plane 的 candidate provenance 字段
CANDIDATE 状态 = NOT FORMED
CERTIFICATION FACT certification 仅经 claim-plane QualificationResultStore/verifier 消费
     qualification 引用；MeasurementQualificationResult 在该 store 不可解析 ⇒ 无法把任何
     certification criterion 抬成 PASS（实测）
CERTIFICATION/DECISION = 未改动 · Production Strategy Authority = EMPTY ·
     StrategyDecision / TradeIntent / C07 / C08 / OMS / Binance / Mainnet 均 NOT REACHED
```

## 8. Gate Q1 / Q2 / Q3（本轮只做这三个）

```text
Gate Q1 Claim Plane isolation：PASS
     · 契约无任何含 "claim" 的字段（字段名遍历断言）
     · claim-plane criterion 恒为 NOT_APPLICABLE，且伪造 claim_verdict/claim_status 字段被契约拒绝
     · QualificationResultStore 无法解析 measurement qualification id（实测）
Gate Q2 Measurement Qualification → Candidate：PASS（无 shortcut）
     · form_candidate 对该 artifact 直接拒绝（类型/属性边界），Candidate 未形成
     · QualificationResultStore 与 MeasurementQualificationStore 相互不可解析
Gate Q3 Candidate → Certification：PASS（未被隐式放宽）
     · certification 的 qualification 引用仍只走 claim-plane verifier；本轮 artifact 无法抬升任何 criterion
     · strategy_registry.json records 仍为空；REAL_TRADING_ELIGIBLE 仍 FALSE
```

## 9. B-3 / B-4 / B-5 / B-6（均未修复，如实保留）

```text
B-3 mapping 分叉 186f2cde…（lock 派生）vs 1399e22d…（ACTIVE registry + 实测）→ 仍然存在；
    本 artifact 记录 registry/实测侧 1399e22d…，未修改任何 mapping
B-4 design universe BTC/ETH vs measurement universe SOLUSDT → 仍然存在；本 artifact 未改写 universe
B-5 6387afe9… 不可自复现（measurement 平面声明身份）→ 仍然存在；本 artifact 仅作 provenance 记录
B-6 valid_sample_target / attempt_cap 跨平面同名不同义 → 仍然存在；本 artifact 把 50 记为
     authorized_sample_target（事实），**不**作为阈值
FACT 以上四项各自仍是独立 governance decision；若其中任一继续阻止 Qualification，状态即为
     BLOCKED_BY_GOVERNANCE_CONFLICT（本轮未出现该状态）
```

## 10. Verification（本轮定向）

```text
NEW      tests/test_measurement_qualification.py = 20 passed
         （契约 fail-closed 矩阵 7 例 · 伪造 claim 字段 3 例 · QUALIFIED 阈值门 · 真实 artifact 逐字段 ·
           producer 三个负向 · store append-only · Q1/Q2/Q3 · reference 绑定正/负）
PASS     tests/test_measurement_qualification.py + test_qualification_result.py +
         test_qualification_runtime_chain.py + test_m2_research_evidence_qualification.py +
         test_candidate_lifecycle.py + test_research_result_economic_adapter.py +
         test_futures_t4_remediation_binding.py = 89 passed
PASS     tests/governance = 133 passed
FACT     compileall（新增 4 个模块）通过；git diff --check clean；Frozen Zone ZERO-DIFF
FULL pytest = NOT RUN（不为让 full suite 变绿而改无关代码）
```

## 11. Final Human Gate / 下一轮入口

```text
STATE B — STOP — HUMAN GATE
唯一剩余的近期人门 = **Measurement Qualification Threshold**：
     人类须明确 measurement-only qualification 的授权阈值（例如最小样本数 / 最小净经济边界），
     并指明其权威来源；在此之前 sample_sufficiency 与 economic_edge_threshold 保持 NOT_RUN，
     overall status 保持 BLOCKED，绝不自动 QUALIFIED。
第二个待决人门 = **Measurement Candidate boundary**：
     是否允许 MeasurementQualification → Candidate，以及 Candidate 如何显式携带
     qualification plane（防止被误识别为 alpha-certified candidate）。
后续仍各自独立的人门：Certification Approval · Production Strategy Authority Grant ·
     Mainnet real-funds authorization（本轮均未触及）。
```

## 12. Workspace Safety

```text
HEAD = 3339c10bba856c574ba0b635d6b3ac327cbdf764（未变）
Frozen Zone = ZERO-DIFF · REAL_TRADING_ELIGIBLE = FALSE（33 blockers）·
     Production Strategy Authority = EMPTY · 无 Binance 订单 · 无资金移动 · 无 live_confirmation
NO COMMIT · NO PUSH · 未 reset/restore/clean/stash · 未删除或覆盖既有文件
本轮写入 = 治理文档 1 + Change Ledger 1 行 + 4 个新模块 + 1 个测试 + 1 个 canonical artifact + 本段
```
