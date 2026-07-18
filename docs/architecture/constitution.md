# SigForge Architecture Constitution

> **类型:** 架构宪法（硬化摘录）  
> **日期:** 2026-07-17  
> **总册:** `SigForge_Architecture_Blueprint.md`  
> **裁决:** 冲突时以 Accepted ADR 为准

## 1. 身份声明

SigForge 是 **AI Native 的加密量化操作系统**（Crypto Quant Operating System / Alpha OS）。

它编排：感知 → 研究 → 信号 → 决策（TradeIntent）→ 治理（Policy）→ 受控执行 → 进化 → CLI 操作面。

一句话：会研究、会评分、会门控、会执行、会学习的量化操作系统——不是单一策略脚本，也不是「LLM 自动交易按钮」。

主体永远是 SigForge，不是任何外部引擎或框架的 Plus 版。

## 2. 三条硬边界

1. **AI 永不直达下单**
2. **外部执行器永不成为大脑**（含 Freqtrade 等；仅为可替换执行适配器）
3. **研究/分析行情与执行环境分离**（分析默认主网市场真相；paper / testnet / live 只改变执行路径；细则见 ADR-0006）

## 3. 合同脊柱

所有可交易路径必须经过：

`TradeIntent → Policy → OMS / Execution`

- TradeIntent 是认知侧可提交的最高决策合同，**不是** Order
- 禁止用评级文本、聊天结论或 Signal 散文替代 TradeIntent

**Policy 与执行指针：** Policy 三层（Soft / Hard / Approval）见 `docs/architecture/policy-plane-charter.md`（ADR-0007）；外部执行器（含 Freqtrade）仅为可替换适配器，见 ADR-0005。

## 4. 双轨纪律（摘要）

- **Analyze** 路径是生产主路径
- **Workflow** 是实验旁路
- 未达 parity 前，Workflow **不得**写 live `OrderCommand`
- 细则见 `docs/architecture/dual-track-policy.md`（ADR-0009）；数据降级可观测性见 `docs/architecture/data-provenance-rules.md`

## 5. 权威与修订

裁决顺序：**Accepted ADR > Constitution / trade-intent-spine & execution-lifecycle > Language Pack > Blueprint > 旧 docs**

Intent spine（`trade-intent-spine.md`）与 lifecycle 词典（`execution-lifecycle.md`）细化合同链与六段语义，细则以该两文档为准；冲突时仍以 Accepted ADR 为准。目标态链可在 Policy 与 OMS 之间显式引入 OrderCommand（见 spine §2），与 §3 一行式路径不矛盾。

- 每年对照 ADR-0001 做 Identity Review
- 出现身份漂移（对标 Plus、AI 直达下单等）时立即复审
- Phase 0 发现与代码冲突：只登记差距，不偷偷重构

Phase 0 Exit：`docs/architecture/phase0-exit-report.md`；差距 backlog：`phase0-gap-backlog.md`；Phase 1 规划：`Phase1_Runtime_Citizens_Plan.md`。

## 附录 A：红线（Forbidden）

| 红线 | 说明 |
|---|---|
| AI / Research / Signal → Broker（绕过 Policy） | 宪法禁止 |
| CLI → Broker（绕过 Policy） | 控制面不可旁路 |
| 以评级文本替代 TradeIntent | 决策合同不可降级 |
| 默认分布式 Agent Swarm | 拒绝无边界协作网 |
| 超低延迟撮合内核为产品中心 | 非产品定位 |
| Phase 0 大规模模块搬迁式重构 | 本阶段禁止 |
| 外部执行器拥有 alpha 决策权 | 适配器不是大脑 |

## 附录 B：SigForge 不是什么（摘要）

不是 NautilusTrader Plus、TradingAgents Plus、Lean/Zipline Plus、Freqtrade Plus、通用多 Agent 平台、券商/交易所、LLM 自动交易按钮。详见 Blueprint §2 与 ADR-0001。
