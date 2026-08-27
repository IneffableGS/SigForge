# H-XSEC-4H-CHD-2026-08-R1 — Independent Pre-registration

- 日期：2026-08-27（Asia/Shanghai）
- 状态：**FROZEN / PRE-OOS**。本文件只固定协议与失败语义，不执行 Discovery，
  不产生任何收益、CI、SNR、胜率或认证结论。
- 基线：本地 `master` @
  `49d3e3841150ac22e92968487cc308adb98092cd`。
- 数据源前置：CryptoHFTData Final Integration Audit 已 PASS。
- 既有 Round 1 状态不变：`docs/research/2026-08-27-h-xsec-4h-preregistration.md`
  仍为 IMMUTABLE，其 HONESTLY REJECTED 结论不变。本轮是独立新数据集/new
  evidence_id 预注册，不是对旧结果的修改、重跑或补救。

## 1. Hypothesis

- **Hypothesis ID / family primary**：
  `H-XSEC-4H-CHD-2026-08-R1`
- **Economic hypothesis**：在真实的 19-symbol USDT perp 4h 面板中，横截面
  相对强度存在短期持续性；做多过去收益率最高 3 个、做空最低 3 个，扣除交易
  成本与 funding 后可能产生正净 edge。
- 本轮不修改假设方向、资产类别、bar 频率、top-N 或既有 H-XSEC 统计契约；
  仅把独立冻结的数据面板从 `r3_window` 换成 CryptoHFTData bounded panel。

## 2. Dataset（冻结）

- Canonical root：`data/cryptohftdata_window/`
- Dataset name：`panel-19x4h-cryptohftdata-bounded-e2e`
- Dataset fingerprint：
  `a43f1ad40e46596b2f716847fd371bc8e99eb687aa6a77490dd3204cca837f0d`
- Window：`2026-08-18T00:00:00Z..2026-08-26T20:00:00Z`
- Timeframe：4h
- Common grid：54 个连续 bar；首/尾 timestamp 与 window 完全一致。
- Funding：每 symbol 27 行，严格 8h UTC grid，latest `funding_time_ms <= bar`
  因果对齐；缺失必须 fail-closed。
- Source provenance：CryptoHFTData LIVE API；SDK 0.7.0；`use_jwt=False`；
  free-tier API transport；513 个 exact mark-price object key 已记录。
- 19 symbols（USDT perp，冻结；排名不依赖此顺序）：
  ADA, APT, ARB, ATOM, AVAX, BCH, BNB, BTC, DOGE, DOT, ETH, LINK, LTC, NEAR,
  OP, SOL, SUI, UNI, XRP。

任何后续运行前必须重读 canonical 文件并重算 fingerprint。若 fingerprint、
19-symbol 集合、54 common bars、27×19 funding rows 或首尾时间不一致，
必须停止；禁止补数据、替换数据、放宽校验或改写 prereg。

## 3. Feature / signal（冻结）

- 特征：`ret_s(t) = close_s(t) / close_s(t-k) - 1`。
- 只使用每个 symbol 在公共网格上的历史 close；不得使用未来 bar。
- 冻结 k 集合：`{6, 12, 24}`。
- 每个 decision timestamp 对 19 个 `ret_s(t)` 升序稳定排名。
  - Long：最高 3 个（top-3），`+1`，等权；
  - Short：最低 3 个（bottom-3），`-1`，等权；
  - 其余 13 个为 `0`。
- 平局规则：symbol 字符串字典序稳定排序；不引入随机 tie-break。

## 4. Holding / cells（冻结）

- Holding horizon 集合：`{6, 12, 24}` bars。
- Top-N：固定 `3/3`；无 threshold、regime filter、volatility filter、
  allocation optimization 或其他参数。
- 非重叠再平衡：`sampling_interval = horizon`。
- 完整 9-cell 网格必须全部执行、记录和报告，包括空 OOS / fail cell。

| # | cell_id | k | top_n | holding_horizon |
|---|---|---:|---:|---:|
| 1 | `H-XSEC-4H-CHD-2026-08-R1-k6-h6` | 6 | 3 | 6 |
| 2 | `H-XSEC-4H-CHD-2026-08-R1-k6-h12` | 6 | 3 | 12 |
| 3 | `H-XSEC-4H-CHD-2026-08-R1-k6-h24` | 6 | 3 | 24 |
| 4 | `H-XSEC-4H-CHD-2026-08-R1-k12-h6` | 12 | 3 | 6 |
| 5 | `H-XSEC-4H-CHD-2026-08-R1-k12-h12` | 12 | 3 | 12 |
| 6 | `H-XSEC-4H-CHD-2026-08-R1-k12-h24` | 12 | 3 | 24 |
| 7 | `H-XSEC-4H-CHD-2026-08-R1-k24-h6` | 24 | 3 | 6 |
| 8 | `H-XSEC-4H-CHD-2026-08-R1-k24-h12` | 24 | 3 | 12 |
| 9 | `H-XSEC-4H-CHD-2026-08-R1-k24-h24` | 24 | 3 | 24 |

## 5. Timing / split / statistics（冻结，严格复用既有协议）

- Signal：`t`。
- Entry：`t+1` open。
- Exit：`t+1 + horizon` close。
- Funding：按既有 long-pay / short-receive 语义计入 net bps；任何缺失 funding
  均 fail-closed。
- Split：严格复用 `wave2a._window_bounds(n, horizon, oos_frac=0.6)`：
  - `min_bars = 40`
  - `oos_start_raw = int(n * 0.6)`
  - `purge = horizon`
  - `embargo = max(horizon, int(n * 0.01))`
  - IS = `[min_bars, oos_start_raw - 1]`
  - OOS = `[oos_start_raw + purge + embargo, n - 1]`
- CI：`time_block_bootstrap_mean_ci(..., block_size=24, seed=0, n_boot=2000)`
  的 2.5/97.5 percentile，即 95% confidence interval。
- Pooling：`wave2a._pool_metrics`。
- 禁止修改、包装替代或重新发明以上统计语义。

## 6. Cost semantics（冻结）

- 基础往返成本：`base_round_trip_cost_bps() = 18.1 bps`
  = fee 5×2 + assumed spread 2×2 + assumed slippage 2×2 + precision 0.1。
- Funding：`funding_bps_per_bar(funding, horizon, bar_hours=4)`，使用真实
  canonical funding；不得用均值、常数或 forward-fill 替代。
- 本数据集没有新的 L1 measured-spread snapshot。因此：
  - 计入研究成本的是 **assumed cost 18.1 bps**；
  - `venue_cost_verified = false`；
  - 不得声称 measured spread 已计入历史研究成本；
  - 任何结果不得用于 production cost claim。

## 7. Certification gates（冻结，不降低）

必须继续沿用既有语义：

- pooled OOS net CI lower ≥ **22 bps**；
- pooled OOS samples ≥ **50**；
- pooled OOS net edge > **0**；
- CI 使用上述 95% block bootstrap；
- 任何 eligible cell 只能写 `CERTIFICATION_ELIGIBLE`，仍需 multiplicity
  校正与人工 replication；不得自动 certified，不得进入交易。

## 8. Pre-OOS feasibility facts（不是结果，也不是参数调整理由）

本节只由 `n=54` 与既有 split 公式推导，用于防止误读该 9 天窗口：

| horizon | `oos_start` | valid OOS indices | decision events | max pooled legs |
|---:|---:|---:|---:|---:|
| 6 | 44 | `[44, 53]` | 2（44、50） | 12 |
| 12 | 56 | 空（`oos_start > 53`） | 0 | 0 |
| 24 | 80 | 空（`oos_start > 80 > 53`） | 0 | 0 |

因此在当前 54-bar 数据集上，9 个 cell 均不可能达到 `OOS samples >= 50` 的
既有认证 gate；`h12` 与 `h24` 甚至没有 valid OOS index。这个事实**不是**
放宽 gate、缩短 horizon、扩大窗口、改 split、换数据或省略 cell 的理由。
若未来执行本轮，正确输出只能是完整的 mechanistic failure / insufficiency
record，而不是 Alpha 发现。

## 9. Multiplicity / interpretation（冻结）

- `tests_conducted = 9`。
- Family primary：`H-XSEC-4H-CHD-2026-08-R1`。
- 所有 cell 均标记 `MULTIPLICITY_CORRECTION_REQUIRED`。
- 任何通过门都不得被描述为“发现 Alpha”或“Candidate”；这里由于样本 gate
  已不可达，更不允许任何认证表述。
- 若未来执行后全部 FAIL，也只能记录为“当前数据长度不足以支持认证评估”，
  不得反向解释为“Alpha 不存在”。

## 10. Future execution boundary（当前禁止运行）

本文件创建时**没有运行 OOS，没有计算收益、CI、SNR、win rate、cost breakdown
或认证状态**。未来只有在用户另行明确批准后，才允许创建独立的非生产 runner。

未来 runner 必须满足：

1. 不修改既有 `scripts/h_xsec_4h_discovery.py`；
2. 不修改 evaluator、cost、Gate、governance、evidence、production 或
   `data/r3_window`；
3. 运行前重读并校验 dataset fingerprint 与第 2 节全部事实；
4. 一次运行完整报告 9 cells，不允许先看结果再扩大网格；
5. 结果写入独立路径
   `data/cryptohftdata_window/research/h_xsec_chd_2026_08_r1_results.json`；
6. 结果必须包含 dataset fingerprint、spec hash、git HEAD、per-cell window
   split、sample count、CI、failure reasons、governance/evidence id、
   `venue_cost_verified=false` 和 multiplicity status。

## 11. Hard prohibitions

- 不修改 production、execution、OMS、risk、safety、Gate、cost、evaluator 或
  evidence semantics。
- 不修改 `data/r3_window` 或既有 H-XSEC Round 1 文件。
- 不新增/替换数据源，不在结果后调整 universe、window、k/h/top-N。
- 不使用 synthetic/mock/fabricated data。
- 不执行真实交易。
- 不 push / PR。
- 不创建 Wave/Sprint/backlog/D2/D3。

---

Frozen at: 2026-08-27T22:38:43+08:00, before any OOS evaluation.
