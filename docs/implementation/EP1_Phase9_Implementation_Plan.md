# EP1 Phase 9 Implementation Plan — injected measurement evidence + legacy validation path deletion

> **Status: Draft for Review — v0.1**
> **Freeze:** `docs/adr/0511-injected-measurement-evidence.md` v0.2 Approved（AD-1..AD-5；D1..D5 全部 A；4 补充冻结）· `docs/implementation/EP1_Phase9_Issue_Breakdown.md` v0.1（5 issues；8 条边界断言 M1..M8）· `docs/audit/legacy-validation-path-deletion-review.md`（删除评审）
> **评审点（本计划冻结七项实现决策，含 3 条补充）：**
> ① `ics=None` → 执行真实 `_measure`；`ics=[]` → **合法 injected evidence**，不得回退到 `_measure`，也不得自动转换为 no_ic_points 之外的测量路径（补充 1 / M1-M2）；
> ② 长度校验：注入时 `len(window_returns) == len(ics)`，不一致 ValueError（M2）；
> ③ `measurement_source` 系统派生（`injected iff ics is not None`），调用方不可覆盖（M3）；
> ④ 注入后 canonical path 逐位一致（scorecard → governance → evidence → lifecycle，仅 measurement_source 不同；guardrail 照常，M4/M5）；
> ⑤ B3/B4 退出门迁移（`_ics_provider` → 注入式 `run_validation(ics=...)` / `validate_hook`），固定种子确定性保留（M6）；
> ⑥ parity 迁移：`run_validation(ics=...)` ↔ `a2_exit_gate.validate` 字段级一致（M7）；
> ⑦ **删除后零残留搜索门 + canonical-only 断言**（补充 2/3 / M8）——见 §3 P3。
> **范围:** `validation_runner.py`（注入参数 + measurement_source + 删 provider_for）+ `experiment.py`（删 validate_step / ics_provider / legacy 分支）+ `scripts/b3_exit_gate.py` / `scripts/b4_exit_gate.py`（迁移）+ `tests/*`（parity/experimenter_round/replay/validation_runner）+ 文档。

## 1. 实施总则
- **注入是 override，不是测量**（ADR-0511 AD-1）：`ics` 非 None 时跳过 `_measure`；`ics=[]` 是合法 injected evidence（None≠empty 冻结），走 canonical path（其 no_ic_points skip 是 canonical 判定的结果，**不是"空结果回退测量"**）。
- **canonical path 唯一**（M4）：注入与测量走完全相同的 scorecard → governance → evidence → lifecycle；仅 measurement_source 不同。
- **guardrail 统一**（M5）：注入路径下 `can_auto_validate` 照常。
- **迁移优先于删除**（AD-5）：先落地注入能力 → 迁移退出门 + parity → 再删除 legacy。
- **零判定改动**：scorecard / governance / policy / lifecycle 判定路径不变。

## 2. 里程碑与相位
| Phase | 内容 | Issues | 规模 | 退出 Gate |
|---|---|---|---|---|
| P0 | 基线确认（B3/B4/EP1 门 + 定向测试 + 范围基线） | — | S | 基线全绿（legacy 现状未动） |
| P1 | run_validation 注入参数 + measurement_source + 长度校验 | I1 | M | 注入/标记/校验单测全绿；None 测量零变化 |
| P2 | B3/B4 退出门迁移 + parity 测试迁移 | I2, I3 | M | 双退出门迁移后全绿（固定种子 parity）；parity 锁定迁移 |
| P3 | 删除 legacy + 零残留搜索门 + canonical-only 断言 + 回归/文档/合入 | I4, I5 | M | M1..M8 断言 + 搜索门 + 全门全绿 |

## 3. 相位实施明细
### P0 — 基线确认
- **动作:** B3 退出门 + B4 退出门 + EP1 生产接线门 + 定向测试（validation_runner / experimenter_round / replay / validate_parity / round_validation_hook / cli_*）；记录基线；还原时间戳漂移。
- **范围基线:** `git diff --name-only` + `git status --short` 冻结：P1–P3 结束后变更文件限制在 `validation_runner.py` / `experiment.py` / `scripts/b3_exit_gate.py` / `scripts/b4_exit_gate.py` / `tests/test_validation_runner.py` / `tests/test_experiment_validate_parity.py` / `tests/test_experimenter_round.py` / `tests/test_experiment_replay.py` / 文档；不得触碰 scorecard / governance / policy / lifecycle 判定。
- **验收:** 基线全绿。

### P1 — 注入能力（I1）
- `run_validation(..., ics: list[float] | None = None)`：
  - `ics is None` → 现状（`_measure` 测量）。
  - `ics is not None` → 跳过 `_measure`，直接用注入序列；`ics=[]` 合法（走 canonical，no_ic_points skip 是判定结果）。
  - 注入时 `window_returns` 必须显式且 `len(window_returns) == len(ics)`，不一致 ValueError。
- `ValidationEvidence.measurement_source: str = ""`：系统派生 `"injected" if ics is not None else "measured"`；`from_validation` / `to_dict` / `_evidence_from_payload` 同步。
- **验收:** M1（None≠empty）/ M2（长度校验）/ M3（系统派生）/ M4（canonical 逐位一致）/ M5（guardrail 照常）单测。

### P2 — 迁移（I2 → I3）
- **I2** `scripts/b3_exit_gate.py` / `scripts/b4_exit_gate.py`：
  - E1/E3/E7（B3）+ E1（B4）：`ics_provider=_ics_provider(...)` → 注入式 `validate_hook`（内部 `run_validation(ics=_ics(...), window_returns=RETURNS)`）。
  - B3 E5 parity：`validate_step` → `run_validation(ics=..., window_returns=RETURNS)`。
  - `_ics` 固定种子生成逻辑不变（确定性保留）。
  - **验收:** 迁移后 B3/B4 门全绿；迁移前后固定种子 parity 一致。
- **I3** parity 测试迁移：
  - `test_experiment_validate_parity.py`：`validate_step` → `run_validation(ics=..., window_returns=RETURNS)`；字段级/迁移形态/reason 三锁保持。
  - `test_experimenter_round.py` / `test_experiment_replay.py`：deprecated 用例（ics_provider）→ 注入式 `validate_hook`。
  - **验收:** parity 锁定 `run_validation(ics=...)` ↔ `a2_validate` 全绿。

### P3 — 删除 + 硬门（I4 → I5）
- **I4** 删除：
  - `experiment.py`：删 `validate_step` 定义 + `ics_provider` / `window_returns` / `approval_callback` 参数（run_round / run_experiment）+ legacy 分支（418-425）+ 校验（371-372）。
  - `validation_runner.py`：删 `provider_for`（+ docstring 提及）。
  - 连带测试：`test_validation_runner.py` 删 provider_for 2 用例；其余测试去 legacy 引用。
  - `a2_exit_gate.validate()` 保留。
- **I5** 硬门 + 回归 + 文档：
  - **零残留搜索门**（补充 2）：`rg "validate_step|ics_provider|provider_for" src tests scripts docs`：
    - 生产代码/API（src / scripts）：**0 残留**；
    - 测试：除"禁止残留"断言外 **0 残留**（防 provider_for 删除定义却残留 import / monkeypatch / fixture）；
    - docs（ADR / migration log / deletion review）：允许作为历史记录出现。
  - **canonical-only 断言**（补充 3）：删除后 `run_round → validate_hook → run_validation` 为唯一验证执行路径；`rg "validate_step" src` 为空 + 静态断言无 fallback 分支。
  - 回归：定向全绿 + B3/B4/EP1 门 + A2 cycle check。
  - 文档：ADR-0511 标记 Implemented；ADR-0507 Phase-3 defer 项关闭；deletion review 更新。
- **验收:** M8（零残留）+ canonical-only + 全门全绿。

## 4. 测试执行顺序
1. **P0 基线**（先于一切实现）。
2. **P1**：I1 注入/标记/校验单测 → None 测量零变化回归。
3. **P2**：I2 退出门迁移 + I3 parity 迁移。
4. **P3**：I4 删除 → I5 搜索门 + canonical-only + 全量回归 + 合入。
5. **不跑完整 pytest**（网络/LLM/ccxt 挂起约束——手选定向文件）。

## 5. 风险与缓解
| 风险 | 等级 | 缓解 |
|---|---|---|
| 注入参数改变 run_validation 生产行为 | 高 | 默认 None 零变化 + P0 基线 + I1 回归 |
| 长度校验暴露既有测试隐式长度不匹配 | 中 | 迁移时同步修正（语义修正非回归）；P0 基线先记录 |
| B3/B4 门迁移破坏固定种子 parity | 高 | P0 基线 + 迁移前后 parity 断言 + `_ics` 生成逻辑不变 |
| 删除 legacy 后残留 import/fixture/monkeypatch | 中 | 零残留搜索门（rg 区分 src/tests/docs） |
| run_round 意外保留 validate_step fallback | 高 | canonical-only 断言（rg validate_step src 为空） |
| 判定语义被连带改动 | 高 | 零判定改动断言（scorecard/governance/policy/lifecycle 未触碰） |

## 6. 定义完成（EP1 Phase 9 DoD）
- [ ] P0 基线确认（B3/B4/EP1 门 + 定向 + 范围基线）
- [ ] I1：`run_validation(ics=None)` 注入参数 + 长度校验 + `measurement_source` 系统派生（M1..M5）
- [ ] I2：B3/B4 退出门迁移（固定种子确定性保留，M6）
- [ ] I3：parity 测试迁移（`run_validation(ics=...)` ↔ `a2_validate`，M7）
- [ ] I4：删除 `validate_step` / `ics_provider` / `provider_for` + 连带测试（`a2_exit_gate.validate` 保留）
- [ ] I5：零残留搜索门（src/scripts 0 残留；tests 除禁止残留断言外 0 残留；docs 允许历史记录）+ canonical-only 断言（run_round → validate_hook → run_validation 唯一路径）
- [ ] 全门全绿：B3/B4/EP1 门 + A2 cycle check + 定向回归
- [ ] 零判定改动：scorecard / governance / policy / lifecycle 未触碰

## 7. EP1 Phase 9 之后（记录，不在本期）
- news PIT 查询（后置独立子项）。
- 定时/调度标注（HR-3 defer；ADR-0507 AD-3）。
- 跨 regime 聚合（B2 Knowledge Graph context 维度）。
- A2 退出标准在真实数据上的首次执行验收。