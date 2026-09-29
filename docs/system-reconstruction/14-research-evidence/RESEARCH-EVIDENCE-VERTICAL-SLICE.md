# Research Evidence Vertical Slice

Status: RESEARCH EVIDENCE VERTICAL SLICE = PASS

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

- Requested run `fa96131ca059077247ce6f1776b10c223d2fa66370e7132cbd84858f6f6086ce`: not found in either `data/research_runs` or `data/foundation_runs`; approved fresh-run fallback used.
- Source: `CcxtOHLCVSource(testnet=False, default_type="spot")`; provider `ccxt_ohlcv`; H03 requirement `req-h03-direct-v1`; Admission `ELIGIBLE`.
- Existing H03 configuration: BTC/USDT, 1h, 1000 bars; actual window comes from venue timestamps, not an invented date range.

```text
ResearchRun:       9d00265bb5de9d6878c8f64cae0f518931b8a5a0556b571be824e2c1bda8c166
Dataset:           binance-spot-btcusdt-1h-1787104800000-1790701200000
DatasetIdentity:   aa16d5b5e9af193dc0892d6b108da88d9d11dde8a9b1ba9748cc5c151fa8388e
ReplayManifest:    binance-spot-btcusdt-1h-1787104800000-1790701200000-replay
Requirement:       req-h03-direct-v1
Admission:         ELIGIBLE (provider=ccxt_ohlcv)
EvidenceIdentity:  123b1a57877f0b13e9bef113d739b25ccc2f36c8587e35f42f2a0f2f02e27403
Bars / OOS:        1000 / 944
Evidence sample_n: 468
Measurement:       net_edge=-15.945 bps; CI=[-26.075, -5.814] bps
Reload:            identity and remeasured local-data content verified
Store:             data/research_runs/research-evidence-v1/evidence/store/<EvidenceIdentityV1>.json
```

## Verification and Git

- HEAD before: `1c2b07bc8df15120452469f19beca3a50f01e157`
- Implementation commit: `d2c849ee5d89e157f3d87f68e90580ab7af42343` — `feat(research): add canonical evidence production`.
- Focused slice tests: 13 passed; focused + relevant regression set after real-data verification: 90 passed.
- Python compile check and `git diff --check`: passed. Full pytest: NOT RUN.
- Frozen Zone: ZERO-DIFF.
- Pre-existing WIP preserved: YES; all original checkout changes remain in `D:\SigForge`, with no overlap staged or committed.
- Push: NOT DONE.

## Boundary and Provenance

```text
Binance historical data
→ DatasetIdentity
→ ReplayManifest
→ ResearchDataAdmission
→ ResearchRequirement
→ ResearchRun
→ AlphaEvidence
→ EvidenceIdentityV1
→ append-only store + verified reload
```

```text
Claim = NOT ENTERED
Qualification = NOT ENTERED
Candidate = NOT ENTERED
Certification = NOT ENTERED
Authority = NOT ENTERED
StrategyDecision = NOT ENTERED
D7 = NOT ENTERED
TradeIntent = NOT ENTERED
Execution = NOT ENTERED
```

Remaining blocker: none within this Slice.
