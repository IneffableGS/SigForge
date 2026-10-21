---
name: system-health
description: 系统健康检查：治理检查、alpha 健康与生命周期状态，全部为只读命令。
---
1. 请用户运行治理检查并阅读其 JSON 输出；governance_state 为 PENDING 属于人工闸门，不是故障。 `cli: python -m sigforge.governance check --format json`
2. 查看 alpha 健康状况。 `cli: sf alpha-health`
3. 查看 alpha 生命周期状态（只读）。 `cli: sf alpha-lifecycle`
4. [CHECKPOINT] 列出以上命令供用户运行；未见到输出的项一律记为 UNKNOWN（NOT_RUN），区分事实、推断与 UNKNOWN，等待用户指示。 `cli: sf doctor`

本 copilot 不能审批、晋升或交易；审批只能由人执行（sf alpha）。
