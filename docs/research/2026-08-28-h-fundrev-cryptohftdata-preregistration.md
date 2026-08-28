# H-FUNDREV-CHD-2026-08-R1 — Independent Pre-registration

* 日期：2026-08-28（UTC）
* 状态：**FROZEN / PRE-OOS**。本文件只固定协议与失败语义，不执行 Discovery，
  不产生任何收益、CI、SNR、胜率或认证结论。
* 性质：新的 Research Family / Discovery Unit（与已 CLOSED 的 H-XSEC-4H、
  H-XSEC-4H-CHD-R1、旧 R3、SOL 6h 完全隔离；不复活任何既有假设）。
* 本预注册不修改任何 Frozen Zone、既有 preregistration、Research Gate、
  Certification evaluator、governance 或 production 语义。

## 1. Hypothesis

* **Hypothesis ID / family primary**：`H-FUNDREV-CHD-2026-08-R1`
* **Economic hypothesis**：在 19-symbol USDT perp 4h 面板中，funding rate 是
  拥挤度/持仓压力的真实价格信号：极端正 funding 意味着多头拥挤并支付持有成本，
  后续相对走弱；极端负 funding 意味着空头拥挤，后续相对走强。做多低 funding、
  做空高 funding（对 funding 压力的横截面反转），扣除成本与真实 funding 后
  可能产生正 net edge。
* **经济来源独立性**：与 H-XSEC（价格横截面动量/反转）不同源；本 family 只使用
  funding 作为信号输入，不直接使用价格动量。
* 本假设是否正确由后续 OOS 决定；不预设其有效。

## 2. Universe / Data（冻结）

* Canonical root：`data/cryptohftdata_long_window_s3`
* Dataset fingerprint：`ee6a38645c08fa29aa8cab6f27f940efe72ea35a1eb9af9df52ba68668a5682a`
* Dataset name：`panel-19x4h-cryptohftdata-modern-long-window`
* Window：`2026-04-25T00:00:00Z..2026-08-27T04:00:00Z`
* Timeframe：4h OHLCV；funding 8h UTC grid（00/08/16）
* Common grid：746 个连续 4h bar（19/19 symbol）
* Funding：每 symbol 373 行（8h UTC grid），causal `funding_time_ms <= bar` 对齐
* 19 symbols（USDT perp，冻结；排名不依赖顺序）：
  ADA, APT, ARB, ATOM, AVAX, BCH, BNB, BTC, DOGE, DOT, ETH, LINK, LTC, NEAR,
  OP, SOL, SUI, UNI, XRP
* 运行前必须重读 canonical 文件并重算 fingerprint；不一致即停止。

## 3. Feature / Signal（冻结）

* Feature：`funding_f(t)` = 最近一次 `funding_time_ms <= bar_open_time(t)` 的
  funding rate（causal；8h 边界间保持常数）。
* Signal：在公共网格每个 4h decision timestamp `t`，对 19 个 `funding_f(t)`
  升序稳定排名：
  * Long：最低 3 个（bottom-3），`+1`，等权；
  * Short：最高 3 个（top-3），`-1`，等权；
  * 其余 13 个为 `0`。
* 平局规则：symbol 字符串字典序稳定排序；不引入随机 tie-break。
* 不使用价格动量、成交量或任何未来信息。

## 4. Cells（冻结，M=3）

* Holding horizon 集合：`{6, 12, 24}` 4h bars。
* 无 lookback 网格（feature 固定为最新 funding）；Top-N 固定 `3/3`。
* 非重叠再平衡：`sampling_interval = horizon`。
* **Primary cell（预先指定）：`h=12`**（funding 周期 8h；12×4h=48h ≈ 6 个
  funding 间隔，覆盖 funding 压力衰减主区间）。
* 全部 cell 必须执行、记录和报告，包括失败 cell。

| # | cell_id | holding_horizon (4h bars) | top_n | role |
|---:|---|---:|---:|---|
| 1 | `H-FUNDREV-CHD-2026-08-R1-h6` | 6 | 3 | exploratory |
| 2 | `H-FUNDREV-CHD-2026-08-R1-h12` | 12 | 3 | **primary** |
| 3 | `H-FUNDREV-CHD-2026-08-R1-h24` | 24 | 3 | exploratory |

## 5. Timing / Split / Statistics（冻结，严格复用既有协议）

* Signal：`t`；Entry：`t+1` open；Exit：`t+1 + horizon` close。
* Split：`wave2a._window_bounds(n=746, horizon, oos_frac=0.6)`：
  `min_bars=40`；`oos_start_raw=int(746*0.6)=447`；`purge=horizon`；
  `embargo=max(horizon, 7)`；IS=`[40, 446]`；OOS=`[oos_start, 745]`
  （h6→460、h12→471、h24→495）。
* CI：`time_block_bootstrap_mean_ci(block_size=24, seed=0, n_boot=2000)`
  的 2.5/97.5 percentile（95% CI）。
* Pooling：`wave2a._pool_metrics`（按 symbol 腿池化，与既有口径一致）。
* 禁止修改、包装替代或重新发明以上统计语义。

## 6. Cost Semantics（冻结）

* 基础往返成本：`base_round_trip_cost_bps() = 18.1 bps`（assumed）。
* Funding：`funding_bps_per_bar(funding, horizon, bar_hours=4)`，真实 canonical
  funding，long-pay / short-receive；缺失 funding 即 fail-closed（不交易该腿）。
* `venue_cost_verified = false`；本数据集无 measured spread 快照；结果不得用于
  production cost claim。

## 7. Research Gate / Multiplicity（冻结，本次在运行前定义）

### 7.1 Research Gate（与既有 contract 一致，不降低）

* pooled OOS samples >= 50；
* pooled OOS net edge > 0；
* pooled OOS net CI lower >= 22 bps；
* CI 使用上述 95% block bootstrap。

### 7.2 Multiplicity（预注册定义，避免 researcher degrees of freedom）

* Family：`H-FUNDREV-CHD-2026-08-R1`；cells M=3；
  tests_conducted=3；family primary 同上。
* **Family-level decision rule = PRIMARY-ONLY promotion**：
  * 只有预先指定的 primary cell（h12）可以成为 `CERTIFICATION_ELIGIBLE`；
  * exploratory cells（h6、h24）为 reporting-only，任何情况下不得被事后提升；
  * 全部 3 cells 完整报告，包括失败；
  * 若仓库未来定义了数值化 adjusted family 方法，必须在 promotion 前应用。
* 调整方法类型：design-based primary commitment（预提交单一主假设，消除
  post-hoc winner 选择）；Research Gate 阈值 22bps/50/n>0 不因 multiplicity
  改变。
* 禁止：p-hacking、cherry-pick、隐藏失败、OOS 后调参重跑、事后选 cell。

## 8. Rejection / Robustness / Replication / Certification（冻结）

* Rejection：primary 未过 Research Gate，或 robustness FAIL，或 replication
  delta != 0，或任何 cell 失败未完整报告 → `HONESTLY REJECTED / CLOSED`；
  不得扩大参数空间继续。
* Robustness（仅 primary 进入后执行）：long/short 分解、时间稳定性（前后半段）、
  concentration、cost stress（1.5×）、degraded OOS（后半段）、uncertainty、
  market exposure、regime stability；经济解释必须与预注册一致（若只有 long 腿
  盈利而 short 腿显著亏损，视为 robustness FAIL，不得改写为 long-only）。
* Replication：独立实现/独立数据读取/独立 signal 与 portfolio 构造/独立成本，
  与 primary 结果逐字段 delta=0 对比；不一致即 FAIL-CLOSED。
* Certification：由既有 governance/`certify_candidate` 决定；禁止手工修改。
* 只有 `CERTIFIED_CANDIDATE` 出现后才允许 production handoff 审计；不自动
  R4-R7、不交易。

## 9. Pre-OOS feasibility facts（非结果）

| horizon | oos_start | valid OOS indices | decision events (evaluator-clipped) | pooled legs |
|---:|---:|---:|---:|---:|
| 6 | 460 | [460,745] | 47 | 282 |
| 12 | 471 | [471,745] | 22 | 132 |
| 24 | 495 | [495,745] | 10 | 60 |

全部 cell 的 `OOS samples >= 50` 在结构上可达（60..282 legs）。这只是可行性，
不预示任何结果。

## 10. Hard prohibitions

* 不修改 production、execution、Gate、cost、evaluator、evidence semantics、
  Frozen Zone、`data/r3_window`、既有 preregistration 与既有 OOS/certification
  evidence。
* 不采购/重跑历史 L1（R2 保持 COMPLETE）。
* 不真实交易、不 push、不 PR；不创建交易 approval。
* 不使用未经批准数据；若所需数据缺失 → `DATA_INSUFFICIENT`，不伪造。

---

Frozen at: 2026-08-28 (UTC), before any OOS evaluation.
