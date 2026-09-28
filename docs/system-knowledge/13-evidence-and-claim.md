# 13 — Evidence & Claim Plane

> VERIFIED_AT_HEAD · HEAD `6068a87`

## Evidence（§8）

- AlphaEvidence（`evidence_envelope.py`；envelope 无 confidence）← `validate_alpha_evidence`
 （record 键 `window_returns`；freshness 30d；trace 指纹；HG-04 type 直通）。
- EvidenceIdentityV1（run/sequence/dataset/hypothesis 绑定桥；SG-01）。
- production_evidence（读 EvaluationLedger measured validation；fail-closed provider）。
- Evidence 证明：某 hypothesis 在某 dataset/窗口的测量统计。**不证明**：未来收益、可交易性、已实现成本。
- 可进 Qualification：gate_passed + trace + 真实 run 绑定。Legacy evidence（旧 analyze 输出）禁直入。

## Claim Plane（§9；owner = `evaluate_claim`，READ-ONLY）

- Submission（frozen）→ load（trace/universe/panel/factor/sample 层层 Insufficiency）
  → cycles/windows + bootstrap CI（HG-3）→ ClaimPolicy AND 门 → CLAIMED（需 lifecycle+submissions+record）/ NOT_CLAIMED / FALSIFIED / INSUFFICIENT。
- Panel：sqlite `factor_values(symbol,ts,factor_id,value)`；owner `_panel_summary`；10 symbols / 210 ts（`claim_evidence.py:38-39`，ADR-0513 D2）；4h（D4，gap 众数恰 4.0）。
- Universe：`data/universe/*.json` 静态白名单（D3）；fingerprint 引用不 mint；panel ⊆ universe。
- 210 ts = DISTINCT 4h panel ts 计数下限（≠210 天；= 最小 35 天跨度，数学）；与 200 IC 的关系经 D-1（factor 每 ts 1 IC）+ judgment_min_samples=200。
- 完备性：只查两个独立计数，无 10×210 规则；下游 `len<3` + sample_n 兜底。
- **210/10/Claim 全是 Research/Claim 门，不是 Production 门**（执行脊柱零字面量；CRITICAL QUESTION 答案 NO，证据见 41）。
