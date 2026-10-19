# 模型与研究平台审计

> **DRAFT — NOT APPROVED — AUDIT OUTPUT**

## 目的、基线与证据等级

评估现有模型适配能力与候选模型的位置，未授权采用/集成。SigForge 基线 `master` / `139eef6ea6acc46680540503c587b11ab99b99c9`。本轮不下载模型、不安装依赖、不运行推理/训练/回测、不调用外部模型额度。

模型项目事实和许可摘录复用本轮之前同日的 [EXTERNAL-REFERENCES.md](../system-wide-audit-2026-10-10/EXTERNAL-REFERENCES.md) 一手来源核验；本轮未重新访问外部链接。厂商性能、价格、维护状态和许可适用均须按实际采用时间重新查验，不构成本轮法律意见或独立复现。

## 当前平台判断

- 既有适配包含 Kronos 与 TimesFM 2.5 一类接口；存在 adapter 不代表在目标市场/时段上完成校准、质量比较或部署验证。
- TimesFM-3 和 Jev 仍是候选研究工具，不是正式依赖。
- 研究平台当前关键缺口更偏向合法输入、精确数据与模型身份、可靠基线、实验追踪、时间切分和运行闭环，而非单纯“缺模型”。
- **建议（INFERENCE）：目前不把任何候选变成默认依赖或生产路径。** 先恢复 clean HEAD/CI，得到获批且可重现的数据切片，再决定是否值得专项评估。

## 候选适配与取舍

| 候选 | 已有一手来源支持的事实（以旧核验快照为准） | 合理评估角色 | 主要前置/风险 | 当前决定 |
|---|---|---|---|---|
| Kronos | 官方项目定位为 OHLCVA 预训练模型；README/模型卡列不同大小及 MIT；论文基准数字是作者报告。 | OHLCVA 离线预测候选，和现有输入领域相近。 | 本地吞吐、GPU/RAM、冷启动、预测区间、实际下游效用和许可要实测；论文成绩不能代表目标资产。 | 可在具备输入/基准后作为第一个离线比较候选；本轮不运行。 |
| TimesFM-3 | Google Research 说明 330M 多变量零样本模型、协变量/分位数能力；官方自托管 3.0 权重为非商业、非生产许可；BigQuery 路线另受商业服务条款。 | 多变量预测/协变量的研究比较。 | 自托管权重的非商业/非生产许可边界与 SigForge 研究用途适配需法律确认；托管路线费用、数据外发、延迟和复现性未测。 | 暂不作为生产/商业权重来源；只在许可确认后评估。 |
| Jev / TypeSafe AI | 官方文档描述托管 typed-decision API，需要 HTTPS/API key；公开 SDK 不等于权重可自托管；价格/延迟属于供应商声明。 | 只可考虑非敏感文本/结构化语义评分旁路。 | 数据外发、保留、网络/限流、成本、延迟与供应商变更；不能用于精确算术或确定性授权规则。 | 暂不接入；先确认外发边界和 API/服务条款。 |
| Hyper-Alpha-Arena | 官方仓库是包含数据、交易、AI Trader/工作流等能力的完整交易应用。 | 仅按需参考 dashboard 和研究 UX。 | 整体接入会引入平行交易/账户/执行 stack。 | 不建议整栈接入；仅可逐项 UX 对照。 |
| 统计/朴素基线 | 确定性代码和统计基线没有新增模型服务边界，且可作为模型比较下限。 | naive persistence/mean/seasonal、现有策略及简单统计模型。 | 必须和候选共享同一时间切分、成本口径及输入 identity。 | 任何深度学习候选之前先固定基线。 |

上述许可和产品事实的链接、版本时间及限制见旧外部参考文档的候选专题。当前不得据该表断言供应商在审计日之后的最新版本/服务条款。

## 评估前置条件

1. 通过独立审批选定具体目标：是什么预测量、决策时点、horizon、资产/universe、频率和业务假设。
2. 使用真实、合法、冻结的 research snapshot，绑定数据源、时间、版本、缺失规则、预处理与代码 SHA；不使用合成 PASS。
3. 预先规定时间序列切分/walk-forward，禁止 look-ahead、label overlap、survivorship bias、模型选择偏差和调参泄漏。
4. 同样输入比较 naive、统计、当前算法与各模型；预设主要指标、概率校准/不确定度、置信区间、多重检验、成本和失败计数。
5. 记录模型名称/版本/checkpoint/license、推理参数、随机性、硬件、依赖、latency、内存/GPU、吞吐、失败/缺预测和成本；含调用时间可审计。
6. 预测质量需与可执行经济价值分离，纳入费用/滑点/资金费/延迟和仓位约束，但不得把研究预测提升为经济 truth。
7. model artifact/version 与输出绑定 ResearchRun/Evidence identity；外部 API 另确认敏感输入、数据保留、限流、故障和回退策略。

## 绝不越过的边界

- 模型不负责 admission、retry、routing、精确算术、风险限额、身份校验、auth、state transition 或生产授权。
- 预测不等于 Signal、StrategyDecision、Claim、Qualification、Certification、effective D7、TradeIntent 或 human approval。
- 模型失败/过期/缺失不能静默回退为 PASS；采用何种 fallback 必须显式、确定且不改变 authority。
- 第三方服务不接收策略、账户、交易、客户或其他敏感数据，除非数据 owner 和安全/法律批准。

## 未确认与更新责任

模型适配源码当前 HEAD/WIP 分界、本机可运行硬件、任务收益、最新权重 license、托管 API 价格/配额、隐私/保留合同均未本轮独立确认。模型负责人定义任务和基线，Data/Security/Legal owner 决定可用数据及 license，Research owner 决定结果 artifact/provenance。启动正式 MODEL_EVALUATION 前须另外批准范围。
