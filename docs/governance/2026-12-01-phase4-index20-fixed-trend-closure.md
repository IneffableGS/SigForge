# Phase 4 指数20固定篮子趋势研究关闭记录

> **状态：**CLOSED — PASS WITH KNOWN LIMITATIONS
> **日期：**2026-12-01
> **HEAD：**`bf2d1f990484c13c81479ff515db01adf8557684`
> **分支：**`integrated`，与 `origin/integrated` 的已提交历史一致
> **代码提交：**本条所在的提交写入固定篮子研究运行、测试、命名登记和本记录。无关 WIP 不在该提交中。

本记录只关闭已经实现并验证的固定 `index20` + `trend_sign` 研究运行。它不修改周度收益公式，不接入 Phase 3 模拟账本，不产生资格、认证或生产授权，不启动 Phase 5。

## 1. 判定

Phase 4（探索性组合研究）按 **PASS WITH KNOWN LIMITATIONS** 关闭。

强制合同已经满足：固定 20 个当前永续、至少 26 个完整周、权重与 `trend_weights` / `book_period` 一致、完整周具有周日收盘出场、`stat_kind=EXPLORATORY`、`authorizes_orders=false`。

两项已知限制继续有效，不在本记录里被写成已消除：

1. 2026-10-26 空仓周的平仓成本没有进入 150 个完整周的汇总。
2. 固定当前 20 个成员不是历史逐月 PIT 宇宙，存在幸存者偏差。

## 2. 研究合同

| 项 | 固定值 |
|---|---|
| Universe | `index20` |
| 成员范围 | `FIXED_2026_12_PERP_MEMBERS`。`pit_universe=false`。不是 `u100`，也不是指数历史上的全部成员 |
| 快照月 | `2026-12` |
| 成员 | `BTCUSDT`, `ETHUSDT`, `SOLUSDT`, `ZECUSDT`, `XRPUSDT`, `NEARUSDT`, `BNBUSDT`, `UNIUSDT`, `DOGEUSDT`, `SUIUSDT`, `ENAUSDT`, `1000PEPEUSDT`, `TRXUSDT`, `WLDUSDT`, `ADAUSDT`, `LINKUSDT`, `TAOUSDT`, `PUMPUSDT`, `LTCUSDT`, `AAVEUSDT` |
| 规则 | `trend_sign` |
| 回看 | 28 日与 84 日 |
| 调仓 | 每周一 |
| 权重 | `trend_weights` |
| 持有与收益 | `weekly_backtest.run` / `funding_carry.book_period`：前一个周日收盘到下一周周日收盘 |
| 成本 | 沿用 `COST_BPS_PER_SIDE = 8.5`，未改常量 |
| 结果 | `stat_kind=EXPLORATORY`，`authorizes_orders=false` |

调用链：`index20_fixed_trend.run_from_data_dir` 核对 2026-12 合同后，把上述 20 个永续作为整个窗口的固定名单交给 `weekly_backtest.run`。`weekly_backtest.py` 的收益公式没有改。

完整周的定义：该周是周一，且返回权重里的每个合约都有下一周周日收盘。周日收盘缺失标为 `INCOMPLETE_EXIT`。没有持仓标为 `NO_POSITION`。这两类不进入完整周汇总。

## 3. 实际运行

数据来源是本机 `research/universe100/perp_daily.db`、`research/universe100/derivatives.db` 和 `universe/binance_index20_v1.json`。结果保存了这三份文件的 SHA-256、合同指纹，以及所消费收盘和资金费行的 `inputs_sha256`。重复运行的指纹与完整周数一致。

| 项 | 值 |
|---|---|
| 窗口 | 2024-01-01 至 2026-11-16 |
| 周一总数 | 151 |
| 完整周 | 150 |
| 残缺周日出场 | 0 |
| 空仓周 | 1（2026-10-26） |
| 最后完整周出场日 | 2026-11-22 |
| 第一周有信号的合约数 | 14 |
| 周均净收益 | 0.005899315495584819 |
| 年化夏普 | 0.5549738029757333 |
| 复利总收益 | 0.5616657445709741 |
| 最大回撤 | 0.5119633531329757 |
| 周均成本 | 0.0006447271734592942 |
| 周均资金费 | -0.00046781391591752246 |

这些数字是探索输出。它们不是资格结论，也不是可执行业绩。

## 4. 复核证据

本机历史测试走过全部 150 个完整周。每一周保存的权重、毛收益、资金费、成本和净收益，都与同一输入上的 `trend_weights` 再经 `book_period` 的结果一致。

净收益等于毛收益 + 资金费 - 成本，只减一次。成本系数是换手乘以 8.5 bps/边。资金费沿用周度账面的结算区间，没有再扣一次。

合成数据另证：调仓日都是周一；信号不使用调仓日之后的收盘；缺失的周日收盘被标成 `INCOMPLETE_EXIT`，不进入完整周汇总；输入变化会改变 `inputs_sha256`；同一输入的重复运行保持权重和指纹。

## 5. 测试

Phase 4 定向测试：

`pytest -q --tb=short tests/test_index20_fixed_trend.py`

11 passed，退出码 0，20.12 秒。其中包含本机历史运行。

周度引擎回归：

`pytest -q --tb=line tests/test_weekly_backtest.py tests/test_trend_following.py tests/test_funding_carry.py --deselect=tests/test_weekly_backtest.py::test_the_engine_reproduces_the_incubation_evidence`

31 passed，1 deselected，退出码 0，4.08 秒。

被 deselect 的 `test_the_engine_reproduces_the_incubation_evidence` **不是通过项**。本阶段没有运行它，没有把它计入 31 passed，也没有重生成证据或放宽 1e-9。Phase 2 关闭记录中的分类继续有效：S2-INDEX20 曾在容差内吻合；S2-U100、S3-FUNDCARRY-1W、S5-RIDGE、S5-GBM-D3 偏离。该失败与 Phase 4 无关，保持未解决。

上述结果不是全仓库通过。

## 6. 已知限制

**空仓周。** 2026-10-26 的 20 个合约都没有形成持仓。该周记录的净额是 -0.0008499999999999998，即把上一周总敞口 1 平掉的 8.5 bps 成本。它标为 `NO_POSITION`，没有进入 150 周的均值、夏普、总收益和回撤。汇总因此不含这笔平仓成本。

**幸存者偏差。** 研究使用 2026-12 当时在指数里的 20 个永续，并在整个窗口里保持这份固定名单。后来离开指数的历史成员不在篮子里。这不是逐月 PIT 成员表，不能与 `u100` 或完整历史指数比较。

持有语义仍是既有的周日收盘到下一周周日收盘。没有现金账户。没有把结果写入 Phase 3 的 `simulation_ledger`。

## 7. 授权边界

`stat_kind=EXPLORATORY`。`authorizes_orders=false`。

本运行不产生 Qualification、Certification、生产策略授权、`TradeIntent`、OMS 订单或实验交易器指令。实现文件不引用 `simulation_ledger`、`TradeIntent` 或 `weekly_rebalance_spine`。

## 8. 修改文件

相对当时的 HEAD `bf2d1f990484c13c81479ff515db01adf8557684`，本条所在的提交包含：

- `src/sigforge/layer7_evolution/research/index20_fixed_trend.py`
- `tests/test_index20_fixed_trend.py`
- `docs/architecture/naming-conventions.md`（一行命名登记）
- `docs/governance/2026-12-01-phase4-index20-fixed-trend-closure.md`（本记录）

`weekly_backtest.py`、`trend_following.py`、`funding_carry.py` 和 `COST_BPS_PER_SIDE` 没有改。

没有向 `CHANGE-LEDGER.md` 追加行。该文件仍只有既有未提交的 CHG-2026-11-077，本记录不去改它。

## 9. 保护区

关闭记录写入时核验：

- HEAD 仍是 `bf2d1f990484c13c81479ff515db01adf8557684`。
- Frozen Zone、`docs/registries` 和 `docs/governance/2026-11-30-phase2-single-contract-closure.md` 为零 diff。
- 范围文件仍是既有的 18 行新增。CHG-2026-11-077 仍是既有的一行新增。
- 实验交易器、选币质量、前端和其他既有 WIP 仍留在工作区，不在本条所在的提交中。

## 10. 不在本关闭之内

- 日内、1h 或 4h 调仓。
- 新成本模型、现金账户、历史 PIT 宇宙重建。
- Binance 历史可得性审计。
- Phase 3 模拟账本接入。
- 生产执行链路。
- Phase 5。

本记录不授权启动 Phase 5。
