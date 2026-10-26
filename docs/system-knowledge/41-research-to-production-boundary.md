# 41 — Research → Production Boundary（§17 完全体 + CRITICAL QUESTION）

> VERIFIED_AT_HEAD · HEAD `6068a87`

## 边界定义

Research 止于 CertificationDecision（含）；Production 始于 Authority grant。
跨界唯一合法载体：CERTIFIED + definition + grant + VS-01A 通道。

## CRITICAL QUESTION：210 是否阻塞所有策略下单？

```text
Answer: NO
Evidence:
  1. 210 只出现在 research/claim/measurement 文件（7 个，grep 全量）；
     layer5_execution + strategy_engine 零字面量（双 grep 实证）。
  2. adapter._resolve_authorization 检查项无 210（scope/expiry/attempt/venue）。
  3. OMS.execute_intent 检查项无 210（safety/risk/size）。
  4. ADR-0513 D2 明确是 R0 Data Readiness 门（research route），HR-8 禁止外推为交易价值。
Scope: Research / Claim（factor-panel route）。Production / Execution：不生效。
```

## Production Execution Preconditions（§30-Q20，穷举）

persisted canonical Decision + 有效的生产执行授权（D7）+ 准入链（决策→意图适配器 / 意图闸门 / 执行权限，C06/C07/C08） + attempt 可用 +
venue 就绪 + 人类批准（+ mainnet 时 --confirm-live + 生产执行资格（D8）全绿）。
Research 条件（210/Claim/Qualification/Candidate/Certification 状态）中，
仅 CERTIFIED 经 Authority 间接生效，其余不进执行层。
