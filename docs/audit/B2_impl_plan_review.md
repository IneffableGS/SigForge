# B2 Implementation Plan 自审（逐条评审）记录

> **评审对象:** `docs/implementation/B2_Implementation_Plan.md`（v0.1 → 修订后 v0.2）
> **评审日期:** 2026-08-04
> **评审方式:** 逐条核对（总则 / 相位表 / P0–P3 明细 / 测试顺序 / 风险 / DoD）+ 与 ADR-B2 v0.2、Issue Breakdown v0.1 一致性复核
> **结论:** 建议放行进入 P0（必须修复 2、应该修复 3 已并入 v0.2；记录 3 不阻塞）

## 1. 结构与房规

| 检查项 | 结果 | 说明 |
|---|---|---|
| 与 B1 Implementation Plan 同构 | OK | 总则 / 相位表 / 明细 / 测试顺序 / 风险 / DoD / 衔接七段齐备 |
| 范围声明 | OK | B2 边界 + 不做清单（V1.1 / B3 / B4 / B5 / embedding）显式 |
| 冻结评审点 | OK | matcher v0.1 与 min_deaths 两项 ADR 待评审问题在头部声明 |

## 2. 与 ADR-B2 v0.2 一致性（逐项）

| ADR 契约 | 计划落点 | 结论 |
|---|---|---|
| BD-1 内存纯投影 / 零写入 | 总则"零写入" + I1 零写路径 + I10 断言 | OK |
| BD-2 四元组 / 共享装配 | 总则"零复制" + I1 `build_memory_view` 装配 | OK |
| BD-3 Draft 不入图 | I2 只建 hypothesis 节点（未提及 draft 节点） | OK（可补显式一句，记录 R3） |
| BD-4 7 类边 + 映射 + 出处 | I2 全量映射矩阵 + A2-era 回退 + 出处字段 | OK |
| BD-5 语义 advisory + matcher 版本化 | I6 + 总则 | **必须 M1**：ADR 写"matcher_version 进 provenance"，但 B2 零写入、provenance 是生成期字段——v0.1 计划照抄导致表面冲突，实现者可能误写持久化/GateVerdict。已冻结：只进查询结果元数据 envelope |
| BD-6 V1.1 边界 | 范围声明 + §7 | OK |
| BD-7 sources_exhausted | I5（min_deaths=2 可配） | OK |
| BD-8 5 查询基元 + CLI 名 | I3–I7 + I8（子命令名冻结） | OK（CLI 输出形态未冻结 → 应该 S2，已补） |
| BD-9 零复制 | 总则 + I3 收敛 + I10 双路径清单 | OK |

## 3. 与 Issue Breakdown v0.1 一致性

- I1–I11 全部映射（11/11）；相位分组与 breakdown §3 依赖一致（I1→I2→I3/I4/I5，I6 并行，I7 依赖 I2/I4）。
- **应该 S1**：v0.1 §3 P2 标题"（I3 → I4 → I5 ∥ I6 → I7）"记号歧义（∥ 位置不清）——已改为"（I3 → I4 → I5；I6 与 I3–I5 并行；I7 依赖 I2/I4）"。
- **应该 S2**：breakdown I8 写"输出 JSON/表格"，计划 v0.1 遗漏——已补 `--json` / 人读表格冻结。

## 4. 内部一致性（相位 / 测试 / 风险 / DoD）

| 检查项 | 结果 | 说明 |
|---|---|---|
| 相位依赖 | OK | P0 → P1 → P2 → P3 顺序与退出 Gate 可验证 |
| fixture 来源 | **必须 M2** | v0.1 写"复用 a2_exit_gate fixture（H06/H07 approved）"，但 H06/H07 是运行 a2_exit_gate 时才 approve 产生——未指定装配方式会导致实现者读持久化 DB 或手工造数据（违反"不新建合成数据"）。已冻结：测试内代码重放 approve 序列 |
| 测试顺序 §4 | OK | P0 基线 → P1 边界 → P2 基元+parity → P3 b2 退出门 + 25 文件回归；不跑完整 pytest |
| 风险表 | OK | 7 项覆盖 matcher 误报 / 环 / collision_view 偏差 / 复制 / 零写入 / 范围膨胀 / fixture 漂移 |
| DoD | OK | 覆盖 ADR 验收 1–5（图谱可用 / 零写入 / parity / advisory / 双路径）+ M1 零改动 + M5 语义零变化 |

## 5. 三层汇总

**必须修复（2，已并入 v0.2）**
- M1: matcher_version 落点冻结——只进 `semantic_neighbors` 结果元数据（envelope），不写持久化记录 / GateVerdict / provenance（provenance 是生成期字段，B2 无生成路径；生成期记录归未来集成）。
- M2: P0 fixture 装配冻结——测试内代码重放 `a2_exit_gate` 的 approve 序列（H06/H07 固定输入）构造图状态；不读持久化 DB、不手工造数据。

**应该修复（3，已并入 v0.2）**
- S1: §3 P2 依赖记号歧义修正（I6 并行 / I7 依赖明确）。
- S2: P3-I8 输出形态冻结（`--json` 默认 / 人读表格）。
- S3: I6 token 规范化与停用词表冻结为模块常量（确定性依赖）。

**记录即可（3，不阻塞）**
- R1: score = Jaccard ∈ [0,1]（实现细节，I6 测试覆盖边界）。
- R2: matcher 质量校准专项（P3 后，风险表已列）。
- R3: BD-3 的"图只含 hypothesis 节点、不含 draft 节点"可在 I2 测试以断言显式化（当前实现不会建 draft 节点，低风险）。

## 6. 复验

- 计划 v0.2 修订后 8 项关键标记全部命中（v0.2 / envelope / 不写 GateVerdict / approve 重放 / P2 顺序 / 停用词表 / --json / 评审引用）。
- 修订仅涉及计划文档；未改动代码；未触碰 ADR-B2 v0.2 与 Issue Breakdown。
- 下一步：P0 基线确认（`a2_exit_gate.py` + `b1_exit_gate.py` 仍绿 + fixture 固定）。