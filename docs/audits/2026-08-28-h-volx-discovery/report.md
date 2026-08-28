# H-VOLX-CHD-2026-08-R1 — Discovery Result (HONESTLY REJECTED / CLOSED)

* Family: `H-VOLX-CHD-2026-08-R1`（横截面 realized-vol 反转：低波动 bottom-3
  long / 高波动 top-3 short；k=12 4h trailing vol；lexical tie-break）
* Dataset: `data/cryptohftdata_long_window_s3`，fingerprint
  `ee6a38645c08fa29aa8cab6f27f940efe72ea35a1eb9af9df52ba68668a5682a`
* Spec sha: `19c31ca2...`；execution ts: `2026-08-28T15:16:21Z`；
  git HEAD: `7f1f1e3`；venue_cost_verified=false；history 不足跳过=12（t<12）
* 执行语义：`wave2a._window_bounds(746,h,0.6)`、18.1bps + 真实 funding、
  `time_block_bootstrap_mean_ci(24,0,2000)`；信号测试 2/2 PASS。

## 3-cell 结果（全部报告，无隐藏失败）

| cell | role | OOS n | gross bps | net bps | CI low bps | Gate |
|---|---:|---:|---:|---:|---:|---|
| h6 | reporting_only | 282 | +8.58 | -9.52 | -28.91 | FAIL |
| h12 | **primary** | 132 | +37.37 | +19.04 | -20.29 | FAIL |
| h24 | reporting_only | 60 | +50.20 | +30.70 | -57.23 | FAIL |

* primary h12：net>0、n=132>=50，但 **CI-low=-20.29 < 22 → Gate FAIL**。
* h24 名义 net 为正但 CI-low=-57.23，且按 `PRIMARY_ONLY_PROMOTION` 为
  reporting-only，**不得提升**；eligible_cells=[]。
* Multiplicity：tests_conducted=3，design-based primary commitment 生效。

## 决策

* `H-VOLX-CHD-2026-08-R1 = HONESTLY REJECTED / CLOSED`（CASE A）。
* 不进入 Robustness / Replication / Certification；不扩参数空间；不重跑；
  不自动创建第二个 family；不修改任何 Gate/Frozen Zone/prereg。

## Independent Verification

* `verifier.py` 独立重算 OOS 指标 / Gate / PRIMARY_ONLY eligibility / outcome：
  **PASS（problems=[]）**，与 runner 逐字段一致。

## P5 Isolation

* P5 未触碰：day-0 `2026-08-28T14:43:25Z`、`P5_IN_PROGRESS` 保持；执行时 UTC
  仍 08-28，未到 08-29 日检窗口，未生成提前日检。
