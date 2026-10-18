# SigForge 分阶段架构演进路线图 (Architecture Evolution Roadmap)

> **版本**：v1.0.0  
> **制定基准**：基于 2026-10-18 全局架构审查与目标架构提议  
> **核心原则**：安全加固先行、小步增量验证、零大爆炸重构、单向依赖解耦、全流程可回滚  

---

## 阶段演进总览

```mermaid
gantt
    title SigForge 系统演进路线规划
    dateFormat  YYYY-MM-DD
    section Phase 0 (安全与精度)
    修复执行绕过与接入 Decimal 精度引擎        :active, p0, 2026-10-19, 3d
    section Phase 1 (市场扩展)
    Binance 全量合约候选池与数据层基础设施    :p1, after p0, 5d
    section Phase 2 (真实认知)
    后端真实 L1-L4 流水线与独立 Symbol 决策   :p2, after p1, 7d
    section Phase 3 (界面与通知)
    前端 5 大工作台重构与 Email/飞书通知系统 :p3, after p2, 6d
    section Phase 4 (模型实验)
    Kronos / Chronos 时序基础模型基准测试    :p4, after p3, 8d
    section Phase 5 (CLI 与闭环)
    原生 'sf' 终端工具链与端到端模拟实盘闭环  :p5, after p4, 5d
```

---

## Phase 0：紧急安全闭环与 Binance 精度修复（安全基石）

### 0.1 目标
1. 彻底修补实盘下单直接透传 `/api/binance/order` 绕过 C07/C08/D8 治理门禁的致命安全漏洞；
2. 接入 Binance 官方 `exchangeInfo` 过滤器，替换所有硬编码的 `toFixed` 截断，消灭交易所拒单。

### 0.2 具体范围
- 后端重构 `/api/binance/order` 路由：必须接受合法的 `intent_id` 和经过治理签名的 `hitl_approval_token`，强制校验 `GovernanceService.evaluateC08_D8`；
- 构建 `src/server/services/DecimalPrecisionEngine.ts`：实现基于 Decimal 的 `stepSize` 数量向下截取（Round Down）与 `tickSize` 价格对齐；
- 接入 Binance `/fapi/v1/exchangeInfo`，本地内存缓存合约规格，为所有下单请求提供权威步长标准；
- 移除前端硬编码的 API Key/Secret 输入弹窗（改为服务端 `.env` 凭证注入）。

### 0.3 前置依赖
- 既有单元测试套件全部通过（45/45）；
- Node.js `decimal.js` 依赖安装。

### 0.4 影响文件与模块
- `src/server/routes/api.ts`（改造 `/api/binance/order`）
- `src/server/services/BinanceService.ts`（增加 `getExchangeInfo()` 与精度对齐）
- `src/server/services/DecimalPrecisionEngine.ts`（新建）
- `src/context/SigForgeContext.tsx`（修正 `approveIntent` 调用链）
- `src/components/ExecutionPanel.tsx`（移除前端敏感 API Key 输入框）
- `tests/precision_engine.test.ts`（新建单元测试）

### 0.5 风险与防范
- **风险**：严格的 D8 门禁接入后，若无 D7 授权，实盘下单将 100% 拒绝。
- **防范**：这是系统设计的原本意图（Fail-Closed）；在前端 Execution 面板提供清晰的“无有效 D7 授权，实盘执行已安全拦截”警示横幅。

### 0.6 验收条件
- `npm test` 保持 100% 通过，且新增精度测试用例全部通过；
- 向 `/api/binance/order` 发起伪造请求时，接口返回 HTTP 403 并记录 C08 拒绝审计日志；
- DOGE, PEPE, SOL 等不同步长资产的下单数量 100% 严格符合 stepSize。

### 0.7 回滚策略
- 采用特性开关 `FLAG_ENFORCE_STRICT_D8_GATE`；若出现误拦截，可通过环境变量一键回退到受保护的 Paper 模式。

### 0.8 人工授权要求
- **需要人工授权**：修改实盘下单鉴权规则需经架构师确认。

---

## Phase 1：扩大全量 Binance 合约候选池与数据基础设施

### 1.1 目标
从硬编码的 6 个币种扩展至覆盖 Binance USDⓈ-M 市场的全部活跃合约（~300+ 个），并建立 6 层漏斗筛选体系。

### 1.2 具体范围
- 构建 `src/server/services/BinanceMetadataRegistry.ts`：
  - 定时轮询 `https://fapi.binance.com/fapi/v1/exchangeInfo`；
  - 维护全市场合约生命周期字典（上市、可交易、暂停交易、下架）；
  - 维护动态过滤池：Pool 0（全量）→ Pool 1（可交易）→ Pool 2（流动性合格，24h 成交额 > 10M USDT）→ Pool 4（关注池）；
- 前端 Symbol 选择器由写死 6 个按钮升级为带搜索、成交额排序、分类标签的高性能下拉虚拟滚动列表；
- 淘汰前端 `DEFAULT_SNAPSHOTS` 假数据字典，当币种无数据时明确显示 `NO_DATA` / `UNAVAILABLE`，严禁伪造。

### 1.3 前置依赖
- Phase 0 完成并通过验收。

### 1.4 影响文件与模块
- `src/server/services/BinanceMetadataRegistry.ts`（新建）
- `src/types/index.ts`（将 `MarketSymbol` 由固定联合类型扩展为 `string` 规范化类型）
- `src/components/Header.tsx`（升级 Universe 资产选择组件）
- `src/context/SigForgeContext.tsx`（移除 `DEFAULT_SNAPSHOTS`）
- `src/server/routes/api.ts`（新增 `/api/market/symbols` 与 `/api/market/contracts` 端点）

### 1.5 风险与防范
- **风险**：全市场 300+ 币种若全量并发拉取 K 线会导致 Binance REST 频率限制（Rate Limit 429）。
- **防范**：严格采用按需加载（On-Demand Ingestion），仅对用户在 UI 激活选中的币种拉取高频 K 线；全局仅拉取轻量级的 `fapi/v1/ticker/24hr` 批量接口。

### 1.6 验收条件
- 用户可在前端搜索并切换任意 Binance 官方永续合约（如 SUI, AVAX, NEAR, LINK）；
- 接口能自动识别并过滤已下架或暂停交易的合约；
- 在断网状态下，前端明确提示数据脱机，不再凭空生成伪造 K 线。

### 1.7 回退方案
- 若元数据同步失败，自动降级读取本地缓存的 `config/canonical_contracts.json` 离线字典。

### 1.8 人工授权要求
- **无需人工授权**（纯只读数据层扩展）。

---

## Phase 2：重构真实 L1–L4 认知流水线与 Symbol 独立决策

### 2.1 目标
彻底淘汰前端 `SigForgeContext.tsx` 中的 `setTimeout` + `Math.random()` 模拟，在后端实现真正的特征提取、基线预测与多智能体独立合议。

### 2.2 具体范围
- **后端新建 `src/server/services/CognitionPipelineService.ts`**：
  - **L1 因子引擎**：基于真实 K 线计算真实 EMA20/50、ATR、RSI、资金费率偏离度、现货/合约基差；
  - **L2 预测引擎**：集成统计动量、均值回归基线模型，输出未来 1h/4h 预期收益（bps）；
  - **L3 市场状态检测器**：基于 ATR 百分位与真实涨跌幅度严格判定 `trending` / `ranging` / `high_volatility` / `event_risk`；
  - **L4 决策合议席位**：
    - 4 个 Agent 席位根据不同维度的真实特征进行打分，而非全盘使用同一分数；
    - 引入置信度拒绝机制（当信号冲突度极高或特征数据缺失时，主动拒绝产生方向，输出 `NO_ACTION` / `OBSERVE_ONLY`）；
- 前端 `runAnalysis` 改为请求 `/api/cognition/analyze?symbol=XXX`，展示真实的后端计算耗时与特征快照哈希。

### 2.3 前置依赖
- Phase 1 全量行情数据接入完成。

### 2.4 影响文件与模块
- `src/server/services/CognitionPipelineService.ts`（新建）
- `src/server/routes/api.ts`（暴露 `/api/cognition/analyze` 路由）
- `src/context/SigForgeContext.tsx`（移除 `Math.random` 扰动逻辑，对接真实 API）
- `src/components/DecisionCouncil.tsx`（展示真实的特征支撑与拒绝决策状态）
- `tests/cognition_pipeline.test.ts`（新建单元测试，覆盖 4 类市场状态判定）

### 2.5 风险与防范
- **风险**：真实计算指标可能导致在震荡市中大部分时间输出 `NEUTRAL`，导致没有连续的交易交易信号。
- **防范**：这是量化交易的科学事实。在 UI 上明确标注文明理由：“市场处于震荡无趋势状态，风控模型建议观望（OBSERVE_ONLY）”。

### 2.6 验收条件
- 对同一 Symbol 的多次分析在相同数据输入下产生 100% 确定性的分值（零随机数）；
- 切换不同 Symbol（如 BTC vs DOGE）产生完全不同的特征理由、分值与建议杠杆；
- 单元测试覆盖率达标。

### 2.7 回退方案
- 保留计算管道降级开关，当外部数据异常时快速回退到只读观察模式。

### 2.8 人工授权要求
- **无需人工授权**。

---

## Phase 3：前端 5 大专业工作台重构与 Email / 飞书通知系统

### 3.1 目标
1. 废除 9 个割裂 Tab，聚合为 5 大高密度全功能工作台；
2. 构建企业级统一通知系统，支持 Email（SMTP）与飞书机器人 Webhook，所有规则由前端开关配置。

### 3.2 具体范围
- **前端工作台重构**：
  - `Trading & OMS Cockpit`（交易驾驶舱：图表 + 真实行情 + L4 合议 + 执行面板一体化）；
  - `Research & Hypothesis Lab`（假设全生命周期与 ADR-0514 记分牌）；
  - `Models & Compute Engine`（模型版本、工件完整性与 Worker 监控）；
  - `Governance & Audit Center`（D7 授权看板与密码学全景审计日志）；
  - `Settings & Channel Center`（连接诊断、通知配置与密钥脱敏管理）；
- **后端新建 `src/server/services/NotificationService.ts`**：
  - 支持标准 SMTP 邮件发送（带 HTML 研报模板）；
  - 支持飞书自定义机器人 Webhook 发送（富文本卡片）；
  - 具备 5 分钟告警聚合（防通知风暴）与敏感凭证脱敏处理；
  - 暴露配置保存、查询与测试发送 REST 接口。

### 3.3 前置依赖
- Phase 2 完成。

### 3.4 影响文件与模块
- `src/App.tsx` 与 `src/components/Header.tsx`（更新路由与布局结构）
- `src/components/workbenches/*`（整理与重构工作台组件）
- `src/server/services/NotificationService.ts`（新建）
- `src/server/routes/api.ts`（新增 `/api/notifications/config` 与 `/api/notifications/test`）
- `tests/notification_service.test.ts`（新建测试，模拟 SMTP 与 Webhook 投递）

### 3.5 风险与防范
- **风险**：前端重构可能破坏既有组件功能；通知配置泄露密码。
- **防范**：组件迁移采用模块包裹方式，逐步重构；密码字段只允许写入，返回前端时强制脱敏为 `********`。

### 3.6 验收条件
- 界面在 1920x1080 与常见笔记本分辨率下无横向滚动条，信息密度高，层级清晰；
- 在 Settings 页面配置飞书 Webhook 后，点击“测试发送”，飞书群能成功收到卡片消息；
- 触发 Kill Switch 时，系统在 1 秒内自动向配置渠道发送高危告警。

### 3.7 回退方案
- 前端保留旧 Tab 布局分支，可一键切换展示。

### 3.8 人工授权要求
- **需要人工授权**：测试或配置真实邮件 SMTP 账户与飞书机器人 Webhook 地址需由用户在界面显式操作。

---

## Phase 4：Kronos 与 Chronos 时序基础模型实验与基准测试

### 4.1 目标
在离线研究平面引入 AAAI 2026 金融时序模型 **Kronos** 与轻量模型 **Chronos-Bolt**，建立严格的 Walk-Forward 滚动验证与 22 bps 门禁测试。

### 4.2 具体范围
- 搭建时序基础模型评测基准套件（Benchmark Suite）：
  - 数据集：Binance BTC/ETH/SOL 过去 180 天 1h/4h 历史 K 线；
  - 严格切分：Train (100d) → Val (30d) → Purged OOS (50d)；
- 评测指标：RankIC、IC_IR、MAE、Directional Accuracy（方向准确率）、以及在扣除 18.1 bps 基础交易摩擦后的真实 Net Edge；
- 撰写完整的模型复现与评测证据报告，归档于 `docs/research/`；
- 将表现最优的离线模型导出为 ONNX 格式，注册至 `ComputeInfraService`。

### 4.3 前置依赖
- Python / PyTorch 或 ONNX Runtime 环境支持；
- Phase 0–3 基础设施稳定运行。

### 4.4 影响文件与模块
- `src/server/services/ModelRegistryService.ts`（登记模型工件与真实 SHA-256）
- `src/server/services/ComputeInfraService.ts`（提供轻量推理入口）
- `docs/research/timeseries_benchmark_report.md`（新建评测报告）

### 4.5 风险与防范
- **风险**：大模型预测结果过拟合，样本外净优势无法突破 22.0 bps。
- **防范**：恪守 ADR-0514 宪法，若经评测其净收益不足 22 bps，坚决判定为 `FALSIFIED`，绝不放行进入生产策略候选池。

### 4.6 验收条件
- 产出可复现的评测研报，包含确切的代码版本指纹与数据集校验和；
- 证明模型在未见过的 OOS 数据上是否具备稳定的统计超额收益。

### 4.7 回退方案
- 若模型引入失败或推理开销过重，保持现有基于微观因子的规则/轻量 ML 基线，不影响系统运转。

### 4.8 人工授权要求
- **无需人工授权**（纯离线研究实验）。

---

## Phase 5：原生 'sf' 终端工具链交付与端到端模拟实盘闭环

### 5.1 目标
1. 提供终端原生的极简 CLI 工具（`sf analyze`, `sf ops-gate`, `sf status`）；
2. 打通完整的受控模拟交易与实盘回放闭环。

### 5.2 具体范围
- 在 `package.json` 注册 `bin` 字段，提供可执行脚本 `bin/sf`：
  - 基于 Node.js 直接调用后端服务接口，无需打开浏览器即可在终端查看 Symbol 分析报告；
  - 提供 `sf analyze <symbol>`、`sf gate status`、`sf risk kill` 等短指令；
  - 支持终端 Shell 自动补全脚本（Bash / Zsh）；
- 端到端贯通：
  - 行情进入 → 因子提取 → 模型预测 → L4 合议 → TradeIntent → D7 校验 → HITL 批准 → OMS 模拟撮合 → 写入 WAL 账本 → 更新 AlphaScorecard。

### 5.3 前置依赖
- Phase 0 至 Phase 4 全部通过验收。

### 5.4 影响文件与模块
- `bin/sf`（新建原生可执行入口）
- `package.json`（配置 bin 映射）
- `src/cli/*`（CLI 命令解析与格式化工具）
- `tests/e2e_full_loop.test.ts`（新建端到端全链路自动化集成测试）

### 5.5 风险与防范
- **风险**：CLI 命名冲突（如系统中存在其他 `sf` 工具）。
- **防范**：同时支持全称 `sigforge` 与短名称 `sf`，安装时提供冲突检测。

### 5.6 验收条件
- 在终端输入 `sf analyze BTC/USDT`，能在 1 秒内输出结构化彩色终端研报；
- 全链路 E2E 测试自动化跑通整个生命周期，WAL 账本完整记录每一次状态变迁。

### 5.7 回退方案
- 随时可通过 npm link / unlink 卸载全局命令，不破坏现有系统。

### 5.8 人工授权要求
- **需要人工授权**：首次在用户系统配置全局环境变量与软链接时需确认。

---
*路线图归档完毕。*
