# 14 — Qualification & Candidate

> VERIFIED_AT_HEAD · HEAD `6068a87`

## Qualification（§10）

- Producer `qualification_result_producer.py:101`：criterion 文件 sha 校验（缺→NOT_RUN，篡改→FAIL）+ claim + lock → QUALIFIED（CLAIMED+全PASS+locked）/ INSUFFICIENT（claim INSUFFICIENT）/ NOT_QUALIFIED（其余）。
- 目的：把“证据够不够格”变成机械可验证的裁决。INSUFFICIENT 不得升级（producer 规则硬编码）。
- Claim 不可伪造：状态只能来自真实 verdict（fp 背书）；criterion artifacts 必须真实产出（VS-02B：oos/robustness/replication/multiplicity 四文件）。

## Candidate（§11）

- `form_candidate`（qualification + evidence_identity + definition + store）→ registry + lifecycle FORMED + provenance binding。
- Qualification→Candidate = “够格证据 + 策略定义装配成候选”，单 producer，无 competing。
