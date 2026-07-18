# WP-0.4 Policy Plane Charter + ADR-0005 设计

**日期:** 2026-07-18  
**状态:** 已批准  
**工作流:** Superpowers brainstorming → writing-plans（计划已写）→ 待执行  
**输入:** `SigForge_Evolution_Roadmap.md` WP-0.4 / ADR-0005 / ADR-0007；Constitution；Language Pack §3；Blueprint Policy Shell；`contracts/execution.py`；既有 DataGate / AlphaGate / OpsGate  
**用户确认:** 范围 C→额外 ADR-0005；文档拆分 A；落地结构方案 1

---

## 1. 背景与目标

WP-0.3 已冻结 Intent 脊柱与六段生命周期。Policy 三层权威与外部适配器边界仍分散在 Blueprint / 代码名中，缺少可引用宪章与 ADR。

**本设计范围：**

| 交付物 | 路径 |
|---|---|
| Policy Plane Charter | `docs/architecture/policy-plane-charter.md` |
| ADR-0007 Policy 分层 | `docs/adr/0007-policy-plane-layers.md` |
| ADR-0005 执行适配器边界 | `docs/adr/0005-execution-adapter-boundary.md` |
| ADR 索引 | `docs/adr/README.md`（0005、0007 → Accepted） |
| 指针升级 | Language Pack §3；Constitution 短指针（可选但建议做） |

**非目标：** 改 `src/`；收敛多拦截点实现；TradingState 全文（ADR-0104）；Dual-Track 全文（ADR-0009）；另建 `execution-adapter.md`。

**成功标准：**

1. 决策权矩阵可回答：谁可最终放行 / 一票拒绝 / 仅降权  
2. Soft≠Hard≠Approval 权威清晰；pending ≠ Authorized  
3. ADR-0005：Adapter 非大脑；入队≠Filled；OMS 拥有 Fill 真相  
4. README 0005/0007 Accepted；无 `src/` diff  

---

## 2. 权威关系

Accepted ADR > Charter / spine / lifecycle > Language Pack > Blueprint > 旧 docs  

与 ADR-0001/0002/0003/0004 同向。

---

## 3. Policy Plane Charter 设计

### 3.1 章节

1. 定义与在脊柱中的位置（Intent 后 → Authorized）  
2. 决策权矩阵（核心）  
3. 与生命周期关系  
4. 软门禁实例清单（现状名，非实现说明书）  
5. 禁止项  
6. 与 ADR-0005 交叉引用  
7. 差距附录  

### 3.2 决策权矩阵（必须落地）

| 层 | 最终放行开仓 | 一票拒绝 | 降权/延迟 | 典型实例 |
|---|---|---|---|---|
| Soft Gate | 否（默认） | 否* | 是 | DataGate、AlphaGate、OpsGate |
| Hard Risk | 否（必须通过） | **是** | 可选约束 | RiskEngine.pre_check、circuit breaker |
| Approval / HITL | **是**（当要求 HITL） | **是** | — | PendingApproval |

\* Soft 配置为阻断开仓时，视为**提升为硬门禁行为**的特例，须显式配置并登记；默认不具与 Hard Risk 同等宪法地位。

### 3.3 生命周期对齐

- 未过 Hard Risk（及所需 Approval）→ 不得称 Authorized  
- Soft 失败默认 ≠ Authorized 失败（除非提升）  
- Approval pending ≠ Authorized  

### 3.4 禁止

- Soft / CLI `y/N` / Agent 冒充 Approval  
- 调权、Workflow、Tool 绕过 Hard Risk  
- Adapter 内做 Policy 放行  

### 3.5 差距附录最低项

- 多拦截点未收敛 → Phase 1 / ADR-0106  
- Soft→Hard 提升规则按 mode 核对  
- TradingState ↔ Hard Risk → ADR-0104  
- OrderCommand 未物化（已在 spine 登记，交叉引用）  

---

## 4. ADR-0007 设计

| 节 | 要点 |
|---|---|
| Context | Soft/Hard/Approval 易混；HITL 权威易被聊天/交互取代 |
| Decision | 三层权威以 Charter 矩阵为准；HITL 在 Approval；Soft 默认非最终放行；Hard 可一票否决 |
| Consequences | 评审/新增门禁必须声明层级；旁路=架构缺陷 |
| Alternatives Rejected | Soft 默认等于硬拒绝；交互 y/N 取代 Approval；紧急绕过 Hard Risk |
| Phase | 0+ |
| Review Trigger | 新 Gate；改 Approval；提议 AI/Tool 绕过 Hard |

---

## 5. ADR-0005 设计

| 节 | 要点 |
|---|---|
| Context | FT/外部执行器身份漂移；success 与 Filled/Authorized 混用 |
| Decision | 1) Adapter 可替换、非大脑 2) 只消费已授权命令（目标 OrderCommand；现状 Intent→Pipeline 差距登记）3) 接收/入队成功 ≤ Enqueued 4) Fill/Position 真相在 OMS 5) Fallback 更保守 |
| Consequences | 运维/文档须分段叙述；对账以 OMS 为准；Phase 0 不改 bridge |
| Alternatives Rejected | FT Plus；Adapter 内 alpha；FT success = Intent 成功或 Filled |
| Phase | 0+ |
| Review Trigger | 新后端；改 bridge/fill-ingest；定义入队成功指标 |

Charter「禁止」交叉引用 ADR-0005；不另建长文规范。

---

## 6. 指针更新

- Language Pack §3：指向 `policy-plane-charter.md`（ADR-0007）  
- Constitution：Policy 一句 + 外部执行器一句指向 ADR-0005（保持一页纸篇幅）  
- README：0005、0007 → Accepted  

---

## 7. 实现约束（writing-plans）

1. 仅 markdown；无 `src/`  
2. 软门禁实例用现状模块名，不写改造步骤  
3. ADR 六节齐全；中文为主  
4. 顺序：Charter → ADR-0007 → ADR-0005 → README → 指针  

---

## 8. 验收

| 检查 | 方法 |
|---|---|
| 决策权可复述 | Charter 矩阵 |
| Soft/Hard/Approval 分离 | Charter + ADR-0007 |
| Adapter 边界 | ADR-0005 |
| 索引 | README Accepted |
| Phase 0 合规 | 无 src diff |

---

## 9. 决策记录

| 问题 | 选择 |
|---|---|
| 范围 | C → B + ADR-0005 |
| 扩展选择 | 1 — ADR-0005（非 TradingState） |
| 文档拆分 | A — Charter + ADR 内写适配器 |
| 结构 | 方案 1 |
