# WP-0.8 Phase Gate & Exit Report + Phase 1 Plan 设计

**日期:** 2026-07-18  
**状态:** 已落地  
**工作流:** brainstorming → writing-plans → 已执行  
**用户确认:** 范围 C + 签字方式 C + 文档布局 A + 内容组织方案 3（重规划式）

---

## 1. 目标

正式关闭 Phase 0（满足 E0.7 / E0.8），汇总差距 backlog，并输出可独立执行的 Phase 1 运行时公民规划（规划级，非代码）。

## 2. 交付物

| 路径 | 职责 |
|---|---|
| `docs/architecture/phase0-exit-report.md` | 产物清单（附录 B）；E0.1–E0.8；E0.1 自检；E0.8 签字段；Identity Drift 自检；链到 backlog / Phase1 Plan |
| `docs/architecture/phase0-gap-backlog.md` | E0.7 正式 backlog：去重汇总各文档差距附录（ID、来源、阶段、优先级） |
| `docs/architecture/Phase1_Runtime_Citizens_Plan.md` | Phase 1 重规划：目标/非目标、公民、ADR-0101–0106、建议 WP-1.x、E1.x、风险——可执行规划，非实现步骤 |
| 指针 | Constitution / Language Pack / ADR README（及过时「待 ADR-0009」句）短链更新 |

## 3. 非目标

- 改 `src/` 或任何运行时行为  
- Accepted ADR-010x（仅列触发条件）  
- 声称完成任何 Phase 1 Exit Criteria  
- 实现级代码 checklist（留给 Phase 1 开干时的 writing-plans）

## 4. 签字与 E0.1 规则

1. **E0.1：** 维护者按「是/不是什么」自检清单勾选 + 备注；不要求三人抽测。  
2. **E0.8：** 签字段含确认人、日期、「可进入 Phase 1」；合并进 `master` 即视为生效。  
3. Exit Report 须声明：本阶段未进行代码重构/实现（合规勾选）。

## 5. Gap Backlog 规则

1. 来源：Language Pack、trade-intent-spine、execution-lifecycle、policy-plane-charter、engine-boundary-map、dual-track-policy、data-provenance-rules 等差距附录。  
2. 去重合并同义项；每条保留**来源路径**。  
3. 字段：`GAP-ID` | 标题 | 说明 | 来源 | 建议阶段 | 优先级（P0/P1/P2）| 关联 ADR（若有）。  
4. 本 WP 只登记，不关闭代码差距。

## 6. Phase 1 Plan（重规划）必须含

1. 目标与非目标（对齐 Roadmap Phase 1，可细化表述）  
2. 运行时公民：Portfolio / Cache≠Snapshot / OMS 生命周期 / TradingState / 预交易入口收敛 / Strategy 过渡（ADR-0105）  
3. ADR-0101–0106：触发条件与建议顺序（至少 0101–0104 为进入 Phase 2 前硬依赖）  
4. 建议工作包 WP-1.1…（规划级标题 + 产出 + 验收指针，无代码步骤）  
5. Exit Criteria E1.1–E1.6 复述与依赖  
6. 风险：禁止 Phase 0 未签先改代码；禁止 Policy bypass  

## 7. 成功标准

1. Exit Report 可独立完成 E0.1–E0.8 勾选与签字叙述  
2. Backlog 覆盖已登记差距且可追溯来源  
3. Phase1 Plan 可直接作为 Phase 1 brainstorming / writing-plans 输入  
4. `git diff --name-only -- src` 为空  
5. ADR Bootstrap 索引仍为 0001–0012 全部 Accepted（无回退）  
