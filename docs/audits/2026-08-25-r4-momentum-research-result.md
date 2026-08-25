# R4 Momentum Research Result — No Certified Candidate

- 日期：2026-08-25（Asia/Shanghai）
- 基线：`master` @ `57dfe58`（P0-B 后）
- 性质：只读研究（仅新增研究脚本，不修改任何 gate / Frozen Zone / authority）

## 结论先行

```text
CERTIFIED_CANDIDATE = NONE
R3_STATUS           = COMPLETED-NO-CANDIDATE（保持）
```

R4 把信号空间从 R3 的 RSI 均值回归（MR-1）扩展到趋势动量族（MOM-1 / RGMOM-1 /
VOLB-1），在 SOL/USDT 1h 长历史（约 6 年，51,892 bars）上严格 purged-OOS +
canonical 18.1bps 成本 + per-bar funding + time-block bootstrap CI 验证。**三个信号
在 6/12/24 三个 horizon 全部为负净边缘，无一通过「>=50 samples + positive net
edge + net CI lower >=22bps」。**

## R4 结果（SOL/USDT 1h，OOS）

| signal | h | n | net bps | ci_low bps | certified |
| --- | --- | --- | --- | --- | --- |
| MOM-1 | 6 | 2938 | -18.7 | -26.9 | false |
| MOM-1 | 12 | 1478 | -18.8 | -33.7 | false |
| MOM-1 | 24 | 731 | -25.8 | -55.8 | false |
| RGMOM-1 | 6 | 1696 | -22.2 | -33.4 | false |
| RGMOM-1 | 12 | 851 | -31.2 | -53.6 | false |
| RGMOM-1 | 24 | 425 | -57.7 | -96.2 | false |
| VOLB-1 | 6 | 298 | -35.9 | -58.2 | false |
| VOLB-1 | 12 | 168 | -28.1 | -72.7 | false |
| VOLB-1 | 24 | 60 | -76.2 | -181.1 | false |

## 与既有结果的交叉印证

- Wave 2A（RSI 均值回归）：`data/phase10c/results.json` 中 SOL 1h + 19-symbol
  面板全部 54 cell 无一 certified；最好的是 TREND h24 both（n=168, net=+36bps,
  ci_low=-31bps）。
- Wave 2C（funding carry）：`data/phase10c/wave2c_results.json` OOS 净边缘为负。
- R3（R2 官方窗口）：9 hypothesis × 3 horizon 全部 `certified=false`。

## 主要研究瓶颈（FACT / INFERENCE）

1. **信噪比不足**：crypto perp 单笔波动 std 约 200–400bps，而可观测的简单技术
   信号净边缘仅约 +12～+36bps（最好情况），因此 95% CI 下界始终 < 22bps。
2. **成本拖累**：canonical 18.1bps round-trip（taker 5/leg + spread 2/leg +
   slippage 2/leg）+ funding + venue 真实 spread，把本已很薄的边缘压到负值。
3. **样本与信噪的权衡**：regime/direction 细分会减少 OOS 样本（R3 10 个月窗口
   多数 cell < 50），但合并又会稀释信号。

## 诚实结论

简单的技术指标（RSI MR / momentum / breakout）与 funding carry 在现有数据上
**不具备**通过「22bps CI 下界 + >=50 样本 + 正净边缘」的真实边缘。进一步产生
certified candidate 需要**更高 Sharpe 的信号类**（如 L1 订单流/微观结构，依赖
已就绪但尚未构造信号的 R2 L1 book ticker 数据）或**更长/更广的样本**，属于真实
外部研究条件，而非代码/接线问题。

本轮未修改任何 gate、Frozen Zone、Safety/HITL/OMS/Reconciliation/Ledger/Evidence
authority，未伪造/回填证据，未降低 22bps 或 50 samples。
