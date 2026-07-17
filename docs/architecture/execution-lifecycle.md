# Execution Lifecycle Glossary

> **类型:** 执行生命周期词典  
> **日期:** 2026-07-18  
> **裁决:** Accepted ADR > Constitution / trade-intent-spine & execution-lifecycle > Language Pack > Blueprint > 旧 docs  
> **相关 ADR:** ADR-0004

## 1. 目的

硬化 Intent → 授权 → 入队 → 提交 → 成交 → Outcome 分段，禁止用笼统 success 覆盖任一段。

## 2. 六段定义

| 段 | 定义 | 进入条件（概念） | 所有者 |
|---|---|---|---|
| IntentProposed | Intent 已提出，尚未获 Policy 授权 | 有效 TradeIntent 产出 | AI / Supervisor |
| Authorized | Policy 已放行（硬风控 ± 审批） | Risk/Approval 通过 | Policy |
| Enqueued | 执行队列或适配器已接收 OrderCommand | 命令被接收 | OMS / Adapter 边界 |
| Submitted | 已向 venue/经纪提交（或纸面等价提交） | 提交 ack / 纸面提交记录 | Execution |
| Filled | 成交事实发生（可部分）并写入 OMS | Fill 事件入 OMS | OMS |
| Outcome | 结果进入进化/评估面 | 基于成交/持仓变化生成 Outcome | Evolution |

## 3. 反例集（什么不算）

### IntentProposed
1. 不算已下单（尚无 OrderCommand）  
2. 不算已成交（无 Fill）  

### Authorized
1. 不算 Enqueued（授权后仍可能未入队）  
2. 不算 Filled  

### Enqueued
1. 不算 Submitted（适配器收令 ≠ venue 已挂单）  
2. 不算 Filled  

### Submitted
1. 不算 Filled（挂单可完全未成交）  
2. 不算 Outcome  

### Filled
1. 不算 Outcome（成交后归因可能尚未生成）  
2. 不算「Intent 成功」的充要条件（Intent 只是上游合同）  

### Outcome
1. 不算再次下单的授权凭证  
2. 不算可替代 OMS Fill 真相的来源  

## 4. 禁止混用词

| 禁止说法 | 正确做法 |
|---|---|
| 「成功了 / success」 | 点名生命周期段 |
| 「FT 下单成功 = Filled」 | 映射到 OMS Fill 语义后再称 Filled |
| 「pending 审批 = Authorized」 | pending 仍属未完成授权 |
| 「Intent 已提出 = 已执行」 | 仅为 IntentProposed |

## 5. 差距附录

| 项目 | 说明 | 阶段 |
|---|---|---|
| OrderResult.success | 单布尔无法表达六段 | Phase 1 |
| OrderCommand 独立合同 | 现状无独立代码合同；ExecutionPipeline 直接 TradeIntent → OrderResult；Phase 1 裁决是否物化 OrderCommand | Phase 1 |
| 样例审计叙述 | 任意纸面/实盘样例按六段讲述（E1.3） | Phase 1 |
