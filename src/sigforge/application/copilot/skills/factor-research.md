---
name: factor-research
description: 因子研究流程：盘点已有假设与草稿，查看因子证据，经人工确认后起草新的 PENDING 假设。
---
1. 列出已登记的假设，了解哪些方向已有覆盖。 `tool: list_hypotheses`
2. 列出草稿库，避免重复起草已在审阅队列中的想法。 `tool: list_drafts`
3. 请用户运行查看因子 IC / IR 汇总；copilot 看不到该输出，不陈述、不猜测其中数字，不自行设定“强因子”数值线。 `cli: sf factor ic`
4. 查看单因子详报（IC、五分位、衰减），核对 OOS 每窗样本数是否达到 min_samples（`oos_split.py`）。 `cli: sf factor report`
5. 检查因子相关矩阵与冗余，剔除与已有假设高度重叠的方向。 `cli: sf factor correlate`
6. 多次试验后须用 DSR 校正（`research/deflated_sharpe.py`），声明门槛以 `claim_policy.py` 的 ClaimPolicy 为准，不在此处另设数字。 `cli: sf alpha-readiness`
7. [CHECKPOINT] 按已有证据拟定 symbols、budget 并调用起草工具；引擎会暂停等待人工确认，确认前不写任何草稿；确认后只写草稿库 PENDING 假设，不改假设状态。 `tool: draft_hypotheses`
8. 提示用户：草稿需由人在 CLI 中完成人工审批（由人执行）。 `cli: sf alpha`

本 copilot 不能审批、晋升或交易；审批只能由人执行（sf alpha）。
