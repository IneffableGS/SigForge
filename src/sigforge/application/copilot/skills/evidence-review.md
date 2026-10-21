---
name: evidence-review
description: 证据复核流程：核对假设状态、草稿审阅状态与 alpha 报告，只读、不改任何状态。
---
1. 列出假设及其状态，确认要复核的对象。 `tool: list_hypotheses`
2. 列出草稿及 review_state / review_reason，找出被淘汰或待审的草稿。 `tool: list_drafts`
3. 查看 alpha 注册表视图。 `cli: sf alpha-registry`
4. 查看 alpha 报告，区分 Research truth 与 Economic truth；UNKNOWN、INSUFFICIENT、NOT_RUN 不得解读为通过。 `cli: sf alpha-report`
5. 核对声明依据：样本量与 OOS 周期数以 `claim_policy.py` 的 ClaimPolicy 为准，OOS 每窗 ≥ min_samples（`oos_split.py`），多重检验见 DSR（`research/deflated_sharpe.py`）。 `cli: sf alpha-readiness`
6. [CHECKPOINT] 把发现的缺口与风险汇总给用户，由用户决定后续动作，不自行下结论。 `tool: list_hypotheses`

本 copilot 不能审批、晋升或交易；审批只能由人执行（sf alpha）。
