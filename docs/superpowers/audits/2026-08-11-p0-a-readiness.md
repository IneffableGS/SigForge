# P0-A Measured Edge — Hypothesis / Data / Evidence Readiness Audit

> **Type:** Read-only readiness audit（未修改代码/配置/凭据；未下单；未碰 Frozen Zone；未 commit/push）
> **Date:** 2026-08-11
> **HEAD:** `cd98e47`（Wave K 收口后）
> **Method:** CodeGraph + 源码 + 只读 SQLite 盘点 + 既有 CLI 干跑（`alpha validate --dry-run`，仅临时副本，零生产写入）
> **Scope:** 仅 P0-A hypothesis/data/evidence readiness；不进入 P0-B/C/D/E

---

## 0. 结论速览

**F：不能进入 P0-A implementation。STOP。**

理由（全部实测）：

1. 两个候选都拿不出正向 measured edge：`ob_alpha_v1` 无数据、无 H1 注册；`universe_momentum` 的已注册代表假设 **H06（ret_4h 动量）在 phase13 面板上实测被证伪**（ic_mean −0.0234，killed/falsified）。
2. phase13 面板其余因子（ret_24h / vol_24h）当前窗口实测 IC 同样为负（−0.0047 / −0.0146），均不满足可证伪区间 + 阈值门槛。
3. Claim 级 OOS 未就绪：H06 批准后仅有 33 个 4h 时间戳（需 3×210=630），`phase13_accumulation_status.json` = NOT_READY。
4. 生产 provider 当前无“实测 edge 注入”通路（`expected_edge_bps` 恒 None）——即使有 edge，也还缺注入 seam（这是 P0-A 的既定实施缺口，但现在没有可注入的 edge）。
5. 继续推进 = 只能伪造 edge 或放宽 gate，均被明确禁止。

---

## A. ob_alpha_v1 vs universe_momentum 对比

| 维度 | ob_alpha_v1 | universe_momentum |
| --- | --- | --- |
| 性质 | production provider 默认 hypothesis（orderbook 静态因子：ob_imbalance / ob_microprice_dev / ob_spread_bps / ob_depth_slope / ob_tob_concentration） | factor *profile*（return_7d / volatility_20d / volume_ratio / funding_zscore / volume_ping_1h / net_vol_1h_pct）；**并非注册假设**；其代表注册假设 = **H06**（Phase13 Real Momentum，source=ret_4h，symbol=BTC/USDT，effective_regime=all，falsifiable IC range [−0.02, 0.02]） |
| H1 registry / lifecycle | **无注册**（`data/alpha_lifecycle.db` 只有 H01–H06；无 ob_alpha_v1） | **H06 已注册**，状态 backlog（2026-08-05 draft_approved；`restore_from_ledger` 可恢复） |
| Factor panel 数据覆盖 | **无**：主 data 与 small_live 的 `orderbook_timeseries.db` / `trades_timeseries.db` 均为 0 行；phase13/phase10 panel 均无 ob_* 因子 | **有**：`data/factor_panel_phase13.db` = ret_4h/ret_24h/vol_24h × 19 symbols × 732 ts（4h，2026-04-11→2026-08-10）；`factor_panel_phase10.db` 覆盖 2026-06-15→08-04 |
| 数据 venue | provider 默认 exchange=`binance_futures`，但无 futures 面板 | phase13 panel 为 **spot**（`binance_spot_v1`，market_type=spot）；生产 futures 数据缺失 |
| IC / IC-IR / decay / stability | 无 | phase10 有 66 行 IC（窗口 210）：ret_4h ic_mean −0.0223 / ic_ir −0.066；ret_24h +0.0165 / 0.050；vol_24h −0.0094 / −0.029；**phase13 实测（见 D）全部为负** |
| Walk-forward OOS | 无数据可跑 | 机制存在（claim_evidence / oos_split / cycle_boundary / claim_verdict：35 天窗口 × ≥200 样本 × ≥3 个独立 cycle），但 phase13 readiness = **NOT_READY**（post-approval 33/630 ts，C1 还差 177） |
| S27 closure | 机制存在但依赖 ob 面板 + IC envelope（`alpha-produce` 走 `realtime_orderbook_evidence`）→ 当前 NO_DATA | `FactorHypothesisSignalClosureRegistry` 机制存在；但无 `alpha_validation`(measured) 证据行 → closure 无法闭合 |
| measured edge | **无** | **无**（实测为负） |
| production_provider 消费 | `produce_from_panel_store` → `expected_edge_bps=None`（无注入通路） | 同上（且 exchange 不匹配：panel=binance vs provider=binance_futures） |
| 结论 | 数据 + 注册双重缺口 → 不可作为 P0-A | 有数据有注册，但**当前实测被证伪** → 不可作为 P0-A 正向 alpha |

---

## B. 推荐的 P0-A hypothesis 及证据

**推荐：暂不指定正向 hypothesis；STOP implementation。**

- 当前唯一具备“注册 + 数据 + 可运行验证链”的候选是 **H06（ret_4h 动量）**，但实测 IC 为负 → 被证伪。这是**有效的负面证据**，不是可交易 edge。
- 下一步正确方向（需你决策，非实施）：
  1. 继续 phase13 累积到 claim 级 OOS（C1 还差 177 ts ≈ 30 天），在每个 cycle 边界用 `alpha cycle` + `alpha validate` 做 IS/OOS 分离验证；
  2. 重新选题：基于现有数据可测试的反向/反转假设（如 ret_4h 短期反转 short-momentum）或稳定因子，**先注册新 H1（含 selection-before-cutoff 冻结）再测量**，禁止事后挑因子；
  3. ob_alpha_v1 仅在采集 orderbook timeseries（目前 0 行）并产出 ob_* factor panel、注册 H1 之后才可进入候选池。
- 不推荐：把 phase10 的 ret_24h +0.0165 当作 edge（窗口不稳定，phase13 实测 −0.0047；且 IC 在可证伪噪声带内）。

---

## C. 数据缺口 / 验证链缺口

### 数据缺口

1. **ob_alpha_v1**：orderbook/trades timeseries 全空；无 ob_* factor panel；无 H1 注册。
2. **venue 一致性**：phase13 panel = spot（`binance_spot_v1`）；production provider 期望 `binance_futures`。首笔 MAINNET 的 measured edge 必须来自 venue 一致（futures）的 universe。
3. **因子覆盖面**：panel 仅 ret_4h/ret_24h/vol_24h；`universe_momentum` profile 的 return_7d/volatility_20d/volume_ratio/funding_zscore/volume_ping_1h/net_vol_1h_pct 均不在 panel 中（funding/volume_ping 数据未接入）。
4. **OOS 样本**：H06 批准后仅 33 个 4h ts（需 630）；独立窗口 0/3。
5. **治理库**：`data/model_governance/` 为空（无 hypotheses.db / alpha_generation.db / factor_closure.db）→ `alpha-produce` 的 closure 路径暂不可物化。

### 验证链缺口

6. **无 measured 证据行**：所有 evaluation DB（root/small_live/soak）均无 `kind=alpha_validation` 记录 → claim_evidence 返回 `injected_evidence_only`。
7. **edge 注入 seam 缺失**：`produce_alpha_signal` 恒设 `expected_edge_bps=None`；`production_provider`/`alpha-produce` 无“从 measured evidence → signal.edge”的通路（P0-A 既定实施项，但需先有 edge）。
8. **claim 前置未满足**：`claim_evidence` 要求 universe contract + panel ≥10 symbols/≥210 ts/4h + evidence trace 可解析；`load_claim_evidence` 目前会卡在无 measured 行。
9. **PIT**：panel 有 19 条首条 forward 边界 `forward_missing_prev`（边界伪影，已记录）；无 regime label 数据（H06 为 effective_regime=all，不阻塞，但 regime 类 claim 需要 label_version）。

---

## D. 现有验证链实际可执行到哪一步（实测）

### 已实测可执行（dry-run，零生产写入）

```text
sig-forge alpha validate --hypothesis H06 --factor-db data/factor_panel_phase13.db --dry-run --json
→ measured=210, gate_status=killed, judgment=falsified,
  ic_mean=-0.02341, sample_n=210, reason=IC_BELOW_RANGE

--source factor:ret_24h → ic_mean=-0.00466 (killed)
--source factor:vol_24h  → ic_mean=-0.01459 (killed)
```

即：**H1 恢复（restore_from_ledger）→ SourceSpec(factor) → factor_ic_series_with_returns（每 ts 横截面 IC + 对齐 forward returns）→ build_scorecard → evaluate_hypothesis_gate（judgment_min_samples=200；IC 在 [−0.02,0.02] 内或方向错误 → falsified）→ ValidationEvidence → lifecycle（临时副本）** 整条链真实可跑。

### 机制存在但当前无输入/未到时机

- `load_claim_evidence` / `oos_split`（35d 窗口 × ≥200 × ≥3 cycles）/ `cycle_boundary`（ADVANCED 事件或 terminal fallback）：机制完整，但无 measured 证据行 + 无 cycle ADVANCED 事件（H06 生产状态仍是 backlog）。
- `alpha-produce`（S26 generation + S27 closure）：依赖 ob 面板/IC envelope → 当前 NO_DATA。
- `factor ic` / `factor report`：phase10 已产出 66 行 IC（研究级）；可对 phase13 panel 重算（写 factor_ic 表，属于研究数据，不在本次只读范围内执行）。

### 结论

验证链在“测量 → 判定”段可执行且已产出证伪 verdict；在“claim/closure/measured edge”段**不可执行到终点**——缺正向 edge 与 OOS 证据。

---

## E. 最小 TDD implementation scope（条件性）

**现在不进入 implementation。** 若未来某 hypothesis 通过实测且 OOS 就绪，最小实施范围应为：

1. **edge 注入 seam**：`production_provider`/`signal_production` 支持从 measured `alpha_validation`（S27 closure）读取 `expected_edge_bps` 并写入 `ProductionAlphaSignal`（带 evidence fingerprint / edge_source provenance）；RED 测试：edge 只接受 measured 来源，confidence/probability/IC/factor score 输入必须被拒。
2. **alpha-produce 消费**：closure 通过后 `alpha-produce` 产出带 edge 的 signal（当前恒 None）。
3. **回归**：现有 `test_alpha_authority*` / `test_production_provider` / `test_alpha_runtime_resolver*` 全绿；Frozen Zone diff 为零。

以上均**依赖先存在一个通过验证的 hypothesis**，因此当前不具备实施条件。

---

## F. STOP 原因（明确）

1. **无正向 measured edge**：H06（ret_4h）与 panel 全部因子当前窗口实测 IC 为负，gate 判 falsified。
2. **ob_alpha_v1 无数据无注册**：无法作为候选。
3. **OOS 证据链未就绪**：post-approval 33/630 ts，独立窗口 0/3，claim 级 OOS 最早约 2026-09（C1）~2026-11（C3）才可能就绪。
4. **继续实施 = 必须伪造 edge / 放宽 gate / 用 IS 数据冒充 OOS**，全部违反 P0-A 纪律。
5. **需要你决策**：phase13 继续累积期间，是否批准注册新的可证伪 hypothesis（如反转/反向动量）以并行收集 OOS？ob 数据采集是否启动？

---

## G. 建议的下一步（非实施，等你指令）

1. 保持 phase13 累积运行（只读监控 readiness JSON）。
2. 你审阅后决定：继续等待 H06 类动量假设的 OOS，还是批准注册新 hypothesis / 启动 ob 数据采集。
3. 在任何新 hypothesis 注册前，先确认 selection-before-cutoff 冻结语义（claim_guards）。
4. 只有出现正向实测 edge + claim 级 OOS 后，才回到 P0-A implementation（E 节最小 scope）。

---

## 附录：本次只读证据操作清单

- 只读盘点 DB：`factor_panel.db`（9 values / 0 IC）、`factor_panel_phase10.db`（16796 values / 5681 fr / 66 IC）、`factor_panel_phase13.db`（41534 values / 13927 fr / 0 IC）、`orderbook_timeseries.db`（0）、`trades_timeseries.db`（0）、`small_live` 同（0）、`alpha_lifecycle.db`（H01–H06）、三个 `sigforge_evaluation.db`（无 alpha_validation）、`ohlcv_history_phase13.db`（13946 rows，spot 4h）。
- 读 `phase13_accumulation_status.json`（2026-08-11 00:15）：readiness=NOT_READY，post_approval_ts=33，C1/C2/C3 remaining=177/387/597，universe=binance_spot_v1（spot）。
- 源码核查：`validation_runner` / `measure` / `scorecard` / `governance` / `policy`（judgment_min_samples=200, ic_mean_min=0.02, ic_ir_min=0.3）/ `spec`（SourceSpec horizon=4h, window_days=210）/ `claim_evidence`（REAL-PROV 门槛）/ `oos_split` / `cycle_boundary` / `claim_guards` / `production_provider` / `signal_production` / `alpha-produce`（admin）。
- 干跑：`alpha validate --dry-run`（H06 + ret_4h/ret_24h/vol_24h），仅临时副本，生产库零写入。
