# 15 — Certification & Economic Binding

> VERIFIED_AT_HEAD · HEAD `6068a87`

## Certification（§13）

- `evaluate_certification`：22bps（ci_low）/ n≥50 / net>0（阈值 governance 冻结）+ qualification-backed（无 ref 即 NOT_RUN）+ mechanical（包内重算）+ binding precondition（HEAD 9d9eea3：BindingVerification PASS 先于 criteria，非第七 criterion）。
- NOT_RUN（没轮到跑）≠ NOT_CERTIFIED（跑了没过）≠ CERTIFIED。
- 2026-11-04 补注（HG-GATE-1103）：认证和生产路径仍是 22bps。2026-11-04 之后新预注册的研究单元，单次评估改用"周期无关研究门槛"（`layer7_evolution/research/period_invariant_gate.py`：n≥50、净收益 CI 下限 > 0、成本加倍后均值 > 0、同族 Holm、年化 Sharpe > 1.5）；此前冻结的单元仍按 22bps。注意 22 = 17 成本 + 5 缓冲，却作用在已扣成本的净收益上（OI-48）。

## Economic Binding（§12）

- `evidence_binding.py`（build/verify/produce_bound）：Identity→Lineage→Compatibility；复用既有 identity（禁新 namespace，HG-P0-5）。
- 零 fills → NOT_AVAILABLE（honest；build→None，verify→false）。 synthetic fill 是红线。
- EconomicSample（逐样本 realized；fee NULL/funding·slippage NA 现状 HG-11）vs Research cost model（17bps 假设）：平面隔离，永不互代。
