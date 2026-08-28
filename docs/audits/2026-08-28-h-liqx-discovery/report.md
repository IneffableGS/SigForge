# H-LIQX-CHD-2026-08-R1 — Discovery Result (HONESTLY REJECTED / CLOSED)

* Family: `H-LIQX-CHD-2026-08-R1`（横截面 volume/attention 反转：低量 bottom-3
  long / 高量 top-3 short；k=12 4h base_volume 均值；lexical tie-break）
* Dataset: `data/cryptohftdata_long_window_s3`，fingerprint
  `ee6a38645c08fa29aa8cab6f27f940efe72ea35a1eb9af9df52ba68668a5682a`
* Spec sha: `57f89fd9...`；execution ts: `2026-08-28T15:23:13Z`；
  git HEAD: `e7b3eaa`；venue_cost_verified=false；history 不足跳过=12（t<12）
* 执行语义：`wave2a._window_bounds(746,h,0.6)`、18.1bps + 真实 funding、
  `time_block_bootstrap_mean_ci(24,0,2000)`；信号单测 2/2 PASS。

## 3-cell 结果（全部报告，无隐藏失败）

| cell | role | OOS n | gross bps | net bps | CI low bps | Gate |
|---|---:|---:|---:|---:|---:|---|
| h6 | reporting_only | 282 | -5.68 | -23.71 | -46.17 | FAIL |
| h12 | **primary** | 132 | -6.74 | -24.94 | -64.51 | FAIL |
| h24 | reporting_only | 60 | -29.21 | -47.95 | -118.78 | FAIL |

* primary h12：net < 0 且 CI-low < 22 → **Gate FAIL**（CASE A）。
* 观察：volume 排名导致样本高度集中于少数高/低量 symbol（如 h12 OOS 仅约 7
  symbols 有腿）——属记录性事实，Gate 已 FAIL，不进入 robustness。
* Multiplicity：tests_conducted=3，PRIMARY_ONLY 生效，eligible_cells=[]；
  h6/h24 不得提升。

## 决策

* `H-LIQX-CHD-2026-08-R1 = HONESTLY REJECTED / CLOSED`。
* 不进入 Robustness / Replication / Certification；不扩参数空间；不重跑；
  不自动创建下一个 family；不修改任何 Gate/Frozen Zone/prereg。

## Independent Verification

* `verifier.py` 独立重算 OOS 指标 / Gate / PRIMARY_ONLY eligibility / outcome：
  **PASS（problems=[]）**，与 runner 逐字段一致。

## P5 Isolation

* P5 未触碰：day-0 `2026-08-28T14:43:25Z`、`P5_IN_PROGRESS` 保持；执行时 UTC
  仍 08-28，未到 08-29 日检窗口，未生成提前日检。
