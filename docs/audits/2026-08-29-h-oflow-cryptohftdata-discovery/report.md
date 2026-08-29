# H-OFLOW-CHD-2026-08-R1 — Discovery Complete — HONESTLY REJECTED / CLOSED

* 执行日期：2026-08-29（UTC）
* 状态：**DISCOVERY_COMPLETE → HONESTLY_REJECTED / CLOSED**
* 依据：冻结 prereg `docs/research/2026-08-29-h-oflow-cryptohftdata-preregistration.md`
  （spec sha `fce91c8ab4237ec10ca78e2624952b5e0d08a216b375339d5be4e377660e8bd3`）
  + 独立 lock；PRIMARY_ONLY_PROMOTION；无任何研究自由度。

## Precheck（runner 内 fail-closed 校验）

* dataset fingerprint：`46d08129624bd847d026acff841220a6c22da5d4bf11a311ec8493bd1f30ae97` ✅
* spec/lock SHA：一致 ✅；execution flags 全 false ✅
* 输入完整性：1159 aggTrades + 38 funding 文件全部存在 ✅

## 执行

* 数据：19 symbols × 366 4h bars（公共网格）；feature = trailing k=12 完成窗口
  (buy−sell)/(buy+sell)；signal = bottom-3 long / top-3 short，lexical tie-break；
  跳过历史不足 timestamps = 12。
* 统计：`_window_bounds(n=366,h,0.6)`、`_pool_metrics`、
  `time_block_bootstrap_mean_ci(24,0,2000)`、18.1 bps + 真实 fundingRate
  （long-pay/short-receive）；venue_cost_verified=false。

## 3-Cell 结果（OOS，全部如实报告）

| cell | role | oos_start | samples | gross bps | net bps | CI-low bps | Gate |
|---|---|---:|---:|---:|---:|---:|---|
| h6 | reporting_only | 231 | 132 | −9.94 | −27.78 | −62.88 | FAIL |
| h12 | **primary** | 243 | 60 | −9.52 | −27.26 | −66.98 | **FAIL** |
| h24 | reporting_only | 267 | 24 | −125.86 | −141.60 | −312.60 | FAIL |

* Gate 判定（冻结阈值 n≥50、net>0、CI-low≥22bps）：primary h12 未满足 →
  `CI_BELOW_THRESHOLD` + `NEGATIVE_NET_EDGE`。
* h6/h24 为 reporting-only，结果再差/再好均不得提升；h24 结构样本 24 < 50
  （`INSUFFICIENT_SAMPLE`），已如实记录。
* multiplicity：`eligible_cells = []`；`PRIMARY_ONLY_PROMOTION` 生效。

## 决策（frozen contract）

* primary h12 Gate **FAIL** → **`HONESTLY_REJECTED / CLOSED`**。
* 不进入 Robustness / Replication / Certification；
* 不调参、不扩参数、不挑 winner、不改变 primary、不事后提升 h6/h24；
* 不自动创建下一 Research Family；
* `CERTIFIED_CANDIDATE` 保持 NONE。

## Independent Verification

* 独立 verifier（不同代码路径：模块 concat + 自实现 signal builder）逐字段重算：
  * 3 cells OOS sample_count / gross / net / CI-low / CI-high / per-symbol counts ✅
  * research_gate_pass / primary_only_eligible / outcome / multiplicity ✅
  * dataset fingerprint / spec sha / lock 结构 ✅
* 结果：`verdict=PASS`，`problems=[]`，`recomputed_outcome=HONESTLY_REJECTED_CLOSED`。

## Git / Frozen / WIP

* HEAD：`42c453cb448bde94119fa6123fa89c6467fba3fa`（Discovery 证据将独立 commit）
* Frozen Zone 0 diff；staged 仅本 milestone 文件；USER WIP 原样（3 个既有 modified 未动）
* 不 push / 不 PR / 不交易 / 不触碰 P5

## 下一合法状态

`H-OFLOW-CHD-2026-08-R1 = HONESTLY_REJECTED / CLOSED`

无 candidate、无 certification、无 production handoff。继续 Research 需人工批准新的
preregistered Research / Discovery 单元；当前主线停留在证据已固化的 CLOSED 状态。
