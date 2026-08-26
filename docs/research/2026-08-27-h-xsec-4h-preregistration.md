# H-XSEC-4H Alpha Discovery Round 1 — Pre-registration (IMMUTABLE)

- 日期：2026-08-27（Asia/Shanghai）
- 状态：**IMMUTABLE / FROZEN**。本文件在 OOS 运行之前写入，先于任何结果。
  参数冻结后不可修改；任何修改须重新开一轮并以新 evidence_id 记账。
- 基线：本地 `master` @ `e988712`（origin/master @ `cffe889`），Frozen Zone 0 diff。
- 性质：研究预注册。不实现 production 功能，不改 Gate，不改 Frozen Zone，不执行
  真实交易，不 push。

## 1. Hypothesis

- **Hypothesis ID**：`H-XSEC-4H`
- **Economic hypothesis**：在真实 19-symbol 加密资产面板（4h）中，过去一段时间的
  横截面相对强弱具有持续性；做多相对强者、做空相对弱者，可能产生扣除交易成本后的
  稳定正 Alpha。
- **Family**：横截面相对强弱（cross-sectional relative strength），面板内 long/short。

## 2. Universe（冻结）

- 数据集：`data/r3_window/*-klines-4h.csv`（R2 窗口 2023-06-01..2024-03-29，
  19 symbols，4h OHLCV）+ `data/r3_window/funding/*.csv`（同窗口真实 funding）。
- 19 symbols（冻结顺序仅用于展示，排名不依赖顺序）：
  ADA, APT, ARB, ATOM, AVAX, BCH, BNB, BTC, DOGE, DOT, ETH, LINK, LTC, NEAR, OP,
  SOL, SUI, UNI, XRP（均 USDT perp）。
- 该数据集已由 Reality Audit 验证为 REAL；**禁止新增任何历史数据源**。
- **对齐规则（数据事实，非参数）**：UNIUSDT 缺整个 2024-01（186 根）、XRPUSDT 缺
  整个 2023-10（186 根），其余 17 symbol 满 1830 根。排名与交易只在**全部 19 symbol
  均有 bar 的公共时间戳网格**（1458 个 4h bar）上进行；缺失月份不参与任何 cell。
  该规则无 look-ahead：只用 t 及以前的 bar。
- Dataset fingerprint（由逐文件 sha256 的 manifest 计算，先于 OOS 冻结）：
  `1a2d41e47d4a3a3233aa0b282093cd5d89f3ebf3605219c1d29e3d811cfb1822`
- L1 snapshot fingerprint（venue 数据可用性，只作布尔门）：
  `2228d3245a469e293b5859d715121e76930bff54c2be70925e58c1d062827d60`
- Probe manifest ID：`cda1e9110c9eba80b5e23e2f`

## 3. Feature（冻结）

- `trailing k-bar return`：`ret_s(t) = close_s(t)/close_s(t-k) - 1`，使用公共网格上
  每个 symbol 自己的历史 close，只用 `t` 及以前的 bar（causal）。
- 预注册 k：**{6, 12, 24}**（单位：4h bars）。
- 排名：t 时刻对 19 个 symbol 的 `ret_s(t)` 升序排名；
  - Long：排名最高 3 个（top-3），等权；
  - Short：排名最低 3 个（bottom-3），等权；
  - 其余 13 个不交易。
- **平局规则（冻结）**：`ret_s(t)` 相同时按 symbol 字符串字典序稳定排序（确定性，
  causal，不引入任何随机性）。
- 每个 symbol 独立信号数组：`signal_s(t) = +1`（top-3）/ `-1`（bottom-3）/ `0`。

## 4. Holding horizon / 组合（冻结）

- Holding horizon h：**{6, 12, 24} bars**（预注册）。
- 非重叠再平衡：每 h bars 决策一次（`sampling_interval = horizon`，与既有 R3/R4
  研究协议一致）。
- Top-N 固定为 **3/3**，等权；无 threshold、无 regime filter、无其他参数。

## 5. 9 cells（完整网格，冻结）

| # | cell_id | k | top_n | holding_horizon |
| --- | --- | --- | --- | --- |
| 1 | H-XSEC-4H-k6-h6 | 6 | 3 | 6 |
| 2 | H-XSEC-4H-k6-h12 | 6 | 3 | 12 |
| 3 | H-XSEC-4H-k6-h24 | 6 | 3 | 24 |
| 4 | H-XSEC-4H-k12-h6 | 12 | 3 | 6 |
| 5 | H-XSEC-4H-k12-h12 | 12 | 3 | 12 |
| 6 | H-XSEC-4H-k12-h24 | 12 | 3 | 24 |
| 7 | H-XSEC-4H-k24-h6 | 24 | 3 | 6 |
| 8 | H-XSEC-4H-k24-h12 | 24 | 3 | 12 |
| 9 | H-XSEC-4H-k24-h24 | 24 | 3 | 24 |

全部 9 个 cell 必须执行、记录、报告，包括失败者；禁止只报最好 cell。

## 6. 时间语义（冻结）

- Signal：t（只用 `bars[0..t]` 的 close）。
- Entry：`t+1` open。
- Exit：`t+1+horizon` close。
- 无任何 future information；排名、特征、funding 对齐均 causal。
- 复用既有 `evaluate_signal_array`（t+1 open 进 / t+1+horizon close 出），
  不重新发明 evaluator。

## 7. IS / OOS（冻结，严格复用既有协议）

- 复用 `wave2a._window_bounds(n, horizon, oos_frac=0.6)`：
  - `min_bars = 40`
  - `oos_start_raw = int(n * 0.6)`
  - `purge = horizon`；`embargo = max(horizon, int(n * 0.01))`
  - IS = `[min_bars, oos_start_raw - 1]`；OOS = `[oos_start_raw + purge + embargo, n-1]`
- purged OOS + embargo；OOS 一次性评估；时间顺序不打乱；OOS 不参与任何参数选择。
- CI：既有 `time_block_bootstrap_mean_ci(trades, block_size=24)`（4h × 24 = 1 天块，
  按决策时间戳聚类，2.5/97.5 分位，seed=0, 2000 次），与 R3 面板路径一致。
- 统计池化：既有 `wave2a._pool_metrics`（按 symbol 腿池化，与 R3/R4 相同口径）。
- per-trade Sharpe-like SNR = `mean(net bps) / std(net bps)`（**不是** annualized
  Sharpe）。

## 8. 成本语义（冻结，与 certification 路径一致）

严格执行既有成本链（`canonical_cost.expected_round_trip_cost` +
`validation.base_round_trip_cost_bps`）：

- 基础往返成本 `base_round_trip_cost_bps = 18.1 bps` = 手续费 5×2（10）+ 假设点差
  2×2（4）+ 假设滑点 2×2（4）+ 精度 0.1（单边×2 语义，无双重计算）。
- Funding：既有 `funding_bps_per_bar(funding, horizon, bar_hours=4)`，使用真实
  funding 数据；long 付 funding、short 收 funding（`_net_bps` 既有语义）。
- **三种概念严格区分、不得混用**：
  1. **venue data availability**：`venue_cost_verified_from_provider` 对每个 symbol
     的 probe 时间戳返回真实 spread 数据可用 → 布尔门 `venue_cost_verified`；
  2. **assumed cost**：18.1 bps 假设值（含 4bps 假设点差），是实际计入研究成本的值；
  3. **actual measured spread**：真实 spread 数据**未累加进历史研究成本**，只用于
     上述布尔门。
- 任何结果不得表述为「真实 spread 已计入历史研究成本」。

## 9. Certification（冻结，不自行创造规则）

- 既有认证协议：`CI lower >= 22 bps` AND `OOS samples >= 50` AND `positive net edge`。
- 满足条件的 cell 只报告 `CERTIFICATION_ELIGIBLE`（等待人工 replication 检查），
  **不自动进入交易、不自动 certified**。
- 不降低任何 Gate；不改 22bps / 50 samples / confidence / evidence 语义。

## 10. Multiplicity / selection bias（冻结）

- 本轮预注册 **9 cells**，`tests_conducted = 9`，family primary = `H-XSEC-4H`
  （无单一主 cell）。所有 cell 的 multiplicity 状态为
  `correction_required = true`（`MULTIPLICITY_CORRECTION_REQUIRED`）。
- 任何单一 cell 通过门槛都**不得**被描述为「发现 Alpha」；通过只意味着
  CERTIFICATION_ELIGIBLE 且仍需 multiplicity 校正与人工 replication。
- 禁止 p-hacking、cherry-pick、隐藏失败、OOS 后调参重跑、为得 candidate 改 hypothesis。

## 11. 禁止项（冻结）

- 不修改 `layer5_execution` Frozen Zone / safety / risk / OMS / reconciliation /
  approval / HITL。
- 不修改 `CERTIFIED_CANDIDATE` gate、22bps / 50 samples / confidence / evidence 语义。
- 不修改既有 OOS evaluator 的统计语义。
- 不使用 synthetic/mock 数据；不执行真实交易；不 push；不创建 Wave/Sprint/backlog。

## 12. 可复现性

- 结果 JSON 写入 `data/r3_window/h_xsec_4h_results.json`，含每 cell：
  hypothesis_id / cell_id / k / top_n / holding_horizon / dataset_fingerprint /
  IS sample count / OOS sample count / gross edge / total cost / net edge /
  CI method / CI lower / CI upper / per-trade Sharpe-like SNR / measurement_source /
  provenance / evidence_id / pass-fail / failure reason / multiplicity status。
- 脚本：`scripts/h_xsec_4h_discovery.py`（非生产研究脚本，复用既有 evaluator /
  pool / CI / cost / governance 函数）。
- 若现有 evaluator 窗口切分与本研究不匹配：**先停止并报告，不改 evaluator**。

---

Frozen at: 2026-08-27T00:00:00+08:00 (before any OOS evaluation)
