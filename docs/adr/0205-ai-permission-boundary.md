# ADR-0205: AI Permission Boundary

- Status: Accepted
- Date: 2026-07-18
- Phase: 2
- Relates: ADR-0002, ADR-0003, ADR-0008, ADR-0202
- Source: `docs/architecture/SigForge_Target_Architecture.md` §6
- Note: 细化 Target Architecture 下的 AI 边界�?*不削�?* ADR-0002

## Context

SigForge �?AI Native 为差异化：Multi-Agent 研究、推理、反思必须深入产品。同时机构级系统不能把「认知增强」做成「LLM 自动交易按钮」。ADR-0002 已确立无直接执行权；Target Architecture 进一步要�?Supervisor、Builder、输出分级与 Runtime 治理，需要独�?ADR 固定目标态边界�?
## Decision

**AI 增强认知，但没有交易执行权�?*

1. AI Engine 负责：Multi-Agent Research、Reasoning、Reflection、证据合成�? 
2. AI **可以**：读�?Snapshot/Evidence/Prediction/Signal/Ledger（按权限）；产出 Observation/Evidence/Proposal；经路径提出 **候�?* TradeIntent�? 
3. AI **不可�?*：调�?Broker/Exchange、发�?OrderCommand、修�?OMS 真相、覆�?Hard Risk、伪�?Approval、让 RL/Agent 直接控制 Execution�? 
4. **强制路径�?* Agent 输出 →（�?AI Output Level 3）→ **Supervisor** �?**TradeIntent Builder** �?Policy。Level 0�? 不得直接�?Policy�? 
5. TradeIntent **�?AI 专属**；AI 只是合法来源之一，且必须�?Signal/Human/External 一样经 Builder 标准化�? 
6. Tool/MCP 默认 L0–L1；显式声明才 L2（触发候�?Intent 用例）；不存�?AI 侧交易写权限等级�? 
7. Agent Runtime 管理生命周期、Context、Tool、Timeout、Retry、Cost、Trace；并记录 Agent Evaluation �?Evolution（仍不得直接下单）�?
## Alternatives Considered

| 选项 | 结论 | 原因 |
|---|---|---|
| AI 直接下单 / 持有交易所密钥 | 拒绝 | 架构级不可接受；违反 ADR-0002 |
| 「紧急时 AI 可绕�?Hard Risk�?| 拒绝 | 紧急通道会变成默认旁�?|
| Agent 直接产生 OrderCommand | 拒绝 | 跳过 Supervisor/Builder/Policy |
| 只有 AI 能创�?TradeIntent | 拒绝 | 与多�?Intent 设计冲突 |
| �?Supervisor，Builder 直接�?Agent | 拒绝 | 幻觉/越权/过期数据会进�?Policy |
| 默认 Agent Swarm 无编�?| 拒绝 | ADR-0008 |

## Consequences

- **正面�?* AI Native 与机构门禁可同时成立；权限可审计；与合同脊柱一致�? 
- **负面�?* 全自动演示受限；HITL/Approval 成本保留；Agent 链路变长�? 
- **检测：** 新增 Tool/MCP/Workflow 触达执行面必须做权限审查；出�?AI→Broker 边视为缺陷�?
## Phase Applicability

�?ADR-0002 一同全阶段有效；本 ADR �?Runtime/分级/Evaluation �?Phase 2�? 物化，不得等待物化期间引入更弱边界�?
## Review Trigger

- 新增可能下单或改单的 Tool/MCP
- 提案关闭 Supervisor �?Hard Risk
- RL/Agent 拟直�?Execution
- Workflow 拟写 live OrderCommand 且无 Policy
