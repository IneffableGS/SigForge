# 决定：研究门槛的年化 Sharpe 下限由 1.5 改为 1.0（HG-GATE-1104）

> **日期：** 2026-11-04
> **决定人：** 所有者 IneffableGS，原话"改为1.0"
> **依据：** AI 对 1.5 来历和统计含义的评估（见下），所有者据此决定
> **范围：** 自本决定起新预注册的研究单元。认证（`cert-v2`）保持 1.5；本决定前冻结的单元（修订单元、两段式第一、二批）保持冻结时的门槛。

## 评估要点（事实与推断）

- **来历（FACT）：**1.5 出自 HG-OI02-1026（`docs/governance/2026-10-26-oi02-annualized-gate-and-p5-decision.md`）。理由是"常见入门基准 1.0，加密噪声大、多重检验、成本后波动，取更保守的 1.5"。同一文件写明：真正起约束作用的是"净 CI 下限 ≥ 22 bps"，Sharpe 只用来过滤高波动结果。
- **角色变化（FACT）：**HG-GATE-1103 把"CI 下限 ≥ 22 bps"改为"CI 下限 > 0"以后，Sharpe 点估计 > 1.5 变成了研究门槛里主要的幅度要求，而它当初并不是为此设定的。
- **统计含义（FACT，公式）：**年化 Sharpe 估计的标准误约为 √((1 + SR²/2) / T)，一年约 1.7。真实值恰为 1.5 的策略只有一半概率过关；真实值为 1.0 的策略，一年内也有约 39% 的概率过 1.5。
- **重复计算（FACT）：**多重检验已经由研究门槛的 Holm / Bonferroni 和认证的 DSR（试验数取确认性检验登记，目前为 18）处理。
- **经济含义（推断）：**作为动用资金之前的门槛，1.5 合理：全年亏损的概率约为 Φ(−SR)，1.5 时约 7%，1.0 时约 16%。所以认证保留 1.5。

## 决定

1. 研究门槛：周期无关研究门槛的其余条件不变（n ≥ 50、CI 下限 > 0、成本加倍后均值 > 0、同族 Holm），年化 Sharpe 下限改为 **> 1.0**。
   - 实现：`layer7_evolution/research/research_gate.py`（`evaluate_research_gate`、`evaluate_sequential_research_gate`，条件键 `sharpe_annualized_gt_1_0`，`GATE_ID = "HG-GATE-1104"`）。
2. 不改动锁内文件（`period_invariant_gate.py`、`sequential_evaluation.py`），也不改 `ValidationPolicy.sharpe_annualized_min`（1.5），因为认证和已冻结单元都依赖它们。
3. 不追溯：已冻结、已评估的单元不重新判定。
