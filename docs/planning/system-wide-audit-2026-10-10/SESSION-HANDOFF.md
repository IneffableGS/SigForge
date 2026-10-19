# 跨会话接续手册

> **DRAFT — NOT APPROVED。下一会话入口；不授予代码、研究、测试网或生产执行权限。**

## 当前基线

- Repo: `D:\SigForge`
- Branch / HEAD: `master` / `139eef6ea6acc46680540503c587b11ab99b99c9`
- Remote: `origin` = `git@github.com:IneffableGS/SigForge.git`；本轮只读查询 `origin/master` 仍同 SHA。
- 初次审计快照：2026-10-10 15:12:13 +08:00；28 tracked modifications、231 untracked paths。
- 校准快照：2026-10-10 16:11:11 +08:00；28 tracked modified paths、240 untracked file paths（`--untracked-files=all`）；无 staging。审计目录九份旧文件在校准开始时已是 untracked。
- 这些修改、`data_runs`、`artifacts`、H03 等历史工件均属既有工作。不要 reset/restore/stash/clean、搬移、删除、覆盖或 broad-stage。
- 本目录是当前审计唯一新增的目标文档范围；`EXTERNAL-REFERENCES.md` 由同一任务的来源核验产出。本轮不提交、不 push。
- 校准报告：[AUDIT-CALIBRATION.md](AUDIT-CALIBRATION.md)；失败登记册：[CI-ROOT-CAUSE-REGISTER.md](CI-ROOT-CAUSE-REGISTER.md)。两者均为 `DRAFT — NOT APPROVED`。

## 下一位先读

1. `docs/planning/system-wide-audit-2026-10-10/README.md`
2. `AUDIT-CALIBRATION.md` 与 `CI-ROOT-CAUSE-REGISTER.md`
3. 只针对当前 issue 读取 `END-TO-END-MATRIX.md` / `ISSUE-REGISTER.md` / `CI-DEPENDENCY-AUDIT.md`
4. 按问题层次读取最少的 `docs/system-knowledge/` 文件；其 `6068a87` / `903bbe9` 验证标记较旧，先对当前 HEAD 增量核验再复用。

本轮已重新核对基线、master run 列表、run `37876304091` 的两组原始 failed summaries 和 `37876304122` / dependency-audit logs。后续无需重复这些检查；若 HEAD / remote / 最新 run 有变化，再只核验受影响事实。

## 最有价值的下一项工作

校准提出的最窄首片候选是 **隔离 3 个普通 CI 中访问 Binance metadata 的测试**，将这 3 个 live tests 全部保留在明确可选的 integration lane；详见 `AUDIT-CALIBRATION.md` 与 `CI-ROOT-CAUSE-REGISTER.md` 的 RC-CI-06。是否移出默认 suite 需测试 owner 决定。

这不表示它比已确认的 dependency advisory 更重要：若维护者将安全修复作为发布前置，应优先处理 RC-DEP-01/02。25 个 missing-source failures 含当前工作区 untracked/dirty authority / submission WIP，须先确定 owner；19 个 universe failures 须先确定权威数据分发方式。

本审计没有得到任何 IMPLEMENT 授权；下一会话必须先得到用户明确的 IMPLEMENT 请求。切片入口：

- [AUDIT-CALIBRATION.md](AUDIT-CALIBRATION.md) 的候选、相互依赖和人类决定。
- [CI-ROOT-CAUSE-REGISTER.md](CI-ROOT-CAUSE-REGISTER.md) 的 run/job/step、失败簇、证据等级与验收条件。
- [ISSUE-REGISTER.md](ISSUE-REGISTER.md) 的 SF-CI-001/002/003、SF-DEP-001/002、SF-GOV-001 与相关业务 issues。
- 工作区 untracked/dirty 源码和测试不是 remote master；先确认归属，不要自动纳入或 broad-stage。

CI 之后，对研究主线必须先处理 SF-RESEARCH-001 的人类审批/source 缺口；H03 若未重新获得清晰合法授权，不得运行。能独立推进的非保护研究 intent 也需要明确有效的输入与授权。

## 安全和冻结边界

- 不重跑受保护的 H03、RG-05、RG-06、WP-2；不触发 CCXT 采集、新 ResearchRun、下单或账户/venue 侧效果。
- 当前 H03 one-time authorization request 是 `NOT APPROVED — BLOCKED`；不得将 WIP SOL artifact、`RQ NONE/UNKNOWN`、Claim/Candidate/Qualification 当成执行授权。
- 未经明确决定不得继续 H04；其规格为 DRAFT 且有待人类决策项。
- 生产前置必须包括 persisted canonical Decision、effective D7、C06/C07/C08、attempt、venue readiness 与 human approval。testnet、真实资金与 paper/simulation 是不同验收等级。
- 预测输出不能替代 Research/Economic/Execution truth，也不得自动进入生产 authority。
- 仅允许读本目录 DRAFT 与相关层知识文档；不修改正式合同、冻结历史或用户 WIP，除非新的明确授权指定了目标路径。

## 当前验证与限制

- 本次读取了 CI/Governance 远程 job/log，并用 CodeGraph 对 claim/universe、Evaluation → ResearchIntent、live-data tests 与 UI 请求面作限定调用图核验。
- Python 3.11 与 3.12 两个 job 的计数相同：各 89 failed / 7802 passed / 35 skipped / 11 deselected；3.12 另有 1 warning。89 个 node IDs 完全相同；这不是 178 个独立失败或 89 个根因。
- 没有本地跑测试、build、服务、浏览器、仿真、testnet、交易、采集或 ResearchRun。
- 无清晰证据证明完整系统可运行；不要在后续总结中把 CI 部分 job 成功、测试数值、历史报告或 WIP implementation 写成端到端通过。
- 本文档与其他目录文件全是 DRAFT 工程现状说明，后续状态应以最新提交、CI 和获批运行证据更新，保留旧审计作为历史基线。
