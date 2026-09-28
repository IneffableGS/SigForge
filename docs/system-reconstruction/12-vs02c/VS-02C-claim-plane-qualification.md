# VS-02C — Claim Plane → Qualification（主交付文档）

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


