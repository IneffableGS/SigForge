# SigForge 系统一页纸

> 给完全不了解 SigForge 的工程师：5-10 分钟读完即可上手。

## SigForge 是什么

SigForge = Crypto Alpha OS：一套从市场数据到真实交易执行的全链路系统，
目标是让任何一个 alpha / strategy 从 Research 走到 Production 都是
可验证、可追踪、fail-closed 的。左脑时序预测 + 右脑叙事研究 + 多 Agent 合议，
执行经 Freqtrade 或 native CCXT 落到 Binance（mainnet 行情 + Demo 执行）。

## 为什么存在

解决核心问题：研究统计证据很容易被误当成已实现经济事实，
未经治理的策略很容易直通生产下单。
SigForge 用 Identity / Provenance / Evidence / Human Gate 把整条链锁死：
没有 provenance 就没有 Candidate，没有 Certification 就没有 Authority，
没有 Authorization 就没有 TradeIntent，没有 C06/C07/C08 就进不了 OMS/Binance。

## Canonical 主线（唯一主线）

```text
Research -> ResearchEvidence -> Qualification -> Candidate -> EvidencePackage
-> CertificationDecision -> ProductionStrategyAuthority -> StrategyDefinition/Version
-> StrategyDecision -> Human ProductionExecutionAuthorization
-> TradeIntent(C06) -> C07 -> C08 -> Policy/Risk/HITL -> OMS -> Binance
-> ExecutionTruth -> EconomicSample -> Evaluation/Evolution
```

## 核心对象一句话

- ResearchRun：一次研究的 canonical 容器（who/when/dataset/manifest）。
- Evidence：研究产出的可验证证据；EvidenceIdentityV1 是跨层桥。
- Qualification：证据是否够格的裁决（含 measurement-only 分支 R8）。
- Candidate：够格证据 + 策略定义形成的候选。
- EvidencePackage/CanonicalEconomicBinding：Research 统计面 + Economic 已实现面的绑定体。
- CertificationDecision：唯一终审（阈值 22bps / n>=50 / net>0 不可放宽）。
- ProductionStrategyAuthority：某 Candidate 在某窗口内可被决策的授权。
- StrategyDecision：权威策略决策（含 confidence，HG-D-1 已确权）。
- TradeIntent：C06 唯一可生产的执行意图，需 D7 Authorization。
- EconomicSample：逐样本已实现经济事实（gross/fee/slippage/funding/net）。
- Evaluation：用 EconomicSample 回流研究，形成闭环。

## 现在做到哪里（2026-09-28 HEAD=9d9eea3）

- GREEN：L0/L1 数据身份与回放、C06/C07/C08 脊柱 fail-closed、OMS 基础、EconomicSample 合约与 lifecycle 聚合、Certification entry（含 canonical economic binding precondition）、STOP-7 经济语义、HG-D-1 confidence 归属、HG-C1-1 cost 载体方向。
- YELLOW：Research->Evidence->Qualification->Candidate->Certification 已有 canonical 合约与 store，但 confidence producer 缺失导致 canonical StrategyDecision 仍不可生产；EconomicSample 的 fee/slippage/funding 可用性仍 NOT_AVAILABLE/NULL；Evaluation 回环未闭合。
- RED：canonical confidence 无 producer（C06 required 恒失败）；17bps 仍是 CONSERVATIVE_MODEL 假设、无独立 Research-owned carrier 实现；真实 Binance ExecutionTruth->EconomicSample 的最小闭环未跑通。
- GRAY：legacy strategy engine / intent_adapter fallback / paper/shadow 路径并存，极易误认 canonical。

## 最大阻断（三句话）

1. canonical StrategyDecision.confidence 无 producer，C06 fail-closed 卡死整条生产链。
2. Research 统计面（Plane B）与已实现面（Plane A）的桥已在语义层关闭（STOP-7），但执行层仍缺：cost 假设 carrier 未实现、fee/slippage/funding 真实回灌未闭合。
3. 治理超前实现约 2-3 个身位：语义已 CLOSED（D-1/HG-D-1/STOP-7/HG-C1-1），实现均 NOT AUTHORIZED，开发必须按 Phase 顺序逐个补 producer。

## 新人第一步

1. 读本目录 + `00-index/00-system-reconstruction-index.md` + `09-roadmap/01-development-strategy.md`。
2. 只看 canonical 路径：`src/sigforge/contracts/` + `src/sigforge/application/strategy_engine/strategy_decision_to_intent.py` + `foundation_assembly.py` + `production_provenance_assembly.py`。
3. 碰到 legacy（legacy_adapter / intent_adapter fallback / workflow bridge_paper）一律视为非 canonical。
4. 改动前查 `docs/governance/CHANGE-LEDGER.md` + 对应 Human Gate 是否 AUTHORIZED；未授权不实现。
