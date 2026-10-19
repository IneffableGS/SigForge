# 第五条线：Qualification

- Contract：`contracts/qualification_result.py`（QUALIFIED 需 lock+CLAIMED+四 criterion PASS；指纹独立）。
- Producer：`application/qualification_result_producer.py:101` 真实存在——输入 criterion artifacts（冻结文件 sha 校验）+ claim_status + lock，输出 QUALIFIED/NOT_QUALIFIED/INSUFFICIENT，fail-closed（`return None`）。
- Store/validator：`qualification_result_store.py` + `qualification_result_verifier.py`。
- 真实 Evidence→真实 Qualification：函数级 YES；缺口两处：(a) criterion artifacts（oos/robustness/replication/multiplicity 冻结文件）没有真实产出进程——谁跑出这些文件并无生产调用（UNKNOWN 归属）；(b) claim_status CLAIMED 来自 claim plane（claim verdict），其真实产出链（measure→claim）属 legacy alpha 路径（`layer7_evolution/alpha/measure.py`），输出真实但 plane 待确权。
- `contract exists` ✓ / `producer exists` ✓ / `consume real Evidence` 部分（经 artifacts 间接）/ `consume real ResearchRun` 间接 / `persistable` ✓ / `consumable by Candidate` ✓（form_candidate 接受）。
结论：YELLOW， pivot 缺口 = criterion artifacts 的真实产出进程。
