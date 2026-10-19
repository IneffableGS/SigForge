# 测试、CI、安全、依赖与运维准备度

> **DRAFT — NOT APPROVED — AUDIT OUTPUT**

## 目的和证据基线

报告当前已观察到的 CI/治理门、依赖及执行边界风险。基线：`master` / `139eef6ea6acc46680540503c587b11ab99b99c9`。原始 CI 状态取自既有审计对 GitHub Actions job/log 的只读读取；本轮没有重新调用 Actions、下载日志或运行本地测试。详细 node IDs 与错误现象见旧 [CI-ROOT-CAUSE-REGISTER.md](../system-wide-audit-2026-10-10/CI-ROOT-CAUSE-REGISTER.md)。

## CI 与质量门现状

### 已核对事实

- 最近观测的 master CI run `37876304091` 和 Governance run `37876304122` 均对应当前 HEAD，并于 2026-10-09 失败；旧审计查询时未发现更晚 master run。
- Linux `test (3.11)` / job `113645611423` 与 `test (3.12)` / job `113645611434` 在 `Run tests with coverage` 失败。各报告 `89 failed / 7802 passed / 35 skipped / 11 deselected`，失败 node ID 集合相同（3.12 另有 1 warning）。
- 89 个失败 node 按既有取证归为 7 大症状类、20 个登记簇：HEAD 缺 authority/intent/submission 模块 25；研究工件/basis/WIP 数据 7；universe 缺失 19；外网 Binance metadata 3；decision/provenance/evaluation identity 14；P5 continuity 1；其他行为/集成断言 20。症状簇不是已证明的独立根因数。
- Windows 3.11、`live-mvp-hard-gate`、`gitleaks` job 通过；它们只证明各自 job 范围，不能抵消 Linux test、dependency-audit 或 Governance 失败。
- Governance report 有 `contracts -> layer7_evolution` 的新 architecture boundary violation，severity `BLOCK`；finding 已确认，但触发 import/file 与责任 owner 未确认。
- Governance 同时显示 P5 2026-08-31 至 2026-09-03 chain 缺失并 `FAIL_CLOSED`，要求新的 human-approved day-0 chain。不得回填/伪造历史。
- Vulture 列的 23 项 dead-code WARN 在该子检查中不是失败根因，不构成删除代码的证据。

### 依赖与环境

- `pyproject.toml` 声明 Python `>=3.11` 和范围依赖；旧审计对 workflow/install 配置的限定检查未找到项目 lock/constraints 文件。
- dependency-audit 解析出 `multidict 6.7.1`（经 `ccxt>=4.0`）并报告 `CVE-2026-104874`，建议修复版本 `6.9.1`。这是扫描报告事实；本轮没有做运行时可利用性分析或确认当前最新解析版本。
- 依赖范围缺少统一 lock 使环境可重放性不足；具体后果/漂移概率是风险推断，锁格式、更新周期和兼容策略需依赖维护者决定。
- 不应以忽略 CVE、扩大 allowlist、一次性 workflow override 或跳过扫描来消除红灯。

## CI 失败如何处理（顺序建议）

1. 固定失败 run/job/log 为只读证据；将两个 Python matrix 的重复 node IDs 去重，保留 Python 差异。
2. 将 HEAD 缺源模块、缺测试输入、universe 资源、实时网络、identity/provenance、P5 及其余行为断言分别分派 owner；有不确定根因时先在获批开发任务中逐簇复现。
3. 不把本地 WIP source/universe/工件当作 CI 前提；若产品合同要求资源，决定受版本控制的合法 fixture、data artifact 拉取或正确 fail-closed 期望。
4. 对外网 metadata tests 分成 deterministic fixture/unit 与明确授权的 integration job；保留足够的真实连接覆盖，不让普通 CI 随机依赖实时交易所。
5. 定位 Governance 违规 source file 与 boundary contract，修正所属层依赖；P5 的历史缺链交由 continuity owner/审批人决定是否开新的 day-0，不改既有日期。
6. 由维护者明确选择 pip lock/constraints 流程，并在 Python/OS 矩阵以同一解析执行审计。
7. 新变更在单独获批的实现任务中运行定向测试→全量相关门→远程同 SHA CI；本审计不执行这些操作。

## 安全与执行风险

- 静态 UI/API 不是纯只读：现有 UI/API surface 包括 trade/pending/confirm 等操作路径。页面“只是 dashboard”的假设不成立。
- 旧架构审计注意到 API auth middleware 对 `/ui` 一类前缀有公开路径例外；公开静态 UI 和可变 API 应分开审查。此处不推断敏感 API 已可匿名访问，也未本轮做浏览器/路由鉴权测试。
- 应核验每个有副作用 endpoint 的认证、授权、owner、scope、幂等、CSRF/重放、审计记录与二次 identity read；前端隐藏按钮不能作为访问控制。
- Secrets/API key 不能写入日志、模型 prompt 或无授权服务。密钥隔离、rotation、错误路径和账户权限的全套演练 `NOT_CHECKED`。
- C06/C07/C08、HITL、risk limit、venue readiness、OMS reconciliation 和人工批准是执行保护，不得为 CI/演示方便 mock 掉生产权限语义。
- 旧审计静态看到 Layer 7 `EvolutionService` 配置缺省 `optimizer_dry_run=False`、`optimizer_auto_apply=True`，以及 legacy outcome 达阈值时可调用写 regime weights 的 optimizer 路径。这构成配置/副作用治理风险；是否从生产入口可达、当前运行状态与任何实际配置修改均 `NOT_CHECKED`，不能描述为已发生自动生产变更。需由 evolution/ops owner 核实入口、部署配置和授权。
- 本轮未执行 live preflight、venue request、testnet 或真仓命令。

## 建议的验收门（未授权实施）

- 同 SHA Linux/Windows、Python 3.11/3.12 的 required jobs 全通过，dependency scanner 干净且依赖版本策略可复现。
- Governance architecture violation 有路径级归因并按正式边界解决；P5 continuity 有审批后的合法 disposition。
- CI fixture 与 integration/network job 分层且稳定，失败日志可定位真实因果，测试保留拒绝/安全边界。
- 关键 API auth 正/负权限测试，OMS authority/risk/HITL 的 no-bypass、identity drift、幂等、reconcile、恢复路径 tests。
- 任何可自动写入配置的 optimizer 被明确授权、关闭默认危险路径或实现审批/审计/回滚；实际选择由 owner 决定。
- Live readiness/交易运营另需独立授权与人类批准，不可从本报告派生。

## 未检查与责任

未运行本地测试/build/lint/扫描/服务；未做完整威胁模型、load、恢复或实际 API auth 测试；未验证 optimizer 当前运行态。仓库维护者/CI owner 负责 CI 和依赖，architecture owner 负责层边界，security/API owner 负责访问控制，evolution/ops/production owner 负责自动写与交易保护。后续证据需原样记录 run ID、commit、job、时间和环境。
