# H-FUNDREV-CHD-2026-08-R1 — Discovery Result (HONESTLY REJECTED / CLOSED)

* Family: `H-FUNDREV-CHD-2026-08-R1`（funding 压力横截面反转；bottom-3 funding
  long / top-3 funding short；lexical tie-break）
* Dataset: `data/cryptohftdata_long_window_s3`，fingerprint
  `ee6a38645c08fa29aa8cab6f27f940efe72ea35a1eb9af9df52ba68668a5682a`
* Spec sha: `59145d96...`；execution ts: `2026-08-28T15:04:06Z`；
  git HEAD: `5467b8b`；venue_cost_verified=false
* 执行语义：`wave2a._window_bounds(746,h,0.6)`、18.1bps + 真实 funding
  （long-pay/short-receive）、`time_block_bootstrap_mean_ci(24,0,2000)`；
  funding 缺失跳过数 = 0。

## 3-cell 结果（全部报告，无隐藏失败）

| cell | role | OOS n | gross bps | cost bps | net bps | CI low bps | Gate |
|---|---:|---:|---:|---:|---:|---:|---|
| h6 | reporting_only | 282 | -21.68 | 15.26 | -36.94 | -50.00 | FAIL |
| h12 | **primary** | 132 | +4.77 | 12.28 | -7.52 | -38.16 | FAIL |
| h24 | reporting_only | 60 | +36.70 | 6.06 | +30.64 | -56.23 | FAIL |

* primary h12 未通过 Research Gate（CI-low < 22 且 net < 0）→ **CASE A**。
* h24 名义 net 为正，但 CI-low=-56.23 < 22，且按
  `PRIMARY_ONLY_PROMOTION` 属 reporting-only，**不得提升**；eligible_cells=[]。
* Multiplicity：tests_conducted=3，design-based primary commitment 生效，
  无 winner picking / post-hoc primary selection。

## 决策

* `H-FUNDREV-CHD-2026-08-R1 = HONESTLY_REJECTED / CLOSED`。
* 不进入 Robustness / Replication / Certification（未达 Gate）；不扩大参数空间；
  不重新 Discovery；不创建新 prereg；不修改任何 Gate/Frozen Zone/prereg。

## Independent Verification

* `verifier.py` 独立重算 OOS 指标（sample count / gross / net / CI low/high /
  per-symbol counts）、Gate、PRIMARY_ONLY eligibility 与 outcome：
  **PASS（problems=[]）**，与 runner 逐字段一致。

## P5 Isolation

* P5 未触碰：day-0 `2026-08-28T14:43:25Z`、`P5_IN_PROGRESS` 保持；当前 UTC 仍
  08-28，未到 08-29 日检窗口，未生成提前日检；Research 未写任何 P5 evidence。
