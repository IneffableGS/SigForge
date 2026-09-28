# 15 — Certification & Economic Binding

> VERIFIED_AT_HEAD · HEAD `6068a87`

## Certification（§13）

- `evaluate_certification`：22bps（ci_low）/ n≥50 / net>0（阈值 governance 冻结）+ qualification-backed（无 ref 即 NOT_RUN）+ mechanical（包内重算）+ binding precondition（HEAD 9d9eea3：BindingVerification PASS 先于 criteria，非第七 criterion）。
- NOT_RUN（没轮到跑）≠ NOT_CERTIFIED（跑了没过）≠ CERTIFIED。

## Economic Binding（§12）

- `evidence_binding.py`（build/verify/produce_bound）：Identity→Lineage→Compatibility；复用既有 identity（禁新 namespace，HG-P0-5）。
- 零 fills → NOT_AVAILABLE（honest；build→None，verify→false）。 synthetic fill 是红线。
- EconomicSample（逐样本 realized；fee NULL/funding·slippage NA 现状 HG-11）vs Research cost model（17bps 假设）：平面隔离，永不互代。
