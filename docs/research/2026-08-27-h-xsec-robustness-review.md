# H-XSEC-4H-k24-h24 Robustness Review

- 日期：2026-08-27（Asia/Shanghai）
- 性质：Phase 3。预定义检查 A–H（不依据结果选择）；研究级 PASS/WEAK/FAIL，
  不构成 production Gate，不替代 certification Gate。
- 结论：**OVERALL ROBUSTNESS = FAIL**（long/short 与 economic interpretation 双
  FAIL；5 项 WEAK；1 项 PASS）。

## 预定义检查与判定规则（先于结果冻结）

- A long/short：两腿 net>0 且 CI low>0 → PASS；任一腿 net≤0 → FAIL；其余 WEAK。
- B BTC/market exposure：|corr(portfolio, BTC)| ≥ 0.7 → WEAK；否则 PASS（诊断项）。
- C symbol concentration：剔除最大贡献 symbol 后 net>0 且 CI low>0 → PASS；
  net>0 但 CI low≤0 → WEAK；net≤0 → FAIL。
- D time/regime concentration：top-25% 再平衡对正 net 的贡献 ≤60% → PASS；
  ≤80% → WEAK；>80% → FAIL。
- E cost sensitivity：1.5× cost 下 CI low ≥22 → PASS；net>0 → WEAK；否则 FAIL。
- F degraded OOS：net>0 且 CI low>0 → PASS；net>0 → WEAK；否则 FAIL。
- G uncertainty：SNR ≥0.2 且 CI width ≤4×|mean| → PASS；SNR ≥0.1 且 width ≤6×|mean|
  → WEAK；否则 FAIL（SNR = per-trade Sharpe-like = mean/std，非 annualized）。
- H economic interpretation：short 腿 net≤0 → FAIL（原始 long/short 假设不成立）；
  否则 PASS。
- Overall：任一 FAIL → FAIL；无 FAIL 但有 WEAK → WEAK；全 PASS → PASS。

## A. Long / Short decomposition

| 腿 | legs | gross (bps) | net (bps) | CI low | CI high | SNR | win |
| --- | --- | --- | --- | --- | --- | --- | --- |
| long | 66 | 691.2 | 638.7 | 268.6 | 864.4 | 0.42 | 65.2% |
| short | 66 | −206.4 | −191.2 | −342.2 | −33.6 | −0.22 | 36.4% |

**short 腿显著为负**（CI upper = −33.6 < 0）。这不是「长期多空横截面 alpha」，
而是 **long-only momentum（k=24）**：做多相对强者有效，做空相对弱者亏钱。

## B. Market / BTC exposure

- corr(portfolio, BTC) = −0.166；beta(portfolio on BTC) = −0.182；
  corr(portfolio, 19-symbol 等权基准) = 0.214；long-only 篮子 corr(BTC) = 0.170。
- BTC 未被选入 long 篮（long legs 中 BTC=0），short legs 中 BTC=1。
- **市场 beta 低**：edge 主要不是 crypto market beta；是相对分散的 idiosyncratic
  long 动量。verdict = PASS（诊断）。

## C. Symbol concentration

- 最大贡献：NEAR/USDT（13 legs，总贡献 10,039 bps，均 772 bps/腿）；其后
  AVAX、DOGE、SOL、OP。
- 剔除 NEAR 后：net 163.8 bps，CI low = −22.2 → **WEAK**（edge 部分依赖单一 symbol）。

## D. Time / regime concentration

- OOS 再平衡 22 次；top-25%（6 次）对正 net 的贡献 = 73.5% → **WEAK**。
- OOS 月份分布（公共网格剔除 2024-01，因 UNI 整月缺失）：2023-12 = 315.8 bps/月、
  2024-02 = 49.3、2024-03 = 293.0。edge 集中于 2023-12 与 2024-03。
- 未事后选择 regime；regime 标签仅作诊断（ranging/trending/high_vol 均值见
  discovery_results.json）。

## E. Cost sensitivity

| 场景 | cost | net (bps) | CI low | CI high |
| --- | --- | --- | --- | --- |
| base 1× | 18.1 | 223.8 | 23.4 | 374.0 |
| stressed 1.5× | 27.15 | 214.7 | **14.4** | 365.0 |
| stressed 2× | 36.2 | 205.7 | **5.3** | 355.9 |

1.5× stress 下 CI low 跌破 22 → **WEAK**（净 edge 仍正，但对成本高度敏感）。

## F. Data degradation（degraded OOS = 后半段）

- degraded OOS：n=66，net 138.3 bps，CI [−91.4, 360.7] → **WEAK**。
- 明确：degraded 结果是 robustness 证据，**不是** primary certification 结果。

## G. Statistical uncertainty

- n=132；mean 223.8；median 39.9（右偏严重）；std 1304.9；SNR 0.17；
  CI [23.4, 374.0]（宽度 350.6 ≈ 1.57× mean）；win 50.8%；p5 −1440 / p95 +2504。
- **WEAK**：SNR < 0.2、CI 极宽、中位数远低于均值 → 点估计由少数大赢家驱动。

## H. Economic interpretation

**FAIL。** 预注册假设是「做多相对强者、做空相对弱者」的横截面相对强弱持续性。
实测 short 腿显著为负 → 该假设在当前窗口/成本/协议下**不成立**。观测到的正 edge
实际上是「k=24 long-only momentum」，与预注册 long/short 假设不一致；按任务规则，
**不得**将 hypothesis 改名为 long-only momentum 来维持候选。

## 结论

**OVERALL ROBUSTNESS = FAIL**（A、H FAIL；B PASS；C/D/E/F/G WEAK）。

按 decision tree（CASE C）：Replication PASS 但 robustness 明显脆弱 →
**NOT CERTIFIED → STOP**。robustness 是研究级判断，未创建新 production Gate，
未降低既有 certification Gate。

机器可读证据：`docs/audits/2026-08-27-h-xsec-official-evidence/robustness_result.json`
