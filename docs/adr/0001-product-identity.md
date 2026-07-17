# ADR-0001: 产品身份 — Alpha OS / Quant OS

- Status: Accepted
- Date: 2026-07-17
- Phase: 0

## Context

SigForge 同时靠近多类参照物（NautilusTrader、TradingAgents、Freqtrade 等），评审与文档中容易滑向「做成 XX Plus」。
旧文档 `docs/superpowers/specs/2026-07-05-evolution-roadmap-design.md` 曾出现「Freqtrade = 肌肉 / SigForge = 大脑」式分工表述，与 Gap Analysis **路径 A**（坚持 AI Native Alpha OS，执行器仅为适配）存在张力，需要明确裁决。

## Decision

1. SigForge 的产品身份是 **AI Native Crypto Quant Operating System（Alpha OS）**，不是任何现有平台的 Plus 版。
2. 坚持 Gap Analysis **路径 A**：以 SigForge 既有护城河（TradeIntent 门控、双脑、Policy Shell、进化闭环、CLI First）为主体演进。
3. 外部执行系统（含 Freqtrade）定位为 **可替换执行适配器**，不是 alpha brain，也不是产品中枢。
4. Benchmark（Nautilus / TradingAgents 等）只允许借鉴**原则**，禁止照搬产品形态。
5. 身份检查是文档与功能评审的门禁项；Identity Drift Flags 目标为 0。

## Consequences

- 正面：后续 ADR、Constitution、功能提案有统一裁决；减少架构争论成本
- 负面：部分「快速做成机器人 Plus」的捷径被显式拒绝，短期功能叙事需改写
- 旧文档冲突：以本 ADR 为准；冲突点登记在 Language Pack 差距附录，不在 Phase 0 改代码

## Alternatives Rejected

| 选项 | 拒绝原因 |
|---|---|
| NautilusTrader Plus | 不以超低延迟撮合内核为产品中心 |
| TradingAgents Plus | 不以五档评级文本为终点 |
| Freqtrade Plus | FT 不可成为大脑或决策中枢 |
| 通用大 Agent / Swarm 平台 | 交易域约束优先，拒绝无边界 Swarm |
| 放弃路径 A 转向纯执行引擎 | 丢掉 SigForge 护城河 |

## Phase Applicability

Phase 0 起全阶段有效；每年 Identity Review；Phase 4 仍须对照本 ADR。

## Review Trigger

- 引入新执行后端或「托管策略市场」类能力
- 多租户 / 团队化可能改变产品叙事时
- 任何提案出现「先做成 XX Plus 再回来」
- 年度 Identity Review
