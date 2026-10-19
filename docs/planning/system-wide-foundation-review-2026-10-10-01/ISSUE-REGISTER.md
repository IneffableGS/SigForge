# 问题、风险与缺口登记册

> **DRAFT — NOT APPROVED — AUDIT OUTPUT**
>
> 目的：把审计发现整理成可追踪风险及验收条件。基线：`master` / `139eef6ea6acc46680540503c587b11ab99b99c9`，2026-10-10。授权边界：仅登记问题，不授权修复/运行。来源：[本轮方法与范围](AUDIT-METHODOLOGY.md)、[上一轮校准](../system-wide-audit-2026-10-10/AUDIT-CALIBRATION.md)、[CI 根因登记](../system-wide-audit-2026-10-10/CI-ROOT-CAUSE-REGISTER.md)。影响因果、WIP owner 和部分根因仍 UNKNOWN；issue owner 仅建议由各行所列领域负责人认领。

## 评级说明

- **严重性**：`Critical` 表示已有证据显示可能无授权执行/严重破坏权威边界；`High` 表示阻塞关键路径或使关键结果不可信；`Medium` 表示重要但可独立延期；`Low` 表示局部质量/效率。
- **置信度**：指问题事实，不是根因或影响的概率。`Confirmed`、`Supported`、`Insufficient` 分开使用。
- 本登记册不把问题直接变成修复授权。建议验收只描述未来可验证的解除条件。

## 优先风险

| ID | 严重性 / 置信度 | 问题及证据 | 关键路径影响 | 依赖/owner | 可验收的解除条件 |
|---|---|---|---|---|---|
| SF-CI-001 | High / Confirmed | 同 SHA Linux Python 3.11/3.12 job 各有 89 个失败 node；无更晚成功记录的旧审计快照。 | 不能用远程质量门确认当前 master 可回归；多个研究/执行 contract 断言失败。 | CI 与对应测试 owner。 | 单独修复/处置失败簇后，同 SHA 的所有 required jobs 在支持矩阵通过，失败原因可追溯；不得 skip/弱化断言。 |
| SF-GOV-001 | High / Confirmed finding; owner/root source unknown | Governance 报 `contracts -> layer7_evolution` boundary violation，BLOCK；具体违规 source 尚未定位。 | 架构层边界质量门失败。 | architecture/contract owner。 | 原始 finding 有源文件/依赖边与 owner 归因；按批准方向解决且治理通过。 |
| SF-P5-001 | High / Confirmed missing chain; remediation needs approval | Governance 报告 2026-08-31 至 2026-09-03 P5 chain 缺失，并 `FAIL_CLOSED`，要求新的 human-approved day-0。 | Continuity readiness 不能通过；禁止回填历史。 | P5 owner 与审批人。 | 有明确审批的新链起点和可审计连续性证明；历史仍零改动。 |
| SF-RESEARCH-001 | High / Supported; current slice unknown | 当前 H03 one-time request 为 `NOT APPROVED — BLOCKED` 且来源不合法；一般获批非保护 slice 是否存在为 `INSUFFICIENT_EVIDENCE`。实现或 dirty WIP 不等于当前 run。 | 研究到 Evidence/Qualification 主链无合法输入闭环证据。 | Research/data owner 与人工审批。 | 获批非保护 input，精确 requirement/unit/dataset/lock/run 身份一致，运行结果可复现到资格判断。 |
| SF-E2E-001 | High / Supported | 没有当前 clean HEAD 全周期运行证据；旧矩阵多个阶段是 `PARTIAL` / `IMPLEMENTED_NOT_RUN`。 | 无法证明从 research 到 execution/economic feedback 可运行。 | 各阶段 owner；前序闭环依赖 CI 与合法输入。 | 每个阶段独立证明、保存来源/身份/状态；授权生产阶段单独做权限与人工批准验证。 |
| SF-WIP-001 | High / Confirmed snapshot; ownership unknown | 有 28 tracked dirty modifications 和 242 untracked paths；包含源代码、合同、测试、配置及研究工件。 | HEAD/WIP/CI 事实易混淆，误提交/误引用可能污染身份与合同判断。 | 文件作者/维护者逐项认领；审计者无权猜 owner。 | 每个路径由 owner 明确归属/审批，且提交边界分离；历史/数据不被清理。 |
| SF-IDENTITY-001 | High / Supported | CI 多簇涉及 authority、Decision ID、research provenance、evaluation identity；代码/WIP 边界与合同消费者需校验。 | 可能让资格/生产决定失去可审计 lineage；当前具体根因须逐簇确认。 | Research/Certification/Production owner。 | producer/consumer 正负路径以 canonical IDs、hash、来源、时间和生命周期做合约验收；fail-closed cases 通过。 |
| SF-DATA-001 | High / Supported; runtime unknown | CI 缺研究工件和 19 个 universe 资源失败；有本地 WIP 数据工件 identity 不一致案例；依赖锁缺失。 | 研究结果、资格和 CI 可重现性不可靠。 | Data/Research/CI owner。 | 固定受版本控制或可验证拉取的数据快照，identity/fingerprint 自洽；clean环境可重算且无 lookahead。 |
| SF-DEP-001 | High / Confirmed scanner finding; runtime impact not assessed | `multidict 6.7.1` / `CVE-2026-104874` 由 `ccxt>=4.0` 解析，scanner 给出 `6.9.1` 修复版本；无 lock/constraints 证据。 | 依赖安全扫描失败，解析可重复性弱。 | 依赖维护者；须同时维护 Python/OS 矩阵。 | 采取批准的依赖锁定策略，在所有支持环境解析到已修复版本且审计无此 advisory；不忽略漏洞。 |
| SF-API-001 | High risk / Supported surface; auth exploitability unknown | UI 请求 trade/pending/confirm 等有副作用路由；`/ui` 相关公开 auth 前缀曾被静态审计注意。未做本轮路由权限测试。 | UI/API 有敏感状态或操作时，错误授权会造成执行/泄露风险。 | API/Security/Production owner。 | 路由级角色、scope、身份重读、重放/CSRF、审计和负向 auth tests 证明仅授权操作可进入 Pipeline。 |
| SF-OPS-001 | High potential impact / Supported static config; production reach unknown | Layer 7 optimizer 静态默认 `optimizer_dry_run=False` 与 `optimizer_auto_apply=True`，legacy outcome 路径存在写 regime weights 的路径。 | 若路径部署可达且无人审查，可能触发持久配置变更；是否实际生产可达未知。 | Evolution/ops owner。 | 清楚记录入口、部署配置、authorizer、审计/回滚和 fail-safe defaults；以受控测试证明未授权不能写入。 |
| SF-UI-001 | Medium / Supported | 缺少已验证的 canonical lifecycle read API/UI timeline；现 UI 偏分析/市场/交易操作。 | 人员难以理解 Research/Qualification/Authority 真实状态，易自行拼接推导。 | API/UI、domain owners。 | 第一阶段只读 API/UI 从 canonical stores 返回 ID/source/status/reason，并测试 unknown/error/auth。 |
| SF-EVAL-001 | Medium / Supported; architecture semantics open | 有 M24 EvaluationFinding→ResearchIntent 适配器和旧 Evaluation/Reflection 路径；未发现生产 caller。 | 回流可能未接线，或重复 Evaluation 概念日后混淆 owner。 | Evaluation/Evolution/Research owner。 | 决定唯一职责图和持久化 owner；若接线，明确身份来源、审查与 canonical admission，避免 adapter 自写副作用。 |
| SF-MODEL-001 | Medium / Confirmed not evaluated here | 有模型 adapter/外部候选，不存在本轮同输入公平、可复现的比较和许可/成本实测。 | 提前采用会带来数据外发、依赖、许可、成本和结果可比性风险。 | Research/model/data/security/legal owners。 | 先有合法可重现数据与基线，批准评估范围，再完成离线对照和license/privacy review；不默认模型依赖。 |

## 问题簇与非根因声明

89 个 CI failed node 不是 89 个独立根因；20 个登记簇同样不是已证明的根因总数。错误现象需在未来 IMPLEMENT 任务中对照完整 traceback、fixture、正式合同和 owner 逐项重现。本轮不改测试预期、不调整 skip、不补造 universe/fingerprint、不回填历史。

治理的 23 个 vulture warning 不是 CI job 失败根因；不能借其直接删代码。生产风险标记不说明发生过未授权执行、实际数据损坏或自动生产改配置。

## 可独立先行与依赖

- 可并行只读澄清：API route auth inventory、模型官方许可复核、architecture violation 原始 source 定位、untracked path owner 认领。
- 阻塞代码切片：CI 基线恢复，合法 Research 输入与身份决定。
- 生产路径必须等待：有效 canonical research/evidence/qualification/authority，D7/C06/C07/C08 与生产 human approval；venue/testnet 独立授权。
- 无需提前启动：模型部署、实盘 dashboard、optimizer auto-apply、全仓死代码清理。

更新责任：各 owner 只更新自己可决定的 issue，并附 SHA、证据与验收结果。审计维护者更新聚合状态；无证据的 issue 留在 UNKNOWN。
