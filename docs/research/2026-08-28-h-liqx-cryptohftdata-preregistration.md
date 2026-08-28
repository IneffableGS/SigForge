# H-LIQX-CHD-2026-08-R1 — Independent Pre-registration

* 日期：2026-08-28（UTC）
* 状态：**FROZEN / PRE-OOS**。只固定协议与失败语义；不执行 Discovery，
  不产生任何收益/CI/SNR/胜率/认证结论。
* 性质：新的 Research Family / Discovery Unit；与已 CLOSED 的 H-XSEC-4H、
  H-XSEC-4H-CHD-R1、旧 R3、SOL 6h、H-FUNDREV-CHD-2026-08-R1、
  H-VOLX-CHD-2026-08-R1 完全隔离；不复活旧假设，不围绕旧结果调参。
* 本预注册不修改任何 Frozen Zone、既有 preregistration、Research Gate、
  Certification evaluator、governance 或 production 语义。

## 1. Hypothesis

* **Hypothesis ID / family primary**：`H-LIQX-CHD-2026-08-R1`
* **Economic hypothesis**：在 19-symbol USDT perp 4h 面板中，横截面上
  近期成交量/换手异常偏高的 symbol（注意力驱动、投机资金拥挤）在随后
  12×4h 相对跑输低成交量 symbol；做多低量 3 个、做空高量 3 个，扣除
  成本与真实 funding 后可能产生正 net edge（attention/流动性反转）。
* **经济来源独立性**：使用**成交量（base_volume）**作为信号可观测量的
  横截面排名，与已测试 family 的来源不同：
  * H-XSEC：价格一阶矩（横截面动量）；
  * H-FUNDREV：funding 水平（持仓成本压力）；
  * H-VOLX：价格二阶矩（已实现波动率）。
  本 family 的机制是 attention/turnover/liquidity provision，不直接使用
  价格收益、funding 或波动率。
* 本假设是否正确由后续 OOS 决定；不预设其有效。

## 2. Universe / Data（冻结）

* Canonical root：`data/cryptohftdata_long_window_s3`
* Dataset fingerprint：`ee6a38645c08fa29aa8cab6f27f940efe72ea35a1eb9af9df52ba68668a5682a`
* Dataset name：`panel-19x4h-cryptohftdata-modern-long-window`
* Window：`2026-04-25T00:00:00Z..2026-08-27T04:00:00Z`
* Timeframe：4h OHLCV（含 base_volume）；funding 8h UTC grid（00/08/16）
* Common grid：746 个连续 4h bar（19/19 symbol）；funding 373 rows/symbol
* 19 symbols（USDT perp，冻结）：ADA, APT, ARB, ATOM, AVAX, BCH, BNB, BTC,
  DOGE, DOT, ETH, LINK, LTC, NEAR, OP, SOL, SUI, UNI, XRP
* 运行前必须重读 canonical 文件并重算 fingerprint；不一致即停止。

## 3. Feature / Signal（冻结）

* Feature：`v_s(t)` = trailing k=12 个 4h bar 的 base_volume 均值（因果，
  仅使用 `bar[0..t]` 的 volume）：
  `v_s(t) = mean(base_volume[i], i = t-11 .. t)`。
* Signal：在公共网格每个 4h decision timestamp `t`，对 19 个 `v_s(t)`
  升序稳定排名：
  * Long：最低 3 个（bottom-3，低成交量），`+1`，等权；
  * Short：最高 3 个（top-3，高成交量），`-1`，等权；
  * 其余 13 个为 `0`。
* 平局规则：symbol 字符串字典序稳定排序；不引入随机 tie-break。
* 历史不足（t < k）→ 该 decision timestamp 跳过（fail-closed）。
* 不使用价格收益、funding、波动率或任何未来信息。

## 4. Cells（冻结，M=3）

* Holding horizon：`{6, 12, 24}` 4h bars；Top-N 固定 `3/3`。
* 无 lookback 网格（k=12 固定）；非重叠再平衡 `sampling_interval = horizon`。
* **Primary cell（预先指定）：`h=12`**。

| # | cell_id | holding_horizon (4h bars) | top_n | role |
|---:|---|---:|---:|---|
| 1 | `H-LIQX-CHD-2026-08-R1-h6` | 6 | 3 | exploratory |
| 2 | `H-LIQX-CHD-2026-08-R1-h12` | 12 | 3 | **primary** |
| 3 | `H-LIQX-CHD-2026-08-R1-h24` | 24 | 3 | exploratory |

## 5. Timing / Split / Statistics（冻结，严格复用既有协议）

* Signal：`t`；Entry：`t+1` open；Exit：`t+1 + horizon` close。
* Split：`wave2a._window_bounds(n=746, horizon, oos_frac=0.6)`：
  `min_bars=40`；`oos_start_raw=447`；`purge=horizon`；
  `embargo=max(horizon, 7)`；IS=`[40,446]`；OOS=`[oos_start,745]`
  （h6→460、h12→471、h24→495）。
* CI：`time_block_bootstrap_mean_ci(block_size=24, seed=0, n_boot=2000)` 95% CI。
* Pooling：`wave2a._pool_metrics`。
* 禁止修改、包装替代或重新发明以上统计语义。

## 6. Cost Semantics（冻结）

* `base_round_trip_cost_bps() = 18.1 bps`（assumed）。
* Funding：`funding_bps_per_bar(funding, horizon, bar_hours=4)`，真实 canonical
  funding，long-pay / short-receive；缺失 funding 即 fail-closed。
* `venue_cost_verified = false`；结果不得用于 production cost claim。

## 7. Research Gate / Multiplicity（冻结，运行前定义）

### 7.1 Research Gate（与既有 contract 一致，不降低）

* pooled OOS samples >= 50；pooled OOS net edge > 0；
  pooled OOS net CI lower >= 22 bps。

### 7.2 Multiplicity（预注册定义）

* Family：`H-LIQX-CHD-2026-08-R1`；cells M=3；tests_conducted=3。
* **Family-level decision rule = PRIMARY-ONLY promotion**：
  * 只有预指定 primary（h12）可成为 `CERTIFICATION_ELIGIBLE`；
  * h6/h24 为 reporting-only，任何情况下不得事后提升；
  * 全部 3 cells 完整报告，包括失败；
  * 若仓库未来定义数值化 adjusted family 方法，须在 promotion 前应用。
* 调整方法类型：design-based primary commitment；Gate 阈值不变。
* 禁止：p-hacking、cherry-pick、隐藏失败、OOS 后调参、事后选 cell。

## 8. Rejection / Robustness / Replication / Certification（冻结）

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

## 9. Pre-OOS feasibility facts（非结果）

| horizon | oos_start | valid OOS indices | decision events (evaluator-clipped) | pooled legs |
|---:|---:|---:|---:|---:|
| 6 | 460 | [460,745] | 47 | 282 |
| 12 | 471 | [471,745] | 22 | 132 |
| 24 | 495 | [495,745] | 10 | 60 |

全部 cell 的 `OOS samples >= 50` 结构可达（60..282 legs）。仅为可行性。

## 10. Hard prohibitions

* 不修改 production、execution、Gate、cost、evaluator、evidence semantics、
  Frozen Zone、`data/r3_window`、既有 preregistration 与既有 OOS/certification
  evidence。
* 不采购/重跑历史 L1；不真实交易；不 push/PR；不创建交易 approval。
* 不使用未经批准数据；数据不足 → `DATA_INSUFFICIENT`，不伪造。

---

Frozen at: 2026-08-28 (UTC), before any OOS evaluation.
