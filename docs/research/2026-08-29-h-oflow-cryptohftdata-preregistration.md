# H-OFLOW-CHD-2026-08-R1 — Independent Pre-registration

* 日期：2026-08-29（UTC）
* 状态：**FROZEN / PRE-OOS**。只固定协议与失败语义；不执行 Discovery，
  不产生任何收益/CI/SNR/胜率/认证结论。
* 性质：新的 Research Family / Discovery Unit；与已 CLOSED 的 H-XSEC-4H、
  H-XSEC-4H-CHD-R1、旧 R3、SOL 6h、H-FUNDREV-CHD-2026-08-R1、
  H-VOLX-CHD-2026-08-R1、H-LIQX-CHD-2026-08-R1 完全隔离；不复活旧假设，
  不围绕旧结果调参。
* 本预注册不修改任何 Frozen Zone、既有 preregistration、Research Gate、
  Certification evaluator、governance 或 production 语义。
* 数据：独立 OFLOW 数据集（Binance 官方 archive：aggTrades + monthly
  fundingRate），与 canonical OHLCV/funding dataset
  `ee6a38645c08fa29aa8cab6f27f940efe72ea35a1eb9af9df52ba68668a5682a` 严格区分。

## 1. Hypothesis

* **Hypothesis ID / family primary**：`H-OFLOW-CHD-2026-08-R1`
* **Economic hypothesis**：在 19-symbol USDT perp 4h 面板中，横截面上近期
  （trailing 12×4h）净主动买入压力（net-buy aggressor pressure）持续偏高的
  symbol（拥挤/头寸堆积）随后 12×4h 相对跑输；净主动买入压力持续偏低的
  symbol 均值回复。做多最低 3 个、做空最高 3 个，扣除成本与真实 funding
  后可能产生正 net edge（order-flow 拥挤反转）。
* **经济来源独立性**：信号可观测量为逐笔聚合交易（aggTrades）的**方向性
  主动订单流不平衡**（buy-aggressor − sell-aggressor 成交量，按总成交量归一化），
  与已测试 family 的信息集不同：
  * H-XSEC：价格一阶矩（横截面动量）；
  * H-FUNDREV：funding 水平（持仓成本压力）；
  * H-VOLX：价格二阶矩（已实现波动率）；
  * H-LIQX：base_volume **水平**（attention/turnover）。
  本 family 不使用价格收益、funding、波动率或成交量水平；使用主动买卖方向净压力。
* 本假设是否正确由后续 OOS 决定；不预设其有效。

## 2. Universe / Data（冻结）

* Canonical OFLOW root：`data/orderflow/aggtrades_v1`
* **OFLOW dataset fingerprint：`46d08129624bd847d026acff841220a6c22da5d4bf11a311ec8493bd1f30ae97`**
* 组成（Binance 官方 archive，全部 sha256 校验、deterministic rebuild 已验证）：
  * futures_um_aggtrades_daily：2023-06-01..2023-07-31 × 19 = **1159** 个日度 zip；
    组件指纹 `f69dde853ffd51bfcf025afa6d560fad7f2cb48c16d7219c7545fcc6208ed782`；
    total rows = 299,574,025。
  * futures_um_fundingrate_monthly：2023-06 / 2023-07 × 19 = **38** 个月度 zip；
    组件指纹 `bda4aa979712c983c34e25de9cb4a392e89d6ad5c0aca074b13d5d465cae6013`；
    total funding rows = 3,477（19 × 183）。
* Window：`2023-06-01T00:00:00Z .. 2023-08-01T00:00:00Z`（exclusive）
  = 61 天 = **366 个 4h bar**（公共网格 366/366，19/19 symbols 每 bar 均有成交）。
* Funding：8h UTC grid（00/08/16），366/366 bar 对齐。
* 19 symbols（USDT perp，冻结）：ADA, APT, ARB, ATOM, AVAX, BCH, BNB, BTC,
  DOGE, DOT, ETH, LINK, LTC, NEAR, OP, SOL, SUI, UNI, XRP。
* 运行前必须重读 `data/orderflow/aggtrades_v1/oflow_manifest.json` 并重算
  fingerprint；不一致即停止（fail-closed）。

## 3. Feature / Signal（冻结）

* **Per-bar completed-window imbalance**：对每个 4h bar open `t_i`：
  `imb(t_i) = (B_i − S_i) / (B_i + S_i)`，其中
  `B_i = Σ quantity`（`is_buyer_maker=False`，主动买入），
  `S_i = Σ quantity`（`is_buyer_maker=True`，主动卖出），
  成交区间为 `event_time ∈ (t_{i-1}, t_i]`（边界成交归入完成窗口，与
  `orderflow_feature_series` 语义一致；t_{-1} 之前无数据）。
* **Feature**：`f_s(t_i) = mean(imb(t_{i-11}), …, imb(t_i))`
  （trailing k=12 个完成窗口；t<12 或任一窗口缺失 → 该时间戳无决策，fail-closed）。
* **Signal**：每个 4h decision timestamp `t` 对 19 个 `f_s(t)` 升序稳定排名：
  * Long：最低 3 个（bottom-3，最低净买入压力），`+1`，等权；
  * Short：最高 3 个（top-3，最高净买入压力），`-1`，等权；
  * 其余 13 个为 `0`。
* 平局规则：symbol 字符串字典序稳定排序；不引入随机 tie-break。
* 不使用价格收益、funding、波动率、成交量水平或任何未来信息。

## 4. Price Bars（冻结，由 aggTrades 派生）

* 每个 4h bucket `[t_i, t_i+4h)`（按 event_time 排序，再按 agg_trade_id）：
  * open = 桶内第一条 aggTrade 的 price；
  * close = 桶内最后一条 aggTrade 的 price；
  * high/low = 桶内 max/min price；volume = Σ quantity。
* 无成交的 bucket → 该 bar 缺失 → 数据集 fail-closed（不得 forward-fill/interpolate）。
* Entry：`t+1` open；Exit：`t+1 + horizon` close。

## 5. Cells（冻结，M=3）

* Holding horizon：`{6, 12, 24}` 4h bars；Top-N 固定 `3/3`。
* 无 lookback 网格（k=12 固定）；非重叠再平衡 `sampling_interval = horizon`。
* **Primary cell（预先指定）：`h=12`**。

| # | cell_id | holding_horizon (4h bars) | top_n | role |
|---:|---|---:|---:|---|
| 1 | `H-OFLOW-CHD-2026-08-R1-h6` | 6 | 3 | exploratory |
| 2 | `H-OFLOW-CHD-2026-08-R1-h12` | 12 | 3 | **primary** |
| 3 | `H-OFLOW-CHD-2026-08-R1-h24` | 24 | 3 | exploratory |

## 6. Timing / Split / Statistics（冻结，严格复用既有协议）

* Signal：`t`；Entry：`t+1` open；Exit：`t+1 + horizon` close。
* Split：`wave2a._window_bounds(n=366, horizon, oos_frac=0.6)`：
  `min_bars=40`；`oos_start_raw=219`；`purge=horizon`；
  `embargo=max(horizon, 3)`；IS=`[40,218]`；OOS=`[oos_start,365]`
  （h6→231、h12→243、h24→267）。
* CI：`time_block_bootstrap_mean_ci(block_size=24, seed=0, n_boot=2000)` 95% CI。
* Pooling：`wave2a._pool_metrics`。
* 禁止修改、包装替代或重新发明以上统计语义。

## 7. Cost Semantics（冻结）

* `base_round_trip_cost_bps() = 18.1 bps`（assumed）。
* Funding：OFLOW 数据集内真实 Binance fundingRate（8h UTC grid），
  `funding_bps_per_bar(funding, horizon, bar_hours=4)`，long-pay / short-receive；
  任一 bar funding 缺失 → fail-closed。
* `venue_cost_verified = false`；结果不得用于 production cost claim。

## 8. Research Gate / Multiplicity（冻结，运行前定义）

### 8.1 Research Gate（与既有 contract 一致，不降低；仅 primary h12 门控）

* pooled OOS samples >= 50；pooled OOS net edge > 0；
  pooled OOS net CI lower >= 22 bps。

### 8.2 Multiplicity（预注册定义）

* Family：`H-OFLOW-CHD-2026-08-R1`；cells M=3；tests_conducted=3。
* **Family-level decision rule = PRIMARY-ONLY promotion**：
  * 只有预指定 primary（h12）可成为 `CERTIFICATION_ELIGIBLE`；
  * h6/h24 为 reporting-only，任何情况下不得事后提升；
  * 全部 3 cells 完整报告，包括失败；
  * 若仓库未来定义数值化 adjusted family 方法，须在 promotion 前应用。
* 调整方法类型：design-based primary commitment；Gate 阈值不变。
* 禁止：p-hacking、cherry-pick、隐藏失败、OOS 后调参、事后选 cell。

## 9. Rejection / Robustness / Replication / Certification（冻结）

* Rejection：primary 未过 Gate，或 robustness FAIL，或 replication delta!=0，
  或任何 cell 失败未完整报告 → `HONESTLY REJECTED / CLOSED`；不扩参数空间。
* Robustness（仅 primary 进入后）：long/short 分解、时间稳定性（前后半段）、
  concentration、cost stress（1.5×）、degraded OOS（后半段）、uncertainty、
  market exposure、regime stability；经济解释须与预注册一致（若仅 single leg
  盈利而另一腿显著亏损 → robustness FAIL，不得改写为 single-leg）。
* Replication：独立实现/数据读取/signal/portfolio/成本，逐字段 delta=0。
* Certification：由既有 governance/`certify_candidate` 决定；禁止手工修改。
* 只有 `CERTIFIED_CANDIDATE` 出现后才允许 production handoff 审计；
  不自动 R4-R7、不交易。

## 10. Pre-OOS feasibility facts（非结果；n=366）

| horizon | oos_start | purge | embargo | valid OOS decision events | pooled legs | sample gate >=50 |
|---:|---:|---:|---:|---:|---:|---|
| 6 | 231 | 6 | 6 | 22 | 132 | yes |
| 12 | 243 | 12 | 12 | 10 | 60 | yes |
| 24 | 267 | 24 | 24 | 4 | 24 | **no (reporting-only)** |

* primary h12 `OOS samples >= 50` 结构可达（60 legs）。
* h24 为 reporting-only，结构样本 24 legs < 50；如实报告，不 gate、不可提升。

## 11. Hard prohibitions

* 不修改 production、execution、Gate、cost、evaluator、evidence semantics、
  Frozen Zone、`data/r3_window`、既有 preregistration 与既有 OOS/certification
  evidence。
* 不采购/重跑历史 L1；不真实交易；不 push/PR；不创建交易 approval。
* 不使用未经批准数据；数据不足 → `DATA_INSUFFICIENT`，不伪造。

---

Frozen at: 2026-08-29 (UTC), before any OOS evaluation.
