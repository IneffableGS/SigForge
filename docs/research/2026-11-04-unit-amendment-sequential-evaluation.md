# 修订：撤回两个单元，四个单元改为分阶段评估（2026-11-04）

> **修订编号：** `UNIT-AMENDMENT-2026-11-04`（代码常量 `amended_units.AMENDMENT_ID`）
> **授权：** 所有者 2026-11-04 原话："1、2、3均同意，可执行开发"。其中第 2 项即对"7 个单元解冻后修改"这张表的批准：撤回 2 个、修订 4 个、HAR 不动。
> **推翻的前序决定：** 周期无关研究门槛的决定（`docs/governance/2026-11-03-research-gate-frequency-invariance-proposal.md` §5）规定"已冻结单元按原 22 bps 门槛完成单次评估"。本修订经所有者新决定改变了这一点。
> **机器锁：** `docs/audits/2026-11-04-unit-amendment-lock.json`
> **台账：** `docs/governance/CHANGE-LEDGER.md` CHG-2026-11-011

## 1. 不改动的东西

下面这些全部保持原样，每天的评估运行都会校验它们的哈希：
- 原预注册文件：
  - `docs/research/2026-10-26-h-xrev-4h-preregistration.md`
  - `docs/research/2026-10-26-h-newinfo-family-preregistration.md`
  - `docs/research/2026-10-25-h-hlpos-24h-preregistration.md`
- 原锁文件：
  - `docs/audits/2026-10-26-h-xrev-4h-preregistration-lock.json`
  - `docs/audits/2026-10-26-h-newinfo-family-preregistration-lock.json`
  - `docs/audits/2026-10-25-h-hlpos-24h-preregistration-lock.json`
- 原锁文件列出的源码（`h_xrev.py`、`h_newinfo.py`、`h_hlpos.py`、各自的评估脚本和面板代码）。

`scripts/research/run_single_evaluations.py` 每天校验这三个原锁和本修订的锁，任何一处不一致，四个修订单元都判 INVALID。修订后的评估在新模块里实现，只导入原单元的定义（因子、方向、分位、冻结时间、仓位规则），不复制。

HAR 波动率模型不在本修订范围内：它由另一个计划任务（`SigForge-Vol-Paper-Advance`）评估，规则不变。

## 2. 盲态声明（修订时没有人看过冻结之后的表现）

| 事实 | 依据 |
|---|---|
| 达到最少样本之前，三个原评估函数在计算任何统计量之前就返回，只给出计数 | `h_newinfo.evaluate`、`h_xrev.evaluate`、`h_hlpos.evaluate` 在 `n < min` 时直接返回 `EVIDENCE MISSING` 与计数；预注册写明 "interim runs report counts only" |
| 截至 11-04，没有任何单元达到最少样本 | `data/research/single_evaluations/status.json`（11-04 02:40 UTC）：H-XREV-4H 53/360，H-TAKER / H-OICONF / H-FUND 52/360，H-OFLOW-1H 73/720，H-HLPOS-24H 0/120；该目录下没有任何单元的结论文件 |
| 修订后的评估器在 11-04 用真实数据运行过一次，只输出计数 | 三个 4h 单元各 55 期，H-HLPOS-24H 2 天，均为 `EVIDENCE MISSING`，没有均值、区间或 z 值 |
| 起草修订的 AI 助手没有计算过任何冻结之后的收益 | 本会话中涉及冻结之后数据的操作只有：上一行的计数，以及只读取快照时间戳、不读收益的 Hyperliquid 快照时间分布（§4.3） |
| 修订依据只来自设计层面的事实 | 统计功效、成本口径、采样窗口与主机休眠、数据预算；见 §4 |

## 3. 修订内容

| 单元 | 原规则 | 修订后 |
|---|---|---|
| H-XREV-4H | 4h 横截面反转，满换手每期扣 34 bps，360 期，每期 CI 下限 ≥ 22 bps | **撤回**，不做评估，不计入确认性检验次数 |
| H-OFLOW-1H | 1h 订单流，每小时需 ≥ 80% 秒覆盖，720 期，满换手每期扣 34 bps | **撤回**，不做评估，不计入确认性检验次数 |
| H-TAKER-4H、H-OICONF-4H、H-FUND-4H | 满换手每期扣 34 bps；到 360 期时评估一次；每期 CI 下限 ≥ 22 bps；截止 2027-03-31 | **因子、方向、分位、universe v2 面板、冻结时间 `2026-10-26T00:00Z` 不变**。（1）成本按实际换手计：每期 `2 × 17 bps × 换手`（换手 = 两条腿权重变化之半的均值，首期为 1）；（2）分阶段评估：在第 360 / 720 / 1080 / 2190 期各看一次，单侧显著性每个单元 0.025 / 3（三个单元的 Bonferroni 校正）；（3）通过条件：z ≥ 该次边界，且 n ≥ 50、成本加倍后均值 > 0、年化 Sharpe > 1.5；从第 2 次起 z ≤ 0 即判无效终止；最后一次仍未通过即 FAIL；（4）截止 2028-01-31 |
| H-HLPOS-24H | 每天取 UTC [00:00, 01:00) 的第一次快照；两个币的交易合并计数，120 笔时评估一次；每笔 CI 下限 ≥ 22 bps；截止 2027-02-28 | **特征、cohort、币种、持有 24 根 1h 线、每笔成本 18.1 bps、冻结时间 `2026-10-25T16:00Z` 不变**。（1）决策快照改为 UTC [00:00, 03:00) 内的第一次；（2）每天一个组合期，取当天 BTC、ETH 两笔交易的平均；（3）分阶段评估：第 60 / 120 / 180 / 365 天各看一次，单侧显著性 0.025；通过条件同上；（4）截止 2028-01-31 |

**边界值**（`obrien_fleming_boundaries`，Lan-DeMets O'Brien-Fleming 消耗函数）：
- 三个 4h 单元：6.402 / 4.455 / 3.582 / 2.397；
- H-HLPOS-24H：5.405 / 3.738 / 2.993 / 1.968。

中途查看如果没有停止，结果只是 `CONTINUE`，不带任何统计量。每次查看只用前 N 期，所以后续数据不会改变已经做过的那次查看的结论。

**实现上的一处差异：** 原实现对"至少 2 个币有因子值、但有前瞻收益的不足 2 个"的时点记 0 收益；修订后这样的时点不计入期数，因为没有收益可算。

## 4. 理由（只用设计层面的事实）

### 4.1 评估期太短

- 以 4h 多空组合为参考，每期净收益的标准差约 78 bps。这是推断，由 10-26 冻结前的排序器扫描反推：净收益区间 [−41.35, −33.38]、n = 1464，见 `data/research/l2_xs_ranker_scan_20261026.json`。
- 360 期时：
  - 按原规则，需要每期净收益 ≥ 22 + 1.96 × 78 / √360 ≈ 30 bps，约合年化 Sharpe 18；
  - 即使按周期无关研究门槛，也需要年化 Sharpe 约 4.8 才有一半的把握通过。
- 修订后，最后一次查看（2190 期）需要每期 ≥ 2.397 × 78 / √2190 ≈ 4.0 bps，约合年化 Sharpe 2.4；早期查看只会让极强的效应提前通过。

### 4.2 成本按满换手计

- 资金费率等慢因子的组合，每期只换很少一部分；按满换手扣 34 bps，会把真实存在的慢信号也判成亏损。
- 探索筛选（`factor_screen`）早已同时报告"按实际换手计"的净收益；修订后改为以它为准，再用研究门槛同一口径做 2 倍成本压力测试。

### 4.3 H-HLPOS-24H 的采样窗口

- 只读查看快照时间、不读收益：10-26、10-27、10-28 三天的第一次快照都在 UTC 01:xx。原因是主机在本地 07:54–09:09（UTC 23:54–01:09）处于休眠（OI-46）。原窗口 [00:00, 01:00) 因此没有产生任何决策，新窗口 [00:00, 03:00) 能取到这些快照。
- 10-29 到 11-02 采集器停止运行，没有快照（计划任务故障），这与窗口无关。

### 4.4 两个撤回的单元

- **H-XREV-4H：** 冻结前的扫描中，4h 单因子反转每期毛收益 0.81 bps、平均换手 0.704，按实际换手计成本约 24 bps（`l2_xs_ranker_scan_20261026.json` 的 `baseline_reversal`）。无论怎么改评估规则都不可能通过，继续评估只会多消耗一次确认性检验。
- **H-OFLOW-1H：**
  - 11-03 时冻结后约 200 小时中只有 68 小时达到 80% 秒覆盖（约 35%），依赖主机常开；
  - 1h 满换手每小时 34 bps 的成本最重；
  - 按统一币种标准，秒级流采集将收缩到"核心 10"。
  - 等有了稳定的采集主机，再另立新单元。

## 5. 计数规则

- 撤回的单元没有做过评估，不计入确认性检验次数（`docs/registries/confirmatory_tests.json`）。
- 修订后的单元得出最终结论（PASS / FAIL / HARD STOP）时，各计一次。

## 6. 实现与验证

| 文件 | 内容 |
|---|---|
| `src/sigforge/layer7_evolution/alpha/measure.py` | `leg_turnover`、`factor_long_short_periods` |
| `src/sigforge/layer7_evolution/research/sequential_evaluation.py` | `obrien_fleming_boundaries`、`evaluate_sequential` |
| `src/sigforge/layer7_evolution/research/amended_units.py` | 单元定义、`newinfo_periods`、`hlpos_decision_snapshots`、`hlpos_periods`、`judge`、`evaluate_unit` |
| `scripts/research/amended_units_evaluate.py` | 评估脚本（接口与原脚本相同） |
| `scripts/research/run_single_evaluations.py`、`src/sigforge/application/single_evaluation.py` | 调度：运行修订评估器、校验原锁与新锁、`CONTINUE` 不记为结论、撤回单元列为 `WITHDRAWN` |

测试：
- `tests/test_long_short_turnover.py`
- `tests/test_sequential_evaluation.py`，含四次等距查看与参考值 4.333 / 2.963 / 2.359 / 2.014 一致，以及零效应下的第一类错误率 ≤ 0.05
- `tests/test_amended_units.py`
- `tests/test_run_single_evaluations_amended.py`
- `tests/test_unit_amendment_lock.py`
