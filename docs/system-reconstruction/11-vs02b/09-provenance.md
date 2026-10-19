# Provenance（run_manifest 链）

run_manifest.json → dataset(bars+manifest) → no_unit_lock.json → replay_manifest.json
→ registry/hypothesis_mappings.jsonl → research_runs/ → evidence/alpha_evidence.json
→ evidence_identity.json → criterion/*.json → claim_insufficiency.json
→ evaluation_contract.json → qualification.json。

每一跳：object + identity（fp）+ producer（vs02b-foundation-run-v1/既有函数）+ artifact
路径。T15 按 manifest 逐文件断言存在。
