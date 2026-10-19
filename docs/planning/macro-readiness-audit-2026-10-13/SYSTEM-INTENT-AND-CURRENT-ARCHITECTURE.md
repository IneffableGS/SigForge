> `DRAFT — NOT APPROVED — PHASE 1 AUDIT OUTPUT`

# System Intent and Current Architecture — 2026-10-13

## A. 已批准的长期不变量(Constitution,`docs/architecture/constitution.md`)

1. 身份:AI Native 加密量化操作系统(感知→研究→信号→决策→治理→受控执行→进化→CLI)。
2. 三条硬边界:AI 永不直达下单;外部执行器永不成为大脑;研究/分析行情与执行环境分离(ADR-0006)。
3. 合同脊柱:所有可交易路径必须 `TradeIntent → Policy → OMS/Execution`;TradeIntent ≠ Order。
4. 双轨纪律:Analyze 为生产主路径;Workflow 为实验旁路,parity 前不得写 live OrderCommand(ADR-0009)。
5. 裁决顺序:Accepted ADR > Constitution > 设计文档 > Blueprint > 旧 docs。

## B. 有真实批准证据的架构决策(摘选)

- ADR-0001(AI Native 身份)、ADR-0005(外部执行器适配器)、ADR-0006(环境分离)、ADR-0007(Policy 三层)、ADR-0009(双轨);
- DEC-CERTAUTH-2026-09-16(certification provenance 单一信任根);
- 2026-09 治理路线图采纳(Human Gate 2026-09-14,Phase A–J);
- 本会话用户决策:HD-07/08/09 方案 A(A/A/A,意向已表达、签署待补);E2 Frozen Zone 最小实现(已实施)。

## C. 当前实际实现事实(源码/测试核验)

### 主线链路与状态

| 链路段 | 实现事实 | 测试证据 | 缺口 |
|---|---|---|---|
| Research→Evidence | EvidenceIdentityV1/EvidencePackage/produce_bound_evidence_package 存在;identity/package 为**不同指纹**(by design) | evidence_binding 套件 33 passed | 真实研究运行未发生(HD-06 未决) |
| Qualification | QualificationResult/Store 存在 | 套件覆盖 | 同上 |
| Candidate→Certification | form_candidate/evaluate_certification 存在 | vs01 套件 | 需合格上游输入 |
| Production Authority | M06 gate(Plan A binding-based lineage)+ProductionStrategyAuthority.grant/resolve | lineage gate 6 + m06 5 + m07 13 passed | 真实 grant 未发生(G-05) |
| StrategyDecision | coordinator(唯一编排入口)+ producer(校验先行)+ Store(write/find_by_id) | 153 套件含正向全通(fixture 级) | 真实数据流(HD-07/08 签署)|
| TradeIntent/Policy/Risk/HITL | C06 adapter/C07 gate/C08 authority/pipeline 风控/审批链存在(production_auto_confirm_forbidden 等) | m07/consumer 套件 | D8 生产消费点缺(DEV-12) |
| OMS/Execution | layer5(Frozen Zone)OMS/exchange 适配器 | 既有 | 本轮未触 |
| ExecutionTruth/EconomicSample | ExecutionTruthStartup/EconomicSample 契约存在 | G-20 verifier 缺(DEV-16) | 真实 fill 未发生 |
| Evaluation→Research[n+1] | boundary/store WIP(B 线验证 27 项) | B 线套件 | HD-10..14 未决 |

### Frozen Zone(保护中)

`layer5_execution/`、`core/config/`、`core/secrets/`、`cli/live_preflight.py`、`cli/small_live.py`、`soak_demo/`——本轮唯一授权变更:E2 的 3 个 exchange 文件(`fetch_total_balance_usdt`)。

### 测试规模

tests/ 下 **1058** 个 test 文件;本会话验证的 A/B 核心 18 文件 153 passed。

## D. 历史/DRAFT(非当前权威)

- `docs/architecture/SigForge_Target_Architecture.md`(2026-07-18 Design Draft,旧主线);
- 各 VS-02x 重建审计(DRAFT);
- `docs/planning/system-wide-audit-2026-10-10/`(2026-10-10 快照,CI AUDIT_REPORTED)。

## E. 未决/待验证

HD-01..06/10..18 决策;D8 生产消费点;G-20 verifier;真实研究证据;CI 远端现状。
