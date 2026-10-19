# 合同、状态权威与执行授权边界

> **DRAFT — NOT APPROVED — AUDIT OUTPUT**

## 目的与基线

记录影响全周期可信度的身份、状态、真相源和授权边界。基线为 `master` / `139eef6ea6acc46680540503c587b11ab99b99c9`。本文重述项目合同和既有知识文档的要求，不创建或改变合同。

## 事实与边界

1. **三种 truth 独立。** Research truth、Economic truth、Execution truth 不相互推导；Signal 不等于 Prediction，也不等于 StrategyDecision。
2. **UNKNOWN 要诚实传播。** 缺数据、缺身份、缺 provenance、证据不完整或校验未运行，都不能被转成 PASS。Qualification/Claim/Candidate 状态不替代 Production authority。
3. **生产路径需逐门授权。** 用户项目合同要求 persisted canonical Decision、effective D7、C06/C07/C08、attempt、venue readiness 和 human approval。状态链缺失、身份漂移、撤销/过期、HITL 未完成应保持拒绝/未知。
4. **OMS / venue / fill 语义不同。** intent 或命令接受不等于订单成功，订单成功不等于成交，回报存在不等于对账完成；EconomicSample 只能基于合法且可核验的完整实际生命周期。
5. **历史与 Frozen Zone 不可篡改。** 任何需要“补齐”的 P5/研究历史都必须由既定 owner 决定新的合法链起点；不得改写过去或伪造连续性。
6. **执行 readiness 和研究准入分开。** research 资格只管理研究结论，不自动赋予生产执行权限；生产不得绕过 Risk、HITL、venue readiness 和人工批准。

## 当前实现证据的限制

既有审计静态读到 StrategyDecision store、C06 adapter、C08 authority、Pipeline/OMS、EconomicSample contract 和 fail-closed 测试。这些组件是 HEAD/WIP 分离后才可正确归属的实现线索，不代表本轮运行。旧 CI logs 另显示 canonical provenance、decision ID 和 authority 相关测试失败簇；CI failure cluster 的准确范围与不确定性见 [CI-ROOT-CAUSE-REGISTER.md](../system-wide-audit-2026-10-10/CI-ROOT-CAUSE-REGISTER.md)。

生产/authority 周边若干当前 WIP 文件（如 production authority gate、authorized intent、submission）在本地属于 untracked 或 tracked dirty 内容。不能将它们描述成 master 已拥有的状态转换，亦不能因为 CI 测试失败就自动推翻其语义。需从当前正式合同和源码确认具体归属。

## 身份契约检查表

每个阶段至少应确保：

- 输入、输出、主体、来源与前置 artifact 都由稳定 canonical ID 标识。
- hypothesis / research unit / requirement / dataset / lock / run / evidence / criterion / decision / authority / intent / attempt / order / fill 的对应关系可追溯并可复算。
- 哈希覆盖规范化版本、关键配置及引用对象；验证端重新读取权威来源，而不是信任调用者附带的裸 ID 或 `PASS` 布尔值。
- 失败、缺值、过期、撤销、重复提交和 identity drift 都有明确状态/原因并 fail-closed。
- 事件时间与数据可用时间分开；只读可观察状态不成为权威状态的第二写入方。

这是一份审计检查表，而非声明所有字段都已由一个统一 ID 或现存 contract 实现。不同领域如何绑定需各自 owner 确认。

## 开放语义

- research admission 中 requirement 与 ResearchUnit 的唯一 producer/consumer 接缝，及 legacy entry 的兼容/拒绝策略。
- Phase 3 candidate/certification/production authority 的完整状态转换、撤销和时效 owner。
- M24 EvaluationFinding 与 Layer 7 Evaluation/Reflection/Evolution 分别写入何处，哪个是 authority，谁允许建立自动回流。
- 授权 pending record 在确认时 identity re-read 的精确定义和失败行为。
- API 的只读查询权限以及任何有副作用 endpoint 的独立权限、审计与 HITL 合同。

这些事项没有证据支持默认选择；相关 owner 决策见 [DECISIONS-AND-OPEN-QUESTIONS.md](DECISIONS-AND-OPEN-QUESTIONS.md)。

## 建议验收（仅建议）

- 每个 contract producer/consumer 都有正向、缺来源、错身份、过期、撤销、重复、Tamper 和恢复测试。
- 以同一合法 ID 链实际跑一个非保护研究 slice，并证明 producer 与 consumer 看到同一输入身份。
- 交易边界做独立的 no-order 拒绝用例和审批后的 paper/testnet 生命周期用例；testnet 不替代 production human gate。
- 缺少任何一项 canonical identity 或 authority evidence 时，验证执行命令无法送入 OMS。

## 证据、未知与更新责任

来源：`docs/system-knowledge/README.md`、research/production boundary 文档、旧架构与端到端审计、项目 execution contract。未在本轮运行 authority、OMS、venue 或恢复测试；未逐字段重读所有正式 contract。Research/Production/Execution owner 分别确认本领域语义，合同冲突由正式合同 owner 决议，不能由审计者补定义。
