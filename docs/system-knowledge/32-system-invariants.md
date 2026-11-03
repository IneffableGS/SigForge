# 32 — System Invariants（§21；未来 session 铁律）

1. Data Truth：真实数据禁被 fixture 冒充（loader 全 Insufficiency 路径作证）。
2. Replay Truth：replay 确定性（本地源；同 bytes 同 fingerprint）。
3. Research Truth：结果可回溯到真实 measurement（run manifest 链）。
4. Qualification Truth：INSUFFICIENT 禁升级（producer 硬编码）。
5. Certification Truth：NOT_RUN 禁扮 NOT_CERTIFIED（区分见 15）。
6. Economic Truth：零 fills 禁 synthetic binding（build→None）。
7. Authority Truth：无合法 Authority 禁 canonical decision（producer 全图校验）。
8. Execution Truth：无真实订单无 ExecutionTruth（record_fill 只记真实 fill）。
9. Legacy Isolation：legacy 输出禁未经 canonical binding 进 authority（AST 断言+门）。
10. Human Authority：AI 禁替 required human approval（生产执行授权 approved_by；grant granted_by）。
11. Frozen Zone：未经明确授权禁改（layer5_execution、core/config、core/secrets、live_preflight、small_live、soak_demo）。
