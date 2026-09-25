# D-RC-01 — Human-Approved Identity Declaration Verification

> **Type:** Read-only verification of a NEW human-approved canonical declaration (no registry mutation)
> **Date (UTC):** 2026-09-25T13:35Z (local 21:35)
> **Baseline HEAD:** `e458222b53bb6f26913bd720153457ba437afb7e` — unchanged, no commit, no push
> **Language:** 简体中文 · 标记 HISTORICAL FACT / NEW HUMAN-APPROVED DECLARATION / INFERENCE / HUMAN DECISION

## 1. Baseline

```text
FACT HEAD e458222b… · master · staged 0 · unstaged 49（既有）· Frozen Zone = ZERO-DIFF
FACT REAL_TRADING_ELIGIBLE = FALSE · registry 未变（4883528CA98BC442，1 行）· sample1 未变（753571454BE6151B）
```

## 2. 本轮声明与验证对象

```text
NEW HUMAN-APPROVED CANONICAL DECLARATION（2026-09-25，本轮 Human 明确批准；**不是**从历史 artifact 恢复）
    research_hypothesis_ref  = EXECUTION_ECONOMIC_EDGE_FUTURES_ROUNDTRIP
    production_hypothesis_id = EXECUTION_ECONOMIC_EDGE_FUTURES
    effective_version        = v1

HISTORICAL FACT（既有真实工件，未被本轮修改）
    research_unit_ref = BM-EDGE-FUTURES-ROUNDTRIP-1
    lock_sha256       = 186baa8be3c9de4b32c1d13fd6bdface1f88b63576963b70a09c2015e69ec035
    4 个 human-approved 工件声明的 mapping fingerprint =
        186f2cde25140a38cab26cbbbbf110341d1f3bdb27e5cc4299bde885e21beccb
    （t4_final_declaration.json · identity_binding.json · dataset_declaration.json · evidence/sample1.json）
```

## 3. 机械验证结果（使用既有 HypothesisMappingRecord，未重写算法）

```text
computed mapping_fingerprint = 1399e22ddeecb953cea0a1c386110c5e7e5b89c0ceca2c782030178e16103234
declared mapping_fingerprint = 186f2cde25140a38cab26cbbbbf110341d1f3bdb27e5cc4299bde885e21beccb
MATCH = FALSE
（附带 computed record_fingerprint = f83babd78281d3cfe0d45f4cd0cfe7ec9f17115fffd8a48d21a51d4698415630）
```

## 4. 判定（按本轮规则 §3）

```text
CASE B — D-RC-01 FINGERPRINT MISMATCH

Human-approved identity:
    research_hypothesis_ref  = EXECUTION_ECONOMIC_EDGE_FUTURES_ROUNDTRIP
    production_hypothesis_id = EXECUTION_ECONOMIC_EDGE_FUTURES
    effective_version        = v1
computed: 1399e22ddeecb953cea0a1c386110c5e7e5b89c0ceca2c782030178e16103234
declared: 186f2cde25140a38cab26cbbbbf110341d1f3bdb27e5cc4299bde885e21beccb

No registry mutation performed.
未修改 identity / fingerprint / lock / research_unit_ref；未猜测旧值；未创建任何工件。
```

## 5. 为什么不匹配会造成真实后果（下游影响，INFERENCE）

```text
INFERENCE mapping_fingerprint 是 ResearchRun 与每个 EconomicSample 的 identity 输入：
    research_run_id        = f(run_kind, research_unit_ref, lock_sha256, dataset_identity_fingerprint,
                               hypothesis_identity_fingerprint, economic_unit_version)
    economic_sample_id     = f(lifecycle_identity, research_unit_ref, lock_sha256,
                               dataset_identity_fingerprint, hypothesis_identity_fingerprint,
                               economic_unit_version)
    canonical_sequence_id  = f(research_run_id, samples, partition proof)
⇒ 若把该 unit 的 mapping fingerprint 换成 1399e22d…，则真实 run id 不再是 c3c8060a…，
   sample1 的 economic_sample_id 与 sequence 指纹也不再成立（它们是在 186f2cde… 之下产生的）。
FACT 因而只有两条自洽路径，且都必须由 Human 裁定（agent 不得自选）：
  (A) 新声明生效：以 1399e22d… 建立新的身份链，既有 4 个工件中的 186f2cde… 记录必须被裁定为
      superseded/legacy（不得就地改写；若需要与新链一致的真实证据，必须产生**新的**工件/新测量授权），
      即现有 sample1 不能直接用于新链的 canonical 结果。
  (B) 既有指纹链生效（186f2cde… 为准）：则三字段必须是能哈希到 186f2cde… 的那一组；
      本轮溯源（2026-09-25-drc01-identity-provenance-trace.md）已证明该组值在仓内不存在，
      因此这条路需要 Human 另行提供或裁定指纹本身有误。
HUMAN DECISION 需要明确选择 (A) 或 (B)，并（若选 A）一并裁定既有 4 个工件的映射指纹记录如何登记为 legacy。
```

## 6. 未执行与保持状态

```text
FACT 未注册 mapping（registry 哈希未变）· 未形成 ResearchRun / ResearchResult / ResearchEvidence ·
     未附着 DecisionArtifact · 未运行 Qualification · 未创建 Candidate / EvidencePackage / Certification /
     Authority / StrategyDecision / TradeIntent
FACT 未修改 Frozen Zone / REAL_TRADING_ELIGIBLE / 任何 contract / sample1 / 既有工件
FACT 未 commit / 未 push / 未 reset / 未 restore / 未 clean / 未 stash / 未删除未知文件
STATE B — HUMAN GATE（fingerprint mismatch 需 Human 裁定 (A)/(B)）
```
