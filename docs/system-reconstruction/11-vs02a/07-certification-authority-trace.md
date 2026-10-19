# 第七/八/九/十条线：Package → Binding → Certification → Authority → Decision

## EvidencePackage（§11）

- Producer：`build_evidence_package_from_alpha_evidence`（`evidence_package_producer.py`）——要求 `evidence_gate_passed` + validation_trace_id，真实 capable。
- HEAD 9d9eea3：`research_certification.py:370` 前后 entry 内 build+verify binding（precondition，非第七 criterion）。
- Binding 生产者：`evidence_binding.py:204,255,310`（build/verify/produce_bound）；输入需 ledger EconomicSample 行 + HypothesisMapping + run/sequence。RED 点：ledger 行需真实 fills（当前零真实 fills）→ binding 的真实输入不存在。

## Certification（§12）

- A：真实 Package 可进入（`evaluate_certification` 接受 package dict + stores）。
- B：输入中 qualification ref（有 producer）、mechanical checks（包内重算）、numbers（证据统计量）均有真实来源；唯 binding 需真实 economic 行。
- C：NOT_RUN（缺 qualification ref 即降级）/ NOT_CERTIFIED / CERTIFIED 均合法存在。
- D：可诚实 NOT_CERTIFIED（阈值硬门，无 synthetic 路径）——pipeline 对真实 research 给真实结果的能力为 YES（函数级）。

## Authority（§13）

- `authority.grant` 真实可用（需 CERTIFIED + definition + window + granted_by 人类）。
- CERTIFIED_CANDIDATE：当前无实物（零 certification 运行）。REAL_TRADING_ELIGIBLE：派生 FALSE（D8，无 setter）。

## Definition→Decision（§14）

- Registry（exact-one）+ VS-01A `produce_canonical_strategy_decision_from_evidence` 就绪；foundation→VS-01A 输入映射：AlphaEvidence（confidence+econ）+ definition + authority + candidate + certification——全部字段级对齐，无缺口。
