# 结果：两段式评估第二批——主动买卖比 4h（H-TAKER-4H 的历史留出复刻）

> **检验族：** `HOLDOUT-B2`，单元 `HO-TAKER-4H`
> **预注册：** `docs/research/2026-11-04-holdout-batch-2-preregistration.md`；锁 `docs/audits/2026-11-04-holdout-batch-2-preregistration-lock.json`（提交 `e4066512`，运行前校验无不符项）
> **运行：** 2026-11-04T13:31:42Z，`scripts/research/holdout_b2_stage_run.py`，只运行一次
> **结果文件：** `docs/research/2026-11-04-holdout-batch-2-holdout-result.json`，即 `data/research/two_stage/HOLDOUT-B2/holdout.json` 的逐字节副本，sha256 `4e3b8529936d340fa1e6688a211ec6e65ea32747524ac3515bd743aeffc888a8`
> **结论：`FAIL`**。按预注册 §4，撤回 H-TAKER-4H 的前瞻评估

## 1. 统计（FACT）

| 项目 | 数值 |
|---|---|
| 期数（4h） | 12,214（决策日 2020-01-02 至 2023-05-31、2023-08-03 至 2025-09-30；可评分 99.98%） |
| 净收益均值 | −20.67 bps/期 |
| 95% 时间块自助区间（块长 6 期，2000 次） | [−22.66, −18.63] bps |
| 成本加倍后均值 | −43.45 bps/期 |
| 平均成本（推算） | 22.78 bps/期 |
| 毛收益均值（推算） | +2.10 bps/期 |
| 年化 Sharpe | −8.51 |
| z | −19.69 |

| 条件 | 结果 |
|---|---|
| 期数 ≥ 50 | PASS |
| 区间下限 > 0 | FAIL |
| 成本加倍后均值 > 0 | FAIL |
| Holm | 不需要 |
| 年化 Sharpe > 1.5 | FAIL |

## 2. 解读

- **FACT：**按 4h 跟随主动买卖、每期调仓，毛收益只有约 +2.1 bps/期，但换手成本约 22.8 bps/期。约 5.5 年历史里稳定亏损，区间远在 0 以下。这与探索期的结果一致：2025-10 至 2026-10 净 −21.2 bps/期。
- **推断：**即便主动买卖量带有一点方向信息，4h 频率、每期调仓的组合也远远覆盖不了成本。今后同一信号只值得在低换手的构造下研究。周度、7 天窗口的版本在探索批 B5 中也没有通过入选规则。

## 3. 撤回 H-TAKER-4H 的前瞻评估（UNIT-WITHDRAWAL-2026-11-04）

- **授权：**所有者 2026-11-04"第 1 到 3 项全部都按你的建议去执行"，其中包括"失败的话撤回它的前瞻评估"。
- **做法：**
  - 不改动修订锁 `docs/audits/2026-11-04-unit-amendment-lock.json` 内的任何文件；
  - 每日运行器 `scripts/research/run_single_evaluations.py` 新增 `LATER_WITHDRAWALS`：冻结评估器照常运行，但 H-TAKER-4H 的结果被丢弃、永不写入，状态列为 `WITHDRAWN`。
- **不变：**持仓量确认 4h、资金费率 4h 仍按各自冻结的边界（每个单元 0.025 / 3）评估。撤回一个单元不会把显著性重新分配给其他单元，也不提前终止它们。Hyperliquid 持仓 24h 照常评估。
- **为什么撤回不提高误判率：**撤回只会减少"通过"。依据是另一段从未用过的历史上对同一假设的检验，而不是 H-TAKER-4H 自身的前瞻数据：撤回前它的前瞻结果一直是 `CONTINUE`，不带任何统计量。

## 4. 运行后的登记（与本文件同一次提交）

- **数据使用登记**新增 `HOLDOUT-B2-HO-TAKER-4H`（`derivative_metrics`）和 `HOLDOUT-B2-HO-TAKER-4H-ORDERFLOW`（`orderflow`），均为 universe v2 的 20 个币，2020-01-01 至 2025-09-30。衍生品指标族在这 20 个币上已没有未用的历史。
- **确认性检验登记**新增 `HO-TAKER-4H`，确认性检验数由 17 变为 18。H-TAKER-4H 本身不再另计。
