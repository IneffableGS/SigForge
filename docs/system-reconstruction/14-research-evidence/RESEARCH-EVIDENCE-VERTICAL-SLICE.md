# Research Evidence Vertical Slice

Status: IMPLEMENTED; REAL-DATA VERIFICATION PENDING

## Goal

将已 canonical admitted 的 ResearchRun 显式 reload、验证后交给现有 measurement producer，并以既有 `EvidenceIdentityV1` 写入可 reload、append-only 的 AlphaEvidence store；随后用真实 Binance 历史数据验证完整 provenance。

## Baseline

- Branch: `codex/research-evidence`
- HEAD: `1c2b07bc8df15120452469f19beca3a50f01e157`
- Worktree: clean before slice changes
- Focused baseline: 30 passed (`test_slice_c_measurement_evidence.py`, `test_research_admission_contract.py`, `test_hg13_research_run_store.py`)
- Frozen Zone: baseline zero-diff

## Approved Implementation Plan

1. 在 `tests/test_research_evidence_vertical_slice.py` 先添加 producer binding、unbound/错误绑定拒绝、store reload/tamper/identity/conflict 的行为测试并观察预期失败。
2. 在 `src/sigforge/application/` 增加最小 canonical evidence orchestration 与 AlphaEvidence store；复用既有 ResearchRun/requirement/replay/dataset contracts、`measure_admitted_run`、`validate_alpha_evidence` 和 `EvidenceIdentityV1`，不更改 identity 或统计语义。
3. 复跑 focused tests；若指定 run 不存在，使用主配置 BTC/USDT、1h、`ohlcv_limit=1000` 与 H03 `req-h03-direct-v1`，经 `CcxtOHLCVSource` 与 `canonical_research_entry` 建立 fresh real Binance run，再产出、保存、reload 并验证 evidence。60 bars 的旧 admission smoke window 和 experiment0 配置均不作为 H03 measurement 窗口。
4. 运行相关 regression；审查 Frozen Zone、提交范围和最终 diff；只提交本 Slice 文件，不 push。

## Scope and Guardrails

- Allowed paths only: `src/sigforge/application/`, `tests/`, `docs/system-reconstruction/`.
- Do not change ResearchRun, DatasetIdentity, ReplayManifest, ResearchRequirement, AlphaEvidence statistical semantics, or `EvidenceIdentityV1` semantics.
- No new identity namespace, synthetic production evidence, legacy producer dependency, or downstream Claim/Qualification/Candidate/Certification/Authority/StrategyDecision/D7/TradeIntent/Execution work.
- Frozen Zone must remain zero-diff; push is not authorized.

## Implementation Results

- Added `produce_canonical_research_evidence`: exact run-id reload, admitted binding check, exact H03 requirement resolution, explicit replay reload, canonical run/sequence binding reload, dataset-byte verification, and explicit hypothesis/dataset match before measurement.
- Added identity-keyed, no-overwrite AlphaEvidence artifacts. Persist/reload validates the existing AlphaEvidence contract, recomputes EvidenceIdentityV1 from the bound run and measurement record, then remeasures the verified local dataset to reject coherent record+evidence tampering.
- The producer calls existing `measure_admitted_run` with its artifact sidecar disabled; statistics, TCA, OOS protocol, and EvidenceIdentityV1 fields remain unchanged.
- Focused + relevant regression command: 90 passed. Python compile check and `git diff --check`: passed.

## Real Binance Evidence

Pending.

## Verification and Git

- HEAD before: `1c2b07bc8df15120452469f19beca3a50f01e157`
- Frozen Zone: zero-diff before implementation; current diff check returned no Frozen Zone paths.
- Original checkout `D:\SigForge` was not edited; its pre-existing WIP remains outside the managed worktree.
- Commit and real-data verification: pending.
