# Baseline（只读记录）

- branch=master，HEAD=9d9eea3（feat(certification): enforce canonical economic binding at entry）。
- 前 5 commits：9d9eea3 / 193e683（D-1）/ a7cc4d1（L1 byte-identity+replay）/ 2c82c84（L1→L2 eligibility）/ 2e8a887（provider identity+clock）。
- modified 11（governance 2 + research_run/canonical 9，均为他轮工作）。
- untracked 含 .codex/、audits 6、governance 6、research 2、system-reconstruction/、VS-01A/B/C/D 产物 7、tests 3。
- Frozen Zone：ZERO-DIFF（layer5_execution、core/config、core/secrets、live_preflight、small_live、soak_demo 全干净）。

## 治理状态（CLOSED / OPEN / UNKNOWN）

- CLOSED：D-1（IC 口径）、HG-D-1（confidence 归属+禁 fallback）、HG-C1-0/C1-1（cost 载体方向）、STOP-7（经济语义）、DEC-CERTAUTH §10+HG-P0-5（binding 为 precondition）、D7（Model A 1:1）、L1（byte-identity、replay 本地源、provider、clock≤1s、eligibility）。
- OPEN：confidence formula 校准（v1 工程版待批）、HG-C1-2（carrier schema 未批）、FINDING-3、5m whitelist、Evaluation owner。
- UNKNOWN：criterion artifacts 的真实产出进程归属（见 05）。
- 代码 vs CLOSED 语义：未发现直接冲突（故无 STOP）。
