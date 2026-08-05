# EP1 Phase 11 PERSIST-3 Cycle Boundary Implementation — Design & Plan（待批准）

> **Status: Approved & Implemented – v0.2（2026-08-05）**
> **Implementation:** `src/sigforge/layer7_evolution/alpha/cycle_boundary.py` · `oos_split.partition_by_boundaries` · claim_verdict/claim_evidence/cli 接线（见 Implementation Log）
> **Basis:** `docs/adr/0514-alpha-validity-claim-gate.md` v0.3（PERSIST-3 冻结语义）· `docs/implementation/EP1_Phase11_Issue_Breakdown.md` v0.1 · `docs/implementation/EP1_Phase11_Implementation_Plan.md` v0.1 · `docs/implementation/EP1_Phase11_Implementation_Log.md`（RESULT B 审计结论）
> **Branch:** `codex/ep1-phase11-claim-gate`

## 0. 目标

让 Claim Gate 按 ADR-0514 冻结语义计算**真实独立 OOS cycles**：cycle 身份来自 **CycleLedger ADVANCED boundary**（主）或 **hypothesis terminal boundary**（回退），而非 35 天日历窗口计数。35 天窗口降级为 legacy sampling utility，不再承担 cycle identity。Claim Gate 保持 ZERO-WRITE；Phase 10 与 HG-4 不变。

## 1. 设计：Cycle Boundary Provider

### 1.1 数据对象

```python
@dataclass(frozen=True)
class CycleBoundary:
    cycle_id: str            # ADVANCED: "B3C-<n>"；回退: "TERM-<hyp>-<n>"
    start: str               # ISO date（区间起点，含）
    end: str                 # ISO date（区间终点，含）
    boundary_source: str     # "ADVANCED" | "TERMINAL_FALLBACK"
    source_event_id: str     # cycle_events.rowid 或 lifecycle event id
    source_timestamp: str    # advanced_at 或 lifecycle event timestamp

@dataclass(frozen=True)
class CycleResolution:
    ok: bool
    boundaries: tuple[CycleBoundary, ...] = ()
    reason: str = ""         # "missing_cycle_provenance" | "cycle_mapping_failed" | "insufficient_oos_cycles"
    detail: str = ""
```

### 1.2 `resolve_cycle_boundaries(...)`（pure / read-only / deterministic / auditable）

输入：`cycle_db`（可空）、`lifecycle_db`、`hypothesis_id`、`data_cutoff`、`window_end`、`evidence_timestamps`、`min_samples`（200）、`min_oos_cycles`（3）。

**路径 1 — CycleLedger ADVANCED（主）**

- 读取 `CycleLedger(cycle_db).events()` 中 `status == ADVANCED` 的事件，按 id 升序。
- 构造区间：`start_i = cycle_start_i if cycle_start_i else data_cutoff+1d`；`end_i = boundary_i`。
- **良构校验（不猜）**：要求 `start_i < end_i`；相邻区间相接且不重叠（`end_i == start_{i+1}`，允许 `start_{i+1} == end_i` 的相接）；违反 → `cycle_mapping_failed`。
- **映射（evidence-driven，不猜）**：每个 evidence run 的日期必须落入恰好一个区间；落在所有区间之外 → `cycle_mapping_failed`（conservative fail）。
- **计数**：只把"包含 ≥1 个该 hypothesis 的 measured run 且该 run 的 IC 点数 ≥200"的区间计为有效 cycle；有效 cycle ≥3 才 ok。
- 有效 cycle <3 → `insufficient_oos_cycles`（复用现有原因码，HG-4 兼容）。

**路径 2 — Terminal fallback（仅当无 cycle_db 或 ADVANCED 事件为空）**

- 读取 `LifecycleLedger.events(hypothesis_id)` 中 `to_status == "killed"` 的 terminal 事件（reason 含 DECAY / IC_BELOW_RANGE 等 killed 原因）。
- 每个 terminal 事件构造区间 `[data_cutoff+1d, terminal_ts]`；`boundary_source = "TERMINAL_FALLBACK"`。
- **回退不得制造 ≥3 cycles**：单 hypothesis 至多 1 条 terminal 事件 → 有效 cycle ≤1 → `insufficient_oos_cycles`。
- 无 cycle_db 且无 terminal 事件 → `missing_cycle_provenance`。

**硬边界**

- 不推测 cycle、不按 35 天/样本量反推 cycle、不用别的 hypothesis 的 ADVANCED 冒充本 hypothesis（每个计数 cycle 必须包含本 hypothesis 的真实 measured run）。
- 纯只读：`CycleLedger.events()` 懒加载零副作用（读缺失文件返回空、不建文件）；`LifecycleLedger.events()` 只读。

### 1.3 `partition_by_boundaries(...)`（oos_split 内新增）

- 输入：evidence timestamps + `CycleBoundary` 列表 + `sample_counts` + `min_samples`。
- 输出：有序 cycle 列表（每 cycle 携带落入的 run 与 per-cycle sample_n）；一个 run 只能落入一个 cycle（跨区间即失败）。
- 保留 per-cycle 唯一 run 语义（重复 run 拒绝，P2-4 守卫不放松）。

## 2. 集成点

### 2.1 `claim_verdict.evaluate_claim`

顺序（保持 HG-4）：

1. claim-type / event_risk 短路（不变）；
2. `load_claim_evidence`（REAL-PROV，不变）；
3. research freeze（不变）；
4. `resolve_cycle_boundaries(...)`：
   - `insufficient_oos_cycles` → `INSUFFICIENT(insufficient_oos_cycles)`（Phase 10 走 terminal fallback，1 cycle → 该结果）；
   - `missing_cycle_provenance` → `NOT_CLAIMED(missing_cycle_provenance)`；
   - `cycle_mapping_failed` → `INSUFFICIENT(cycle_mapping_failed)`；
5. terminal guard（不变，仅在 ≥3 周期之后触发，killed/DECAY/IC_BELOW_RANGE 阻断）；
6. 每 cycle 独立统计 + AND gates（GATE-AND / HG-3，窗口→cycle 改名，逻辑不变）；
7. `CLAIMED` 附加要求：boundaries 非空（真实 cycle provenance）+ lifecycle + submission（现有 missing_claim_evidence 逻辑保留）。

`ClaimVerdict` 增加 `cycles`（CycleBoundary 元数据）进报告 → 可审计 boundary provenance。

### 2.2 `ClaimSubmission` / CLI

- `ClaimSubmission.cycle_db: str = ""`；CLI `--cycle-db`（alpha_cycle.db 路径）。
- 默认安全：无 cycle_db 时只走 terminal fallback → 任何假设最多 1 cycle → 无法 CLAIMED。

### 2.3 35 天窗口的 legacy 角色

- `split_oos_windows` / `complete_windows` / `partition_oos`（calendar 路径）**保留**为 legacy sampling utility，供 `test_oos_split.py` 既有日历窗口测试继续覆盖；**evaluate_claim 不再以日历窗口计数作为 cycle identity**。
- `partition_by_boundaries` 成为 claim 主路径；calendar 路径标注 deprecated 注释（不改实现）。

## 3. Decay Snapshot 结论（PHASE 8 审计）

- factor 路径：`ClaimVerdict.windows`（→ cycles）已携带每 cycle `stability`（`rolling_ic_stability`），构成 ADR 要求的"跨窗口 IC 稳定性序列"decay snapshot，**可审计，无需新增代码**。
- signal 路径：`AlphaDecayMonitor.snapshot` 存在但未接线——signal claims 当前短路（signal acceptance 前置），**接线留待 signal 阶段，不引入新语义**（报告为 follow-up）。

## 4. TDD 测试清单（RED 先行）

`tests/test_cycle_boundary.py`（新增）：
1. ADVANCED boundaries → 正确生成 cycles（含 source/cycle_id/start/end）；
2. ADVANCED boundaries 不重叠（相接）；
3. ADVANCED boundaries 正确决定 run→cycle 映射；
4. 一个真实 cycle >35 天：不被切成多个 cycles（边界驱动，一个 ADVANCED 区间只算 1 cycle）；
5. 两个真实 cycles <35 天：不合并（两个 ADVANCED 区间算 2 cycles）；
6. 无 ADVANCED → terminal fallback；
7. 仅一个 terminal → 有效 cycle <3；
8. terminal fallback → `INSUFFICIENT(insufficient_oos_cycles)`；
9. 全局 ADVANCED 无法可靠映射（evidence 落在所有区间外 / 区间退化 / 重叠）→ conservative fail，不猜；
10. 跨 cycle pooling 拒绝（每 cycle 独立统计）；
11. 同 measurement identity 多 run 不增加有效 cycle/sample（重复 run 拒绝）；
12. Phase 10 H-R1/H-R2/H-R3 仍 measured/210/all/killed/falsified；
13. Phase 10 dry-run 仍 `INSUFFICIENT(insufficient_oos_cycles)`。

`tests/test_oos_split.py`：新增 `partition_by_boundaries` 用例（有序/不重叠/start<end/run 唯一归属）；保留 calendar 用例（legacy）。
`tests/test_claim_verdict.py`：`test_clamed_with_three_complete_windows` 等迁移为 tmp CycleLedger（3 个 ADVANCED 事件）+ tmp lifecycle + submission；新增 `missing_cycle_provenance` / `cycle_mapping_failed` 用例。
`tests/test_cli_claim.py`：`--cycle-db` 冒烟；无 cycle_db → 不 CLAIMED。

## 5. 变更面

**新增**：`src/sigforge/layer7_evolution/alpha/cycle_boundary.py`（CycleBoundary / CycleResolution / resolve_cycle_boundaries）；`tests/test_cycle_boundary.py`。
**修改（最小）**：`oos_split.py`（+partition_by_boundaries；calendar 路径标注 legacy）；`claim_verdict.py`（resolve 接线 + cycles 进报告）；`claim_evidence.py`（ClaimSubmission.cycle_db）；`cli/alpha.py`（--cycle-db）。
**禁触（零 diff）**：ADR-0514 / Phase 10 / scorecard / governance / policy / lifecycle / validation_runner / measure / memory / regime_label / news_archive / knowledge_graph / experiment / loop。

## 6. 待批准的设计决策（Open Decisions）

1. 首个 ADVANCED 区间在 `cycle_start is None`（首周期 BC-5 退化）时，`start = data_cutoff+1d`（claim-scoped 约定）——**批准？**
2. evidence run 日期落在所有区间之外 → `INSUFFICIENT(cycle_mapping_failed)`（conservative）——**批准？**
3. 无 cycle_db 且无 terminal 事件 → `NOT_CLAIMED(missing_cycle_provenance)`；fallback <3 → `INSUFFICIENT(insufficient_oos_cycles)`——**批准？**
4. 35 天 calendar 窗口保留为 legacy sampling utility（仅测试覆盖），claim 主路径完全 boundary-driven——**批准？**
5. `CycleBoundary` / `resolve_cycle_boundaries` 命名与位置（新增 cycle_boundary.py）——**批准？**
6. `ClaimVerdict` 报告新增 `cycles`（boundary provenance）字段——**批准？**
7. decay snapshot：factor 路径 per-cycle stability 已满足；signal 接线 defer——**批准？**

## 7. Commit 计划（批准后，2–3 个 logical commits）

1. `feat(alpha): add cycle boundary provider (PERSIST-3)` — cycle_boundary.py + tests；
2. `feat(alpha): make claim OOS partition cycle-boundary driven` — oos_split / claim_verdict / claim_evidence / cli + 迁移测试；
3. `test(alpha): harden PERSIST-3 cycle semantics` — 边界/映射/保守失败边界测试（可并入 2）。

每 commit 前：targeted pytest → `git diff --check` → forbidden surface audit → Phase 10 hash 校验。

## 8. Phase 10 / HG-4 兼容论证

- H-R1/2/3 无 ADVANCED 事件 → 路径 2 terminal fallback（killed @ 2026-08-04T15:37:43.545433+00:00）→ 每假设 1 条 terminal → 有效 cycle ≤1 <3 → `INSUFFICIENT(insufficient_oos_cycles)`（复用原因码）→ **HG-4 不变**。
- Phase 10 evidence / lifecycle / panel 只读，无任何写入；row count 与 SHA256 不变。
