> `DRAFT — NOT APPROVED — PHASE 1 AUDIT OUTPUT`

# Target Architecture and Minimum Closed Loop — 2026-10-13

## 架构形态判定

**模块化单体(现状,维持)** —— 7 层门控管线 + application 编排层,合同脊柱(TradeIntent→Policy→OMS)已固化;无需微服务化。按需独立进程仅限:未来 freqtrade 类外部执行适配器(ADR-0005,可替换)与模型推理服务(DEV-23,延期)。

## 目标架构(14 域,全部有既有实现或合同)

| 域 | 现状 | 缺口 |
|---|---|---|
| Domain/Contracts | 完整(sha256 指纹/canonical payload 体系) | — |
| Research/Evidence | 契约+producer+binding 完整 | 真实研究运行(HD-06) |
| Qualification/Certification | 完整(fail-closed) | 合格输入 |
| Production Authority | M06 gate(Plan A)+registry 完整 | HD-07/08/09 签署、真实 grant |
| StrategyDecision/TradeIntent | coordinator+C06 adapter 完整 | 真实上下文(HD-07/08) |
| Policy/Risk/HITL | C07/C08/pipeline 完整(Frozen) | D8 消费点(DEV-12) |
| OMS/Exchange | Frozen,功能完整 | 授权后使用 |
| Execution Truth | Frozen(ETAS) | 真实运行 |
| Economic Evaluation | boundary/store WIP(B 线验证) | G-20 verifier(HD-10) |
| Data Ingestion/Registry | 既有 | 采集授权 |
| Model Adapter | 未建 | DEV-23(HD-17) |
| Persistence/Observability | DecisionLedger/audit 存在 | D8 消费点接入 |
| API | 只读路由存在(partial) | HD-16 |
| Read-only Frontend | 静态 UI 存在(partial) | HD-16 |

## 最小可信闭环(Minimum Viable Closed Loop)

**阶段 MV-1(离线确定性,全部门禁逻辑):**
Research 合成输入 → Evidence → Qualification → Candidate → Certification → Authority(签署后) → StrategyDecision → TradeIntent → Policy/Risk/HITL → 隔离 OMS(faux exchange)→ 可追溯 ExecutionTruth → EconomicSample(合成 fill)→ Evaluation → ResearchIntent[n+1]
**状态:代码路径已全部存在且 153 项测试覆盖核心段;正向全通已在 coordinator 级打通(60 样本)。**

**阶段 MV-2(真实研究数据,C 级):**
HD-06 真实 slice → 真实 Evidence/Qualification/Certification → 同链路重放(需 HD-01..06)。

**阶段 MV-3(受控模拟交易,B→C 级):**
HD-15 隔离 OMS 仿真 → 真实执行语义验证(需 HD-15+G-09)。

**阶段 MV-4(生产边界,需正式授权):**
production caller + venue(明确不在第一阶段)。

## 离线 vs 需真实/审批分类

| 步骤 | 离线确定性可先行 | 需真实数据/审批 |
|---|---|---|
| Research→Certification | ✓(合成) | 真实数据=HD-06 |
| Authority→StrategyDecision | ✓(适配完成) | 签署+真实数据 |
| TradeIntent→HITL→隔离OMS | ✓ | HD-15 |
| ExecutionTruth→EconomicSample | ✗(需真实 fill) | venue+G-20 |
| Evaluation→Research[n+1] | ✓(pending 存储) | HD-10..14 |
