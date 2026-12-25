# SigForge Alpha 研究第一批：Z-02 先导诊断、INTRA 正确性收敛与首批 3 项 L2 规格

> **文档日期**：`2026-12-26`  
> **研究基线**：云端当前运行版本 `9002c049`（保留未切换，已消耗 `3 / 30` 试次，剩余 `27` 次）；本地修复与准备版本见本次 `main` 提交。  
> **试次消耗**：本轮 **0 新增真实研究试次**（严格未执行任何收益回测或新增 L1 前向预测检验）。  
> **保护红线**：严守 `S1`/`S2`/`S4`、大背离、Frozen Zone、Evidence Freeze（`FREEZE-2026-11-05`）、23 项历史锁文件、确认性 Holdout（`>= 2026-12-01`）与 `P5_FAIL_CLOSED`。

---

## 1. Z-02 因子先导诊断与研究资格边界

### 1.1 治理边界与研究资格分类（严禁以离线诊断绕过独立 L1 授权）

| 诊断类别 | 是否读取未来收益标签 | 试次消耗 | 研究资格状态 |
|---|---|---|---|
| **A. 归档 `L1-20261221-01` 只读复核**（`multiscale_hourly/4`，328 决策日，20 币） | 仅读取已归档历史产物 `D:\SigForge-cs-mapt-l1-20261221` | **0** | **`ARCHIVED_L1_EVIDENCE_READONLY`**（已于历史批次计入 8 试次，非新试次） |
| **B. 零收益信号结构诊断**（168h 信号自相关、跨定义 Spearman 秩相关、40 周隐含换手与持仓数） | **否（严格零前向收益读取）** | **0** | **`RETURN_FREE_STRUCTURAL_DIAGNOSTIC`**（仅度量输入信号结构，不构成预测检验） |
| **C. 参数化 `cs_mapt_cs_runner/v1` 新增前向 IC / RankIC / ICIR / 分位收益检验** | 是（若执行则需读未来 $r_{t \to t+h}$） | 须独立计费 | **`BLOCKED_REQUIRES_INDEPENDENT_L1_GRANT`**（须另行签署 `docs/governance/cs_mapt_l1_owner.json`，**本轮严格未执行、未绕过**） |

### 1.2 归档 `L1-20261221-01` 实证摘要（`multiscale_hourly/4`，168h 主期限，328 决策日）

| 因子（原版定义） | 24h RankIC / ICIR | 72h RankIC / ICIR | 168h IC / RankIC / RankICIR | 168h Q4−Q1 / 单调性 | BY-FDR $p$ ($\alpha=0.10$) | 均值 VIF | 5 折 168h RankIC (`train/val/e1/e2/e3`) |
|---|---:|---:|---:|---:|---:|---:|---|
| **`F1`** (24/72/120h 波动率调整动量) | `+0.0174` / `0.062` | `+0.0407` / `0.152` | `+0.0650` / `+0.0453` / `0.179` | `+1.41%` / `+1.000` | `0.5270` (**未通过**) | `11.38` | `+0.064 / -0.074 / +0.102 / -0.057 / -0.006` |
| **`F6`** (4h/24h Taker 失衡 × RVOL) | `+0.0052` / `0.021` | `-0.0010` / `-0.004` | `+0.0312` / `+0.0222` / `0.093` | `+0.52%` / `+0.400` | `1.0000` (**未通过**) | `2.38` | `+0.010 / -0.103 / +0.123 / +0.036 / -0.029` |
| **`F7`** (24/72h 有符号路径效率比) | `+0.0078` / `0.028` | `+0.0268` / `0.099` | `+0.0581` / `+0.0416` / `0.164` | `+1.15%` / `+0.800` | `0.5270` (**未通过**) | `13.14` | `+0.043 / -0.044 / +0.091 / -0.022 / +0.017` |
| **`csmom_5d`** (5d 纯价格动量) | `-0.0023` / `-0.008` | `+0.0158` / `0.052` | `+0.0396` / `+0.0066` / `0.023` | `+0.76%` / `+0.400` | `1.0000` (**未通过**) | — | `+0.052 / -0.103 / -0.020 / -0.101 / -0.111` |
| `F2`/`F3`/`F5`/`F8` | 均弱或为负 | 均弱或为负 | RankIC `-0.014..+0.011` | 单调性 `-0.80..+0.20` | `1.0000` (**未通过**) | `1.93..2.64` | 折间不稳定 |

> **关键证据**：原版 `multiscale_hourly/4` 在 328 个决策日上 **0 / 8 因子通过 BY-FDR ≤ 0.10**；`F1` 虽具最强名义 168h 单调性（`+1.000`），但 5 折中 3 折 RankIC 为负，且与原版 `F7` 高度共线（Spearman `+0.869`，VIF `11.38/13.14`）。

### 1.3 零收益信号结构对照（`multiscale_hourly/4` vs `cs_mapt_cs_runner/v1`，40 周决策点，零前向收益读取）

1. **跨定义 Spearman 秩相关性证明 6/8 因子语义漂移已造成实质信号分裂**：
   - `F1_orig (24/72/120h)` vs `F1_param (60d)`：**Spearman = `+0.199`**（几乎为两个完全不同的截面排序信号！）。
   - `F6_orig (4h/24h Taker 失衡×RVOL)` vs `F6_param (14d 收益×log1p RVOL)`：**Spearman = `+0.175`**（几乎无关）；反而 `F6_param` 与 `F1_param (20d)` 相关达 **`+0.687`**、与 `MS_5_20_60d` 相关达 **`+0.712`**，证实 `F6_param` 实质为混入 RVOL 的 14d 短期价格动量。
2. **168h 滞后一阶秩自相关（信号持续性）与 40 周隐含换手**：
   - `F1_orig (1–5d)`：`ρ_168h = -0.0308`（周度几乎 100% 翻新，168h 调仓将承受极高换手）。
   - `F1_param (60d)`：`ρ_168h = +0.7980`（高持续性）→ 剔除 `F6_param`（`ρ_168h = +0.4000`）后的 **`H1-CS-F1-ONLY`** 将 40 周隐含单边换手从 `20.43×` 降至 **`16.97×`（降幅 `-16.9%`）**。
   - 收紧滞回带至 `0.20 / 0.35` 的 **`H2-CS-BAND`** 将平均持仓数从 `15.57` 浓缩至 **`10.18`**（聚焦头尾部 50% 强信号标的），40 周隐含换手仅小幅升至 `22.47×`（`+10.0%`）。
   - `H3` 窗口缩短（`20d` / `30d` / `FIXED_MULTI_SCALE 5/20/60d`）使隐含换手升至 `24.16×–26.41×`。
3. **CS 因子归因语义澄清**：[cs_mapt_cs_runner.py](../../src/sigforge/layer7_evolution/research/cs_mapt_cs_runner.py) 新版 `by_factor_pnl_usdt` 严格属于**按因子得分绝对占比进行的组合价格毛损益会计分摊**（$\sum_f = \text{gross\_price\_pnl}$），**绝不等于独立因子 Alpha 贡献**；独立因子增量必须通过 `H1` 等单因子消融实验检验。

---

## 2. INTRA 研究引擎最小正确性修复（`cs_mapt_intra_runner/v2_mtm_gap_fix`）

保留原 `MI-20261225-01` 记录及原 6% 回撤硬阈值（**未引入** 68bps 止损门槛、**未引入**可恢复风控状态机、**未开发** `dual_alpha_event_engine/v2`），仅修复 5 项经确认的计算正确性缺陷：

1. **统一 MTM 净值与 MTM 峰值口径**：新增严格因果 `_mark_to_market_equity(realized_equity, positions, ..., ref_ts)`，在 `t_bar` 闭合时计算 `mtm_before` 并统一维护 `peak_mtm_equity` 与 `day_start_mtm`（日切时按 MTM 初始化）；杜绝原版用 `realized_equity` 对比 `MTM peak` 误平盈利持仓。
2. **回撤触发、强平与重开状态一致性**：引入锁定态 `dd_halted`；一旦 `dd_now >= risk.intraday_drawdown_pct`（6%），立即锁定 `dd_halted = True`、一次性按次柱开盘平掉全部持仓并永久禁止后续重开（彻底消除 11-03 / 11-07 强平后反复重开再强平的振荡缺陷）。
3. **日内亏损与账户回撤规则核验**：`day_dd = (day_start_mtm - mtm_before) / day_start_mtm >= daily_loss_limit_pct`（3%）时当日停止新开仓、次日 `00:00 UTC` 自动随 `day_start_mtm` 复位，持仓继续受止损/止盈管理；仓位规模基准同步使用因果 `mtm_before`。
4. **修复 `STOP_LOSS` 跳空开盘撮合偏乐观问题**：多头触发止损时成交价为 `min(open_ni, stop)`，空头为 `max(open_ni, stop)`，并在每笔交易显式记录 `stop_gapped`、`initial_stop` 与 `initial_risk_usdt`。
5. **边界定向单测验证（`CURRENTLY_VERIFIED`）**：[test_cloud_data_infra.py](../../tests/unit/test_cloud_data_infra.py) 新增 `test_intra_v2_mtm_drawdown_gap_stop_halt_and_cash_conservation` 与 `test_amendment_grant_preserves_remaining_budget_and_anti_replay`，实测验证多空浮盈浮亏、跳空开盘保守止损、锁定熔断零重开、逐笔资金守恒（`init_eq + Σnet_pnl == final_equity`）与初始风险/R 倍数一致性；19/19 定向单测全过，`ruff check` 0 错，`sigforge.governance check` 退出码 **0**。

---

## 3. 优化后的 27 次 L2 研究预算计划与 DSR 统计纪律

### 3.1 27 次研究额度分配（严格总计 27 次，累计上限 30 不重置）

| 板块 | 实验内容 | 试次 | 需新代码/授权 | 提前停止条件 |
|---|---|---:|---|---|
| **1. CS 核心消融与周期研究** | `H1-CS-F1-ONLY` (1) + `H2-CS-BAND` (`0.20/0.35`, 1) + `H3-CS-HORIZON` (`f1_window_days ∈ {20d, 30d}` + `FIXED_MULTI_SCALE 5/20/60d`, 3) | **5** | 首批 `H1`/`H2` 随本次变更合同直接可跑 | 5 组无一锚定净 Sharpe $> 0.40$ 或 $\text{DSR} < 0.50$ → 停止 CS 调参 |
| **2. CS 换手与成本研究（条件触发）** | 仅当板块 1 出现正候选时执行：`rebalance_hours=336` + `turnover_penalty` (3) + `LOW/HIGH` 成本敏感性 (2) | **5** | 同变更合同 | 板块 1 全败则跳过省 5 次；高成本转负则判定经济不可行 |
| **3. INTRA 正确性修复基线复验** | `INTRA_V2_BASELINE_REVERIFY`：原参数 `intra_structure_2r`，仅验证 `v2_mtm_gap_fix` 修复效果 | **1** | **本次变更合同（首批执行）** | 与旧 `MI-20261225-01` 对照诊断是否仍因高频摩擦触发 6% 熔断 |
| **4. INTRA 基线臂对照** | `intra_tsmom_baseline` (4h 趋势, 1) + `intra_csmom_baseline` (1h 截面, 1) | **2** | 同变更合同 | 均触发熔断或净 Sharpe $\le 0$ → 暂停原版 INTRA |
| **5. INTRA `v2` 独立机制消融** | 待首批结果确认后再独立立项：`intra_risk_fsm/v2` + 4×成本最小止损距 + `stop_atr_floor` + `STRUCTURE` 退出对照 | **4** | 须另行开发独立版本并重签 | 4 组全窗净 PF $\le 1.0$ → 正式终止 15m 结构分支 |
| **6. 严格事件融合与 EVT 增量** | 待 CS & INTRA 各自跑出独立正候选后再立项：`dual_alpha_event_engine/v2` 基础融合 (2) + `enable_evt_sizing` 消融 (3) | **5** | 须另行开发独立事件融合并重签 | 任一独立袖套失败即跳过省 5 次；EVT 限仓损毁 Calmar 则停止 |
| **7. 独立验证与机动保留** | 异常复核、成本/参数稳健性交叉检查（**严禁将 334d 与 370d 重叠窗口称为独立样本外验证**；真正 OOS 仅在独立确认性流程中处理，绝不提前触碰 `>= 2026-12-01` Holdout） | **5** | 逐批所有者审批 | 累计试次达 15 次仍无 $\text{DSR} \ge 0.95$ 候选即冻结剩余额度 |
| **合计** | — | **27** | 累计 `3 + 27 = 30` | — |

### 3.2 `H3` 原始多尺度因子可执行性判断
- 当前 `cs_mapt_cs_runner/v1` 支持的 `FIXED_MULTI_SCALE` 为 **5d/20d/60d** 均秩（与原版 `F1_orig 1/3/5d` 秩相关 `+0.530`），且参数 `f1_window_days` 下限为 `20d`，因此 **`H3` 可直接在不改算法定义下测试 `20d` / `30d` / `5-20-60d`**。
- 若未来希望在 L2 中测试原始 `multiscale_hourly/4` 的 `24/72/120h` 因子，当前参数化 Runner 无法表达，必须以**独立版本化模型臂**实现（绝不覆盖历史锁定的 `multiscale.py` 或旧版 `cs_mapt_cs_runner/v1`）；鉴于归档 `L1-20261221-01` 显示其 `BY-FDR p = 0.527` 且周自相关 `-0.031`，当前不建议优先立项开发。

### 3.3 Deflated Sharpe Ratio (DSR) 公式、有效样本量与硬阈值
沿用 Bailey & López de Prado (2014) 规范（与仓库 `validation_diagnostics.py` 一致）：
$$\widehat{\text{SR}}_0(N_{\text{cum}}) = \sqrt{\text{Var}(\{\widehat{\text{SR}}_k\})} \left[ (1-\gamma)\,\Phi^{-1}\!\left(1-\frac{1}{N_{\text{cum}}}\right) + \gamma\,\Phi^{-1}\!\left(1-\frac{1}{e\,N_{\text{cum}}}\right) \right],\quad \gamma \approx 0.5772$$
$$\text{DSR} = \Phi\!\left(\frac{(\widehat{\text{SR}} - \widehat{\text{SR}}_0)\sqrt{T_{\text{eff}} - 1}}{\sqrt{1 - \hat{\gamma}_3\,\widehat{\text{SR}} + \frac{\hat{\gamma}_4 - 1}{4}\,\widehat{\text{SR}}^2}}\right)$$
- **累计试次数 $N_{\text{cum}}$**：取不可重置 `exploration_ledger.jsonl` 累计总试次（当前 `3`，首批 3 项完成后为 `6`，全计划上限 `30`），失败或熔断试次全部计入。
- **有效样本量 $T_{\text{eff}}$**：CS 周频按 40 个无重叠周度独立观测计（$T_{\text{eff}} \approx 40$，年化因子 $\sqrt{52.14}$）；INTRA 小时 MTM 曲线须按一阶自相关调整 $T_{\text{eff}} = T \cdot \frac{1-\rho_1}{1+\rho_1}$ 且剔除永久停仓零收益期；334d 窗口仅约 `0.75–0.91` 年，统计功效有限，**370d 窗口与 334d 重叠 90.3%，严禁宣称为独立样本外验证**。
- **硬统计门槛**：候选保留须满足 **锚定净 Sharpe $> \max(0.50, \widehat{\text{SR}}_0)$** 且 **$\text{DSR} \ge 0.95$** 且高成本压力下净收益 $> 0$；若 $\text{DSR} < 0.50$ 或成本后净收益 $\le 0$，立即停止该方向参数微调。

---

## 4. 首批 3 项待批准真实 L2 实验完整规格（合计 3 / 27 剩余试次）

共同前置与数据指纹（三项完全一致，严格 `< 2026-12-01` Holdout 隔离）：
- **数据根目录**：`/data/sigforge/research/cs_mapt_recovery`（`minutes_v1/minutes.json` SHA256 `675bbc99d02ec38e27f0d3b1f18af74f93767f84c6fb66bac5ef7777a35c657c`；`funding_v1/funding.json` SHA256 `4c725e309779a4b62023f0aad69512e02160a7484109e729f171e5bece1e3b15`；`minute_cvd_manifest.json` `2717884473842e2642bfefaf6bfbf5fb0faa9501b02174df03078cb9b9efa502`）
- **资产池与成本合同**：`fixed_20`（披露幸存者偏差）、初始研究资金 `\$100,000`、`cost.scenario = BASE`（`5.0 bps taker + 3.5 bps slippage`）、`cost.funding_mode = L2_CONTRACT_PROXY`（逐事件结算标记价，代理 `0.0001/8h` 仅覆盖至多 3 处 `2026-06-24 04:00Z` 4h 缺口）
- **载入窗口**：`[2025-10-27, 2026-09-26)` UTC（334 天）
- **新版代码 LF SHA256 指纹（绑定于变更合同 `CS-MAPT-WB-L2-20261225-CLOUD-01-AMEND-01`）**：
  - `src/sigforge/application/cs_mapt_workbench_auth.py`: `5238aad80ac765e9faaec14316a11b87a348b2886ce154c9b71b2bc5e31f036c`
  - `src/sigforge/layer7_evolution/research/cs_mapt_workbench_schema.py`: `01ae8dfd4b73ca010e2a884c40e769c34f769550662939611e3786117c20a6fb`
  - `src/sigforge/layer7_evolution/research/cs_mapt_cs_runner.py`: `4e5e4fbb3cf41237a703d8ab90953cf41b1207b5dfb050678e78b56ca4db6305`
  - `src/sigforge/layer7_evolution/research/cs_mapt_intra_runner.py`: `ed0e2112a3e31bed2ea589741fb95d9cf22e222a832b77c515463eb1a73fe95d`
  - `src/sigforge/layer7_evolution/research/cs_mapt_evt_runner.py`: `a75cecdbae0c8e3469a4cb44b07c8ed13936ba340e97996e8c0b7ace57830319`

| 序号 | 实验名称 | 策略与 Runner 版本 | 相对基线的唯一变更 | 有效评价区间 (UTC) | 规范 `spec_sha256`（完整 64 位） | 试次 |
|---:|---|---|---|---|---|---:|
| **1** | `INTRA_V2_BASELINE_REVERIFY` | `CS-MAPT-INTRA` (`v2_mtm_gap_fix`) | **参数 100% 不变**（`STRUCTURE + APPROX_VP + FIXED_2R`，6% DD 阈值不变）；仅启用 `v2_mtm_gap_fix` 正确性修复 | `2025-10-28 06:00 → 2026-09-25 23:45`（30h 预热，约 332.74d）+ 公共窗 `[2025-12-26, 2026-09-26)` | `ed1cf7eb90c030f0afa09f03c467fa47316de095d76f5dab137fc3c9bae48dda` | **1** |
| **2** | `H1-CS-F1-ONLY` | `CS-MAPT-CS` (`v1.1_metrics2`) | 仅变更 `cs.factors.enabled = ["F1"]`、`cs.factors.weights = {"F1": 1.0, 其余 0.0}`（剔除 F6，保留 168h / `0.30/0.50` / LS / `inv_vol`） | `2025-12-26 00:00 → 2026-09-25 23:00`（60d 预热，40 周 / 273.96d） | `6b87154f5c998b0b989ea768eca0585f886dd28c73531aba0eef160adb254c73` | **1** |
| **3** | `H2-CS-BAND` | `CS-MAPT-CS` (`v1.1_metrics2`) | 仅变更 `cs.selection.entry_quantile = 0.20`、`cs.selection.retain_quantile = 0.35`（4 进 / 7 留，保留 `F1 65%/F6 35%` / 168h / LS / `inv_vol`） | `2025-12-26 00:00 → 2026-09-25 23:00`（60d 预热，40 周 / 273.96d） | `5876e696fbd01979b71fdab66e9130ea2d8fb1142bfcf731b951467451ec8836` | **1** |

- **试次计费核验**：每项 1 试次，本批合计 **3 / 27**（完成后累计 **6 / 30**，剩余 **24**）；变更合同下抗重放键按 `(spec_sha[:16], grant_sha[:8])` 隔离，既保留原 `claims/ed1cf7eb90c030f0` 历史不可变证据，又允许 `INTRA_V2_BASELINE_REVERIFY` 在新变更合同下合法执行恰好 1 次。
