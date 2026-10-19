# Codex 工程导航与安全工作规程

> **DRAFT — NOT APPROVED — AUDIT OUTPUT**
>
> 此文件是本轮审计建议，不能覆盖根目录 `AGENTS.md`、冻结区/生产合同或用户最新明确任务指令。
>
> 目的：提供后续会话导航草案。基线：2026-10-10 / `master` / `139eef6ea6acc46680540503c587b11ab99b99c9`。证据：本轮 `AGENTS.md`、`docs/system-knowledge/README.md` 和既有审计索引。未确认：此内容是否获治理批准、是否适合合并入长期项目规则。相关文档见下方导航；仅由仓库治理 owner 批准后更新/采纳。

## 新会话启动

1. 先读根目录 `AGENTS.md` 和 `docs/system-knowledge/README.md`，再读实际受影响的单层知识文档；只核验任务相关事实，不全仓重扫。
2. 用 `git status --short --branch` 与 `git rev-parse HEAD` 记录快照；不要默认 dirty/untracked 是可弃工作，不要运行 clean/reset/restore/stash/checkout。
3. 若存在 `.codegraph/`，在 grep/直接读代码前先用 CodeGraph 定位 symbol/call path；若不存在，不初始化索引，按规则使用 `rg` / `rg --files`。
4. 明确任务类型（AUDIT / IMPLEMENT / REFACTOR / FRONTEND / MODEL_EVALUATION 等）、写入授权、完成标准及保留区；遇到真实含混才询问。
5. 复用现有权威审计或知识文档；更新快照需增量写入，不能覆盖历史证据或已存在的 DRAFT。

## 实施/诊断基本规则

- 诊断请求不变相写代码；IMPLEMENT 任务须检查调用者/合同/测试，在改动后做相关验证及最终 diff。
- 围绕一个已批准 root cause 作最小完整变更；不用模型解决确定性路由、身份、状态/权限或算术。
- 保留 fail-closed、provenance、风险、人审、审计和恢复机制；未知信息不得转 PASS。
- 高风险生产行为先核对源路径/配置，再走独立审批；任何生产交易、外部写入、研究成本或模型费用须显式授权。
- 审计与设计文档不得写成正式决策；建议在文本中标 `FACT`、`INFERENCE`、`HUMAN-DECISION-REQUIRED`、`UNKNOWN`。
- 冻结历史和数据只读保护；不得为跑通 CI 伪造历史、扩大 bypass、移除 assertion 或用未批准数据替代正式输入。

## 文档与仓库导航

- 系统知识：`docs/system-knowledge/README.md`。
- 当前系统审计：`docs/planning/system-wide-audit-2026-10-10/README.md`（旧快照、须按时间解释）。
- 本轮 Foundation Review：本目录 `README.md`（同为 DRAFT 快照）。
- CI job/run 原始证据从审计引用的 run IDs 定向核查，不反复扫描全部历史 Actions。
- 只读模型资料优先供应商官方 docs/repository/model card/license/论文；不下载/推理/调用服务，除非任务授权。

## 运行与验证约束

- 基础任务按照根目录 `AGENTS.md` 执行；审计任务不得运行本目录文档中列为禁用的 tests/build/lint/research/service/network/trade。
- 运行外部依赖或有副作用的集成测试前，确认它会不会采集、发请求、花钱、写历史或连接账户。
- 实际交易闭环必须有 canonical Decision、effective D7、C06/C07/C08、attempt、venue readiness 和 human approval；任何缺口就停在安全边界。
- 完成前检查精确变更路径和完整 diff/status，不用 broad staging；不擅自 commit/push。

## 停止与汇报

- 若遇到保护数据、工作区 owner 不明、合同冲突、external authorization、生产权限不清，停止受影响分支但继续独立安全工作。
- 最终报告区分 COMPLETE/PARTIAL/BLOCKED，基线、已做/未做、验证结果、证据限制、需要人决定的事项。
- 下一步明确但不自动进入超出当前授权的实现、研究、服务调用或交易。

建议责任：仓库维护者评估是否将这些建议正式采纳到工程治理；本 DRAFT 不修改现有规则。
