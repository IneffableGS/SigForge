# 01 — Project Purpose & First Principles

> Knowledge Status: VERIFIED_AT_HEAD · HEAD `6068a87` · 2026-09-28

## 初衷（§2 十问）

1. 构建 Crypto Alpha OS：分析 + alpha 闭环 + 受控执行，而非单次策略脚本。
2. 解决“研究统计被误当已实现收益、未经治理直通下单”。
3. Research 目的：产出可证伪、可复现的 edge 统计（不是找圣杯）。
4. Candidate/Certification 目的：把“够格”变成可审计的终审裁决。2026-11-04 起认证按分层认证标准（CHG-2026-11-012：n≥50、DSR≥0.95、年化 Sharpe>1.5、容量、成本加倍、样本来源）；22 = 17 成本 + 5 缓冲回到逐笔门槛（预期净优势 ≥ 5 bps）。新预注册研究单元用周期无关研究门槛（HG-GATE-1103）。
5. 非普通回测→信号→下单：因为普通链无法区分假设与事实，SigForge 用平面隔离强制区分。
6. 每层存在理由：Dataset Identity（数据可复现）→ Replay（不依赖实时）→ ResearchRun（研究容器）
   → Evidence（测量载体）→ Claim（审计口径）→ Qualification（够格裁决）
   → Candidate（候选装配）→ Certification（终审）→ Authority（授权窗口）
   → StrategyDecision（决策）→ TradeIntent（执行指令）。
7. 研究质量控制：Dataset/Replay/Claim/Qualification/Certification。
8. 生产交易授权：Authority / 生产执行授权（D7）/ 准入链（决策→意图适配器 / 意图闸门 / 执行权限，C06/C07/C08） / attempt / eligibility。
9. 绝不能混：Research 统计 vs Execution truth；CONSERVATIVE_MODEL vs realized；
   同名 confidence 跨层；strategy_source 进 canonical。
10. Research gate（210/10/Claim/Qualification/Candidate/Certification）vs
    Production gate（生产执行授权 / 准入链 / attempt / venue / eligibility）——见 41。

## 首要纪律（§31）

“当前缺实现” ≠ “架构要求”。例：Claim 要 210 ⟹ 不能写成“交易要 210”。
每个条件先问：它是哪个平面的门？证据不足则 UNKNOWN，不推测。
