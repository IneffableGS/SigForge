# 修订：H-XREV-4H 与 H-NEWINFO 族的多空组合并列处理（2026-11-03）

> 授权：HG-EVOLVE-1103 D1（所有者 2026-11-03："D1-D5 全部按你的最优推荐去执行"），`docs/governance/2026-11-03-evolution-human-gate-decision.md`；CHANGE-LEDGER `CHG-2026-11-001`；OPEN-ISSUES OI-42。
> 本修订不改动原预注册文档、锁文件和被锁定的源码：`docs/audits/2026-10-26-h-xrev-4h-preregistration-lock.json`、`docs/audits/2026-10-26-h-newinfo-family-preregistration-lock.json` 列出的 7 个文件在修订后重新计算哈希，全部与锁一致（`docs/audits/2026-10-25-h-hlpos-24h-preregistration-lock.json` 的 3 个文件同样一致，H-HLPOS 不使用该函数）。

## 1. 修订内容

两个预注册单元族都通过 `layer7_evolution/alpha/measure.py` 的 `factor_long_short_returns` 构造多空组合（锁文件哈希的是 `h_xrev.py`、`h_newinfo.py`，没有哈希 `measure.py`）。

- **原实现**：排序键是 `(因子值, 前瞻收益)`。因子值相同的币，按前瞻收益决定进入哪一条腿：收益高的进多头，收益低的进空头。这是一处前视实现错误，不属于假设内容：两份预注册都只写了"按因子值取前 / 后 30%"，没有规定并列怎么处理。
- **修订后**（`ties="fractional"`，默认值）：跨越分位边界的并列组按等比例分数权重进入该腿，结果与组内收益的分配无关。没有并列时，结果与原实现逐期完全相同（`tests/test_factor_long_short_ties.py::test_without_ties_the_result_equals_v1`）。

单元定义、因子、方向、分位、成本、门槛（`n ≥ 50`、`net_edge_bps > 0`、`CI-low ≥ 22 bps`）、bootstrap 参数、最少期数、单次评估规则全部不变。

## 2. 为什么修订、为什么在现在

- 修订发生在任何一个单元的单次评估运行**之前**：两个族目前都是 EVIDENCE MISSING（H-XREV-4H 需要 360 期，H-NEWINFO 各单元需要 360 / 720 期），没有任何单元出过结论。
- 修订方式只取决于"并列怎么处理"，不取决于结果。分数加权是唯一与收益无关、而且没有任意性的处理方式（按 symbol 名排序也与收益无关，但结果依赖名字的字母顺序）。

## 3. 影响估计（只用冻结前的时点）

`factor_panel_v2_4h_deriv.db` 副本，冻结前 181 期，`funding`、`short`、扣成本前：

| 实现 | 毛收益 |
|---|---|
| 原实现（`ties="by_forward_return"`，复现 v1） | −16.35 bps/期 |
| 修订后（默认） | −2.47 bps/期 |

各单元的影响：

| 单元 | 因子并列情况 | 影响 |
|---|---|---|
| H-FUND-4H | `funding` 有大量并列（默认费率 0.0001） | 原实现会系统性压低结果约 13–14 bps/期（偏保守，不会产生假 PASS） |
| H-XREV-4H | `ret_4h` 在 5.9% 的时点有并列 | 偏差约 −0.05 bps/期，可忽略 |
| H-TAKER-4H、H-OICONF-4H、H-OFLOW-1H | 观测期内没有并列 | 不受影响 |

**如实披露**：11-03 第一次量化（OI-42）用的是当时面板的全部 194 个时点，其中约 13 个在 H-NEWINFO 冻结（2026-10-26T00:00）之后。它们只混在整体平均里，没有单独查看。本修订中的数字只用了冻结前的时点。

## 4. 复现

- 修订后：`factor_long_short_returns(...)`（默认）。
- 原实现：`factor_long_short_returns(..., ties=measure.TIES_BY_FORWARD_RETURN)`。
- 因子验证流程的证据标识随之升为 `factor_long_short_q30_v2`（`validation_runner.WINDOW_RETURNS_FACTOR`）。已记录的 `factor_long_short_q30_v1` 证据保留原标识，不重新计算。
