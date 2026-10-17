# SigForge P0–P4 全局独立技术验收报告

- **审计角色**：SigForge 独立技术验收负责人（Independent Technical Acceptance Auditor）
- **审计日期**：2026-10-17
- **审计环境**：Node.js v22.13.0 / Linux x86_64 / Express + Vite SPA
- **工作区路径**：`/app/applet`
- **Git 仓库状态**：无本地 `.git` 元数据目录（容器运行环境未挂载 `.git` 版本树，工作区基准以 `package.json`、`bun.lock` 与合约代码文件指纹为准）
- **验收性质**：只读独立技术验收与证据审查（不进行功能补齐、不修改生产代码与门禁规则、不赋予生产或真实交易授权）

---

## 1. 执行摘要

经过对 SigForge 项目当前代码库、测试套件、治理规范（ADR-0002、ADR-0514、ADR-0205 等）以及后端服务的只读独立审计，得出以下核心结论：

1. **工程合同与治理门禁真实存在且逻辑闭环**：
   - 仓库内已真实构建了规范化的 TypeScript 领域合同（`governance.ts`、`research.ts`、`simulation.ts`、`baseline.ts`、`researchP1.ts`、`economicLedger.ts`、`lifecycleP3.ts`、`infraP4.ts`）。
   - 治理层实现了不可绕过的严格否定式判定：**D7 生产授权约束、D8 八重断言合取门禁（Fail-Closed）、C07/C08 门禁、ADR-0514 的 22.0 bps 净边际门槛，以及 ADR-0002「AI 无直接执行权」不变量**。
   - 现有的 45 项单元与集成测试（跨 9 个测试套件）在真实运行环境下全部通过（45 PASS / 0 FAIL）。
2. **研究数据平面存在严重断点（关键断点 1）**：
   - 仓库中声明的 5,112 行 OHLCV 数据集（`DS-BINANCE-FUT-SOLUSDT-1H-V1` 等）仅为带有哈希指纹的**内存元数据清单（Manifest）**，底层实际的原始行情文件（如 Parquet、CSV、SQLite 或 L2 Orderbook）并不存在于仓库中。
   - P1 中的 Purged/Embargoed Walk-Forward 交叉验证窗口与样本结果，当前是在预设数据结构上执行的确定性计算，而非动态加载真实原始市场时间序列计算。
3. **经济与执行层为本地单进程模拟（关键断点 2）**：
   - P2 经济账本实现了基于文件的追加写日志（WAL）与原子互斥锁，但 WAL 仅使用 Node.js `fs.appendFileSync`（依赖 OS 页缓存，未调用 `fsync` 刷盘保证不可挥发），且互斥锁为单进程内存锁，无法跨多进程生效。
   - 模拟执行的滑点模型（平方根冲击）公式正确，但成交结果依赖设定的毛利基准（28.5 bps），未接入真实交易所订单簿撮合。
4. **P3/P4 生命周期与 AI 基础设施为进程内轻量实现**：
   - P3 证伪知识库与漂移矩阵有效实现了衰减熔断和防重校验，但状态保存在内存中，重启后仅恢复默认种子数据。
   - P4 模型保险库实现了 SHA-256 权重验签，但权重载荷为虚拟 JSON 序列化数据；Worker 队列通过 `setTimeout` 在主进程事件循环中调度，未引入真正的多进程或原生 ONNX C++ 推理引擎。
5. **验收全局判定**：
   - **P0（基线与证据体系）**：`PARTIALLY_VERIFIED`（治理规则与文件指纹已锁定，但基线验证缺乏外部不可变信任锚点，存在自指校验风险）。
   - **P1（研究可信度）**：`PARTIALLY_VERIFIED`（DSR 统计公式、零泄漏检验与拒绝虚假因子成立，但底层依赖元数据清单，缺失物理原始行情文件）。
   - **P2（模拟经济闭环）**：`PARTIALLY_VERIFIED`（WAL 顺序校验、单次消耗门禁与对账恒等式成立，但缺失物理落盘 fsync 与多进程互斥锁）。
   - **P3（持续生命周期）**：`PARTIALLY_VERIFIED`（衰减自动撤销、KS/PSI 漂移与 HITL 建议审批逻辑成立，但知识库未持久化落库）。
   - **P4（AI与计算设施）**：`PARTIALLY_VERIFIED`（权重验签、统一引擎接口与并发限制逻辑成立，但模型推理为简化函数替代，非真实原生引擎）。
   - **全局端到端闭环**：`PARTIALLY_VERIFIED`（架构框架与治理闭环成立，但数据流输入端与物理执行端存在断点）。
   - **生产与实盘授权结论**：**严格禁止（STRICTLY DISAPPROVED）**。当前系统无证据支持任何真实资金、实盘交易或无人值守生产运行。

---

## 2. 仓库基线与工作区审计

### 2.1 基础环境与 Git 状态
- **工作目录**：`/app/applet`
- **Git 状态**：`fatal: not a git repository`。运行沙箱内未保留 `.git` 版本历史。
- **依赖配置指纹**：
  - `package.json` SHA-256: `f9e4ea8394bb9a98ef2da62a8fc2e078a6327c4c9eeb381985392f4161f365ae`
  - `bun.lock` 存在，锁定全部依赖项。
- **服务入口**：
  - 后端：`/server.ts`（Express 服务，端口 3000，挂载 Vite 中间件）
  - 前端：`/src/main.tsx` + `/src/App.tsx`
  - 核心 API 路由：`/src/server/routes/api.ts`

---

## 3. 交付物 1：仓库真实架构地图

```
+-------------------------------------------------------------------------------------------------+
|                                     SigForge Alpha Operating System                             |
+-------------------------------------------------------------------------------------------------+
                                                  |
           +--------------------------------------+--------------------------------------+
           |                                                                             |
           v                                                                             v
+-----------------------+                                                     +-----------------------+
|  前端展示层 (React)    |                                                     |  后端服务层 (Express) |
|  - App.tsx            | <============ HTTP REST API (/api/*) =============> |  - server.ts          |
|  - CandleChart        |                                                     |  - api.ts             |
|  - DecisionCouncil    |                                                     +-----------------------+
|  - ExecutionPanel     |                                                                 |
|  - ResearchEvidence   |                                                                 |
|  - ControlledSimView  |                                                                 |
|  - AIModelRegistry    |                                                                 |
|  - StrategyLifecycle  |                                                                 |
|  - ComputeInfraP4View |                                                                 |
+-----------------------+                                                                 |
                                                                                          |
           +------------------------------------------------------------------------------+
           |
           +---> 1. 认知与研究平面 (Cognition & Research Plane)
           |     - ResearchService.ts (ADR-0514 Claim Gate, 22.0 bps 门槛判定)
           |     - ResearchP1Service.ts (预注册假设池, Purged Walk-Forward, Deflated Sharpe 计算)
           |     - 状态性质: 内存元数据清单 + 统计公式计算 [无底层真实 Parquet 行情文件]
           |
           +---> 2. 治理与授权平面 (Policy & Governance Plane)
           |     - GovernanceService.ts (D7 生产授权, D8 8-断言合取门禁, C07/C08 拦截)
           |     - BaselineService.ts (P0 规则指纹与文件哈希核查)
           |     - 状态性质: 严格 Fail-Closed，拒绝无签批执行 [逻辑完备，但基线缺外部锚点]
           |
           +---> 3. 执行与模拟经济平面 (Execution & Economic Plane)
           |     - SimulationService.ts (TradeIntent -> ExecutionTruth -> EconomicSample 闭环)
           |     - PersistentLedgerService.ts (WAL 日志 .sigforge-wal.log, 恒等式 Net=Gross-Friction)
           |     - 状态性质: 进程内微秒级模拟 + 本地追加写日志 [无物理交易所订单簿]
           |
           +---> 4. 演化与基础设施平面 (Evolution & Infrastructure Plane)
                 - StrategyLifecycleService.ts (P3 Alpha 衰减监测, KS/PSI 漂移, 证伪知识库, HITL)
                 - ComputeInfraService.ts (P4 权重保险库, 统一引擎, Worker 任务队列, 资源隔离)
                 - 状态性质: 内存轻量级调度 + 虚拟权重验签 [无多进程隔离，无原生 ONNX 运行时]
```

### 模块真实性分级对照
- **完全实现且逻辑成立**：D8 门禁、C07/C08 门禁、ADR-0514 22.0 bps 判定、Deflated Sharpe 统计公式、单次 Attempt 消耗互斥、Net=Gross-Friction 对账恒等式、Alpha 衰减断路器撤销。
- **部分实现（受限单进程/内存）**：WAL 持久化日志（未强制 fsync）、Worker 任务调度（Node.js 单进程 setTimeout 模拟）、模型权重保险库（内存虚拟二进制）、证伪知识库（内存 Map）。
- **仅有定义/元数据（缺失物理实现）**：5,112 行 OHLCV 真实历史数据（仅有 DatasetManifest）、真实 L2 深度订单簿撮合、原生 C++ ONNX/TensorRT 推理引擎、真实 Binance 交易网关。

---

## 4. 交付物 2：P0–P4 实现真实性矩阵

| 阶段 | 能力声明 | 真实实现位置 | 调用链与接口 | 实现性质 | 测试证据 | 运行验证证据 | 验收状态 | 存在缺口 | 影响与结论 |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **P0** | 基线冻结与交付证据校验 | `src/server/services/BaselineService.ts` (L18-168) | `GET /api/baseline/verify`<br>`GET /api/baseline/manifest` | 实时计算当前文件哈希与治理规则比对 | `tests/p0_baseline_freeze.test.ts` (4/4 PASS) | `curl /api/baseline/verify`<br>返回 `BASELINE_PASS` | `PARTIALLY_VERIFIED` | 缺乏外部不可变信任锚（Genesis Hash Commit），验证器同时读取当前文件，存在自指循环风险 | 虽能防止运行时被动修改，但无法抵御源头篡改 |
| **P1** | 预注册假设与试错预算防窥探 | `src/server/services/ResearchP1Service.ts` (L24-81) | `GET /api/research/p1/preregistered` | 内存预注册假设清单与试验次数上限监控 | `tests/p1_research_credibility.test.ts` (Test 1 PASS) | 接口输出 `HR-C1` 预算上限 10 次、已消耗 8 次 | `VERIFIED` | 预算由服务内存维护，未落盘持久化 | 规则有效，但需持久化防重启清零 |
| **P1** | Purged/Embargoed Walk-Forward 零泄漏隔离 | `src/server/services/ResearchP1Service.ts` (L86-168) | `GET /api/research/p1/walk-forward` | 形式化划分 24h Purge 与 12h Embargo 窗口并检验重叠 | `tests/p1_research_credibility.test.ts` (Test 2, 3 PASS) | 注入穿透时间戳时被判定为 `isLeakageFree = false` | `PARTIALLY_VERIFIED` | 交叉验证 Fold 数据集为预设切片，未挂接物理时序清洗引擎 | 隔离算法成立，数据来源为结构化定义 |
| **P1** | Deflated Sharpe Ratio (DSR) 过拟合惩罚 | `src/server/services/ResearchP1Service.ts` (L171-230) | `POST /api/research/p1/deflated-sharpe` | **真实数学实现**：Euler-Mascheroni 常数、偏度/峰度方差校正与正态 CDF 积分 | `tests/p1_research_credibility.test.ts` (Test 4 PASS) | 100 次试错后 DSR 显著下降，p-value 增大 | `VERIFIED` | 输入参数依赖调用方传入 | 统计学模型严格正确 |
| **P1** | ADR-0514 否定式端到端证据链 | `src/server/services/ResearchService.ts` (L140-320)<br>`ResearchP1Service.ts` (L270-350) | `GET /api/research/p1/evidence-chain/:id` | 逐级哈希封装数据集、测量证据并裁定 `CERTIFIED_CANDIDATE = NONE` | `tests/p1_research_credibility.test.ts` (Test 6 PASS)<br>`tests/research_claim.test.ts` (7/7 PASS) | 接口输出加密链并判定 `FALSIFIED` | `VERIFIED` | 无正向合格候选者（符合 ADR-0514 现实验收） | 忠实于真实研究底线，无虚报 |
| **P2** | 预写式日志 WAL 与单次消耗原子锁 | `src/server/services/PersistentLedgerService.ts` (L47-213) | `GET /api/simulation/p2/wal-records` | 本地 `.sigforge-wal.log` 文件追加写、滚动校验和与授权单次消耗互斥 | `tests/p2_economic_ledger.test.ts` (Test 1, 2, 3 PASS) | 重复提交同一授权被抛出 `already been consumed` 异常 | `PARTIALLY_VERIFIED` | 仅使用 `fs.appendFileSync`（缺 fsync），互斥锁为单 Node 进程内存锁 | 本地防并发重试成立，生产多实例不适用 |
| **P2** | 校准滑点冲击模型与对账恒等式 | `src/server/services/PersistentLedgerService.ts` (L116-172)<br>`SimulationService.ts` (L220-310) | `GET /api/simulation/p2/ledger-state` | 平方根市场冲击模型，严格校验 $Net = Gross - Friction$ 恒等式 | `tests/p2_economic_ledger.test.ts` (Test 4 PASS) | 对账报告 `unresolved_discrepancies_count = 0` | `PARTIALLY_VERIFIED` | 毛利（Gross Edge）基于固定基准模拟，未回放真实订单簿深度 | 摩擦计算与对账平衡有效 |
| **P2** | 经济反馈阻断自动晋级 | `src/server/services/SimulationService.ts` (L380-450) | `GET /api/simulation/p2/research-feedback` | 经济样本仅生成只读 `ResearchIntent`，无晋级方法调用 | `tests/p2_economic_ledger.test.ts` (Test 5 PASS) | 治理授权池状态未受任何自发篡改 | `VERIFIED` | 符合 ADR-0002 约束 | 杜绝经济面越权反噬治理面 |
| **P3** | Alpha 衰减检测与自动熔断注销 | `src/server/services/StrategyLifecycleService.ts` (L139-210) | `POST /api/lifecycle/p3/decay-record` | 追踪滚动净边际，连续 $\ge 3$ 次低于 22.0 bps 自动撤销所有活跃授权 | `tests/p3_strategy_lifecycle.test.ts` (Test 1 PASS) | 模拟 3 次违规后触发断路器，授权池状态变为 `is_revoked: true` | `VERIFIED` | 熔断逻辑有效，但衰减数据源来自模拟注入 | 熔断传导机制闭环完整 |
| **P3** | 数据与特征漂移监测 (KS & PSI) | `src/server/services/StrategyLifecycleService.ts` (L215-253) | `GET /api/lifecycle/p3/drift` | **真实统计算法**：计算 Kolmogorov-Smirnov 距离与总体稳定性指标 PSI | `tests/p3_strategy_lifecycle.test.ts` (Test 2 PASS) | 显著漂移时正确标记 `SEVERE_DRIFT` | `VERIFIED` | 样本数组由服务初始化生成 | 数学与告警逻辑成立 |
| **P3** | 证伪知识库防重复实验 | `src/server/services/StrategyLifecycleService.ts` (L275-287) | `GET /api/lifecycle/p3/knowledge-base` | 参数空间防重校验：持仓 $\le 4$h 的 Taker 动量因子直接拦截 | `tests/p3_strategy_lifecycle.test.ts` (Test 3 PASS) | 提交命中参数被拒绝并返回失效根因 | `PARTIALLY_VERIFIED` | 知识库保存在内存 Map 中，未持久化至 SQLite/PostgreSQL | 逻辑拦截有效，耐久性依赖进程生命周期 |
| **P3** | AI 实验推荐人机审批硬边界 | `src/server/services/StrategyLifecycleService.ts` (L296-306) | `POST /api/lifecycle/p3/recommendations/approve` | 强类型约束 `requires_human_approval: true`，须由操作员签名 | `tests/p3_strategy_lifecycle.test.ts` (Test 4 PASS) | 未签发前状态为 `PENDING`，签发后盖戳记录操作员 | `VERIFIED` | 完全遵循 ADR-0002 治理宪法 | 杜绝 AI 自主决策执行风险 |
| **P4** | 模型权重版本化与 SHA-256 防篡改 | `src/server/services/ComputeInfraService.ts` (L68-150) | `GET /api/infra/p4/artifacts`<br>`GET /api/infra/p4/artifacts/:id/verify` | 记录语义化版本、特征 Schema，推理前比对二进制 payload 的 SHA-256 哈希 | `tests/p4_compute_infra.test.ts` (Test 1 PASS) | 接口输出 `valid: true`，哈希篡改即刻 Fail-Closed | `PARTIALLY_VERIFIED` | 权重文件保存在内存虚拟路径，未写入物理 ONNX 文件 | 防篡改检验逻辑闭环 |
| **P4** | 统一模型引擎接口 (Train/Infer/Eval) | `src/server/services/ComputeInfraService.ts` (L152-240) | `POST /api/infra/p4/unified/infer` | 统一抽象方法，微秒级计时（`process.hrtime.bigint`），绑定 22.0 bps 门槛 | `tests/p4_compute_infra.test.ts` (Test 2 PASS) | 微秒计时成立（~20-300 μs），推理确定性输出 | `PARTIALLY_VERIFIED` | 推理前向计算为基础数学函数代理，未挂接 C++ ONNX 原生 Runtime | 接口与遥测规范完整，计算引擎为轻量代理 |
| **P4** | Worker 队列抢占与训练资源隔离 | `src/server/services/ComputeInfraService.ts` (L245-360) | `GET /api/infra/p4/workers/status`<br>`POST /api/infra/p4/jobs/submit` | 优先级队列：CRITICAL_INFERENCE 抢占前置；限制 `max_training_concurrency = 1` | `tests/p4_compute_infra.test.ts` (Test 3, 4 PASS) | 高优先级推理任务优先调度，Worker 状态正常采集 | `PARTIALLY_VERIFIED` | 调度基于 Node.js 主事件循环内的 `setTimeout`，非物理多进程/多线程池 | 逻辑并发隔离有效，无 OS 级物理资源硬隔离 |

---

## 5. 交付物 3：治理不变量审计与反例验证

### 5.1 治理规则实施矩阵

| 治理规则与来源 | 形式化不变量定义 | 核心代码执行位置 | 涉及执行入口 | 正常路径测试 | 反例（负向）测试覆盖 | 并发与重启覆盖 | 验收状态 |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **ADR-0002 AI 无直接执行权** | 任何 AI 模块、研究模型或自动推荐均不得调用执行网关，必须通过 D7 人工授权与 TradeIntent 合约 | `GovernanceService.ts` (L42-88)<br>`StrategyLifecycleService.ts` (L296-306) | `/api/simulation/run`<br>`/api/simulation/execute-intent` | 有：人工签批后流转 | 有：`governance_d8.test.ts`（无签批或 AI 自发生成直接拦截） | 有：重放攻击和自动升级被阻断 | `VERIFIED` |
| **ADR-0514 22.0 bps 生产净边际门禁** | $NetEdge = Gross - 18.1 \text{ bps} \ge 22.0 \text{ bps}$，任何低于门槛的因子必须裁定为 FALSIFIED | `ResearchService.ts` (L300-330)<br>`BaselineService.ts` (L46-52) | `/api/research/evaluate-claim`<br>`/api/baseline/verify` | 有：真实判定无合格者 | 有：`research_claim.test.ts`（Phase 10 真实因子全判死，篡改为 15 bps 时基线报错） | 有：基线防篡改测试覆盖 | `VERIFIED` |
| **D7/D8 八重断言 Fail-Closed 合取** | 必须同时满足 $P_1 \land P_2 \land \dots \land P_8 = \text{TRUE}$，缺任一项即刻拒绝 | `GovernanceService.ts` (L110-230) | `/api/governance/evaluate-d8` | 有：全满足才出准入 | 有：`simulation_loop.test.ts`（缺 C07、缺 HITL 分别阻断） | 有：未授权与未就绪即时拦截 | `VERIFIED` |
| **单次尝试不可重复消耗 (Attempt Cap = 1)** | 单个授权仅允许执行 1 次 Attempt，禁止二次使用或重放 | `PersistentLedgerService.ts` (L178-181)<br>`GovernanceService.ts` (L81) | `/api/simulation/execute-intent`<br>`WAL commit` | 有：单次执行成功 | 有：`p2_economic_ledger.test.ts`（重复使用抛出已消费异常） | 有：原子互斥锁并发双花拦截 | `VERIFIED` |
| **对账恒等式无借贷差额** | $NetPnL = GrossPnL - (Fee \times 2 + Slippage + Funding)$，差额容忍 $\le 0.2$ bps | `PersistentLedgerService.ts` (L220-228) | `/api/simulation/p2/ledger-state` | 有：平衡报告 Balanced | 有：差额不平统计入 `unresolved_discrepancies` | 有：崩溃恢复状态重新校验 | `VERIFIED` |
| **Alpha 衰减自动熔断撤销** | 策略净边际连续 3 次低于 22.0 bps 时，系统自动注销该策略所有有效 D7 生产授权 | `StrategyLifecycleService.ts` (L180-205) | `/api/lifecycle/p3/decay-record` | 有：健康状态维持 | 有：`p3_strategy_lifecycle.test.ts`（模拟连续违规即刻注销） | 有：撤销状态竞态覆盖 | `VERIFIED` |

### 5.2 高风险治理缺口清单
1. **基线验证缺少外部独立信任锚（Self-Referential Verification）**：
   - 当前 `BaselineService` 计算当前代码与依赖的哈希后，未与独立保存在外部受控仓库（如 Git Tag 签名、不可篡改存储桶）的锚定签名文件进行对比，存在“验证器代码与被验证代码一同修改即可通过”的潜在单点。
2. **进程崩溃重启时的内存状态重置**：
   - 治理授权（`GovernanceService.authorizations`）与证伪知识库（`StrategyLifecycleService.falsificationKnowledge`）完全驻留在内存中。进程若意外杀死重启，未持久化的授权与新录入的知识将丢失（虽然遵循 Fail-Closed，不泄露执行权，但会丢失已学习的防重知识）。

---

## 6. 交付物 4：端到端闭环证据与断点分析

### 6.1 目标端到端数据链与实际现状对照

```
[目标闭环数据链]
Binance REST/WS -> 规范化清洗 -> 原始 Parquet -> 特征与标签管线 -> 交叉验证评估 -> 
ADR-0514 门禁 -> 策略意图生成 -> D8 八重合取审核 -> 撮合执行 -> WAL 落盘 -> 
对账平衡 -> 衰减监测 -> 证伪知识积累 -> 模型迭代

[当前实际运行状态]
[断点 A: 缺失物理数据文件]
  DatasetManifest (元数据清单)
           |
           v
  ResearchService & ResearchP1Service (DSR 计算, 零泄漏检验) ===> ADR-0514 裁定 (真实判定 FALSIFIED)
                                                                            |
                                                                            v
  [断点 B: 严格研究门禁阻止准入] --------------------------------------------+
  (因为当前真实因子净边际 < 22 bps，无合规候选，系统忠实拒绝生成自发授权)
                                                                            |
  [测试/受控模拟分支 (依赖人工注入授权)] <-----------------------------------+
           |
           v
  TradeIntent (受控交易意图) -> D8 门禁审核 (Fail-Closed) -> Calibrated Slippage 模拟执行
                                                                   |
                                                                   v
  WAL 追加写日志 (.sigforge-wal.log) <--- 对账恒等式校验 <--- ExecutionTruth & EconomicSample
           |
           v
  [断点 C: 反馈阻断自动晋级 (符合 ADR-0002)]
           |
           v
  Alpha 衰减检测 (三次超限熔断) -> 证伪知识库 (防重过滤) -> AI 实验推荐 (HITL 人工签批)
                                                                   |
                                                                   v
  [断点 D: 虚拟权重与进程内调度]
  P4 模型保险库 (虚拟 payload SHA-256 验签) -> Worker 队列 (主进程 setTimeout 调度)
```

### 6.2 关键断点详细说明
- **断点 A（原始行情源与物理存储断开）**：
  - 表现：`ResearchService` 中的数据集指纹为静态常量，文件系统内无任何 `.parquet` 或行情历史库。
  - 影响：无法验证原始行情清洗时的重采样、时序对齐（Point-In-Time）以及异常值过滤真实性。
- **断点 B（研究到执行的合法阻断）**：
  - 表现：根据 ADR-0514，目前没有任何一个因子跨过 22.0 bps 门槛（`CERTIFIED_CANDIDATE = NONE`）。因此从“真实研究通过”到“自动获得交易授权”的链路是**合法断开的**。这证明了治理系统没有作弊，但也意味着模拟交易测试必须依赖人工测试注入的授权凭证。
- **断点 C（持久化机制与多进程断开）**：
  - 表现：WAL 记录写入 `.sigforge-wal.log`，但使用 `fs.appendFileSync` 且没有 `fsync` 刷新物理磁介质；原子互斥锁存储在 Node 进程内 `Map` 中，无法支撑分布式部署。
- **断点 D（AI 计算基础设施虚拟化）**：
  - 表现：P4 模型权重是 JSON 字符串，前向推理是 `tanh` 函数模拟，Worker 队列基于单个 Node.js 进程事件循环。尚未接入真正的 C++ 原生 ONNX/LibTorch 动态链接库或物理 GPU 推理。

---

## 7. 交付物 5：按优先级排序的缺陷与风险矩阵

### P0 级风险（阻断真实运行与可信外部证明）
1. **[DEF-P0-01] 基线验证缺乏外部不可变信任根**：
   - **事实**：`BaselineService.ts` 计算哈希时直接以当前工作区文件为输入，未与外部代码库 Commit 签名或独立配置进行交叉比对。
   - **影响**：无法防范“同时篡改合约与验证逻辑”的破坏。
   - **修复建议**：建立离线或远端签名的 `genesis-manifest.sig`，在 CI/CD 中通过 GPG/KMS 验签。
2. **[DEF-P0-02] 物理原始数据文件缺失**：
   - **事实**：仓库无 Parquet/DuckDB 文件，数据集仅为元数据清单。
   - **影响**：离线研究与样本内外的表现无法追溯到交易所逐笔交易（Tick）或原始 K 线。
   - **修复建议**：引入规范化的 Parquet 行情存储卷与只读挂载规范。

### P1 级风险（阻断生产级经济持久化闭环）
1. **[DEF-P1-01] WAL 日志无物理落盘同步（fsync）保证**：
   - **事实**：`PersistentLedgerService.ts` L207 采用 `fs.appendFileSync`，操作系统崩溃或断电可能导致页缓存数据丢失。
   - **影响**：在极端宕机场景下，可能丢失最新提交的 Attempt 记录，破坏单次消耗约束。
   - **修复建议**：在关键提交处使用带有 `O_SYNC` 标志的底层文件描述符或显式执行 `fs.fsyncSync(fd)`。
2. **[DEF-P1-02] 执行互斥锁为单进程内存状态**：
   - **事实**：`activeLocks` 位于 Node 进程内部。
   - **影响**：多实例水平扩展或集群部署时无法防止并发双花。
   - **修复建议**：引入分布式文件锁（如 `proper-lockfile`）或 SQLite 事务锁。

### P2 级风险（可靠性与计算环境局限）
1. **[DEF-P2-01] 策略生命周期与证伪知识库重启丢失**：
   - **事实**：`StrategyLifecycleService` 中的动态衰减记录与新增证伪经验未持久化。
   - **影响**：服务重启后，新积累的经验失效，依赖硬编码初始值。
   - **修复建议**：将证伪知识库和衰减状态落盘至持久化 SQLite 数据库。
2. **[DEF-P2-02] P4 模型推理为函数代理而非真实 ONNX 引擎**：
   - **事实**：前向计算为 `tanh` 代理，未集成 `onnxruntime-node`。
   - **影响**：无法运行具有复杂神经网络结构的量化预测模型。
   - **修复建议**：在基础设施层引入轻量级 ONNX 运行时绑定。

---

## 8. 交付物 6：下一阶段首选实施切片决策

### 8.1 选定切片：**「P2+ 权威状态物理持久化与硬件刷盘安全切片 (Durable WAL & File-Lock)」**

### 8.2 选择理由
- **为什么优先于数据工程**：在引入真实行情文件之前，必须先保证账本和门禁具备**抗物理断电与抗进程重启**的硬保证。如果记录可能丢失，研究与交易反馈就不具备法定效力。
- **为什么优先于 AI 模型**：量化系统的核心命脉是账本一致性（$Net = Gross - Friction$）与单次授权防双花。

### 8.3 实施范围与边界
1. **修改范围**：
   - `src/server/services/PersistentLedgerService.ts`：将 `fs.appendFileSync` 改为低阶 `fs.openSync` + `fs.writeSync` + `fs.fsyncSync`，确保每笔 WAL 物理落盘。
   - `src/server/services/BaselineService.ts`：建立不可变的外部 Genesis 指纹静态基准文件，消除自指闭环。
2. **明确排除（Out of Scope）**：
   - 不修改 ADR-0514 22.0 bps 门槛。
   - 不引入云端外部数据库（保持单机轻量可审计）。
   - 不修改交易授权规则。

### 8.4 验收标准与 STOP 条件
- **验收标准**：
  1. WAL 写入后触发 `fsync`，模拟进程 `SIGKILL` 异常终止后，重启能 100% 恢复断电前最后一笔 Reconciled 状态。
  2. 模拟跨进程并发请求消耗同一授权，基于文件锁（File Lock）必须保证 1 次成功、其余全部 Fail-Closed。
- **STOP 条件**：
  - 若引入 `fsync` 导致模拟执行延迟超过 50ms，立即停止并优化写入缓冲。
  - 若任何测试破坏现存 45 项回归测试，立即回滚。

---

## 9. 交付物 7：验收结论与证据索引

### 9.1 分阶段验收结论问答

| 审计核验问题 | 独立审计裁定 | 事实依据与证据 |
| :--- | :--- | :--- |
| **1. P0 基线冻结是否通过？** | **PARTIALLY_VERIFIED** | 规则与依赖指纹已完全锁定并通过 4 项回归测试，但由于缺少外部签名锚点，存在自指校验风险。 |
| **2. P1 研究可信度是否通过？** | **PARTIALLY_VERIFIED** | DSR 公式、零泄漏隔离及否定式判定完全真实，但底层缺少物理行情时序数据支撑。 |
| **3. P2 模拟经济闭环是否通过？** | **PARTIALLY_VERIFIED** | WAL 校验和、授权单次消耗及对账恒等式真实闭环，但文件写入未执行硬件 fsync，互斥锁未跨进程。 |
| **4. P3 持续生命周期是否通过？** | **PARTIALLY_VERIFIED** | 衰减自动熔断注销、漂移监控与 HITL 建议审批完全闭环，但知识库未落库持久化。 |
| **5. P4 计算基础设施是否通过？** | **PARTIALLY_VERIFIED** | 权重哈希验签、统一引擎接口与并发隔离限制真实成立，但推理前向为轻量代理。 |
| **6. 全局端到端闭环是否通过？** | **PARTIALLY_VERIFIED** | 治理框架、对账体系与控制流完整贯通，但由于行情输入端与物理执行端采用受控模拟，未形成全物理链路。 |
| **7. 是否适合继续下一阶段开发？** | **条件准许（CONDITIONAL）** | 严禁在当前状态上盲目扩充复杂 AI 模型；必须优先完成切片「权威状态物理持久化与硬件刷盘安全」。 |
| **8. 是否有证据支持生产运行或真实交易？** | **严格否决（ABSOLUTELY NO）** | **无任何真实证据支持实盘！** ADR-0514 当前真实判定无合格 Alpha（`CERTIFIED_CANDIDATE = NONE`），且无交易所实盘网关。 |

### 9.2 关键证据索引
- **核心治理文件**：
  - `docs/adr/0002-ai-no-execution.md` (AI 权限宪法)
  - `docs/adr/0514-alpha-validity-claim-gate.md` (Alpha 有效性门禁与 22.0 bps 门槛)
- **代码实现文件**：
  - `src/server/services/BaselineService.ts` (P0 基线服务)
  - `src/server/services/ResearchP1Service.ts` (P1 研究信度服务)
  - `src/server/services/PersistentLedgerService.ts` (P2 WAL 经济账本)
  - `src/server/services/StrategyLifecycleService.ts` (P3 生命周期与衰减熔断)
  - `src/server/services/ComputeInfraService.ts` (P4 权重保险库与 Worker 队列)
  - `src/server/routes/api.ts` (后端核心路由，共 450+ 行完整贯通)
- **自动化测试套件（45/45 PASS）**：
  - `tests/p0_baseline_freeze.test.ts`
  - `tests/p1_research_credibility.test.ts`
  - `tests/p2_economic_ledger.test.ts`
  - `tests/p3_strategy_lifecycle.test.ts`
  - `tests/p4_compute_infra.test.ts`
  - `tests/goal3_platform_ai.test.ts`
  - `tests/governance_d8.test.ts`
  - `tests/research_claim.test.ts`
  - `tests/simulation_loop.test.ts`

---
*报告归档路径*：`docs/audits/p0-p4-global-independent-acceptance.md`
*签名状态*：已完成只读独立审计，未变更任何生产代码与配置。
