# WP-0.5 Engine Boundary Map + ADR-0006 设计

**日期:** 2026-07-18  
**状态:** 已落地  
**工作流:** Superpowers brainstorming → writing-plans → 已执行（Task 1–3）  
**输入:** Roadmap WP-0.5 / ADR-0006；Blueprint §2.2；Language Pack §4；Constitution 硬边界 #3；`src/sigforge` 顶层包  
**用户确认:** 范围 B + 文档拆分 A + 映射粒度方案 1

---

## 1. 背景与目标

Policy / Intent / Lifecycle 已硬化。十一引擎与现状包的 Responsible/Forbidden 映射、以及「分析主网 vs 执行可换」ADR 仍缺。

**交付物：**

| 路径 | 职责 |
|---|---|
| `docs/architecture/engine-boundary-map.md` | 十一引擎主表 + 红线边 + 差距附录 |
| `docs/adr/0006-analysis-vs-execution-env.md` | Accepted |
| `docs/adr/README.md` | 0006 → Accepted |
| Language Pack §4 指针；Constitution 硬边界 #3 短指针 | 对齐 |

**非目标：** 改 `src/`、包搬迁、穷尽子包归属、ADR-0008/0009/0010–0012。

**成功标准：**

1. 十一引擎均有现状主包 + Responsible + Forbidden  
2. 禁止依赖边成文（含 AI→Broker）  
3. ADR-0006 Accepted：分析默认主网；执行环境不替换分析语义  
4. 无 `src/` diff  

---

## 2. Boundary Map 设计

### 2.1 每引擎字段

Engine | 平面 | 现状主包 | Responsible | Forbidden | 差距（可选列或附录）

### 2.2 建议映射（落地时按此表，可微调包名但不可删引擎）

| Engine | 平面 | 现状主包 |
|---|---|---|
| CLI | Control | `cli/`、`application/`（入口用例） |
| Data | Cognition | `layer1_data/`、`layer0_universe/` |
| Research | Cognition | `layer3_research/`、`layer3_scenario/` |
| AI | Cognition | `layer4_decision/`、`intelligence/`、`layer6_memory/` |
| Signal | Cognition | `layer2_factor/`、`layer2_forecast/`、`layer2_graph/` |
| Risk | Policy | `layer5_execution/risk/` |
| Portfolio | Policy | 目标一等；现状碎片含 `layer4_decision/agents/portfolio_manager.py` 等 |
| OMS | Execution | `layer5_execution/`（store/pipeline 真相侧） |
| Execution | Execution | `layer5_execution/bridge/`、exchange 适配 |
| Backtest | Evolution | `application/*backtest*`、replay 相关 |
| Plugin | Cross | 各 `*registry*` / plugin 包 |

`workflow/`：旁路编排（非十一引擎），指针 ADR-0009。

Responsible/Forbidden 与 Language Pack §4 / Constitution / ADR-0002/0005 同向。

### 2.3 红线边

AI/Research/Signal → Broker；CLI → Broker 绕过 Policy；Research → OMS；Execution 回调改 Intent 并成交；等（对齐 Roadmap §3.3）。

### 2.4 差距附录最低项

Portfolio 非一等包；OMS/Execution 同包未分清；多 Registry；OrderCommand 未物化；Workflow 旁路待 ADR-0009。

---

## 3. ADR-0006 设计

| 节 | 要点 |
|---|---|
| Context | testnet/纸面行情污染研究结论的风险 |
| Decision | 分析默认主网真相；paper/testnet/live 只改执行路径；默认无例外；Data vs Execution 在 Map 中分离 |
| Consequences | 配置须可区分分析源与执行 venue；冲突登记不改代码 |
| Alternatives Rejected | 默认 testnet analyze；执行行情静默污染认知；取消分离 |
| Phase | 0+ |
| Review Trigger | 新源绑定执行 venue；analyze 走 testnet；多 venue 研究 |

---

## 4. 指针

- Language Pack §4 → `engine-boundary-map.md`  
- Constitution 硬边界 #3 → ADR-0006  
- README 0006 Accepted  

---

## 5. 实现约束

1. 仅 markdown；无 `src/`  
2. 映射到主包级，不列 367 文件  
3. 顺序：Map → ADR-0006 → README → 指针  

---

## 6. 验收

| 检查 | 方法 |
|---|---|
| 十一引擎完整 | 数行=11 |
| 无 AI→Broker 合法边 | 红线表 |
| ADR-0006 | Accepted + 主网原则 |
| Phase 0 合规 | 无 src diff |

---

## 7. 决策记录

| 问题 | 选择 |
|---|---|
| 范围 | B — Map + ADR-0006 |
| 文档拆分 | A |
| 映射粒度 | 方案 1 — 主包级 |
