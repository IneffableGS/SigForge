# H-XSEC-4H-k24-h24 Independent Replication

- 日期：2026-08-27（Asia/Shanghai）
- 性质：Phase 2。对唯一 mechanically eligible cell 的独立 replication。
- 结论：**REPLICATION PASS**（所有对比字段 delta = 0.0）。

## 1. 独立性设计

Replication 不是「再跑一次同一个脚本」：

- 独立实现（不 import round-1 脚本）：CSV 加载、公共网格构造、横截面排名
  （pandas `rank(method="first")`，列按 symbol 字典序 → 平局规则一致）、funding
  对齐、直接 gross-return 交叉校验（entry t+1 open / exit t+1+24 close）。
- 复用已冻结 canonical 组件：`evaluate_signal_array`、`_window_bounds`、
  `_pool_metrics`、`time_block_bootstrap_mean_ci(block=24, seed=0, n_boot=2000)`、
  `base_round_trip_cost_bps()`=18.1、`funding_bps_per_bar`。
- 参数只来自 pre-registration（k=24、h=24、top-3/bottom-3），不读取第一次结果
  选择任何参数；第一次结果仅用于最终对比。
- 独立 provenance：脚本路径 `scripts/h_xsec_4h_replication.py`、git HEAD、
  dataset fingerprint 校验。

## 2. 输入指纹

| 项 | 值 |
| --- | --- |
| dataset fingerprint | `1a2d41e47d4a3a3233aa0b282093cd5d89f3ebf3605219c1d29e3d811cfb1822`（复算一致） |
| L1 snapshot | `2228d3245a469e293b5859d715121e76930bff54c2be70925e58c1d062827d60` |
| probe manifest | `cda1e9110c9eba80b5e23e2f` |
| 公共网格 | 1458 bars（UNI 缺 2024-01、XRP 缺 2023-10，规则不变） |

## 3. 结果对比（first vs replicated，delta 全部 0.0）

| 字段 | first | replicated | delta |
| --- | --- | --- | --- |
| OOS sample_count | 132 | 132 | 0 |
| OOS long_count / short_count | 66 / 66 | 66 / 66 | 0 / 0 |
| OOS gross_edge_bps | 242.4296287537263 | 242.4296287537263 | 0.0 |
| OOS total_cost_bps | 18.67373636363635 | 18.67373636363635 | 0.0 |
| OOS net_edge_bps | 223.75589239008994 | 223.75589239008994 | 0.0 |
| OOS ci_low_bps | 23.40922111769252 | 23.40922111769252 | 0.0 |
| OOS ci_high_bps | 374.03885875528744 | 374.03885875528744 | 0.0 |
| per_trade_sharpe | 0.1714765464053776 | 0.1714765464053776 | 0.0 |
| win_rate | 0.5075757575757576 | 0.5075757575757576 | 0.0 |
| OOS long_net / short_net | 638.74 / −191.23 | 638.74 / −191.23 | 0.0 |
| IS sample_count | 210 | 210 | 0 |
| IS net_edge_bps | −3.3687393550637506 | −3.3687393550637506 | 0.0 |

- **独立直接 gross 交叉校验**：直接按 `(close[t+1+24]-open[t+1])/open[t+1]` 重算
  的 OOS gross 均值 = 242.4296287537263，与池化 gross edge 完全一致。
- tolerance：边/CI/总成本 ≤ 1e-6 bps，计数精确；无任何字段越界。

## 4. 重点验证项

- signal alignment / ranking / public-grid alignment / t-only causality：
  独立实现 + 回归测试覆盖（`tests/test_h_xsec_replication.py`）。
- t+1 entry / t+25 exit / non-overlapping sampling：canonical evaluator + 独立
  gross 交叉校验。
- funding alignment / cost application：独立对齐 + canonical 成本函数，
  total_cost 18.6737 与 first 一致。
- pooled legs / CI bootstrap：canonical，同 seed 同输入 → 完全一致。
- long/short 腿：66/66，数值一致。
- BTC exposure / symbol concentration / missing-data effects / OOS boundaries：
  交由 Phase 3（Robustness）专项检查。

## 5. Verdict

**REPRODUCIBILITY = PASS**

相同的 dataset fingerprint、假设、参数、时间语义、成本语义下，独立构造的
replication 与第一次结果逐字段一致（delta=0.0），且独立 gross 交叉校验吻合。
未修改任何代码以求数字一致；未发现无法解释的差异。

进入 Phase 3（Robustness）。注意：replication PASS 只证明「该结果是可复现的
历史切片事实」，**不**证明经济稳定性，也不等于 certification eligibility。

机器可读证据：`docs/audits/2026-08-27-h-xsec-official-evidence/replication_result.json`
