# 00 — SigForge System Map

> Knowledge Status: VERIFIED_AT_HEAD · Last verified HEAD: `6068a87`
> Verification date: 2026-09-28 · Primary source: repo read-only audit (VS-01A~VS-02C.1)
> Scope: full mainline map · Known gaps: Evaluation/Evolution plane (BLACK)

## 一句话

SigForge = Crypto Alpha OS：从真实市场数据到真实交易执行的全链路系统，
用 Identity / Provenance / Evidence / Human Gate 把“研究统计”与“已实现事实”
锁死在不同平面，任何策略进生产都必须可验证、可追踪、fail-closed。

## 主线（canonical only）

```text
Truth → Market Data → Dataset Identity → Replay → ResearchRun → Hypothesis
→ Measurement → Evidence → Claim → Qualification → Candidate → EvidencePackage
→ Economic Binding → Certification → Production Authority → StrategyDefinition
→ StrategyDecision → TradeIntent → Policy/Risk/HITL → OMS → Venue
→ ExecutionTruth → EconomicSample → Evaluation/Evolution
```

## 三条主线划分（防 drift 第一原则）

- Research 主线：Truth → … → Certification。回答“这个策略行不行”，产出是证据与裁决。
- Production 主线：Authority → … → Venue。回答“谁批准、按什么执行”，产出是订单与 truth。
- Governance 主线：Human Gate + Frozen Zone + REAL_TRADING_ELIGIBLE。回答“谁有权决定”，横跨两条主线但只出现在固定检查点。

Research 门（210/10/Claim/Qualification/Candidate/Certification）**不**自动成为
Production 门；Production 门是 有效的生产执行授权（D7）+ 准入链（决策→意图适配器 / 意图闸门 / 执行权限，C06/C07/C08） + attempt + venue + eligibility
（证据：执行脊柱零阈值字面量，见 41）。

## 状态色卡（工程状态，非评分）

GREEN = 已实现+已验证+canonical；YELLOW = 部分/未闭环；RED = 阻断；
GRAY = legacy/非 canonical；BLACK = 未知。
