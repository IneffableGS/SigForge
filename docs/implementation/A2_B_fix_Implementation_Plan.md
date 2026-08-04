# A2 Exit-B Fix Implementation Plan — Cycle-2 Provenance Contract

> **Status: Draft for Review — v0.1**
> **Freeze:** `docs/adr/0512-cycle2-provenance-contract.md` v0.2 Approved（AD-1..AD-4；H1-H3；3 细节；D1..D6 全部 A）· `docs/implementation/A2_B_fix_Issue_Breakdown.md` v0.1（5 issues；P1..P8）
> **评审点（本计划冻结八项实现决策，含 3 硬门）：**
> ① `ProvenanceRef` 合法性 = **可解析 + 可定位**，不是四字段非空——`decision_reference` 必须能 resolve 到真实 event/trace（硬门 1）；
> ② **BLOCK = 批准动作失败，不是验证失败**——`approve_draft()` 时 NEW_SOURCE + provenance 双空 → BLOCK → `status=draft`、no approval evidence、no Cycle 2 membership、no terminal verdict；**绝不先进入 backlog 再靠验证阶段处理**（硬门 2）；
> ③ **A2 重跑区分两个结果**：`A2 B 修复验收 PASS` 与 `Real-Market Measurement Acceptance：NOT CLAIMED` 分开陈述，不混在同一个 PASS（硬门 3）；
> ④ machine tie-breaker 确定性：`recent killed → latest created_at → hypothesis_id ascending`；
> ⑤ 双字段解析：`human_approved（非空）→ machine_generated（非空）→ BLOCK`；
> ⑥ B 检查最终批准后的 provenance（human 优先 / machine fallback）；
> ⑦ 旧字符串证据兼容（fallback 解析）；
> ⑧ 非 NEW_SOURCE 不新增校验。
> **范围:** `draft.py`（ProvenanceRef + human_approved_provenance + approve 校验/写入）+ `research_agent.py`（B1 machine 动因）+ `cycle.py`（check_exit_b 最终 provenance）+ `lineage.py`（如需）+ 测试 + 文档。

## 1. 实施总则
- **provenance 合法 = 可解析 + 可定位**（硬门 1）：`cycle_id/hypothesis_id/verdict/decision_reference` 四者存在 ≠ 合法；`decision_reference` 必须 resolve 到真实 event/trace（如 `val-<hypothesis_id>` trace 或 lifecycle terminal 事件引用）。无法 resolve → 视为缺失。
- **BLOCK 是批准动作失败**（硬门 2）：`approve_draft` 在批准边界完成判定——NEW_SOURCE 双空 → 返回 `blocked`，草稿保持 draft 状态，**零注册、零 approval evidence、零 lifecycle 事件**；验证阶段永远看不到它。
- **双结果分离**（硬门 3）：A2 重跑报告分别输出 `b_fix_acceptance`（PASS/FAIL）与 `real_market_measurement`（NOT CLAIMED）两个独立结论。
- **迁移优先**：先契约（I1）→ 生成（I2）→ 校验/写入（I3）→ 检查（I4）→ 验收（I5）。

## 2. 里程碑与相位
| Phase | 内容 | Issues | 规模 | 退出 Gate |
|---|---|---|---|---|
| P0 | 基线（B1 门 + M4 草拟测试 + 定向 + A2 验收现状记录） | — | S | 基线全绿（现状 B FAIL 记录） |
| P1 | ProvenanceRef 契约 + B1 machine 动因 | I1, I2 | M | 契约序列化/兼容 + 动因确定性单测全绿 |
| P2 | approve_draft 校验/写入 + check_exit_b 最终 provenance | I3, I4 | M | BLOCK/写入/最终 provenance 断言全绿 |
| P3 | 测试 + 退出门 + A2 验收重跑（双结果） | I5 | M | P1..P8 + 硬门 1-3 + 验收双结果 |

## 3. 相位实施明细
### P0 — 基线
- **动作:** B1 门 + M4 草拟测试（test_draft_pipeline / test_draft_batch / test_approval）+ 定向（cycle / loop / research_agent）+ 当前 A2 验收结果记录（B FAIL 现状）。
- **范围基线:** `git diff --name-only` + `git status --short` 冻结：P1–P3 变更限制在 `draft.py` / `research_agent.py` / `cycle.py` / `lineage.py`（如需）/ `memory.py`（如需）/ 测试 / 文档。
- **验收:** 基线全绿 + 现状 B FAIL 记录。

### P1 — 契约 + 生成（I1 → I2）
- **I1** `ProvenanceRef`（cycle_id/hypothesis_id/verdict/decision_reference）+ `resolve_provenance_refs`（反序列化 + 旧字符串 fallback）+ **可定位校验**（decision_reference resolve 到真实 trace/event；无法 resolve → 缺失）。
- **I2** B1 `rule_generate` NEW_SOURCE 动因：确定性选择（recent killed → latest created_at → hypothesis_id ascending）→ `machine_generated_provenance`；`decision_reference` 用被引用假设的 trace/terminal 事件。
- **验收:** 硬门 1（可解析 + 可定位）；tie-breaker 确定性；无判决 → 空。

### P2 — 校验/写入 + 检查（I3 → I4）
- **I3** `DraftHypothesis.human_approved_provenance` + `approve_draft`：
  - NEW_SOURCE 分支解析规则：human 非空 → human；machine 非空 → machine；双空 → **BLOCK**（硬门 2：返回 blocked、草稿保持 draft、零注册、零 evidence、零 lifecycle、不进 cycle 2）。
  - 批准时最终 provenance 写入 creation evidence（human 优先 / machine fallback）。
- **I4** `check_exit_b` 读最终批准后的 provenance（human 优先 / machine fallback）→ 与 cycle 1 verdict ids 交集。
- **验收:** BLOCK 边界（≠ killed、不在 backlog、验证阶段不可见）；写入正确；最终 provenance 生效。

### P3 — 测试 + 退出门 + 验收重跑（I5）
- **动作:** P1..P8 断言 + B1 门 / M4 草拟测试同步（approve blocked 新条件）+ A2 验收重跑（真实持久化 + B1 生成 + human 确认 + 双周期 cycle check）。
- **双结果报告（硬门 3）**：
  - `b_fix_acceptance`：B 修复验收 PASS（A/B/C/D + 相关性闭合；injected）。
  - `real_market_measurement`：**NOT CLAIMED**（真实 factor panel 数据补足后单独验收）。
- **验收:** P1..P8 全绿 + 硬门 1-3 + 验收双结果文档落盘。

## 4. 测试执行顺序
1. **P0 基线**。
2. **P1**：I1 契约/兼容/可定位 → I2 动因确定性。
3. **P2**：I3 BLOCK/写入 → I4 最终 provenance。
4. **P3**：P1..P8 矩阵 + 退出门 + A2 重跑（双结果）+ 合入。
5. **不跑完整 pytest**（网络/LLM/ccxt 挂起约束——手选定向文件）。

## 5. 风险与缓解
| 风险 | 等级 | 缓解 |
|---|---|---|
| ProvenanceRef 破坏旧证据解析 | 高 | 旧字符串 fallback（P6）+ P0 基线 + 兼容测试 |
| approve_draft blocked 影响 B1/M4 现有测试 | 高 | P0 基线先锁定；blocked 条件只对 NEW_SOURCE 双空生效（P7） |
| BLOCK 被误实现为验证阶段处理 | 高 | 硬门 2：批准边界完成判定；测试断言草稿不进 backlog/无 lifecycle |
| decision_reference 形式化（非空即合法） | 高 | 硬门 1：可定位校验（resolve 到真实 trace/event） |
| 验收 PASS 被误读为真实测量验收 | 高 | 硬门 3：双结果分离（b_fix_acceptance vs real_market_measurement NOT CLAIMED） |

## 6. 定义完成（A2 Exit-B Fix DoD）
- [ ] P0 基线确认（B1 门 + M4 + 定向 + 现状 B FAIL 记录）
- [ ] I1：ProvenanceRef + resolve + 可定位校验（硬门 1 / P1 / P6）
- [ ] I2：B1 NEW_SOURCE machine 动因 + 确定性 tie-breaker（P2）
- [ ] I3：human_approved_provenance + approve_draft 校验（human → machine → BLOCK；BLOCK = 批准失败，不进 backlog；最终写入）（硬门 2 / P3 / P4 / P7）
- [ ] I4：check_exit_b 读最终批准后的 provenance（P5）
- [ ] I5：P1..P8 断言 + B1/M4 退出门 + A2 验收重跑（b_fix_acceptance PASS + real_market_measurement NOT CLAIMED 双结果）（硬门 3 / P8）
- [ ] 变更面冻结 + 零判定改动（scorecard/governance/policy/lifecycle 未触碰）

## 7. 之后（记录）
- Real-Market Measurement Acceptance：真实 factor panel 数据补足后单独验收。
- A2 退出标准最终确认（双结果合流）。