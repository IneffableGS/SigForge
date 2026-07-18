# WP-0.5 Engine Boundary Map Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 落地十一引擎边界图（现状主包 + Responsible/Forbidden）与 ADR-0006（分析行情与执行环境分离）。

**Architecture:** Map 为查阅主表；ADR-0006 裁决分析主网原则；指针对齐 Language Pack / Constitution。

**Tech Stack:** Markdown；对照 Blueprint §2.2、Language Pack §4、`src/sigforge` 顶层包。

**Spec:** `docs/superpowers/specs/2026-07-18-wp05-engine-boundary-design.md`

## Global Constraints

- 仅 markdown；禁止修改 `src/` 或包搬迁
- 映射到主包级，不穷尽子文件
- 十一引擎一行不少；含红线依赖边与差距附录
- ADR-0006 六节齐全，Status=Accepted
- 权威：Accepted ADR > Map / Charter / spine > Language Pack > Blueprint

---

## File Structure

| 文件 | 职责 |
|---|---|
| `docs/architecture/engine-boundary-map.md` | 十一引擎映射主表 |
| `docs/adr/0006-analysis-vs-execution-env.md` | 分析 vs 执行环境 |
| `docs/adr/README.md` | 0006 → Accepted |
| `docs/architecture/ubiquitous-language.md` | §4 指针 |
| `docs/architecture/constitution.md` | 硬边界 #3 指针 |

---

### Task 1: Engine Boundary Map

**Files:**
- Create: `docs/architecture/engine-boundary-map.md`

- [ ] **Step 1: 创建 Map**

写入完整内容（引擎表不可删行）：

```markdown
# Engine Boundary Map

> **类型:** 引擎边界图  
> **日期:** 2026-07-18  
> **裁决:** Accepted ADR > 本图 / Charter / spine > Language Pack > Blueprint > 旧 docs  
> **相关:** ADR-0002、ADR-0005、ADR-0006、ADR-0007

## 1. 目的

将 Blueprint 十一引擎映射到现状主包，标明 Responsible / Forbidden，登记差距。Phase 0 **不**搬迁代码。

## 2. 十一引擎映射

| Engine | 平面 | 现状主包 | Responsible | Forbidden |
|---|---|---|---|---|
| CLI Engine | Control | `cli/`、`application/`（入口用例） | 触发用例、展示结果 | 不拥有业务真相；不直连 Broker 绕过 Policy |
| Data Engine | Cognition | `layer1_data/`、`layer0_universe/` | MarketSnapshot、数据质量、血统输入 | 不发布 OrderCommand；不决策下单 |
| Research Engine | Cognition | `layer3_research/`、`layer3_scenario/` | ResearchReport / AgentEvidence | 不直达执行 / OMS |
| AI Engine | Cognition | `layer4_decision/`、`intelligence/`、`layer6_memory/` | 合议与 TradeIntent 提出 | 不调用 Broker（ADR-0002） |
| Signal Engine | Cognition | `layer2_factor/`、`layer2_forecast/`、`layer2_graph/` | SignalBundle / 评分信号 | 用散文替代合同；直接下单 |
| Risk Engine | Policy | `layer5_execution/risk/` | Hard Risk 预检与否决 | 直连交易所；冒充 Approval |
| Portfolio Engine | Policy | 目标一等公民；现状碎片含 `layer4_decision/agents/portfolio_manager.py` 等 | 组合约束 / 配置目标 | Agent 建议当已执行配置；直连交易所 |
| OMS Engine | Execution | `layer5_execution/`（store / pipeline 真相侧） | Order / Fill / Position 真相 | 研究推理；改 Signal 权重 |
| Execution Engine | Execution | `layer5_execution/bridge/`、exchange 适配 | 路由与 Adapter 执行 | alpha 决策；绕过 OMS 真相（ADR-0005） |
| Backtest Engine | Evolution | `application/*backtest*`、replay 相关 | 合同同构仿真与重放 | 私有不可映射 success 指标 |
| Plugin Engine | Cross-cutting | 各 `*registry*` / plugin 包 | 发现 / 注册 / 权限壳 | 拥有策略主权或放行权威 |

## 3. 旁路（非十一引擎）

| 组件 | 现状 | Forbidden |
|---|---|---|
| Workflow | `workflow/` | 未达 parity 前写 live OrderCommand（细则 ADR-0009） |

## 4. 禁止依赖边（红线）

| 禁止边 | 原因 |
|---|---|
| AI / Research / Signal → Broker | 宪法 / ADR-0002 |
| CLI → Broker（绕过 Policy） | 控制面旁路 |
| Research → OMS | 研究不可下单 |
| Signal → Execution | 信号不可下单 |
| Execution → AI（决策回调改 Intent 并成交） | 执行器变大脑 |
| Adapter 内 alpha / Policy 放行 | ADR-0005 |

## 5. 分析 vs 执行（指针）

分析行情与执行环境分离见 **ADR-0006**。Data Engine 服务认知主网快照；Execution 服务可换执行环境。

## 6. 差距附录（E0.7）

| 项目 | 说明 | 阶段 |
|---|---|---|
| Portfolio 非一等包 | 语义分散 | Phase 1 |
| OMS / Execution 同包 | 边界叙述需硬化 | Phase 1 |
| 多 Registry | Plugin 生命周期未统一 | Phase 3/4 |
| OrderCommand 未物化 | 见 trade-intent-spine §7 | Phase 1 |
| Workflow 旁路纪律 | 待 ADR-0009 | WP-0.7 |
```

- [ ] **Step 2: 数引擎行 = 11**

- [ ] **Step 3: Commit**

```powershell
git add docs/architecture/engine-boundary-map.md
git commit -m "docs(architecture): add eleven-engine boundary map"
```

---

### Task 2: ADR-0006

**Files:**
- Create: `docs/adr/0006-analysis-vs-execution-env.md`
- Modify: `docs/adr/README.md`

- [ ] **Step 1: 创建 ADR-0006**

```markdown
# ADR-0006: 分析行情与执行环境分离

- Status: Accepted
- Date: 2026-07-18
- Phase: 0

## Context

若用 testnet 或纸面环境行情驱动 analyze/research 结论，再拿到 live 执行，会造成系统性偏差。分析用市场真相与执行资金/venue 环境必须分离。

## Decision

1. **分析与研究默认使用主网市场真相**（Data Engine / MarketSnapshot 语义）。  
2. paper / testnet / live **只改变执行路径与资金环境**，不替换分析用的主网语义。  
3. **默认无例外**；若未来需要例外，必须新开 ADR 明示，不得静默。  
4. `docs/architecture/engine-boundary-map.md` 中 Data 与 Execution 行必须保持此分离。  
5. 配置与观测应能区分「分析数据源」与「执行 venue」。  

## Consequences

- 正面：研究结论不被执行环境污染；与 Constitution 硬边界 #3 对齐  
- 负面：不能图省事让 analyze 默认走 testnet 行情  
- Phase 0 只固化原则，不改数据管道代码  

## Alternatives Rejected

| 选项 | 原因 |
|---|---|
| 默认用 testnet 行情做 analyze | 系统性偏差 |
| 执行环境行情静默污染 Research/Signal | 不可审计 |
| 为方便取消分析/执行分离 | 违反宪法硬边界 |

## Phase Applicability

Phase 0 起全阶段有效。

## Review Trigger

- 新数据源绑定执行 venue  
- 提议 analyze 使用 testnet 行情  
- 多 venue 研究设计启动时  
```

- [ ] **Step 2: README 0006 → Accepted**

- [ ] **Step 3: Commit**

```powershell
git add docs/adr/0006-analysis-vs-execution-env.md docs/adr/README.md
git commit -m "docs(adr): accept ADR-0006 analysis vs execution environment split"
```

---

### Task 3: 指针 + 闭环

**Files:**
- Modify: `docs/architecture/ubiquitous-language.md`
- Modify: `docs/architecture/constitution.md`
- Optional: design spec → 已落地

- [ ] **Step 1: Language Pack §4** 表后增加指向 `engine-boundary-map.md` 的指针。

- [ ] **Step 2: Constitution** 硬边界 #3 增加「细则见 ADR-0006」短句。

- [ ] **Step 3: 验收**

```powershell
git diff --name-only -- src
```

清单：Map 11 引擎；红线含 AI→Broker；0006 Accepted；无 src。

- [ ] **Step 4: Commit**

```powershell
git add docs/architecture/ubiquitous-language.md docs/architecture/constitution.md docs/superpowers/specs/2026-07-18-wp05-engine-boundary-design.md
git commit -m "docs(architecture): link Language Pack and Constitution to engine boundary map"
```

---

## Self-Review

| Spec | Task |
|---|---|
| engine-boundary-map.md | 1 |
| ADR-0006 + README | 2 |
| 指针 | 3 |
| 无 src/ | 各 Task |

---

## Execution Handoff

Plan complete and saved to `docs/superpowers/plans/2026-07-18-wp05-engine-boundary.md`.

**Two execution options:**

**1. Subagent-Driven (recommended)**  
**2. Inline Execution**  

**Which approach?**
