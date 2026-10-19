# Measurement-Plane Commit Boundary Audit

> **Type:** Engineering commit-boundary evidence（本轮**未提交**；边界审计 + 定向验证）
> **Round:** 2026-09-26 · `MEASUREMENT PLANE COMMIT BOUNDARY & CLEAN COMMIT`
> **HEAD (unchanged):** `bc1297c` · branch `master` · ahead 29 / behind 0 · staged = empty
> **Language:** 中文简体 · 标记 FACT / COMMIT_READY / NOT_COMMIT_READY / UNRELATED / BLOCKED
> **Terminal state of this round:** `STATE = COMMIT BLOCKED`（详见 §6：capability 与 T4 未闭合部分存在硬依赖）

## 1. Baseline（本轮实测，未假设旧状态）

```text
FACT HEAD = bc1297c（"test(strategy-execution): keep the offline foundation authority window live"）
FACT branch master · origin divergence = ahead 29 / behind 0 · staged = 空
FACT Frozen Zone = ZERO-DIFF · git diff --check = clean
FACT REAL_TRADING_ELIGIBLE = FALSE（33 blockers）· Production Strategy Authority = EMPTY {"records":[]}
FACT R8：Attempt #7 = COMPLETE · Attempt #8 = NOT EXECUTED（本轮未 reserve / 未 submit / 未调用 order 端点）
FACT working tree = 15 tracked-modified + 22 untracked（CHG-057…061 capability + T4 remediation chain + 无关遗留）
FACT Measurement → Candidate = 仍为 PENDING_HUMAN_DECISION（本轮未做任何相关修改）
```

## 2. 治理依据复核（FACT）

```text
FACT CHG-2026-09-057 = measurement-only qualification（OPTION A，`HG-MQ-OPTION-A-2026-09-26`）
FACT CHG-2026-09-058 = MQ threshold（`HG-MQ-THRESHOLD-2026-09-26`：50 samples / 0 bps）
FACT CHG-2026-09-059 = aggregate definition（`HG-MQ-AGGREGATE-2026-09-26`：Σnet_pnl/Σentry_notional×10000）
FACT CHG-2026-09-060 = declaration cap/target 扩展 + ResearchResult multi-sample（Human Decision 方案 (ii)）
FACT CHG-2026-09-061 = R8 canonical slippage（`HG-R8-CANONICAL-MEASUREMENT-001`，1e-6 bps ROUND_HALF_EVEN）
FACT Measurement → Candidate：docs/governance/2026-09-26-measurement-to-candidate-boundary-decision-package.md
     保持 PENDING_HUMAN_DECISION；本轮未触碰
FACT 全表检索 CHANGE-LEDGER：没有记录 T4 remediation / P2 = α / dataset_identity.json /
     measurement_dataset_declaration.json / research_dataset_identity_binding
     （唯一 "P2" 命中来自 notification 轴的优先级字符，与本线无关）
```

## 3. Commit candidate boundary（文件 + hunk 级判定）

```text
COMMIT_READY（CHG-057…061 的 capability 本体）
  src/sigforge/contracts/measurement_qualification_result.py（新，CHG-057）
  src/sigforge/contracts/measurement_qualification_threshold.py（新，CHG-058）
  src/sigforge/contracts/measurement_qualification_aggregate.py（新，CHG-059）
  src/sigforge/application/measurement_qualification_{store,verifier}.py（新，CHG-057）
  src/sigforge/contracts/research_result.py（sample_membership 条件化身份键，CHG-060）
  src/sigforge/application/research_result_adapter.py（多 sample 承载 + 授权 aggregate，CHG-060）
  src/sigforge/application/futures_provenance.py（canonical slippage 规则，CHG-061）
  src/sigforge/application/futures_declaration_measurement.py（cap/target ≥1 + unit 上限，CHG-060）
  scripts/bm_edge_futures_declaration_write.py（--attempt-cap/--valid-sample-target + 剩余预算，CHG-060）
  tests/test_futures_measurement_provenance.py · test_futures_declaration_{runner,writer}.py ·
     test_research_result_economic_adapter.py · test_futures_gate1_artifacts.py ·
     test_bootstrap_measurement_materialization.py
  docs/governance/2026-09-26-measurement-only-qualification-decision.md（CHG-057）
  docs/governance/2026-09-26-measurement-qualification-threshold-decision.{md,json}（CHG-058）
  docs/governance/2026-09-26-measurement-qualification-aggregate-decision.{md,json}（CHG-059）
  docs/governance/2026-09-26-r8-canonical-measurement-decision.md（CHG-061）
  docs/governance/2026-09-23-futures-measurement-gate1-decision-package.md §7（CHG-061 contract 附注）
  docs/audits/2026-09-26-measurement-qualification-{threshold-gate,aggregate-gate}/（CHG-058/059 工件）
  docs/audits/2026-09-26-{real-measurement-qualification-convergence,research-to-mainnet-convergence,
     r8-measurement-campaign-convergence.md,r8-measurement-campaign-convergence/}（执行记录）

COMMIT_READY 但被硬依赖阻断（见 §6）
  src/sigforge/application/measurement_qualification_producer.py（CHG-057 producer）
  tests/test_measurement_qualification.py（CHG-057/058/059 的 42 项定向测试）

NOT_COMMIT_READY（T4 remediation chain：治理记录缺失）
  docs/research/BM-EDGE-FUTURES-ROUNDTRIP-1/measurement_dataset_declaration.json
  docs/research/BM-EDGE-FUTURES-ROUNDTRIP-1/dataset_identity.json
  docs/research/BM-EDGE-FUTURES-ROUNDTRIP-1/research_dataset_identity_binding.json
  src/sigforge/application/research_dataset_identity_binding.py（P2 α binding contract）
  src/sigforge/application/research_unit_resolver.py（P2 α resolver hunks）
  tests/test_futures_t4_remediation_binding.py
  docs/audits/2026-09-23-research-to-authority-convergence.md 的 ADDENDUM 3/4 段
  docs/audits/2026-09-26-bm-edge-futures-{original-dataset-recovery,t4-remediation-human-gate,
     t4-remediation-convergence/}
  reason = CHANGE-LEDGER 无对应授权记录（Human Decision A / B / P2 α 仅记录在 ADDENDUM 4）

UNRELATED（明确排除）
  .codex/ · docs/research/rcs-15a/docs_corpus.json ·
  docs/audits/2026-09-25-hg1-fresh-preview-blocker.md · docs/audits/2026-09-25-hg1-real-measurement.md
```

## 4. CHG 逐项判定（§4/§5）

```text
CHG-057 = COMMIT_READY（授权 ✅ · contract/producer/store/verifier ✅ · 定向测试 ✅ ·
          被 snapshot-2…8 使用 ✅ · 无 TODO/synthetic/legacy ✅ · 未改 Frozen Zone ✅ ·
          未改 Candidate/Certification/Authority 语义 ✅）
CHG-058 = COMMIT_READY（阈值工件 db4d3089… 被 snapshot-4…8 使用）
CHG-059 = COMMIT_READY（aggregate 工件 84cdeb96… 被 snapshot-4…8 使用）
CHG-060 = COMMIT_READY（r8 declaration cap 55/target 49 + snapshot-2…8 多样本承载）
CHG-061 = COMMIT_READY（治理记录 + Contract §7 + R8#3 raw 逐字节保留 + R8#6 起运行时即 canonical）
FACT 不存在 CHG 自身的未解决治理缺口（STATE C 不成立）
```

## 5. Targeted tests（§9，本轮实测）

```text
PASS tests/test_measurement_qualification.py + test_futures_measurement_provenance.py +
     test_futures_declaration_runner.py + test_futures_declaration_writer.py +
     test_research_result_economic_adapter.py + test_futures_gate1_artifacts.py +
     test_bootstrap_measurement_materialization.py + test_candidate_lifecycle.py +
     test_mainline_seam_failclosed.py = 167 passed
FACT Candidate fail-closed 边界（MeasurementQualification 不会自动成为 Candidate）由
     test_measurement_qualification gate Q2 + test_candidate_lifecycle +
     test_mainline_seam_failclosed 覆盖，全部通过
FULL pytest = NOT RUN
```

## 6. BLOCKED 原因（本轮核心发现）

```text
FACT CHG-057 producer 对 P2 α binding 模块是硬依赖：
  measurement_qualification_producer.py:34
      from sigforge.application.research_dataset_identity_binding import binding_from_document
  （:202 无条件调用；tests/test_measurement_qualification.py 亦依赖该模块与 producer）
FACT 同一 binding 模块亦被 research_unit_resolver.py:222（P2 α）与
     tests/test_futures_t4_remediation_binding.py 使用
⇒ 按 §6/§11 排除 T4 未闭合部分时：
   (a) 排除 binding 模块 ⇒ 被提交的 producer（CHG-057 本体）import 失败，其 42 项测试无法运行；
   (b) 连 producer + test_measurement_qualification.py 一并排除 ⇒ 只剩无核心 producer、无定向测试的
       片段，不构成 CHG-057 capability（违反 §5 纳入标准第 4/5 条）
⇒ 依 §15：STATE = COMMIT BLOCKED（capability 与 T4 remediation 未闭合部分无法安全分离）

未做的事（严格遵守 §1/§3/§6/§11）
  · 未 commit / 未 push / 未 reset·restore·clean·stash / 未删除或覆盖任何文件 / 未 stage 任何文件
  · 未修改 CHANGE-LEDGER（不自行补治理记录）· 未改动 Frozen Zone
  · 未执行 R8 Attempt #8 · 未创建 Candidate / EvidencePackage / Certification / Authority /
    StrategyDecision / TradeIntent · 未触碰 Measurement → Candidate boundary
```

## 7. Required Human Decision（解除阻塞的最小输入）

```text
OPTION 1（补治理记录）：为 T4 remediation / P2 = α chain 提供正式 CHANGE-LEDGER 记录所需的人类元数据
   （decision_id · approved_by · approved_at_utc · effective_at_utc），
   之后 binding 模块 + resolver α + T4 artifacts 可纳入同一 measurement-plane commit。
OPTION 2（显式接受依赖）：明确授权把 research_dataset_identity_binding.py 作为 CHG-057 的依赖一并提交，
   其 CHANGE-LEDGER 行事后补齐。
OPTION 3（保持现状）：capability 继续留在 working tree，待治理记录齐备后再提交。

其余待决 Human Gates（未变）：GATE A RESUME R8 FROM ATTEMPT #8 ·
  GATE B MEASUREMENT → CANDIDATE BOUNDARY · GATE C CERTIFICATION APPROVAL ·
  GATE D PRODUCTION STRATEGY AUTHORITY GRANT · GATE E REAL MAINNET FUND AUTHORIZATION
```

## 8. Working tree（本轮结束时，与开始时一致）

```text
FACT new commit SHA = 无（本轮未提交）
FACT HEAD = bc1297c（未变）· staged = 空
FACT tracked-modified = 15 项（CHG-057…061 + T4 remediation + ADDENDUM 3–6 + CHANGE-LEDGER）
FACT untracked = 22 项（capability 新文件 + T4 artifacts + 既有无关项）
FACT .codex/ · docs/research/rcs-15a/docs_corpus.json · 两份 2026-09-25 hg1 草稿 = 未被触碰
FACT Frozen Zone = ZERO-DIFF · REAL_TRADING_ELIGIBLE = FALSE · R8 Attempt #8 = NOT EXECUTED
```
