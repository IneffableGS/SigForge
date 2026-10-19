# VS-02C — Claim Plane → Qualification（主交付文档）

> **NOTE (2026-10-01):** the sections below are the original VS-02C IC claim-plane
> record. The **H03 EVENT evidence → claim → qualification** result of the current
> VS-02C Phase B is appended at the end of this same file under
> "REAL H03 EVENT EVIDENCE → CLAIM PLANE → QUALIFICATION".

---

# REAL H03 EVENT EVIDENCE → CLAIM PLANE → QUALIFICATION

> Phase B of VS-02C (approved decision package HD-1…HD-9 all = A, except HD-4 = B).
> Additive only: no contract, threshold, identity, gate or execution-plane change.
> Baseline `master` @ `35a784f`, 2026-10-01.

## 1. Executive Result

```text
VS-02C Verdict:   PASS
Claim Plane:      PASS      (real H03 EVENT evidence entered the canonical claim plane)
Claim Verdict:    LONG = CLAIMED · SHORT = NOT_CLAIMED
Qualification:    LONG = NOT_QUALIFIED · SHORT = NOT_QUALIFIED
Candidate:        NOT_RUN
Certification:    NOT_RUN
EconomicBinding:  NOT_AVAILABLE
Real Orders:      ZERO
```

```text
Success definition met (§28): REAL H03 EVENT -> canonical EVENT Claim Measurement ->
canonical ClaimSubmission -> real ClaimVerdict -> EXISTING Qualification Producer ->
real QualificationResult. QUALIFIED was never a target and was not reached (the
robustness / replication / multiplicity criteria stay NOT_RUN by existing design).
```

## 2. Approved Human Decisions

| ID | Decision | Effect in this slice |
|---|---|---|
| HD-1 | A — DIRECTIONAL_RETURN accepts the EVENT observation population | the claim measures EVENT observations, not per-bar STATE |
| HD-2 | A — sample_n per direction | LONG 14 / SHORT 14 (never pooled 28) |
| HD-3 | A — two direction submissions, one multiplicity family | two `ClaimSubmission`s, m = 2 |
| HD-4 | B — minimal EVENT claim measurement producer | new `application/h03_event_claim.py` |
| HD-5 | A — claim keeps the existing claim-plane CI construction | claim CI computed by `claim_stats._bootstrap_ci`; the MBB interval stays research evidence |
| HD-6 | A — direction-level `EvidenceIdentityV1` via the existing constructor | two direction identities; `research_evidence_ref` carried in existing lineage fields |
| HD-7 | A — reuse `directional_family_multiplicity` | family dict + `evaluate_multiplicity` governance object |
| HD-8 | A — any Qualification outcome acceptable | both directions = NOT_QUALIFIED, recorded as-is |
| HD-9 | A — gross signed bps input, 17 bps applied once | `cost_applied_count = 1`; no legacy runtime artifacts |

## 3. H03 Evidence

```text
ResearchRun      b50a4cbc2e64553d91d5ab7235eb1285b9c2726d0f6b5413cfea77df1a89f5f5  (CANONICAL_BOUND)
Dataset          dataset_ref binance-spot-btcusdt-1h-1787176800000-1790773200000 (1000 closed bars)
AlphaEvidence    gross 105.741 / net 88.741 / tca 17 / n 14 (evidence/alpha_evidence.json)
EvidenceIdentity bc69f60d3ab42f54104d525fcae8dc03f381c2bc248f2fe5a11bc84c7cec33b2
Contract v2      c3dbf40df93eaa06f3c994071710eabac72a7915e90481c51107df72df0c25e2  (EVENT, horizon 9)
MBB inference    statistical_contract/inference/{long,short}.json
                 LONG  CI [15.484059, 166.233235] · SHORT CI [-30.977157, 33.922550]
                 (block L=3, R=5000, percentile central 95% — RESEARCH inference evidence only)
```

## 4. Claim Producer

```text
file      src/sigforge/application/h03_event_claim.py            (NEW, additive)
entry     run_h03_event_claim(run_root, requirements_path, requirement_id,
                              research_evidence_ref, research_inference_ref, seed)
reuse     detect_crossover_events + measure_event_direction_oos (EVENT measurement)
          EvidenceIdentityV1 (direction-level identity)
          _append_measurement / build_directional_submission / evaluate_directional_claim
          directional_family_multiplicity / evaluate_multiplicity
          directional_claim_to_qualification -> build_qualification_result
          QualificationResultStore (round-trip persistence)
params    horizon 9 + EVENT + overlap ALLOW  <- the run's own contract v2
          MA 20/50                          <- canonical H03 foundation run config
          nothing hard-coded; a non-EVENT contract raises (refuse-to-run guard)
contract  load_canonical_run (CANONICAL_BOUND + binding verification) + dataset byte verification
legacy    no run_manifest.json / evaluation_contract.json reference, no
          research_foundation_run call, no research_evidence_qualification import
```

## 5. Claim Measurement

| direction | sample_n | gross_edge_bps | net_edge_bps | claim CI (percentile of the claim bootstrap) | R | window_seed | direction evidence_id |
|---|---|---|---|---|---|---|---|
| LONG | 14 | 105.741182 | 88.741182 | [27.571516, 148.748147] | 5000 | 11400714819323198485 | 6f9306a5bc1c9fe4d815117b347821a91732520e2fd2d8e0cb762f7ddb5d6eab |
| SHORT | 14 | 9.749105 | −7.250895 | [−34.842094, 22.279265] | 5000 | 11400714819323198485 | 1202a91358c17213d917c2fe36fb8cad7d5a672e8ebe247dfd01d040b9c4271e |

```text
cost_applied_count = 1 for both directions (net = gross − 17 exactly).
the claim CI is NOT the H03 MBB CI: for LONG the MBB interval is
[15.484059, 166.233235] while the claim interval is [27.571516, 148.748147]; they
are produced by different constructions and are never substituted for each other.
EVENT observations: 30 crossovers detected -> 28 usable (14 LONG / 14 SHORT).
sequence (both) = b13b3a09d84876a2cbac3b98adf89d104c113b823381900f972d1e244c59c818
                  (= ResearchRun.sequence_ref.sequence_id)
ledger row kind = directional_claim_measurement (EvaluationLedger
                  data/foundation_runs/vs02c-h03-foundation/directional_claim/evaluation.db)
```

## 6. Claim Verdict

```text
LONG  CLAIMED       reason directional_criterion_passed   (edge_bps > 0 AND ci_low_bps > 0)
SHORT NOT_CLAIMED   reason directional_criterion_failed   (ci_low_bps < 0)
verdicts produced by the EXISTING evaluate_claim (claim_verdict.py) through
evaluate_directional_claim; the stored statistic is recomputed from the raw signed
returns and must match within tolerance — a tampered row is rejected (INSUFFICIENT).
rule, threshold and construction unchanged.
```

## 7. Qualification

```text
LONG  claim_status CLAIMED      qualification NOT_QUALIFIED  criteria {oos PASS,
      robustness NOT_RUN, replication NOT_RUN, multiplicity NOT_RUN}
      result_id db39c38bc3c704360704549cf9b762b5a97d3fe0e6070db9680266f50f751f91
SHORT claim_status NOT_CLAIMED  qualification NOT_QUALIFIED  criteria {oos PASS,
      robustness NOT_RUN, replication NOT_RUN, multiplicity NOT_RUN}
      result_id 0ca6c8713940024f437990213a7ed4af4a160b1f8e655a2d7ae23184ea25bb2e

produced by the EXISTING directional_claim_to_qualification -> build_qualification_result;
persisted into the canonical QualificationResultStore with a verified round trip
(data/foundation_runs/vs02c-h03-foundation/qualification_store/{long,short}/…).
QUALIFIED requires claim_status = CLAIMED AND all four criteria PASS AND a
research-unit lock; robustness/replication are deliberately NOT_RUN in the A2
consumer, so QUALIFIED is unreachable — recorded, not "fixed" (HD-8).
multiplicity criterion: family = m 2 / holm-bonferroni / correction_required true,
governance status DECLARED -> criterion NOT_RUN (existing semantics, HD-7).
```

## 8. Provenance

| hop | identity | producer | store / artifact |
|---|---|---|---|
| Binance → dataset | DatasetIdentity (byte b4796dca… / logical 06db2dba…) | closed-candle acquisition (previous slice) | dataset/bars.jsonl + manifest |
| dataset → evidence | AlphaEvidence + EvidenceIdentityV1 bc69f60d… | h03_measurement_pipeline | evidence/alpha_evidence.json, evidence/evidence_identity.json |
| evidence → inference | H03 contract v2 c3dbf40d… + MBB artifacts | h03_statistical_inference | statistical_contract/{statistical_contract_v2.json, inference/*.json} |
| evidence → claim measurement | direction EvidenceIdentityV1 (6f9306a5… / 1202a913…) bound by run_id + evidence_id + sequence + direction | h03_event_claim | EvaluationLedger kind directional_claim_measurement |
| claim measurement → submission | ClaimSubmission (6-field binding) | build_directional_submission | directional_claim/<dir>/submission.json |
| submission → verdict | ClaimVerdict | evaluate_claim | directional_claim/<dir>/verdict.json |
| verdict → qualification | QualificationResult | directional_claim_to_qualification | directional_claim/<dir>/qualification.json + qualification_store |

```text
cross-links preserved: every measurement row and submission carries
research_evidence_ref = bc69f60d… and research_inference_ref = the MBB artifact
paths + content fingerprints; the direction identity's existing lineage field
(validation_trace_ids) carries the claim trace and the research evidence ref.
No new identity namespace, no new binding namespace.
```

## 9. Tests

```text
Focused:      rtk pytest tests/test_vs02c_h03_claim_qualification.py -q = 15 passed
              T1 real run loads · T2/T3/T4 EVENT-only + horizon 9 + no STATE fallback ·
              T5/T6 n=14 per direction · T7/T8 gross + single cost ·
              T9/T10 direction evidence identity + research evidence provenance ·
              T11–T14 exact run/evidence/hypothesis/sequence bindings ·
              T15/T16 submission + ledger persistence · T17–T19 real verdicts
              (recomputed deterministically) · T20 real qualification + store round trip ·
              T21 wrong binding rejected · T22 tampered measurement rejected ·
              T23/T24 old STATE artifact + old run 50ce0726 rejected ·
              T25–T27 no legacy foundation call / no run_manifest / no
              evaluation_contract · T28 deterministic replay of the EVENT measurement ·
              T29 provenance chain complete · plus a refuse-to-run guard on a
              non-EVENT contract.
Claim/Qualification regression:
              test_claim_verdict · test_claim_stats · test_claim_evidence ·
              test_claim_policy · test_a2_directional_claim · test_a2_closure ·
              test_phase12_claim_guards                     = 100 passed, 5 skipped
H03 + qualification regression:
              test_qualification_result · test_qualification_runtime_chain ·
              test_event_qualification_statistics · test_event_qualification_policy ·
              test_h03_statistical_inference · test_h03_closed_candle_acquisition ·
              test_h03_dataset_reproducibility · test_statistical_contract
                                                           = 186 passed
Real-data:    the H03 foundation run is REAL (Binance public, closed-candle); the
              VS-02C producer re-measures its own stored bytes — no fixture, no
              synthetic observation, no mocked canonical result.
Full pytest:  NOT RUN
```

## 10. Boundary

```text
changed/added by this slice
  src/sigforge/application/h03_event_claim.py                (NEW)
  tests/test_vs02c_h03_claim_qualification.py                (NEW)
  docs/system-reconstruction/12-vs02c/VS-02C-claim-plane-qualification.md (this file, extended)
  data/foundation_runs/vs02c-h03-foundation/directional_claim/**   (measurement /
     submission / verdict / qualification / multiplicity + evaluation.db)
  data/foundation_runs/vs02c-h03-foundation/qualification_store/** (canonical store)

unchanged (verified)
  22 / 17 / n>=50 / net>0 · H03 EVENT · horizon 9 · MBB L=3 / R=5000 / percentile ·
  H03 contract v1 (fingerprint 366c93e4…, file sha 602447e9…) · H03 contract v2
  (c3dbf40d…, not rewritten) · DatasetIdentity · ReplayManifest authority ·
  ResearchRun identity · AlphaEvidence contract · EvidenceIdentityV1 contract ·
  ClaimVerdict semantics · Qualification semantics · Certification / Authority /
  D7 / C06 / C07 / C08 / OMS / ExecutionTruth / EconomicSample /
  REAL_TRADING_ELIGIBLE · 12 user-WIP files
  new identity namespace: NONE · new Human Gate: NONE · synthetic evidence: NONE
  legacy runtime artifacts in the H03 foundation: NONE (run_manifest.json /
  evaluation_contract.json intentionally absent)
  Frozen Zone: ZERO-DIFF · Real orders: ZERO · Commit / Push: NOT DONE / NOT DONE
```

## 11. Remaining Issues

```text
R1  QUALIFIED is unreachable by existing semantics (robustness / replication are
    NOT_RUN in the A2 consumer and multiplicity stays NOT_RUN while DECLARED).
    Accepted by HD-8; producing those criteria is a later slice with its own gate.
R2  the claim's own CI construction (circular block bootstrap, block ⌊√n⌋, single
    sided quantiles) differs from the locked H03 MBB construction. Both are now
    recorded side by side; any future decision to make the claim carry the MBB
    interval requires a claim-side contract change (explicitly out of scope here).
R3  entry/exit semantics are still not fields of the H03 statistical contract (they
    live in the measurement code + artifact provenance).
R4  Holm p-value basis remains undefined; the multiplicity criterion therefore
    stays NOT_RUN rather than FAIL.
R5  inference-artifact consumer wiring and the deferred Change Ledger rows are
    still open (carried from earlier slices).
R6  the earlier governance-sync audit's P0 items (commit the H03 slice work,
    refresh docs/system-knowledge, decide the untracked H03 v1 freeze doc) remain
    outstanding; nothing was committed here.
```

## 12. Final Verdict

```text
VS-02C Verdict:   PASS
Claim Plane:      PASS
Claim Verdict:    LONG CLAIMED / SHORT NOT_CLAIMED
Qualification:    LONG NOT_QUALIFIED / SHORT NOT_QUALIFIED
Candidate:        NOT_RUN
Certification:    NOT_RUN
EconomicBinding:  NOT_AVAILABLE
Real Orders:      ZERO

STOP at QualificationResult (no Candidate / EvidencePackage / Certification /
Authority / StrategyDecision / D7 / TradeIntent / Execution).
```

> 单主文档原则（§6/§25）：本 Slice 只保留此一份报告 + run-root 运行产物。

## 1. Executive Result

- Claim Plane 可被真实证据调用：`evaluate_claim` 是纯函数（submission + ledger），READ-ONLY audit，从不写 ledger。
- 现有 producer 足够，无需新增 producer；缺 adapter + orchestration（§5-Q12）。
- 可达诚实结果：Path B（INSUFFICIENT → Qualification INSUFFICIENT）。CLAIMED 不可达的原因是真实缺失（universe panel 10 symbols/4h/210ts vs 本 run 单 symbol 1h），不是语义缺失。
- STOP 检查：14 项全通过，无一触发（§7）。

## 2. Baseline

- branch=master，HEAD=9d9eea3；VS-01A/B/C/D、VS-02A/B 全部视为 BASELINE（modified 12 + untracked 堆，未动）。
- Frozen Zone：ZERO-DIFF（开工）。
- 治理：D-1/HG-D-1/HG-C1-1/STOP-7/DEC-CERTAUTH/D7/L1 均为 CLOSED 且与代码一致；11-vs02a/11-vs02b 已读。

## 3. Claim Plane Audit（文件/函数级）

| # | 问题 | 答案 | 证据 |
|---|---|---|---|
| 1 | owner | claim plane：`evaluate_claim`（READ-ONLY audit） | `layer7_evolution/alpha/claim_verdict.py:92` |
| 2 | measurement contract | ValidationEvidence（measured）+ universe contract + 4h panel（10 symbols/210ts）+ lifecycle/cycles + bootstrap CI（HG-3）+ ClaimPolicy | `claim_evidence.py`，`claim_policy.py` |
| 3 | submission contract | `ClaimSubmission` frozen dataclass（hypothesis/claim_type/cutoff/window_end/universe+fingerprint/panel_db/labels） | `claim_evidence.py` |
| 4 | submission producer | `record_submission`（oos_split）；仅 gates-pass + record=True 时调用，无独立生产调用方 | `oos_split.py:176`，`claim_verdict.py:309` |
| 5 | lifecycle | CLAIMED（全过 + lifecycle_db + submissions_dir + record）/ NOT_CLAIMED（gate_failed/missing_claim_evidence）/ INSUFFICIENT（short-circuit + insufficiency）/ FALSIFIED | `claim_verdict.py:280-320` |
| 6 | CLAIMED 唯一产生点 | `evaluate_claim` 内 all_passed 分支 | 同上 |
| 7 | INSUFFICIENT 合法路径 | per_regime/cross_regime 短路（later ADR）+ 各 ClaimInsufficiency（trace/universe/panel/factor/sample） | `claim_evidence.py` |
| 8 | verdict→Qualification | 调用方把 claim_status + verdict fp 传给 `build_qualification_result`；尚无 canonical 调用方（adapter 即本 Slice） | `qualification_result_producer.py` |
| 9 | persistence owner | ledger 行（append）/ verdict 报告（write_report，claim-plane artifacts）/ submissions（record_submission） | `ledger.py`，`claim_verdict.py` |
| 10 | competing producer | 无（调用方仅 CLI alpha.py:1343 + tests） | grep |
| 11 | canonical 可直接调 | YES（纯函数；需 adapter 组装 submission/ledger/panel） | 签名 |
| 12 | 缺什么 | adapter + orchestration；producer 足够 | — |
| 13 | 绑定 | submission 字段 + trace_ids；adapter 显式绑定 run/evidence/hypothesis/sequence | §13 表（实现节） |
| 14 | legacy producer | 同一 evaluate_claim（legacy 指旧 analyze 输出喂给它，非函数本身） | `cli/alpha.py` |
| 15 | 隔离 | adapter 仅 import claim_evidence/claim_verdict/ledger/memory；ledger 用 run-scoped DB（不碰共享 eval DB） | 实现节断言 |

真实 universe contract 存在：`data/universe/binance_spot_v1.json`（只读引用，不 mint）。
本 run（单 symbol 1h）止于 panel/universe 门是真实求值，不是缺文件走捷径。

## 4. Implementation

唯一新模块 `src/sigforge/application/claim_plane_adapter.py`（`vs02c-claim-adapter-v1`）：run-scoped ledger 组装（不碰共享 eval DB）→ 真实 universe 只读引用（fingerprint 照抄文件）→ run-owned 单 symbol panel DB（真实内容）→ ClaimSubmission 绑定 run/evidence/dataset → `evaluate_claim` 原样调用 → verdict 落盘 → `claim_to_qualification` 经既有 producer。复用零修改。

## 5. Real Run Evidence

沿用 VS-02B 真实 run（run_id 50ce0726…，944 points，net -3.933，n=497）。claim 输入全部来自该 run 落盘物。

## 6. Claim Verdict

INSUFFICIENT，reason=panel_unavailable（symbols=1<10，timestamps=1000，factor 真实；universe 指纹已通过）。Path B。

## 7. Qualification Result

INSUFFICIENT（4 artifacts 全 PASS；claim INSUFFICIENT 决定）。落 `claim/qualification.json`；VS-02B 版 qualification.json 保留不动。

## 8. Candidate / Package / Certification Status

NOT_CREATED / NOT_BUILT / NOT_RUN（§18：INSUFFICIENT 即停）。

## 9. Economic Binding Status

NOT_AVAILABLE（零 fills；零修改）。

## 10. Provenance

dataset → ReplayManifest → ResearchRun → EvidenceIdentity → artifacts → ClaimMeasurement → ClaimSubmission → ClaimVerdict → QualificationResult；run-root/claim/ 下 measurement/submission/verdict/panel.db/evaluation.db/qualification.json 全在。

## 11. Tests

Focused 15 passed（T1-T16）；回归见 §12。Full pytest NOT RUN。

## 12. Boundary

Frozen ZERO-DIFF（实测）；C06/C07/C08/D7/OMS/Certification/REAL_TRADING_ELIGIBLE unchanged；Legacy untouched；Mainnet/Testnet 零接触；零订单。

回归：VS-02C focused 15 + VS-02B 静态 12 + VS-01A/B 32 passed。

## 13. Git Commits

e32c0ec audit baseline；d56316f implementation + verification；本 commit 为 delivery。push = NOT DONE。

## 14. Remaining Blocker

唯一 blocker：multi-symbol 4h universe panel（10 symbols/210ts）+ 210 天窗口的真实数据工程。语义侧无缺口。

## 15. Final Verdict

VS-02C = PASS（Path B：Claim Plane 被真实打通，真实 INSUFFICIENT 驱动真实 Qualification；QUALIFIED 非目标）。


