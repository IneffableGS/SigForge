# 40 — Architecture Truth vs Implementation（§20）

> VERIFIED_AT_HEAD · HEAD `6068a87` · 五态：DESIGNED / IMPLEMENTED / WIRED / PRODUCTION-CONSUMED / VERIFIED

| Topic | Intended | Current | Evidence | Gap |
|---|---|---|---|---|
| Replay authority | 数据层本地确定性 | IMPLEMENTED+VERIFIED | replay_manifest + VS-02B 实跑 | 无 |
| Run admission | 研究单元层准入进程 | IMPLEMENTED（类型全）/ WIRED 缺 | 无 admission producer | 准入进程 |
| Claim panel | 10/210/4h 真实 panel | IMPLEMENTED+VERIFIED（门） | ADR-0513 + claim_evidence + VS-02C 实判 | 数据（backfill） |
| 210 ts | Claim 门 | IMPLEMENTED，未被误用 | 执行脊柱零字面量 | 无（纪律维持） |
| Qualification | 机械裁决 | WIRED（VS-02C 真实 INSUFFICIENT） | claim/qualification.json | claim 数据规模 |
| Certification | 终审 | IMPLEMENTED，未被真实调用 | tests + HEAD entry | 真实 Package |
| StrategyDecision | 唯一入口 | WIRED+VERIFIED（VS-01A） | from_evidence + 19 tests | 真实 foundation 输入 |
| Execution | 脊柱直通 OMS | WIRED（fake 止 authority）+ VERIFIED门 | VS-01C 10 tests | 真实 OMS 调用（VS-01D） |
| ResearchRun prod调用 | — | 仅 VS-02B run 脚本 | grep 调用者 | 生产编排 |

反证（§29）结论：shortcut 无（loader 全拒）；fallback 无（grep or 0.5 仅 legacy）；
contamination 无（AST）；duplication 无（sole owner 处处）；drift 已知一处——
VS-02C 旧述“210 天”已证伪；function-exists-but-no-caller = 左半边常态（已逐项标注）。
