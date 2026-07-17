# Phase 0 最小治理闭环设计

**日期:** 2026-07-17  
**状态:** 已批准  
**工作流:** Superpowers brainstorming → writing-plans（计划已写）→ 待执行  
**输入:** `SigForge_Evolution_Roadmap.md`、`SigForge_Architecture_Blueprint.md`、`SigForge_Gap_Analysis.md`、`SigForge_Architecture_Audit.md`  
**用户确认:** 范围 B + 权威关系 A + 语言 A + Language Pack 全量对齐 C + 目录方案 1

---

## 1. 背景与目标

`SigForge_Evolution_Roadmap.md` 将 Phase 0 定义为**身份冻结与合同硬化**，明确禁止本阶段编码/重构。仓库已有 Blueprint / Audit / Gap / Roadmap，但：

- 无 `docs/adr/` 目录与 ADR Bootstrap
- 无独立可复述的 Architecture Constitution
- 无 Ubiquitous Language Pack（术语仍散落在 Blueprint 与历史 docs）
- 旧路线图（如 `docs/superpowers/specs/2026-07-05-evolution-roadmap-design.md`）存在与路径 A 张力的表述（例如 Freqtrade=肌肉），需用 ADR 裁决

**本设计范围（最小闭环，扩大 Language Pack）：**

| 交付物 | 路径 |
|---|---|
| Architecture Constitution | `docs/architecture/constitution.md` |
| Ubiquitous Language Pack（Blueprint 全量词汇对齐） | `docs/architecture/ubiquitous-language.md` |
| ADR 目录约定 | `docs/adr/README.md` |
| ADR-0001 产品身份 | `docs/adr/0001-product-identity.md` |
| ADR-0002 AI 无执行权 | `docs/adr/0002-ai-no-execution.md` |

**非目标（本设计明确不做）：**

- ADR-0003–0012、Intent Spine、Lifecycle Glossary 全文、Policy Charter、Engine Boundary Map、Dual-Track / Provenance 全文、Phase 0 Exit Report
- 任何 `src/` 修改、包搬迁、运行时行为变更
- Phase 1+ 运行时一等公民实现

**成功标准：**

1. 非作者可读 Constitution 后复述「是什么 / 不是什么」与三条硬边界  
2. Language Pack 中核心合同词各仅一义，并含禁止同义词表；与代码冲突项进入「差距附录」  
3. `docs/adr/README.md` 可指导后续 Bootstrap；0001/0002 状态为 Accepted  
4. 权威顺序成文：Accepted ADR > Language Pack / Constitution > Blueprint > 旧 docs  
5. 全程无代码变更（合规 Phase 0）

---

## 2. 权威关系与裁决顺序

| 层级 | 角色 |
|---|---|
| `SigForge_Architecture_Blueprint.md` | 目标架构**总册**（叙事与全景） |
| Constitution / Language Pack | 从总册抽出的**硬化摘录**，可独立引用 |
| Accepted ADR | **冲突裁决源**；压过口头争议与旧文档 |

**冲突处理（Phase 0）：**  
发现文档与代码或旧 docs 冲突 → **登记差距**（Language Pack 附录 / 后续 E0.7 backlog），**不**在本阶段改代码或偷偷重构。裁定后先改治理文档对齐 Accepted ADR。

---

## 3. 目录与文件职责

```text
docs/architecture/
  constitution.md           # 一页纸身份 + 硬边界 + 红线附录
  ubiquitous-language.md    # 全量词汇 + 禁止同义词 + 差距附录
docs/adr/
  README.md                 # 编号、状态机、六节模板、索引
  0001-product-identity.md
  0002-ai-no-execution.md
```

选用「分层治理目录」（方案 1），而非全部塞进 `docs/adr/` 或堆在仓库根目录。

---

## 4. Constitution 设计

**文件:** `docs/architecture/constitution.md`  
**篇幅:** 正文约一屏；红线附录不超过半页。

### 4.1 必须包含的章节

1. **身份声明** — AI Native Crypto Quant OS / Alpha OS；循环：研究 → 信号 → TradeIntent → Policy → 受控执行 → 进化；主体是 SigForge，非外部引擎 Plus  
2. **三条硬边界**  
   - AI 永不直达下单  
   - 外部执行器（含 Freqtrade 等）永不成为大脑  
   - 研究/分析行情与执行环境分离（分析默认主网语义；执行可为 paper/testnet/live）  
3. **合同脊柱一句话** — 可交易路径必须经 `TradeIntent → Policy → OMS/Execution`；Intent ≠ Order  
4. **双轨纪律摘要（指针）** — Analyze 主路径；Workflow 旁路；未达 parity 前 Workflow 不得写 live OrderCommand；细节留给 ADR-0009 / Dual-Track Policy  
5. **附录：红线 Forbidden** — AI/Research/Signal→Broker（绕过 Policy）；CLI→Broker（绕过 Policy）；评级文本替代 TradeIntent；默认 Agent Swarm；超低延迟撮合内核为产品中心；Phase 0 大规模搬迁式重构  
6. **权威与修订** — Accepted ADR > Constitution / Language Pack > Blueprint > 旧 docs；每年对照 ADR-0001；身份漂移立即复审  

### 4.2 验收映射

- Roadmap E0.1、E0.4（概念层）

---

## 5. Language Pack 设计

**文件:** `docs/architecture/ubiquitous-language.md`  
**覆盖策略:** 对齐 Blueprint 中已出现的架构词汇（用户选择 C），以表格为主，不发明 Blueprint 未有之概念。

**「全量」完成定义（可验收，避免无限扩表）：**

- **必须完整：** §5.1 下列 8 类章节均有表；合同脊柱 10 词 + 生命周期 6 段 + Policy 5 词 + 十一引擎 11 行 + 基础设施 5 词 + 禁止同义词表（至少 6 组）均有唯一定义  
- **允许附录「待补」：** 仅限 Blueprint 偶发出现、非合同脊柱的次要别称；不得把核心合同词标成待补  
- **明确不收入：** 具体 CLI 子命令名、第三方库类名、未写入 Blueprint 的实现细节

### 5.1 文档结构

1. 使用规则与裁决顺序  
2. 合同脊柱术语表（必须含：MarketSnapshot、ResearchReport/AgentEvidence、SignalBundle、TradeIntent、RiskDecision、PortfolioAllocation、OrderCommand、Fill、Position、Outcome/Reflection）  
3. 生命周期分段词（指针级）：IntentProposed → Authorized → Enqueued → Submitted → Filled → Outcome；禁止笼统 success（完整反例集留给 WP-0.3）  
4. Policy / 控制面：Policy Plane、Soft Gate、Hard Risk、Approval/HITL、TradingState  
5. 十一引擎：每引擎一句话职责 + 一句话 Forbidden  
6. 基础设施：EventBus（Cognition vs Execution）、Clock、Cache（≠ Snapshot）、Scheduler、Plugin  
7. 禁止同义词表（至少：Risk≠Portfolio、Signal≠Intent、Intent≠Order、笼统 success、外部成交≠OMS Fill 真相、Snapshot≠Cache）  
8. 附录：与代码/旧文档差距（E0.7 预登记；例：Portfolio/TradingState/Cache 分层多为目标态；`TradeIntent` 已存在于 `src/sigforge/contracts/intent.py`）

### 5.2 每词条字段

英文名 | 中文名 | 唯一义 | 不是什么 | 典型产出者/所有者

### 5.3 验收映射

- Roadmap E0.2（核心合同词无交叉冲突）；全量词条服务于后续 ADR 写作，不要求本会话完成 E0.3 反例全集

---

## 6. ADR 体系设计

### 6.1 `docs/adr/README.md`

- 文件名：`NNNN-kebab-title.md`  
- 编号：Phase 0 Bootstrap `0001–0012`；Phase 1+ 用 `01xx` / `02xx`…（与 Roadmap 一致）  
- 状态：`Proposed` → `Accepted` → `Deprecated` / `Superseded`  
- 每份 ADR 必含：Context / Decision / Consequences / Alternatives Rejected / Phase Applicability / Review Trigger  
- 索引表：0001–0012；本设计落地后仅 0001、0002 为 Accepted，其余 Planned  
- 批准：架构负责人审阅后更新文件内状态；聊天确认可作为批准信号，但**以文件状态字段为准**

### 6.2 ADR-0001 — 产品身份：Alpha OS / Quant OS

| 节 | 要点 |
|---|---|
| Context | 易被理解成 Freqtrade / Nautilus / TradingAgents Plus；旧 docs 存在「FT=肌肉」等张力表述 |
| Decision | SigForge = AI Native Crypto Quant OS；执行适配器可替换；拒绝 Plus 形态；坚持 Gap **路径 A** |
| Consequences | 身份检查成为文档/功能评审门禁；Benchmark 只借原则；冲突以本 ADR 为准并登记旧文差距 |
| Alternatives Rejected | Nautilus Plus；TradingAgents Plus（止于评级）；Freqtrade Plus（FT 当大脑）；通用 Agent Swarm 平台 |
| Phase Applicability | Phase 0+ |
| Review Trigger | 新执行后端、多租户、或提议「先做成 XX Plus」；每年 Identity Review |

### 6.3 ADR-0002 — AI 权限宪法：无直接执行权

| 节 | 要点 |
|---|---|
| Context | Agent/Tool/MCP 增强后存在直连 Broker 或工具下单诱惑 |
| Decision | AI 可产出 Research/Evidence、Signal 输入、辩论、经 Supervisor 的 TradeIntent；不可调用 Broker、发布 OrderCommand、绕过 Policy；Tool 默认无交易类权限（细化可后续 ADR-0305） |
| Consequences | 边界禁止 AI→Execution/Broker；新 tool 必过权限审查；违规视为架构缺陷 |
| Alternatives Rejected | LLM 直接下单；Agent 持有交易所密钥；「紧急时 AI 可绕过风控」 |
| Phase Applicability | Phase 0+ |
| Review Trigger | 新 Tool、MCP、Workflow 节点可能触达执行面时 |

### 6.4 与 Constitution 的关系

Constitution 白话写硬边界；ADR-0001/0002 为可引用裁决记录。若措辞冲突，**改 Constitution 对齐 Accepted ADR**。

---

## 7. 实现约束（供 writing-plans）

1. **仅新增上述 5 个 markdown 文件**（可按计划拆 commit）；不修改 `src/`  
2. 内容从 Blueprint / Roadmap **摘录硬化**，禁止引入与 Blueprint 矛盾的新身份叙事（除非 ADR Decision 明确裁定）  
3. Language Pack 按 §5「全量完成定义」验收；仅次要别称可进附录「待补」
4. ADR-0001 须显式处理与 `2026-07-05-evolution-roadmap-design.md` 的张力：Freqtrade 仅为执行适配器候选，**不是** alpha brain  
5. 语言：简体中文为主，关键术语保留英文  
6. 落地顺序建议：ADR README → Constitution → Language Pack → ADR-0001 → ADR-0002（或 Constitution 与 Language Pack 可并行于 README 之后）

---

## 8. 测试与验收（文档型）

| 检查 | 方法 |
|---|---|
| 身份可复述 | 对照 Constitution §身份 + ADR-0001 Decision 做抽检清单 |
| 无 AI→Broker 合法边 | Constitution 红线 + ADR-0002 Decision 交叉阅读 |
| 术语无交叉定义 | Language Pack 内搜同一中文/英文是否两义 |
| 权威顺序 | README + Constitution「权威与修订」一致 |
| Phase 0 合规 | `git diff` 无 `src/` 变更 |

无单元测试要求（本阶段无代码）。

---

## 9. 后续（本设计结束之后）

1. writing-plans → `docs/superpowers/plans/2026-07-17-phase0-minimal-governance.md`  
2. 按计划撰写 5 个文件并审阅 Accepted  
3. 后续会话继续 WP-0.3～0.8 与 ADR-0003–0012  

---

## 10. 决策记录（brainstorming）

| 问题 | 选择 |
|---|---|
| 本会话范围 | B — Phase 0 最小闭环（Language Pack 按 C 加宽） |
| 与 Blueprint 关系 | A — Blueprint 总册；硬化摘录；ADR 裁决冲突 |
| 文档语言 | A — 简体中文 + 英文术语 |
| Language Pack 覆盖 | C — 尽量 Blueprint 全量 |
| 目录结构 | 方案 1 — `docs/architecture/` + `docs/adr/` |
