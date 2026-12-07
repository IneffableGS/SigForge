# Three-Pillar Research Core 真实数据离线基线报告

> **状态**：ARCHIVED (`EXPLORATORY` — 非正式确认性证据，**`authorizes_orders = false`**)
> **日期**：2026-12-06（滚动再筛选对照补测：2026-12-07）
> **数据模式**：离线只读（所有本地 SQLite 数据库均以 `mode=ro` URI 打开，零写盘、零实盘网络请求、零 Schema 变更）
> **严守边界**：Frozen Zone 零改动、`FREEZE-2026-11-05` 零解冻、S1/S2/S4 实盘授权与 Phase 2–5 历史合同零改动、受保护门禁阈值（22/50/200/35/3）零改动

---

## 1. 数据集指纹与确定性重放验证

### 1.1 本地真实研究数据指纹（`mode=ro`）

| 数据集文件 | 字节数 | SHA-256 |
|---|---|---|
| `data/research/universe100/perp_daily.db` | `63,754,240` | `583fb47b000e0dd85a78b1fc87269912cb027007a5ae5179e34693522b57a1d8` |
| `data/research/universe100/derivatives.db` | `63,782,912` | `2f0008ded3cfcf7ef754b21dd42b6e0bd12753c529b7bf080a4e8e6889f7f646` |
| `data/research/universe100/factor_panel_u100_1w.db` | `73,781,248` | `626abf367ad186489b9eefdbf48516136e248747ca48d7e3f221811ee3b453eb` |
| `data/universe/binance_index20_v1.json` | `114,362` | `065043d988c706d79257579ca6c264b21319c51db64fa5384fa551d1babfd27b` |
| `data/universe/binance_perp_index100_v1.json` | `655,442` | `d966e9a6d6c578d17e6640a7e3bfe7fd72c25bbd279053251a1afe94003cd96c` |

### 1.2 双次运行确定性重放哈希（Run 1 == Run 2）

| 验证模块 | 重放一致 | 规范 JSON SHA-256（Run 1 == Run 2） |
|---|---|---|
| Case A — Trend & Momentum | `true` | `1cd20629abc9fb8fd9ca503d212289af2f732a83e7b11393e060a547ce2b3528` |
| Case B — Statistical Arbitrage（静态三段式） | `true` | `b13c84ee0eced0d7a57fa3eb8bb7efa54f53aa0f085ae3460dc40e5b2e152b02` |
| Case B — Statistical Arbitrage（静态 vs 滚动 Walk-Forward 对照） | `true` | `c8314639e7db42eefcc91e1e9738f1ad0f13e9640097c0c44d77381ac52a89c3` |
| Case C — Financial AI（非冻结统一基准） | `true` | `5b9660a074e823d8983f17d15fa7128dbe83d681f65af943e1304863013a5232` |

Case C 5 个最终模型/输入产物确定性哈希亦在 Run 1 与 Run 2 间逐字节一致：
- `Ridge`: `099f90760a08ece971a6b8ec6fb81f8b5efe6a7d9181f3a55ff43a9ad4dc4b82`
- `LogisticRegression`: `6b15b6d706cf290a5e6a7ccf7d770f481a89dcf1bab7e3d976d57f9cfcd7ebe1`
- `LightGBM_Reg`: `09031b88a97fd15ac9c5f627412c097ee3531e4acb853e01ab748f4b93184f34`
- `LightGBM_Clf`: `54a16e9448126c2adb6aed665db5447e08fccc92db3c682925cdffee1b736511`
- `DeepSeq_GRU_LogicalInput`: `f54b9540349edf19ac784181ba368d2f4726a5e8d817ea00b86623e89aa2c5b7`

---

## 2. Case A：Trend & Momentum 真实数据基线

### 2.1 历史回归锚点复核（零容差放宽）

| 锚点 | 标的池 | 周数 | 最大逐周绝对差异 | 结论 |
|---|---|---|---|---|
| `S2-INDEX20` | `index20` | 200 | `6.94e-18`（`< 1e-12`） | `OK`（精确一致） |
| `S2-U100` | `u100` | 304 | `5.011e-05` | `INPUT_DRIFT`（符合 `CHG-2026-12-007` 实库 Funding 回补诊断，非引擎缺陷） |

### 2.2 同数据集、同口径四策略对照（`u100`，`2021-01-04..2026-10-26`，304 周，`8.5 bps/side` + 真实 Funding，Trials = 4）

| 策略配置 | 毛总收益 | 净收益 (1x) | 净收益 (2x) | Sharpe (1x) | Sortino (1x) | CAGR (1x) | Max DD (1x) | 均换手 | 块自助 `p_positive` (1x / 2x) | DSR (1x) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `TSMOM_u100_unscaled` | `+510.12%` | `+232.31%` | `+177.16%` | `0.6403` | `0.9827` | `+22.80%` | `65.89%` | `0.7028` | `0.0535 / 0.0715` | `0.6915` |
| `TSMOM_u100_vol_target_25pct` | `+135.61%` | `+85.35%` | `+65.86%` | `0.5124` | `0.7399` | `+11.13%` | `29.82%` | `0.4308` | `0.0840 / 0.1085` | `0.5639` |
| `TSMOM_u100_har_rv_25pct` | `+85.78%` | `+44.23%` | `+26.40%` | `0.3610` | `0.5246` | `+6.46%` | `40.89%` | `0.5119` | `0.1475 / 0.1865` | `0.4267` |
| `XSMOM_u100_ret28d_q20` | `-40.43%` | `-43.03%` | `-54.71%` | `-0.1910` | `-0.2412` | `-9.17%` | `59.11%` | `0.8857` | `0.6145 / 0.7500` | `0.0635` |

> 注：本代码库中 `p_positive` 为块自助单侧 p 值 `P(boot_mean <= 0)`（越小越显著正向）。

**关键发现**：
1. **HAR-RV 预测层与交易层背离（真实暴露）**：非冻结 BTC 1h HAR-RV 风险模型在独立波动率预测上显著优于 Naive 基准（`n = 2,046`，`QLIKE = 0.49261` vs Naive `0.82523`，Diebold-Mariano `DM = -10.3677`），但仅以单币 BTC HAR-RV 缩放全池 `u100` 趋势组合时，净收益（`+44.23%`）与回撤（`40.89%`）均不及组合协方差目标波动率（`+85.35%` / `29.82%`）。**结论**：波动率预测精度不自动等价于组合风控收益提升，二者必须严格分账评估。
2. **Funding 覆盖诊断（非静默披露）**：四策略 `funding_diagnostics.status` 均为 `PARTIAL_MISSING`，覆盖率 `99.91%–99.94%`（缺失 `11–13` 个持仓槽位，涉及 `AI16ZUSDT`/`AIAUSDT`/`EPICUSDT`/`IPUSDT`/`MKRUSDT`/`OMNIUSDT`），同时观测到 `64–76` 个混合 `1h/2h/4h/8h` 推断结算周期槽位（`funding_interval_source = "inferred"`，`schema_mutation = false`）。

---

## 3. Case B：Statistical Arbitrage 真实数据基线（静态筛选 vs 滚动 Walk-Forward）

### 3.1 统一只读数据卫生层审计（`data_hygiene.load_tradable_daily_bars`）

在 `perp_daily.db` 全库扫描 `716,341` 行日线中，通过 `tradable_mask` 显式剔除 `108,333` 行异常/非加密记录（零静默丢弃），保留 `608,008` 行有效加密永续日线（`671` 个合约）：
- 零/空成交量 bar（如 `PUMPUSDT` 上线前零量段）：`63,985` 行（未先过滤非加密行时的原始全库计数为 `64,592` 行）；
- 已知退市/重用代码异常（`ANTUSDT`、`NUUSDT`）：`1,045` 行；
- 非加密合约（`TRADIFI_PERPETUAL`、指数/盘前合约，共 `252` 个符号）：`43,303` 行；
- 非正/非有限收盘价：`0` 行。

### 3.2 严格三段式静态筛选结果（`2022–2023` Discovery / `2024H1` Warmup / `2024H2–2026-10` OOS）

- 候选池：严格按 Discovery 窗口成交额中位数排序的前 20 个高流动永续合约（零 OOS 前瞻），共筛查 $\binom{20}{2} = 190$ 对候选配对；
- Discovery 通过协整与半衰期（$\le 30\text{d}$）检验：`16` 对；其中在 OOS（`2024-07-01..2026-10-31`，852 天）仍维持 5% 协整显著性的仅 **`4/16`（25.0% 留存率，75.0% 样本外衰减）**；
- Top 5 逆波动率组合 OOS 表现：净收益 1x **`-28.43%`**，净收益 2x **`-32.74%`**，Sharpe `-0.7644`，Sortino `-0.8799`，Max DD `39.81%`，跨配对 PBO `0.8571`，DSR（`trials=190`）`0.0000` -> 诚实判定 **`INSUFFICIENT`**。

### 3.3 滚动 Walk-Forward 再筛选、协整失效退出与全试次记账对照（同 OOS 区间 `2024-07-01..2026-10-31`）

将统一数据卫生、`stat_arb_portfolio.run_rolling_walk_forward_portfolio`（定期训练窗重筛、重估 OLS 对冲比与逆波动率风险预算、滚动残差 ADF 失效监控平仓 + 硬止损 `stop_z` + 冷却期 `cooldown_bars`、全候选对试次记账入 DSR）与同窗口静态热身基线在同一 20 币宇宙及同一 852 天 OOS 区间（`8.5 bps/side` + 真实 Funding）对比：

| 模式配置 | 滚动窗数 | 全量筛查试次（计入 DSR） | 净收益 (1x) | 净收益 (2x) | Sharpe (1x) | Max DD (1x) | 均换手 | 失效/止损/回归出场数 | 冷却拦截 bar | DSR (1x) | 结论 |
|---|---:|---:|---:|---:|---:|---:|---:|---|---:|---:|---|
| Discovery 静态筛选（Stage 2） | 1（跨期） | `190` | `-28.43%` | `-32.74%` | `-0.7644` | `39.81%` | — | — | — | `0.0000` | **`INSUFFICIENT`** |
| 同窗静态热身（`train=182d`） | 1 | `190` | `+1.20%` | `-5.10%` | `+0.1115` | `24.51%` | — | — | — | `0.0049` | **`INSUFFICIENT`** |
| 滚动 WF（`182d/60d`，ADF 10%，冷却 10d） | 15 | `2,850` | `-17.52%` | `-22.03%` | `-0.9311` | `25.92%` | `0.0774` | `114 / 2 / 34` | `163` | `0.0000` | **`INSUFFICIENT`** |
| 滚动 WF（`182d/90d`，ADF 5%，冷却 15d） | 10 | `1,900` | `-4.24%` | `-8.77%` | `-0.1130` | `16.53%` | `0.0667` | `114 / 2 / 23` | `196` | `0.0002` | **`INSUFFICIENT`** |

**诚实结论**：
1. 滚动再筛选 + 协整失效监控退出机制在真实数据上确实触发了 `114` 次 `cointegration_breakdown` 主动平仓与 `163–196` 根冷却拦截，将尾部最大回撤从 `39.81%` 大幅压降至 `16.53%`（`90d / ADF 5%` 配置）；
2. 但即便加入动态重筛与失效平仓，高流动加密永续日线简单双腿 OLS 价差在扣 1x/2x 成本与真实 Funding 后仍为负净收益（`-4.24%` ~ `-22.03%`），且当所有 `1,900–2,850` 次候选配对筛查试次如实计入 `exploration_accounting` 与 DSR 后，`DSR ≈ 0`；
3. Funding 诊断如实披露 `PARTIAL_MISSING`（覆盖率 `95.85%–96.28%`，缺失 `29–40` 个槽位，集中在 `AXSUSDT`，推断周期含 `4h/8h`，`funding_interval_source="inferred"`）。**StatArb 日线普通双腿 OLS 策略维持 `INSUFFICIENT`，严禁放宽门槛或挑选窗口。**

---

## 4. Case C：Financial AI 非冻结统一基准（`FREEZE-2026-11-05` 严格隔离）

### 4.1 防泄漏与数据卫生核验
- **截断不变性校验**（`cutoff = 2024-01-01`）：`truncation_leakage_alerts = 0`（截断未来数据后，历史周特征与标的集合完全不变）；
- **缺失值非零语义**：原始 10 因子面板共 `298,040` 个槽位，显式保留 `2,241` 个原始缺失槽位（未静默填 0）；
- **验证协议**：`u100` 周频（10 特征，`2021-01-04..2026-10-26`，OOS `2023-01-02..2026-10-26` 共 200 周），扩展窗口每 13 周重训，严格 `purge_gap = 1 week`（与 1 周标签地平线一致），所有 5 模型共享完全一致的特征集、成本（`8.5 bps/side` + 真实 Funding）与多空 10 币组合规则。

### 4.2 预测层 vs 交易层对照（严格分账）

| 模型（均属非冻结族） | 均周 Rank IC | 方向胜率 | Brier | LogLoss | ECE (10-bin) | 毛收益 | 净收益 (1x) | 净收益 (2x) | Sharpe (1x) | Max DD | 均换手 | DSR (1x) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `Ridge` | `0.1086` | `53.85%` | `0.2479` | `0.6890` | `0.0113` | `+84.50%` | `+34.57%` | `+10.41%` | `0.4156` | `41.08%` | `1.1632` | `0.3564` |
| `LightGBM` | `0.1075` | `54.05%` | `0.2479` | `0.6890` | `0.0041` | `+58.63%` | `+11.96%` | `-7.96%` | `0.2409` | `46.21%` | `1.1515` | `0.2365` |
| `LogisticRegression` | `0.1058` | `53.72%` | `0.2478` | `0.6887` | `0.0021` | `+40.52%` | `+2.95%` | `-15.12%` | `0.1712` | `52.70%` | `1.1332` | `0.1961` |
| `Baseline_Mom28d` | `-0.0107` | `49.55%` | `0.3343` | `0.9598` | `0.2520` | `+27.13%` | `+30.94%` | `+9.50%` | `0.3878` | `38.31%` | `1.0530` | `0.3342` |
| `Baseline_HistMean` | `0.0365` | `51.43%` | `0.3122` | `0.8787` | `0.2130` | `+4.67%` | `+6.64%` | `+2.66%` | `0.1990` | `50.66%` | `0.2242` | `0.2067` |

- **CPCV（6 组选 2，`15` 折 / `5` 路径）均值 Rank IC**：`Ridge = 0.0995`、`LightGBM = 0.1015`，与时间序列 Walk-Forward 一致；
- **跨 5 模型 CSCV PBO**：`0.9143`（高过拟合风险警示）；
- **单资产日内深度序列参考（独立频率/宇宙，严禁与周频截面混排）**：`BTCUSDT` 1h CPU PyTorch `GRU`（`1,500` bars，`4` 折，`393` OOS 步，逻辑输入哈希 `f54b9540…`）：Rank IC `-0.0085`，Hit Rate `53.19%`，净收益 1x `-8.38%`，净收益 2x `-10.83%`，Sharpe `-3.067`，Max DD `9.75%`（优于 `always_long` `-45.06%`，弱于 `trailing_sign` `-19.58%` 与 `zero_flat` `0.0%`）。

**关键发现**：
1. 三个监督模型在预测层具有稳定正 Rank IC（`0.106–0.109`）与良好概率校准（`ECE = 0.0021–0.0113`），但高周换手（`1.13–1.16`）在 1x/2x 扣费后大幅侵蚀毛收益（`LightGBM` 与 `LogisticRegression` 在 2x 成本下转负，唯有 `Ridge` 维持 2x 正净收益 `+10.41%` 但 `DSR = 0.3564` 且跨模型 `PBO = 0.9143`）；
2. 因此现已将校准指标、截断不变性校验、确定性 `artifact_sha256` 落盘与**默认关闭的可选因果信号平滑/换手缓冲配置**（`SignalSmoothingConfig`）沉淀至 `ai_model_benchmark.py`，供后续受控探索研究对比换手控制效果。

---

## 5. 治理声明与已知数据限制

1. **探索边界**：本基线所有结论均为 `stat_kind = "EXPLORATORY"`、`authorizes_orders = false`，**不构成** `ResearchEvidence`、`Candidate`、`QualificationResult`、`CertificationDecision` 或任何实盘交易授权。
2. **已知数据限制**：
   - `derivatives.db` 的 `funding_rates` 表尚未持久化 `funding_interval_hours` 列（需 Human Gate 才能变更公共 DB Schema），当前周期均标记 `funding_interval_source = "inferred"`；部分币种（如 `AXSUSDT` 等）在部分日期存在 Funding 缺失槽位，已由 `funding_diagnostics` 显式披露。
   - `perp_daily.db` 缺乏官方全市场逐日 `TRADING/HALT/SETTLING` 状态时间线；本地 1m K 线（`minute_klines.db`）仅覆盖当前存续的 20 个主流永续合约（存在幸存者偏差）。
   - 上述静态/滚动 StatArb 与非冻结 AI 基线均未达到进入实盘孵化的统计与经济门槛，仅作为研究基础设施可复现性与方法论收口的长期基线留档。
