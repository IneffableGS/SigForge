# BM-EDGE-FUTURES-ROUNDTRIP-1 — T4 REMEDIATION / DATASET WINDOW HUMAN GATE

> **Type:** Human Gate Decision Package（READ-ONLY；本轮未创建任何 canonical artifact、未改任何文件）
> **Date (UTC):** 2026-09-26 · **HEAD:** `3339c10bba856c574ba0b635d6b3ac327cbdf764`
> **Language:** 简体中文 · 标记 FACT / INFERENCE / UNKNOWN / CONFLICT
> **Terminal state:** `STATE D — HUMAN GATE READY`
> **本文件只准备决策，不替 Human 决定**：不提议窗口值、不决定是否允许 remediation。
> 前置证据：`docs/audits/2026-09-26-bm-edge-futures-original-dataset-recovery.md`（原设计恢复审计）

## 1. Baseline

```text
FACT HEAD = 3339c10bba856c574ba0b635d6b3ac327cbdf764
       （"docs(research): record dataset-identity binding blocked on contract extension"）
FACT branch master · origin divergence = ahead 28 / behind 0 · staged 0 · unstaged 0
FACT untracked（既有，未触碰）= .codex/ ·
     docs/audits/2026-09-25-hg1-fresh-preview-blocker.md ·
     docs/audits/2026-09-25-hg1-real-measurement.md ·
     docs/audits/2026-09-26-bm-edge-futures-original-dataset-recovery.md ·
     docs/research/BM-EDGE-FUTURES-ROUNDTRIP-1/declarations/hg1-solusdt-roundtrip-7.json ·
     docs/research/rcs-15a/docs_corpus.json
FACT Frozen Zone = ZERO-DIFF · git diff --check = clean
FACT REAL_TRADING_ELIGIBLE = FALSE · Production Strategy Authority = EMPTY（{"records": []}）
FACT canonical root（data/canonical）不存在 · attempts.jsonl 17 行 · evidence.jsonl 3 行
FACT 本轮零写入：未改代码 / 未改任何既有 artifact / 未 commit / 未 push /
     未 reset·restore·clean·stash / 未删除或覆盖任何文件
```

## 2. Recovered original Dataset Definition（来自恢复审计，均为 FACT）

| 字段 | 原始设计值 | 证据 artifact |
|---|---|---|
| source | Binance USDT-M Futures venue truth（REAL_EXCHANGE_FILL；一次 round-trip 为观测单位） | Gate-1 决策包 §2 A1；`admission.json`；`identity.json`；`lock.json` |
| market / venue / instrument / settlement | Binance · USDT-M_FUTURES · linear_perpetual · USDT | `admission.json.data_universe`；Gate-1 §2 A1 |
| symbols（原始 universe） | **BTCUSDT, ETHUSDT** | `admission.data_universe.symbols`；`identity.notional_policy`；`dataset_declaration.canonical_scope.symbol_allowlist`；Gate-1 §6 |
| granularity | **EVENT_DRIVEN**（一次 human-authorized entry→exit lifecycle；两腿 fresh arrival-BBO） | `identity.identity_payload`（research/strategy_timeframe）；`lock.timeframe_basis`；`bbo_policy.json` |
| event schema | REAL_EXCHANGE_FILL → ROUND_TRIP → NET ECONOMIC RETURN/BPS → DIRECTIONAL_TRADE_EDGE | `admission.expected_evidence`；`dataset_declaration.json`；`lock.economic_edge_semantics` |
| dataset 表示 | 声明工件本身（`identity.dataset_declaration.declaration_ref` → `dataset_declaration.json`） | `identity.json`；`lock.dataset_refs`；Spot T4 先例 |
| procedure | `bm-economic-edge-roundtrip-v1` | `identity.json`；`lock.evaluation_contract` |
| **dataset window** | **PENDING_GATE_2（从未定义）** | `admission.measurement_window`；`dataset_declaration.canonical_scope`；`lock.dataset_fingerprint_basis`；Gate-1 §6 |
| rows | 未记录（`valid_sample_target = 50` 是目标，不是行数） | `admission.budget` |

```text
FACT T4 模板已由 Spot unit 实证可复用（上一审计已逐值重算 MATCH）：
     docs/research/BM-EDGE-ROUNDTRIP-1/dataset_identity.json
       dataset_ref            = "BM-EDGE-ROUNDTRIP-1-MEASUREMENT-DATASET"
       identity_bearing_files = ["docs/research/BM-EDGE-ROUNDTRIP-1/measurement_dataset_declaration.json"]
       dataset_window         = 2026-09-22T00:00:00Z → 2026-11-06T00:00:00Z
       dataset_sha256 = 2cf86abf…5446 · dataset_identity_fingerprint = 14031bc8…bec7
     ⇒ 对 measurement unit：dataset = 声明工件本身；字节身份 = 对该工件字节取 manifest hash
```

## 3. Why the Dataset Window cannot be historically recovered

```text
FACT 原始设计**明文拒绝**在 Gate-1 固定窗口：
     admission.measurement_window.start_utc = "PENDING_GATE_2"
     admission.measurement_window.end_utc   = "PENDING_GATE_2"
     admission.measurement_window.rule      = "the real window is fixed by read-only preflight + Gate 2
                                               before REAL_MEASUREMENT_AUTHORIZED can be considered"
     lock.json.dataset_fingerprint_basis    = "the T4 final declaration with the real measurement window is
                                               produced after preflight / Gate 2 and is deliberately NOT
                                               pre-committed here (no fabrication)"
FACT 该 PENDING_GATE_2 首次随 futures 工件进入 git 于 commit 2e0bae4（2026-09-25T22:54），此后未变
FACT git log --all --diff-filter=D 对 docs/research/BM-EDGE-FUTURES-ROUNDTRIP-1/* → 无命中
     ⇒ 没有任何历史文件被删除，因此不存在"被删掉的原窗口"
FACT 全 ref 检索 dataset_ref 命名式 "BM-EDGE-FUTURES-ROUNDTRIP-1-MEASUREMENT-DATASET" → 0 命中
     ⇒ futures 的 T4 记录**从未存在**（不是被覆盖）
结论：UNKNOWN 不是"证据丢失"，而是"初始设计有意推迟"。除 Human 新决定外，
     该值在任何历史 artifact 中都不存在，也不可被推导。
```

### 3.1 Decision A 需要看到的"窗口候选来源"（仅陈述 provenance，不推荐任何一个）

| 候选 | 值 | 性质 | 是否可作为 Research Dataset Window |
|---|---|---|---|
| W1 `dataset_declaration.json`（Gate-1 声明） | `window_start = window_end = "PENDING_GATE_2"` | 唯一出现在**身份承载** payload 中的取值；basis 原文标注 metadata only | 它是"未定义"本身，不是窗口值 |
| W2 `t4_final_declaration.json` 的补充字段 | `window_start_utc = 2026-09-23T12:40:48Z` → `window_end_utc = 2026-09-24T12:40:48Z`（24h）；`window_rule = "FIXED by Sample #1 Human Gate (2026-09-23): one bounded real round-trip…"`；`authorization_id = BM-AUTH-2`；symbols BTC/ETH | 属 **Sample #1（旧链 ETHUSDT 实测）的测量窗口**；该文件同时把身份承载字段 `canonical_scope.window_start/end` 保持为 `PENDING_GATE_2` | 属 measurement window（见 §4） |
| W3 r3–r7 declarations | Attempt #1–#5 各自的 24h 授权窗口（r7：2026-09-26T05:50Z → 09-27T05:50Z） | HG-1 / SOLUSDT measurement authorization windows | 属 measurement window（见 §4） |

```text
FACT 额外精确事实（避免误读）：futures unit **存在**一个名为 "T4 final declaration" 的 artifact
     （docs/research/BM-EDGE-FUTURES-ROUNDTRIP-1/t4_final_declaration.json，
      kind futures_measurement_t4_final_declaration，t4_fingerprint = d4efeea9…4a3，本轮重算自洽 ✔，
      dataset_provenance.declaration_source = "GATE2_T4_FINAL_DECLARATION_SAMPLE_1"），
     但：
       · 它的身份承载窗口字段仍是 PENDING_GATE_2；
       · 它绑定 BM-AUTH-2 与 BTC/ETH（Sample #1 = 旧链 ETHUSDT 实测，2026-09-23）；
       · 它**不是**字节级 DatasetIdentity 记录（无 dataset_sha256 / dataset_identity_fingerprint）。
     ⇒ 不能据此声称"futures 的 T4 Dataset Identity 已执行"。
```

## 4. Why actual measurement windows cannot be reused

```text
FACT Attempt #1–#5 的窗口（r3–r7）都是 **measurement authorization window**，每次 24h，
     scope 为 SOLUSDT（r7: 2026-09-26T05:50:00Z → 2026-09-27T05:50:00Z）
FACT W2 的窗口是 Sample #1 的测量窗口（2026-09-23T12:40:48Z → 2026-09-24T12:40:48Z，BM-AUTH-2，ETHUSDT）
FACT 两者都属于"实测发生过的时间段"，而非"研究数据集定义"
FACT 恢复审计已判定：把这些窗口倒灌为 Research Dataset Window 属禁止操作
     （倒灌会让 dataset 定义由**结果**决定，破坏 T4 必须早于真实测量的因果不变量）
FACT 原始 design universe 为 BTC/ETH，而 Attempt #1–#5 实测为 SOLUSDT：
     用实测 symbol/窗口定义 dataset，会同时改写 universe 与 window 两项设计事实
```

## 5. T4 invariant violation

```text
FACT 规范阶梯（docs/governance/2026-09-20-hg-bm-07-research-binding-decision.md §6，normative）：
     T0 Research Unit LOCK
     T1 Economic Edge Hypothesis identity fixed
     T2 Measurement Procedure / Inclusion Contract frozen
     T3 Measurement Authorization
     T4 Final Measurement Dataset materialized + fingerprint frozen
     T5 ResearchRun
     T6 Measurement
     T7 Real Exchange Fill
     T8 EconomicSample
     T9 DIRECTIONAL_TRADE_EDGE
     Invariant 原文："T4 MUST precede any real Measurement / Real Fill. No later real outcome may
     retroactively change the Research Binding, Hypothesis Identity, Measurement Procedure,
     Inclusion Contract or Dataset Identity."

FACT futures unit 实际时序：
     T0 LOCK ✔（lock.json，186baa8b…）· T1 ✔（identity.json）· T2 ✔（inclusion/exclusion/economic contract）·
     T3 ✔（BM-AUTH-2 + Gate-2 Sample #1 记录；HG-1 另有 r3–r7 各次授权）·
     **T4 = NOT EXECUTED（无 dataset_identity.json；无字节级 dataset_sha256/指纹）** ·
     T6/T7/T8 = COMPLETED（Attempt #1–#5；Attempt #5 = COMPLETE，EconomicSample 3613f721…6ed7）

FACT 因此存在 invariant 冲突：真实测量与真实成交都已发生，而 T4 从未执行。
FACT 本决定包**不**判定该冲突应如何补救，也不把 T4 写成"历史上已执行"。
```

## 6. DECISION A — Dataset Window

```text
HUMAN DECISION A

是否正式为 BM-EDGE-FUTURES-ROUNDTRIP-1 定义一个 Dataset Window？

start_utc = __________________
end_utc   = __________________

（可选项，由 Human 勾选其一）
[ ] 定义一个新的 Dataset Window（填入上面两行）
[ ] 明确维持"未定义"（PENDING_GATE_2），并接受 T4 无法完成
[ ] 其他明确裁定：__________________________________
```

```text
FACT 这个 Window 将是**新的 governance decision**，不是历史事实恢复：
     · 历史 artifact 中不存在该值（§3）；
     · 任何填写都必须能与实测窗口（§4）区分开，并在 artifact 中标注其来源为 Human Decision。
FACT Codex 不提议窗口值、不选择 start/end、不改变既有 artifact。
```

## 7. DECISION B — T4 Remediation

```text
HUMAN DECISION B

是否允许对已经发生真实 Measurement 的 BM-EDGE-FUTURES-ROUNDTRIP-1
执行一个明确标记为 REMEDIATION 的 T4 Dataset Materialization？

[ ] APPROVE REMEDIATION
[ ] REJECT REMEDIATION

若 APPROVE，还必须明确（四项均为必填，缺一即 fail-closed）：
    t4_remediation_at_utc  = __________________
    remediation_authority  = __________________（具体人类身份/授权来源）
    remediation_reason     = __________________（为何需要补救）
    original_t4_status     = NOT EXECUTED      （固定值，不得改写为"历史已执行"）
```

```text
FACT 允许与不允许的表述边界：
     允许：produced_by = REMEDIATION · original_t4_status = NOT EXECUTED ·
           t4_remediation_at_utc · remediation_authority · remediation_reason
     禁止：任何形式的 "T4 historically executed" / 回填时间戳 / 改写 Gate-1、
           Sample #1 T4 声明、lock、identity、identity_binding 或既有 sample
FACT 若 REJECT：T4 永久记录为 NOT EXECUTED，DatasetIdentity/ResearchRun/ResearchResult
     保持 BLOCKED（并需另行裁定 futures 主线的后续形态）。
```

## 8. Secondary provenance / consistency issues（B-3 ~ B-6，本轮仅记录）

```text
B-3 mapping fingerprint 不一致：
     unit 工件声明 186f2cde25140a38cab26cbbbbf110341d1f3bdb27e5cc4299bde885e21beccb（旧链）
     registry ACTIVE 行与 r6/r7 实测绑定 1399e22ddeecb953cea0a1c386110c5e7e5b89c0ceca2c782030178e16103234（新链）
B-4 universe 不一致：
     original design = BTCUSDT / ETHUSDT；实际测量 = SOLUSDT
B-5 dataset_declaration 指纹不可重算：
     dataset_declaration.json.dataset_identity_fingerprint = 6387afe9…346a3d
     但按其自身内容重算得 0c93e771…（去掉 5 个 economic-edge 扩展字段得 f191a0e6…），均不等
B-6 同名不同义：
     Gate-1/admission：valid_sample_target 50 · measurement_attempt_cap 60（unit 级测量战役目标）
     HG-1 declarations：valid_sample_target 1 · attempt_cap 1（每次 declaration 的 attempt 上限）
FACT B-3~B-6 均不得被顺手修复；它们各自需要独立的 Human 裁定。
```

## 9. Explicit prohibited shortcuts（Decision A/B 批准之前一律禁止）

```text
禁止：DatasetIdentity materialization
禁止：ResearchRun materialization
禁止：ResearchResult / ResearchEvidence / QualificationResult / Candidate / EvidencePackage /
      CertificationDecision / CanonicalStrategyDefinition / ProductionStrategyAuthority /
      StrategyDecision / TradeIntent / C07 / C08 / Mainnet
禁止：Actual Measurement → retroactive Dataset（用实测窗口/符号/成交反推 dataset 定义）
禁止：把 W2（Sample #1 窗口）或 W3（Attempt 窗口）当作 Research Dataset Window
禁止：把 lock.dataset_fingerprint（metadata）冒充 DatasetIdentity 字节指纹
禁止：把 6387afe9… 冒充字节级 dataset identity
禁止：为通过 adapter 而放宽/改写任何 fail-closed 检查
禁止：以 "T4 历史上已执行" 表述补救物化
禁止：修改 Frozen Zone / REAL_TRADING_ELIGIBLE / 任何既有 canonical artifact / 任何阈值
```

## 10. Exact artifacts that will be produced after approval（仅列出，本轮不执行）

```text
仅在 Decision A 与 Decision B 双双 APPROVE 后，且只复用既有 contract 与既有 producer（不新增 schema）：

P-1  T4 Final Measurement Dataset Declaration（新文件，不覆盖既有）
     docs/research/BM-EDGE-FUTURES-ROUNDTRIP-1/measurement_dataset_declaration.json
     由既有 producer 生成：contracts.bootstrap_measurement_dataset
        .dataset_declaration_payload(...)  →  .dataset_declaration_bytes(...)
        （身份 = dataset_declaration_fingerprint(payload)）
     内容须含：research_unit_ref · lock_sha256 · identity_sha256 · hypothesis_mapping_fingerprint ·
              procedure/inclusion/exclusion/economic-measurement contract identities ·
              canonical_scope（含 Human 决定的 window）· universe_binding_semantics · dataset_provenance
     并须通过 verify_dataset_declaration(...)

P-2  Dataset Identity record（新文件）
     docs/research/BM-EDGE-FUTURES-ROUNDTRIP-1/dataset_identity.json
     kind = bootstrap_measurement_dataset_identity_record
     由既有 producer 生成：application.dataset_manifest.build_dataset_identity(...)
        dataset_ref            = "BM-EDGE-FUTURES-ROUNDTRIP-1-MEASUREMENT-DATASET"
        identity_bearing_files = [P-1 的路径]
        dataset_window         = Human 决定的 window
        lock_sha256            = 186baa8b…ec035
     生成 dataset_sha256 与 dataset_identity_fingerprint，并以
        application.dataset_manifest.verify_dataset_identity(...) 复算通过
     （形态与 Spot 的 docs/research/BM-EDGE-ROUNDTRIP-1/dataset_identity.json 完全同构）

P-3  两个新文件都必须携带 REMEDIATION 标记（Decision B 的必填四项）：
        produced_by = REMEDIATION · original_t4_status = NOT EXECUTED ·
        t4_remediation_at_utc · remediation_authority · remediation_reason

P-4  验证：仿既有 tests/test_bootstrap_measurement_materialization.py 的方式，
     对 P-1/P-2 做确定性重算（declaration payload 指纹、dataset_sha256、dataset_identity_fingerprint）
     与 verify_dataset_identity 全通过；Frozen Zone 保持 ZERO-DIFF。

FACT 以上 producer 全部已存在；不需要新 schema、不需要修改任何既有 artifact、
     不需要修改 unit resolver / adapter / Frozen Zone。
```

## 11. Exact next gate after approval

```text
STEP-1  Decision A + Decision B 裁定（本文件）
STEP-2  T4 remediation 物化（P-1/P-2，带 REMEDIATION 标记）+ 确定性重算验证
STEP-3  【仍待独立裁定的 Human Gate】前一轮 addendum 2 §5 的 P1/P2：
        该字节级 DatasetIdentity 如何被消费 ——
          (α) 新链的 ResearchUnit dataset 绑定改为消费它；或
          (β) 明确 adapter 的 dataset 检查应针对 binding 记录的字节级指纹。
        在此之前 ResearchResult 仍会以 DATASET_BINDING_MISMATCH fail-closed。
STEP-4  仅在第 3 步裁定后：ResearchRun（既有 hg13 builder）→ ResearchResult（既有 adapter）
        → ResearchEvidence → Qualification → Candidate → EvidencePackage → Certification
        （Certification 需独立 Human Approval）→ Authority（需独立 Human Grant）→
        StrategyDecision → TradeIntent → C07 → C08 → REAL MAINNET HUMAN GATE
FACT 上述每一步都不得自动跨越 Human Gate；本决定包不授权任何一步。
```

## 12. CURRENT STATE（本轮唯一结论）

```text
STATE D — HUMAN GATE READY

Research Dataset Definition
= PARTIALLY RECOVERED（source/market/venue/universe/granularity/schema/procedure = FACT；
  dataset window = 历史从未定义）

Dataset Window
= HUMAN DECISION REQUIRED（Decision A）

T4 Materialization
= HUMAN GOVERNANCE DECISION REQUIRED（Decision B；当前事实为 NOT EXECUTED）

DatasetIdentity      = BLOCKED
ResearchRun          = BLOCKED
ResearchResult       = BLOCKED
Downstream（ResearchEvidence / Qualification / Candidate / EvidencePackage /
            Certification / Authority / StrategyDecision / TradeIntent / C07 / C08 / Mainnet）
= NOT ENTERED

Decision A required: Dataset Window
Decision B required: T4 Remediation Authorization
```

```text
本轮零写入 / 零修复 / NO COMMIT / NO PUSH；Frozen Zone ZERO-DIFF；
未修改任何既有 canonical artifact，未替 Human 选择窗口，未决定 remediation。
```
