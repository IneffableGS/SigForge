# 第六条线：Candidate

- `form_candidate`（`application/candidate_formation.py:20`）：输入 QualificationResult + EvidenceIdentityV1 + StrategyDefinition + store——全真实 artifact 类型；src 内调用者仅 `foundation_assembly`（offline）+ tests。
- Contract/registry/lifecycle：`contracts/candidate.py` + `candidate_registry.py`（register）+ `candidate_lifecycle.py`（FORMED）+ `candidate_provenance.py`（binding）。
- 检查项：不要求不存在的 artifact；不依赖 synthetic fixture；不依赖旧 analyze/trade（输入面干净）；单 producer（无 competing）；registry 可接受（register 真实可用）。
结论：GREEN（函数级完整真实可用）——唯一的“缺”是没人用真实输入调用它。
