# ADR-0202: Contract Spine Design

- Status: Accepted
- Date: 2026-07-18
- Phase: 2
- Relates: ADR-0003, ADR-0004, ADR-0007
- Source: `docs/architecture/SigForge_Target_Architecture.md` §1.3, §4
- Supersedes (partial intent): 无；细化并扩�?spine，不废除 ADR-0003

## Context

若缺少统一合同链，系统会出现：用评�?聊天结论下单、Prediction 直接当买卖指令、Policy 与执行语义混用、结果只�?PnL 无法复盘。Target Architecture 要求 Research-to-Execution 全链路可审计、可回放、可进化�?
## Decision

采用如下 **合同脊柱（Contract Spine�?* 作为唯一合法语义链：

```
MarketSnapshot
  �?ResearchEvidence
  �?Prediction
  �?AlphaAssessment
  �?SignalBundle
  �?TradeIntent
  �?PolicyVerdict
  �?OrderCommand
  �?Order / Fill / Position
  �?Outcome
  �?EvolutionUpdate
```

关键语义�?
1. **Prediction** 表达方向/概率/置信�?预期收益�?*不是** BUY/SELL�? 
2. **AlphaAssessment** 只做评估，不�?Alpha Generation（生成在 Prediction）�? 
3. **TradeIntent** 是统一交易意图合同�?*�?AI 专属**；来源可�?Signal / AI / Human / External�?*一律经 TradeIntent Builder** 进入 Policy�? 
4. **PolicyVerdict** 聚合：Risk Pre-check �?Portfolio Sizing �?Risk Post-check �?Approval�? 
5. **OrderCommand** 是执行指令合同；不得�?Intent/Signal 散文冒充�? 
6. **Outcome** 为一级合同：�?PnL、Prediction Accuracy、Alpha Quality、Risk Decision Quality、Execution Quality、Market Regime�? 
7. 全链路由 Persistence + Decision Ledger 持久化与溯源�?
## Alternatives Considered

| 选项 | 结论 | 原因 |
|---|---|---|
| Signal/Prediction 直接下单 | 拒绝 | 跳过 Intent �?Policy，不可审�?|
| �?`TradeIntent �?OMS`（无 OrderCommand�?| 拒绝作为目标�?| 决策与执行指令混层（现状差距可登记，目标须分离） |
| �?AlphaAssessment �?| 拒绝 | 无法区分 Generation �?Assessment，软门禁与预测耦合 |
| Outcome 仅记 PnL | 拒绝 | 无法支撑 Evolution 与模�?风控质量评估 |
| AI 独占 TradeIntent 创建�?| 拒绝 | 与多�?Intent �?Builder 归一冲突 |

## Consequences

- **正面�?* 闭环每一跳有类型化边界；复盘�?Replay 有锚点；�?Quant OS 规则一致�? 
- **负面�?* 合同与状态机数量增加；需 Schema/版本治理；短期实现成本高于「一把梭下单」�? 
- **迁移�?* 现状 `TradeIntent �?Risk/Approval �?OMS` 视为差距，不在本文偷偷改代码关闭�?
## Phase Applicability

目标态全阶段有效；物�?OrderCommand / Outcome 扩展字段等按 Phase 计划与后续实�?ADR 推进�?
## Review Trigger

- 提案缩短脊柱（跳�?Alpha/Policy/OrderCommand�?- 新对象要插入脊柱而未更新本文�?Language Pack
- Outcome 维度被删减导致无法评估预�?风控质量
