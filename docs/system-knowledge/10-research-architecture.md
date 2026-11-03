# 10 — Research Architecture（主线总览 + Boundary Matrix）

> VERIFIED_AT_HEAD · HEAD `6068a87` · 2026-09-28

## Research 主线状态（VS-02B 实跑结论）

REAL klines → Run（50ce0726…）→ 944 OOS points → net -3.933 → INSUFFICIENT。
链是通的，结果是诚实的（负 edge 照样产出证据）。

## Boundary Matrix（§17；每格均有源码/ADR/调用链证据）

| Condition | Research-only | Qualification-only | Certification-only | Production Strategy | Execution |
|---|---|---|---|---|---|
| 210 panel ts | Claim 门（ADR-0513 D2） | 间接（经 Claim） | 间接 | NO | NO |
| 10 symbols | Claim 门（同上） | 间接 | 间接 | NO | NO |
| Claim | 审计口径 | 输入（status） | 间接 | NO | NO |
| Qualification | NO（下游） | 本层裁决 | 输入（ref） | NO | NO |
| Candidate | NO | 输出装配 | 输入 | NO | NO |
| Certification | NO | NO | 本层终审 | 输入（CERTIFIED） | NO |
| Authority | NO | NO | NO | 授权窗口（grant） | NO |
| StrategyDefinition | NO | 输入引用 | NO | 版本锁定 | NO |
| StrategyDecision | NO | NO | NO | 本层决策（VS-01A） | 输入 |
| 生产执行授权（D7） | NO | NO | NO | NO（授权属执行前） | YES（必需） |
| 意图闸门（C07） | NO | NO | NO | NO | YES（必需） |
| 执行权限（C08） | NO | NO | NO | NO | YES（必需） |

“间接”= 经由下游传递，不直接检查。Execution 列全 NO 除了生产执行授权 / 意图闸门 / 执行权限：
执行脊柱无 210/22/n50 字面量（grep 实证，见 41）。
