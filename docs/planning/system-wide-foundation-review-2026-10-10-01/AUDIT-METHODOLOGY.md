# 审计方法、证据等级与覆盖边界

> **DRAFT — NOT APPROVED — AUDIT OUTPUT**
>
> 基线：`master` / `139eef6ea6acc46680540503c587b11ab99b99c9`；本轮时间 2026-10-10 17:47–17:52 +08:00。状态及唯一写入授权：仅本目录的只读审计 Markdown；详见 [BASELINE-AND-PROTECTION.md](BASELINE-AND-PROTECTION.md)。

## 文档范围

目的：说明本轮结论如何建立、旧审计如何复用、哪些范围没有检查。审计基线与时间见 [BASELINE-AND-PROTECTION.md](BASELINE-AND-PROTECTION.md)。本文件不授权研究、运行或实现。

## 方法

1. 先核对 AGENTS.md 指定的项目边界及 `docs/system-knowledge/README.md`，按本轮触及的研究/生产边界读取必要知识文档；知识文档中早于当前 HEAD 的校验日期作为历史证据，不冒充当前实现事实。
2. 读取已有审计索引、基线校准、端到端矩阵、CI 根因登记、架构/前端与外部来源报告，优先复用其具体路径和原始 CI 证据。
3. 只对会影响本轮结论的快照项目重新核对：分支/HEAD/dirty 状态/远程 HEAD、已有审计目录、冻结路径状态及目标目录是否存在。对旧矩阵中的源码检查注明其原审计时点，不把静态源代码推断写成运行事实。
4. 将当前 HEAD、tracked WIP、untracked/ignored 资产、历史 DRAFT、CI 数据和外部来源分开。不可从本机 WIP 推导 master/CI 能力，也不可把旧报告里的本地输出升级为正式证据。
5. 只在专用、开始时不存在的本目录新增审计 Markdown；不编辑旧报告、合同、生产代码、配置、测试或数据。

## 证据等级

- `FACT`：本轮观察到的 Git/路径/原始 CI 结果，或有明确定位的实现事实。
- `SUPPORTED`：既有审计和源证据支持，但只适用于标明的时点/范围，或没有运行验证。
- `INFERENCE`：基于事实的风险或架构解释；不是合同。
- `UNKNOWN` / `INSUFFICIENT_EVIDENCE`：目前证据不足以判定。
- `HUMAN-DECISION-REQUIRED`：语义、许可、优先级或授权需要相应 owner/审批人决定。
- `NOT_CHECKED`：明确未检查。

能力状态采用 `IMPLEMENTED_NOT_RUN`、`PARTIAL`、`BLOCKED` 等描述“证据成熟度”；它们均不等于生产 PASS。`UNKNOWN` 与 `INSUFFICIENT` 不可转成 PASS。

## 覆盖与复用映射

| 用户要求主题 | 本轮文档 | 复用/校准材料 |
|---|---|---|
| 系统初衷、双主线、冻结边界 | SYSTEM-INTENT-AND-TARGET-ARCHITECTURE | system-knowledge README、architecture and frontend |
| 当前架构、业务调用链、端到端成熟度 | CURRENT-ARCHITECTURE-AND-CAPABILITY-MATRIX | END-TO-END-MATRIX |
| 问题、风险、优先级、验收 | ISSUE-REGISTER | ISSUE-REGISTER 与 CI-ROOT-CAUSE-REGISTER |
| 状态权威、合同、授权 | CONTRACT-AND-STATE-AUTHORITY-AUDIT | 项目 system-knowledge research/production docs、矩阵 |
| 数据来源、血缘、复现 | DATA-AND-REPRODUCIBILITY | CI-ROOT-CAUSE-REGISTER、既有 status/handoff |
| 测试、CI、依赖、安全、运维 | TEST-CI-SECURITY-AND-OPERATIONS | CI-DEPENDENCY-AUDIT、CI-ROOT-CAUSE-REGISTER、AUDIT-CALIBRATION |
| Kronos / TimesFM-3 / Jev | MODEL-AND-RESEARCH-PLATFORM | EXTERNAL-REFERENCES；本轮未独立复测供应商声明 |
| API/UI 与前后端工作边界 | BACKEND-API-AND-FRONTEND | ARCHITECTURE-AND-FRONTEND |
| 目标结构、依赖 DAG、阶段出口 | TARGET-DEVELOPMENT-ROADMAP | RECOVERY-ROADMAP |
| Codex 工作约束、决策待办 | CODEX-ENGINEERING-GUIDE、DECISIONS-AND-OPEN-QUESTIONS | 仓库 AGENTS.md 与已有 handoff |

独立的长篇“外部来源引用”“CI 根因全文”“全量 issue 详情”和“架构决策登记”未重复复制；具体引用定位保留在旧 DRAFT，需继续时从其来源报告追踪。没有必要为文档数量制造空洞主题。

## 未检查范围

- 未运行测试、build、lint、静态安全扫描、服务、浏览器或集成环境。
- 未逐文件识别所有 untracked/ignored 资产归属，也未检查全部工作区 WIP。
- 未逐项重读 22 节点矩阵涉及的全部源码；引用旧矩阵时保留其采集时间和验证范围。
- 未重新查询 GitHub Actions 原始 run/job/log；本轮引用最近的既有审计记录。
- 未执行全仓死代码审计、性能/负载/灾备/威胁建模或端到端安全演练。
- 未下载、安装、训练、运行或计费任何模型；未做模型性能比较。
- 未做云服务/API 商业条款的法律解释、账户/venue 连接、testnet 或真实交易验证。
- 未从全量合规角度检查依赖所有许可证或所有传递依赖。

若未来 IMPLEMENT 或运营任务获批，按其独立授权、风险和验证计划执行，不得把本只读审计当作跳过门槛的许可证。

## 未决事项与更新责任

事实冲突由更直接、同范围、更新的证据解决；合同语义由合同 owner 解决；外部许可/数据外发由法律、数据和安全负责人解决。下次校准应先对照本轮 SHA、工作区基线和 CI head；维护者可按新证据增量更新，而不是覆盖本快照。
