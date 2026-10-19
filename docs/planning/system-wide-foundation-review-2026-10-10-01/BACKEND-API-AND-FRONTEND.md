# 后端 API 与前端配套审计

> **DRAFT — NOT APPROVED — AUDIT OUTPUT**

## 目的与基线

审查已有 UI/API 的真实能力和权威生命周期可观察性差距。本轮未启动 FastAPI、未打开浏览器、未运行 auth/UI tests。静态路由与 UI 请求细节复用 `ARCHITECTURE-AND-FRONTEND.md` 的 2026-10-10 核验快照，未在本轮重新逐路由执行访问控制测试。

## 当前实现事实

- 有轻量静态页面：`src/sigforge/ui/static/index.html`、`app.js`、`styles.css`；FastAPI 挂载静态 UI 并提供 `/ui/config`。
- 页面/API 请求覆盖分析、K 线、symbol/universe、factor、alpha、PnL、positions，以及 `trade/pending/confirm` 等路径。故当前不是只读 dashboard。
- API 有 health、metrics、认证 middleware 等能力；存在认证机制不代表所有 route 的资源/角色/操作权限已验证。
- 前端未确认有 canonical `ResearchRun → Evidence → Qualification → Candidate → Certification → Authority → Decision → ExecutionTruth` timeline。
- 既有审计中没有确认该 UI bundle 的直接回归测试，也未实际运行服务或浏览器。

## 主要风险

1. **权威状态投影缺失**：若前端自行拼接多个旧接口或推导资格，很容易出现状态不一致；必须由 canonical owner 在后端提供有 identity 的 DTO。
2. **查询与副作用边界混淆**：`trade/*` 路径需要逐条授权和审计；隐藏按钮不是安全控制。
3. **未知态展示**：缺来源、过期或服务失败应显示 UNKNOWN/INSUFFICIENT 与 reason，不能渲染为绿色成功。
4. **身份漂移/缓存**：run、用户、decision、pending approval 和数据对象必须由后端校验；不得信任浏览器传来的 `PASS` 或 ID 组合。
5. **未验证的 UI 常见边界**：权限不足、空数据、超时、重复提交、过期状态、刷新、错误恢复、键盘/屏幕阅读器与小屏幕行为均未检查。

## 推荐的第一阶段只读切片（建议）

先定义并实现后端只读生命周期查询 contract，再做一页 `ResearchRun → Evidence → Qualification` 页面：

- 后端是唯一状态 owner，返回 `run_id`、requirement/unit/lock/dataset/evidence identity、status/source、timestamp 和拒绝/unknown reason。
- 无权访问应按 API auth contract 拒绝；无数据、identity 缺失、状态未知、后端错误应区分显示。
- UI 只呈现权威 DTO，不计算 eligibility，也没有交易、授权、策略激活或修改功能。
- 测试覆盖正确 ID lineage、交叉身份拒绝、空结果、权限不足、未知态和 API error；UI 保留易访问的状态文本。
- API 权限、scope、是否对非授权用户暴露策略/市场数据由 API/security owner 批准，不能借前端功能需求反向放宽权限。

后续 Candidate/Certification/Authority/OMS 页面各自等候对应 canonical 状态和敏感数据合同。实盘操作、策略自动激活、AI 对话控制和预测触发订单不属于第一阶段。

## 未确认 / 责任

只读生命周期 DTO、认证/授权角色、用户与账户隔离、UI framework/test conventions、当前 bundle 的 auth/CSRF 行为、可访问性都未充分核验。API owner 定义 DTO/权限；每个领域 owner 定义状态与身份；前端 owner 按现存 UI 约定做呈现；Security owner 检查读写边界。本文为方案，不是前端实现授权。

相关文档：[状态权威审计](CONTRACT-AND-STATE-AUTHORITY-AUDIT.md)、[问题登记](ISSUE-REGISTER.md)、旧 [架构与前端盘点](../system-wide-audit-2026-10-10/ARCHITECTURE-AND-FRONTEND.md)。后续由 API/security/domain owners 依据批准合同更新。
